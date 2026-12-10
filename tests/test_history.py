"""History builder, phase A: seed import, NSE listing-price check, demand-only back-test."""
import csv
import sys
from datetime import date, timedelta

import pytest

from ipo_agents.backtest import run_backtest
from ipo_agents.history import (NSEPrices, build, import_seeds, map_columns, name_key, parse_years,
                                render, write_history)

# Columns as Chittorgarh's report names them, copied from a web page (tab-separated).
CHITTOR = (
    "Company Name\tOpening Date\tIssue Price\tIssue Amount\tQIB (x)\tNII (x)\tRetail (x)\tTotal\t"
    "Listing Date\tOpen Price on Listing\tClose Price on Listing\t% Gain / Loss\n"
    "Acme Foods Ltd\tDec 2, 2024\t100\t600\t42.5\t20.1\t8.2\t25.3\tDec 9, 2024\t120\t118.5\t18.5\n"
    "Zen Small Ltd\tDec 3, 2024\t50\t20\t5\t5\t5\t5\tDec 10, 2024\t55\t54\t8\n"
)
# Dataset-style CSV: one date column, gain in percent, HNI/RII names.
DATASET = (
    "IPO_Name,Date,Issue_Size(crores),QIB,HNI,RII,Total,Issue_Price,Listing_Gains\n"
    "Beta Motors Limited,15/03/2021,1450,0.9,1.2,2.0,1.4,250,-8.0\n"
    "Old Co Ltd,15/03/2016,100,10,10,10,10,100,5\n"
)


@pytest.fixture
def seeds(tmp_path):
    a, b = tmp_path / "chittor.tsv", tmp_path / "dataset.csv"
    a.write_text(CHITTOR)
    b.write_text(DATASET)
    return [str(a), str(b)]


def test_columns_are_recognised_from_common_names():
    mapping = map_columns(["Company Name", "QIB (x)", "Close Price on Listing", "Open Price on Listing",
                           "% Gain / Loss", "Issue_Size(crores)", "HNI", "Date"])
    assert mapping == {"Company Name": "name", "QIB (x)": "qib_x", "Close Price on Listing": "listing_price",
                       "Open Price on Listing": "listing_open", "% Gain / Loss": "listing_gain_pct",
                       "Issue_Size(crores)": "issue_size", "HNI": "nii_x", "Date": "listing_date"}


def test_a_map_overrides_the_guess():
    mapping = map_columns(["Firm", "Day Listed"], {"Day Listed": "listing_date", "Firm": "name"})
    assert mapping == {"Firm": "name", "Day Listed": "listing_date"}


def test_build_imports_both_formats_and_filters(seeds):
    imported = import_seeds(seeds)
    rows, report = build(imported, parse_years("2018-"))
    names = [r["name"] for r in rows]
    assert names == ["Beta Motors Limited", "Acme Foods Ltd", "Zen Small Ltd"]  # 2016 row left out
    acme = rows[1]
    assert acme["listing_price"] == "118.5" and acme["open_date"] == "2024-12-02"  # close, not open
    assert acme["qib_x"] == "42.5" and acme["listing_basis"] == "close"
    beta = rows[0]
    assert beta["listing_price"] == "230" and beta["close_date"] == ""  # 250 x (1 - 8%)
    assert report.kept == 3 and report.coverage["qib_x"] == 3


def test_sme_and_rows_without_price_are_left_out(tmp_path):
    path = tmp_path / "s.csv"
    path.write_text("Company Name,Segment,Listing Date,Issue Price,Close Price on Listing\n"
                    "Tiny Ltd,NSE SME,2024-01-10,50,60\nNoprice Ltd,Mainboard,2024-01-10,,60\n"
                    "Nolist Ltd,Mainboard,2024-01-10,50,\n")
    rows, report = build(import_seeds([str(path)]), (2018, None))
    assert rows == [] and len(report.skipped) == 3


def test_duplicates_keep_the_fuller_row(tmp_path):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    a.write_text("Company Name,Listing Date,Issue Price,Close Price on Listing\nAcme Foods Ltd,2024-12-09,100,118\n")
    b.write_text("Company Name,Listing Date,Issue Price,Close Price on Listing,QIB (x)\n"
                 "ACME FOODS LIMITED,2024-12-09,100,118,42\n")
    rows, report = build(import_seeds([str(a), str(b)]), (2018, None))
    assert len(rows) == 1 and rows[0]["qib_x"] == "42" and report.duplicates


# --- NSE ---

EQUITY_L = ("SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE\n"
            "ACMEFOODS,Acme Foods Limited,EQ,09-DEC-2024,10\n"
            "ACMEOLD,Acme Foods Limited,EQ,01-JAN-2001,10\n")
BHAV = ("SYMBOL, SERIES, DATE1, OPEN_PRICE, CLOSE_PRICE\n"
        "ACMEFOODS, EQ, 09-Dec-2024, 121.00, 120.00\n")


def fake_nse(tmp_path, files):
    calls = []

    def fetch(url):
        calls.append(url)
        for key, text in files.items():
            if url.endswith(key):
                return text
        return None
    return NSEPrices(tmp_path / "cache", fetch), calls


def test_nse_matches_name_and_listing_date_and_corrects_the_seed(tmp_path, seeds):
    nse, calls = fake_nse(tmp_path, {"EQUITY_L.csv": EQUITY_L, "sec_bhavdata_full_09122024.csv": BHAV})
    assert nse.symbol("ACME FOODS LTD", date(2024, 12, 9)) == "ACMEFOODS"
    assert nse.symbol("Acme Foods Ltd", date(2010, 5, 5)) is None  # same name, other listing
    rows, report = build(import_seeds(seeds), (2018, None), nse)
    acme = next(r for r in rows if r["name"] == "Acme Foods Ltd")
    assert acme["listing_price"] == "120" and acme["listing_checked"] == "nse"
    assert report.nse_checked == 1 and report.nse_not_found == 2 and report.nse_disagreed == []
    before = len(calls)
    build(import_seeds(seeds), (2018, None), NSEPrices(tmp_path / "cache", lambda url: calls.append(url)))
    assert len(calls) == before  # everything came from the cache


def test_nse_big_difference_is_reported(tmp_path, seeds):
    bhav = BHAV.replace("120.00", "150.00")
    nse, _ = fake_nse(tmp_path, {"EQUITY_L.csv": EQUITY_L, "sec_bhavdata_full_09122024.csv": bhav})
    _, report = build(import_seeds(seeds), (2018, None), nse)
    assert report.nse_disagreed == ["Acme Foods Ltd: seed 118.5, NSE 150 (NSE used)"]


def test_nse_failure_falls_back_to_seed_prices(tmp_path, seeds):
    def refuse(url):
        raise ConnectionError("blocked")
    rows, report = build(import_seeds(seeds), (2018, None), NSEPrices(tmp_path / "c", refuse))
    assert report.nse_error == "ConnectionError: blocked"
    assert all(r["listing_checked"] == "no" for r in rows) and len(rows) == 3
    assert "seed prices were used" in render(import_seeds(seeds), report, tmp_path / "h.csv")


def test_unquoted_comma_row_is_reported_not_crashing(tmp_path):
    path = tmp_path / "s.csv"
    path.write_text("Company Name,Opening Date,Listing Date,Issue Price,Close Price on Listing\n"
                    "Bad Ltd,Nov 22, 2023,2023-11-30,500,600\nGood Ltd,2023-11-22,2023-11-30,500,600\n")
    imported = import_seeds([str(path)])
    assert [r.values["name"] for r in imported.rows] == ["Good Ltd"]
    assert "needs quotes" in imported.problems[0]


def test_name_key_ignores_suffixes_and_case():
    assert name_key("ACME FOODS LIMITED") == name_key("Acme Foods Ltd.") == "acme foods"


# --- the built file feeds the demand-only back-test ---

def test_built_history_runs_a_demand_only_backtest(tmp_path):
    lines = ["Company Name,Opening Date,Listing Date,Issue Price,Close Price on Listing,QIB (x),Total"]
    start = date(2020, 1, 6)
    for i in range(80):
        qib = [0.8, 3, 12, 60, 150][i % 5]
        opened = start + timedelta(days=10 * i)
        price = 120 if qib > 10 else 90
        lines.append(f"Co {i} Ltd,{opened},{opened + timedelta(days=7)},100,{price},{qib},{qib / 2}")
    seed = tmp_path / "seed.csv"
    seed.write_text("\n".join(lines) + "\n")
    rows, _ = build(import_seeds([str(seed)]), (2018, None))
    out = tmp_path / "history.csv"
    write_history(rows, out)
    result = run_backtest(str(out), ["demand"])
    assert result.parts == ["demand"] and result.fitted["demand"] == 100
    fitted60 = next(o for o in result.outcomes if o.rule == "Score 60+ (fitted weights)")
    assert fitted60.picks > 0 and fitted60.hit_rate == 1.0
    with pytest.raises(ValueError, match="partial back-test"):
        from ipo_agents.backtest import save_weights
        save_weights(result, tmp_path / "w.json")
    with pytest.raises(ValueError, match="Unknown part"):
        run_backtest(str(out), ["demandd"])


def test_command_line_refuses_to_overwrite(tmp_path, monkeypatch, seeds):
    import main
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "history.csv").write_text("keep me")
    monkeypatch.setattr(sys, "argv", ["main.py", "--build-history", "--seed", seeds[0], "--no-nse"])
    with pytest.raises(SystemExit, match="already exists"):
        main.main()
    assert (tmp_path / "data" / "history.csv").read_text() == "keep me"
    monkeypatch.setattr(sys, "argv", ["main.py", "--build-history", "--seed", seeds[0], "--no-nse", "--force"])
    main.main()
    with open(tmp_path / "data" / "history.csv") as handle:
        assert [r["name"] for r in csv.DictReader(handle)] == ["Acme Foods Ltd", "Zen Small Ltd"]
