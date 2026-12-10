"""Round 1 of the redesign: fact sheet, RHP page picking, extractors and the stronger checker."""
import pytest
from langchain_core.runnables import RunnableLambda

from ipo_agents import rhp as rhp_mod
from ipo_agents.brain import LLMBrain
from ipo_agents.demo import demo_ipos
from ipo_agents.extract import combine, extract_section, research
from ipo_agents.facts import ExtractedFact, Extraction, RedFlag, to_standard
from ipo_agents.models import Source
from ipo_agents.rhp import RHP, pick_pages
from ipo_agents.verify import build_sheet, check_fact, domain, mentions

CO = "Acme Foods Ltd"
WEB = Source(url="https://news.example/acme", title="Acme Foods IPO",
             text="Acme Foods reported revenue from operations of Rs 1,250 lakh in FY26. "
                  "The company posted a loss of (12.5) crore in FY24.")
NSE = Source(url="https://www.nseindia.com/acme", title="Acme Foods",
             text="Acme Foods revenue from operations stood at Rs 12.6 crore for FY26.")


def fact(**changes):
    base = dict(field="revenue_latest", value=1250, unit="lakh", url=WEB.url,
                quote="revenue from operations of Rs 1,250 lakh in FY26")
    return ExtractedFact(**(base | changes))


# --- units ---

@pytest.mark.parametrize("changes,expected", [
    ({}, 12.5),                                                   # lakh -> crore
    ({"value": 125, "unit": "million"}, 12.5),
    ({"value": 2, "unit": "billion"}, 200),
    ({"field": "ronw_pct", "value": 18, "unit": "percent"}, 18),
    ({"field": "debt_equity", "value": 0.4, "unit": "times"}, 0.4),  # times ~ ratio
    ({"field": "ronw_pct", "value": 18, "unit": "crore"}, None),   # wrong unit for field
    ({"field": "made_up"}, None),                                  # unknown field
])
def test_units_are_converted(changes, expected):
    assert to_standard(fact(**changes)) == expected


# --- the checker ---

def test_fact_with_real_quote_passes_in_crore():
    checked = check_fact(fact(), [WEB], CO)
    assert checked and checked.value == 12.5


@pytest.mark.parametrize("changes", [
    {"value": 1500},                                   # number not in quote
    {"quote": "revenue from operations of Rs 9,999 lakh in FY26", "value": 9999},  # invented quote
    {"url": "https://other.example/"},                 # wrong page
])
def test_fact_without_proof_is_dropped(changes):
    assert check_fact(fact(**changes), [WEB], CO) is None


def test_loss_in_brackets_is_accepted_as_negative():
    loss = fact(field="pat_2y_ago", value=-12.5, unit="crore",
                quote="The company posted a loss of (12.5) crore in FY24.")
    assert check_fact(loss, [WEB], CO).value == -12.5


def test_company_match_needs_two_name_words():
    assert mentions("shree ram twistex ipo opens", "Shree Ram Twistex Ltd")
    assert not mentions("shree cement results", "Shree Ram Twistex Ltd")
    assert mentions("acme files rhp", "Acme Ltd")


def test_agreeing_sources_keep_the_official_one():
    official = fact(url=NSE.url, value=12.6, unit="crore",
                    quote="revenue from operations stood at Rs 12.6 crore")
    sheet = build_sheet([fact(), official], [], [WEB, NSE], CO)
    assert sheet.facts["revenue_latest"].url == NSE.url  # 12.5 vs 12.6 agree within 5%


def test_disagreeing_sources_leave_the_field_unknown():
    page = Source(url="https://b.example/", title="Acme Foods",
                  text="Acme Foods revenue from operations was Rs 20 crore.")
    other = fact(url=page.url, value=20, unit="crore", quote="Acme Foods revenue from operations was Rs 20 crore")
    sheet = build_sheet([fact(), other], [], [WEB, page], CO)
    assert "revenue_latest" not in sheet.facts and len(sheet.conflicts["revenue_latest"]) == 2
    assert "revenue_latest" in sheet.missing("financials")


def test_red_flags_are_checked_and_deduplicated():
    page = Source(url="https://sebi.gov.in/o", title="Acme Foods order",
                  text="SEBI issued a show cause notice to Acme Foods promoters in 2025.")
    real = RedFlag(kind="regulatory_action", detail="SEBI notice", url=page.url,
                   quote="SEBI issued a show cause notice to Acme Foods promoters")
    fake = RedFlag(kind="auditor_qualification", detail="made up", url=page.url,
                   quote="The auditor refused to sign the accounts of Acme Foods")
    sheet = build_sheet([], [real, real, fake], [page], CO)
    assert sheet.red_flags == [real] and sheet.dropped == [fake]


def test_www_and_bare_domain_count_as_one_site():
    assert domain("https://www.x.com/a") == domain("https://x.com/b") == "x.com"


# --- RHP page picking ---

PAGES = [
    "Acme Foods Limited Red Herring Prospectus",
    "TABLE OF CONTENTS restated .......... 10 revenue from operations ..... 12 net worth ..... 14 "
    + " ..........".join(str(i) for i in range(10)),
    "Restated statement: revenue from operations 120.5, profit after tax 10.2, net worth 80",
    "Business overview of our factories",
    "Basis for Offer Price: P/E ratio 30 against listed peers",
]


def test_pick_pages_skips_contents_and_links_each_page():
    chosen = pick_pages(PAGES, "financials", "https://sebi.gov.in/rhp.pdf", CO)
    assert [s.url for s in chosen] == ["https://sebi.gov.in/rhp.pdf#page=3"]
    assert chosen[0].title.startswith(CO)  # page is labelled with the company


def test_pick_pages_respects_budget():
    assert pick_pages(PAGES, "financials", "u", CO, budget=10) == []


def test_rhp_of_another_company_is_refused(monkeypatch):
    search = lambda q: [Source(url="https://sebi.gov.in/zenith-rhp.pdf", text="")]
    monkeypatch.setattr(rhp_mod, "download", lambda url: b"%PDF")
    monkeypatch.setattr(rhp_mod, "pdf_pages", lambda data: ["Zenith Motors Limited prospectus"])
    assert RHP.fetch(search, CO) is None
    monkeypatch.setattr(rhp_mod, "pdf_pages", lambda data: PAGES)
    assert RHP.fetch(search, CO).url == "https://sebi.gov.in/zenith-rhp.pdf"


def test_draft_prospectus_is_not_used():
    search = lambda q: [Source(url="https://sebi.gov.in/acme-draft.pdf", text="")]
    assert rhp_mod.find_rhp(search, CO) is None


# --- extractors ---

class FakeBrain:
    def __init__(self, extraction=None, fail=False):
        self.extraction, self.fail, self.calls = extraction or Extraction(), fail, []

    def extract(self, section, ipo, sources):
        self.calls.append((section, [s.url for s in sources]))
        if self.fail:
            raise RuntimeError("model down")
        return self.extraction


IPO = demo_ipos()[0].model_copy(update={"name": CO})


def test_rhp_is_used_first_and_web_is_the_fallback():
    doc = RHP("https://sebi.gov.in/rhp.pdf", PAGES, CO)
    searched = []
    search = lambda q: searched.append(q) or [WEB]
    brain = FakeBrain()
    assert extract_section("financials", IPO, doc, search, brain).origin == "rhp"
    assert extract_section("demand", IPO, doc, search, brain).origin == "web"   # never in RHP
    assert extract_section("financials", IPO, None, search, brain).origin == "web"
    assert len(searched) == 2


def test_extractor_keeps_only_its_own_fields_and_survives_errors():
    mixed = Extraction(facts=[fact(), fact(field="qib_x", value=12, unit="times")])
    kept = extract_section("financials", IPO, None, lambda q: [WEB], FakeBrain(mixed))
    assert [f.field for f in kept.facts] == ["revenue_latest"]
    failed = extract_section("financials", IPO, None, lambda q: [WEB], FakeBrain(fail=True))
    assert failed.error == "RuntimeError: model down" and failed.facts == []


def test_research_builds_a_checked_fact_sheet():
    brain = FakeBrain(Extraction(facts=[fact(), fact(value=999)]))
    sheet, results, note = research(IPO, lambda q: [WEB], brain)
    assert sheet.facts["revenue_latest"].value == 12.5
    assert len(sheet.dropped) >= 1                       # the invented 999 was thrown out
    assert note == "no official search available"
    assert len(results) == 5 and 0 < sheet.coverage() < 1


def test_llm_brain_extract_uses_structured_output():
    expected = Extraction(facts=[fact()])

    class FakeLLM(RunnableLambda):
        def __init__(self):
            super().__init__(lambda prompt: None)

        def with_structured_output(self, schema):
            assert schema is Extraction
            return RunnableLambda(lambda prompt: expected)

    assert LLMBrain(llm=FakeLLM()).extract("financials", IPO, [WEB]) == expected
    assert combine(IPO, []).facts == {}
