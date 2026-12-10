"""Round 2 of the redesign: number-based scoring, red-flag block, confidence, stage, gap filler."""
from datetime import date

from ipo_agents.demo import demo_ipos
from ipo_agents.extract import SectionResult, fill_gaps
from ipo_agents.facts import ExtractedFact, Extraction, Fact, FactSheet, RedFlag
from ipo_agents.graph import build_graph
from ipo_agents.models import Source
from ipo_agents.scoring import WEIGHTS, explain, ramp, score, signals, stage

IPO = demo_ipos()[0].model_copy(update={"name": "Acme Foods Ltd",
                                        "open_date": date(2026, 12, 9), "close_date": date(2026, 12, 11)})


def sheet(**values) -> FactSheet:
    return FactSheet(facts={k: Fact(field=k, value=v, quote="q", url="https://x.example/")
                            for k, v in values.items()})


GOOD = dict(qib_x=60, total_x=40, revenue_latest=130, revenue_prev=100, pat_latest=13, pat_prev=10,
            ronw_pct=25, debt_equity=0.2, pe_issue=20, pe_peer_median=30, ofs_pct=0, promoter_post_pct=72)


def test_ramp_both_directions_and_clipping():
    assert ramp(5, 0, 10) == 0.5 and ramp(-1, 0, 10) == 0 and ramp(20, 0, 10) == 1
    assert ramp(0.3, 2.0, 0.3) == 1 and ramp(3, 2.0, 0.3) == 0  # lower debt is better


def test_strong_numbers_score_full_marks():
    s = score(IPO, sheet(**GOOD), date(2026, 12, 11))
    assert s.score == 100 and s.parts == {p: float(w) for p, w in WEIGHTS.items()}


def test_size_of_a_number_matters_not_just_its_direction():
    slow = score(IPO, sheet(revenue_latest=103, revenue_prev=100), date(2026, 12, 11))
    fast = score(IPO, sheet(revenue_latest=200, revenue_prev=100), date(2026, 12, 11))
    assert fast.score > slow.score


def test_unknown_parts_are_left_out_not_given_half_marks():
    s = score(IPO, sheet(qib_x=60), date(2026, 12, 11))
    assert set(s.parts) == {"demand"} and s.score == 100 and s.confidence == "low"


def test_nothing_known_scores_zero_with_low_confidence():
    s = score(IPO, FactSheet(), date(2026, 12, 11))
    assert s.score == 0 and s.parts == {} and s.confidence == "low"


def test_loss_making_company_gets_no_valuation_credit():
    sigs = signals(sheet(pat_latest=-5, pe_issue=10, pe_peer_median=30))
    assert [s.value for s in sigs if s.part == "valuation"] == [0.0]


def test_pe_is_worked_out_from_market_cap_when_not_given():
    sigs = signals(sheet(market_cap=600, pat_latest=30, pe_peer_median=20))
    assert "P/E 20.0 vs peer median 20" in next(s.text for s in sigs if s.part == "valuation")


def test_confidence_needs_final_day_for_high():
    assert score(IPO, sheet(**GOOD), date(2026, 12, 10)).confidence == "medium"  # day 2 of 3
    assert score(IPO, sheet(**GOOD), date(2026, 12, 11)).confidence == "high"    # final day


def test_stage_labels_skip_weekends():
    friday_to_tuesday = IPO.model_copy(update={"open_date": date(2026, 12, 11), "close_date": date(2026, 12, 15)})
    assert stage(friday_to_tuesday, date(2026, 12, 14)) == ("provisional: day 2 of 3 of bidding", False)
    assert stage(friday_to_tuesday, date(2026, 12, 15))[1] is True
    assert stage(friday_to_tuesday, date(2026, 12, 10))[0] == "bidding not yet open"


def test_red_flag_is_reported_as_a_block():
    s = sheet(**GOOD)
    s.red_flags = [RedFlag(kind="regulatory_action", detail="SEBI order", quote="q", url="u")]
    scored = score(IPO, s, date(2026, 12, 11))
    assert scored.score == 100 and scored.blocked_by  # still scored, but blocked from being picked
    assert explain(s, scored.signals)["red_flags"][0].stance == "negative"


def test_each_fact_is_judged_by_its_own_rule():
    s = sheet(**GOOD)
    points = explain(s, signals(s))
    qib = next(f for f in points["demand"] if f.claim.startswith("QIB"))
    assert qib.stance == "positive" and "60×" in qib.claim


# --- gap filler ---

PAGE = Source(url="https://n.example/p", title="Acme Foods IPO",
              text="The Acme Foods QIB portion was subscribed 55.2 times on the final day.")


class GapBrain:
    def __init__(self):
        self.calls = 0

    def extract(self, section, ipo, sources):
        self.calls += 1
        if section != "demand":
            return Extraction()
        return Extraction(facts=[ExtractedFact(field="qib_x", value=55.2, unit="times", url=PAGE.url,
                                               quote="QIB portion was subscribed 55.2 times")])


def test_gap_filler_finds_missing_facts_and_stops_when_nothing_new():
    queries = []
    search = lambda q: queries.append(q) or [PAGE]
    brain = GapBrain()
    sheet_, results, filled = fill_gaps(IPO, [SectionResult("demand")], search, brain)
    assert sheet_.facts["qib_x"].value == 55.2 and filled == 1
    assert "QIB portion subscription" in queries[0]   # demand, the heaviest part, goes first
    assert len(queries) == 6                          # 2 rounds x 3 searches, never more
    assert all(r.origin == "gap" for r in results[1:])


def test_gap_filler_respects_its_budget_and_survives_errors():
    calls = []

    def broken(q):
        calls.append(q)
        raise TimeoutError("search down")

    _, results, filled = fill_gaps(IPO, [], broken, GapBrain())
    assert filled == 0 and len(calls) == 3  # stops after a round that found nothing
    assert all(r.error == "TimeoutError: search down" for r in results)


# --- the whole pipeline with an RHP ---

def test_graph_reads_the_rhp_when_official_search_finds_it(monkeypatch):
    from ipo_agents import rhp as rhp_mod
    from ipo_agents.demo import DemoBrain, demo_search
    pages = ["Alphaexample Foods Limited red herring prospectus",
             "Restated: revenue from operations 412.6, profit after tax 38.5, net worth 180"]
    monkeypatch.setattr(rhp_mod, "download", lambda url: b"%PDF")
    monkeypatch.setattr(rhp_mod, "pdf_pages", lambda data: pages)
    official = lambda q: [Source(url="https://www.sebi.gov.in/alpha-rhp.pdf", text="")]
    seen = []

    class Brain(DemoBrain):
        def extract(self, section, ipo, sources):
            seen.append((section, sources[0].url))
            return super().extract(section, ipo, sources)

    events = []
    graph = build_graph(lambda: demo_ipos()[:1], demo_search, Brain(), official_search=official,
                        on_event=events.append)
    result = graph.invoke({"today": date.today()})
    e = result["evaluations"][0]
    assert e.rhp_url == "https://www.sebi.gov.in/alpha-rhp.pdf" and e.origins["financials"] == "rhp"
    assert ("financials", "https://www.sebi.gov.in/alpha-rhp.pdf#page=2") in seen
    assert e.origins["demand"] == "web"
    assert {ev.get("step") for ev in events if ev.get("status") == "done"} >= {
        "financials", "valuation", "offer", "demand", "red_flags", "checker", "score"}
