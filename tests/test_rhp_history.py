"""History builder, phase B: SEBI RHP list, RHP extraction without web search, merge, spot-check."""
import csv
import sys
from datetime import date

import pytest

from ipo_agents import rhp_history as rh
from ipo_agents.facts import ExtractedFact, Extraction, RedFlag
from ipo_agents.history import HISTORY_COLUMNS

# The two row layouts SEBI's list uses (first page, and pages loaded later).
PAGE0 = """<tr><td>Dec 10, 2024</td> <td><a href="https://www.sebi.gov.in/c.pdf" target="_blank"
title="Acme Foods Limited – Corrigendum to RHP" class="points"> Acme Foods Limited – Corrigendum to RHP</a></td></tr>
<tr><td>Dec 02, 2024</td> <td><a href="https://www.sebi.gov.in/filings/acme-foods-limited-rhp_1.html" target="_blank"
title="Acme Foods Limited - RHP <br><a href= 'https://www.sebi.gov.in/ap.pdf' style=color:#000000>Acme Foods Limited - Abridged Prospectus</a>" class="points">
Acme Foods Limited - RHP</a></td></tr>
<input type='hidden' name='totalpage' value=3 />"""
PAGE1 = """<td>Mar 01, 2021</td><td><a href='https://www.sebi.gov.in/beta-motors.pdf'  target="_blank"
title="Beta Motors Limited – Red Herring Prospectus Beta Motors Limited - Abridged Prospectus" class='points'>Beta Motors Limited – Red Herring Prospectus <br/></a></td>
<td>Feb 01, 2016</td><td><a href='https://www.sebi.gov.in/old.pdf' class='points'>Old Co Limited - RHP</a></td>"""
PAGE2 = "<td>Jan 01, 2010</td><td><a href='https://x/never.pdf'>Never Read Limited - RHP</a></td>"


def test_both_list_layouts_are_read_and_non_rhps_skipped():
    entries = rh.parse_list(PAGE0) + rh.parse_list(PAGE1)
    assert [(e.filed, e.company) for e in entries] == [
        (date(2024, 12, 2), "Acme Foods Limited"), (date(2021, 3, 1), "Beta Motors Limited"),
        (date(2016, 2, 1), "Old Co Limited")]


def make_index(tmp_path, pages=(PAGE0, PAGE1, PAGE2), since=2018):
    calls = []
    index = rh.SEBIIndex(tmp_path, since, lambda n: calls.append(n) or pages[n])
    return index, calls


def test_index_stops_at_the_start_year_and_is_cached(tmp_path):
    index, calls = make_index(tmp_path)
    assert len(index.entries()) == 3 and calls == [0, 1]  # page 1 reached 2016, so page 2 never read
    again, calls2 = make_index(tmp_path)
    again.entries()
    assert calls2 == []  # read from today's cache


def test_find_matches_name_and_filing_window(tmp_path):
    index, _ = make_index(tmp_path)
    assert index.find("ACME FOODS LTD", date(2024, 12, 12)).filed == date(2024, 12, 2)
    assert index.find("Acme Foods Ltd", date(2024, 11, 30)) is None   # filed after listing: not it
    assert index.find("Acme Foods Ltd", date(2025, 6, 1)) is None     # over 90 days before listing
    assert index.find("Zenith Ltd", date(2024, 12, 12)) is None


def test_pdf_link_direct_or_from_frame():
    direct = rh.Entry(date(2021, 3, 1), "https://www.sebi.gov.in/beta.pdf", "Beta - RHP")
    assert rh.pdf_link(direct) == direct.url
    page = "<iframe src='../../../web/?file=https://www.sebi.gov.in/sebi_data/attachdocs/x/1.pdf' width='100%'>"
    framed = rh.Entry(date(2024, 12, 2), "https://www.sebi.gov.in/a.html", "Acme - RHP")
    assert rh.pdf_link(framed, fetch=lambda url: page) == "https://www.sebi.gov.in/sebi_data/attachdocs/x/1.pdf"


# --- one IPO end to end, with a fake RHP and a fake AI ---

FILLER = "Business description of the company and its plants. " * 600  # makes the PDF "readable"
PAGES = ["Acme Foods Limited Red Herring Prospectus " + FILLER[:2000],
         "Restated summary: revenue from operations was Rs 412.6 crore in FY24 and profit after tax "
         "was Rs 38.5 crore. Net worth and total borrowings are shown below.",
         "Basis for Offer Price: the average industry P/E of listed peers is 25.6. Basic EPS 18.04.",
         "Outstanding litigation: SEBI issued a show cause notice to Acme Foods promoters in 2023.",
         FILLER]
ROW = {c: "" for c in HISTORY_COLUMNS} | {"name": "Acme Foods Ltd", "listing_date": "2024-12-12",
                                          "open_date": "2024-12-04", "issue_price": "100",
                                          "listing_price": "120", "qib_x": "42"}


class FakeBrain:
    def __init__(self):
        self.sections = []

    def extract(self, section, ipo, sources):
        self.sections.append(section)
        url = next((s.url for s in sources if "page=2" in s.url), sources[0].url)
        flag_url = next((s.url for s in sources if "page=4" in s.url), sources[0].url)
        if section == "financials":
            return Extraction(facts=[
                ExtractedFact(field="revenue_latest", value=412.6, unit="crore", url=url,
                              quote="revenue from operations was Rs 412.6 crore in FY24"),
                ExtractedFact(field="pat_latest", value=99, unit="crore", url=url,   # invented: dropped
                              quote="profit after tax was Rs 99 crore in FY24")])
        if section == "red_flags":
            return Extraction(red_flags=[RedFlag(kind="regulatory_action", detail="SEBI notice", url=flag_url,
                                                 quote="SEBI issued a show cause notice to Acme Foods promoters")])
        return Extraction()


def run_process(tmp_path, pages=PAGES, row=ROW):
    index, _ = make_index(tmp_path)
    brain = FakeBrain()
    result = rh.process(row, index, brain, tmp_path, link=lambda e: "https://www.sebi.gov.in/acme.pdf",
                        get_pdf=lambda url: list(pages))
    return result, brain


def test_rhp_is_extracted_without_web_search(tmp_path):
    result, brain = run_process(tmp_path)
    assert result.status == "done" and result.rhp_url == "https://www.sebi.gov.in/acme.pdf"
    assert result.facts["revenue_latest"]["value"] == 412.6 and "pat_latest" not in result.facts
    assert result.dropped == 1 and result.flags[0]["kind"] == "regulatory_action"
    # Only sections with matching RHP pages cost an AI call (this RHP has no offer pages,
    # and the web is never searched instead). Demand is never asked: it is not in an RHP.
    assert sorted(brain.sections) == ["financials", "red_flags", "valuation"]


def test_scanned_other_company_and_missing_rhps_are_reported(tmp_path):
    assert run_process(tmp_path, pages=["", " "])[0].status == "scanned"
    other = ["Zenith Motors Limited prospectus " + FILLER] + PAGES[1:]
    assert run_process(tmp_path / "b", pages=other)[0].status == "other company"
    assert run_process(tmp_path / "c", row=ROW | {"name": "Unknown Ltd"})[0].status == "not found"


def test_apply_fills_only_empty_columns_and_records_proof(tmp_path):
    result, _ = run_process(tmp_path)
    row = dict(ROW) | {"revenue_latest": "400"}  # a value from the seed: kept
    proof = rh.apply(row, result)
    assert row["revenue_latest"] == "400" and row["red_flag"] == "yes" and row["rhp_status"] == "done"
    assert [p["field"] for p in proof] == ["red_flag"]
    fresh = dict(ROW)
    proof = rh.apply(fresh, result)
    assert fresh["revenue_latest"] == "412.6" and proof[0]["source"].endswith("#page=2")
    sheet = rh.spot_check([fresh], proof)
    assert "Revenue, latest year: 412.6" in sheet and "[RHP page]" in sheet


def test_command_asks_first_caches_and_never_pays_twice(tmp_path, monkeypatch):
    import main
    monkeypatch.chdir(tmp_path)
    history = tmp_path / "history.csv"
    with open(history, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HISTORY_COLUMNS)
        writer.writeheader()
        writer.writerow(ROW)
    calls = []

    def fake_process(row, index, brain, cache, **kw):
        calls.append(row["name"])
        return rh.RHPResult("done", "https://www.sebi.gov.in/acme.pdf",
                            facts={"revenue_latest": {"value": 412.6, "quote": "q", "url": "u#page=2"}})
    monkeypatch.setattr(rh, "process", fake_process)
    monkeypatch.setattr("ipo_agents.brain.LLMBrain", lambda: object())

    monkeypatch.setattr(sys, "argv", ["main.py", "--rhp-facts", str(history)])
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    with pytest.raises(SystemExit, match="nothing was spent"):
        main.main()
    assert calls == []

    monkeypatch.setattr(sys, "argv", ["main.py", "--rhp-facts", str(history), "--yes"])
    main.main()
    main.main()  # second run: everything cached
    assert calls == ["Acme Foods Ltd"]
    with open(history) as handle:
        row = next(csv.DictReader(handle))
    assert row["revenue_latest"] == "412.6" and row["qib_x"] == "42" and row["rhp_status"] == "done"
    assert (tmp_path / "history_proof.csv").exists()
    assert list((tmp_path / "reports").glob("history-spotcheck-*.md"))
