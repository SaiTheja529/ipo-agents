from datetime import date

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from ipo_agents import sources as src
from ipo_agents.brain import LLMBrain
from ipo_agents.demo import DemoBrain, demo_ipos, demo_search
from ipo_agents.graph import build_graph
from ipo_agents.models import Finding, Source
from ipo_agents.verify import is_proven

PAGE = Source(url="https://a.example/x", text="Acme revenue rose to Rs 120 crore in FY26.")


def finding(**changes):
    base = dict(claim="Revenue was 120 crore", quote="Acme revenue rose to Rs 120 crore",
                url=PAGE.url, stance="positive")
    return Finding(**(base | changes))


def test_verifier_accepts_real_proof():
    assert is_proven(finding(), [PAGE], "Acme Ltd")


@pytest.mark.parametrize("changes", [
    {"quote": "Acme revenue tripled to Rs 900 crore"},  # invented quote
    {"claim": "Revenue was 210 crore"},                 # number not in quote
    {"url": "https://other.example/"},                  # wrong page
    {"quote": "Acme"},                                  # too short
])
def test_verifier_rejects_bad_proof(changes):
    assert not is_proven(finding(**changes), [PAGE], "Acme Ltd")


def test_verifier_rejects_other_company():
    assert not is_proven(finding(), [PAGE], "Zenith Ltd")


@pytest.mark.parametrize("text,expected", [
    ("₹120 – ₹127", 127), ("₹120-₹127", 127), ("120-127", 127), ("₹-3", -3),
    ("1,250", 1250), ("--", None), ("", None),
])
def test_parse_number(text, expected):
    assert src.parse_number(text) == expected


def test_parse_html_table():
    html = """<h2>SME IPOs</h2><table><tr><th>Company</th><th>Open Date</th><th>Price Band</th>
    <th>GMP (₹)</th><th>GMP %</th><th>Close Date</th></tr>
    <tr><td>Acme</td><td>09 Dec 2026</td><td>₹90 – ₹100</td><td>₹12</td><td>12%</td><td>11 Dec 2026</td></tr>
    <tr><td>Broken</td><td>TBA</td><td>-</td><td>-</td><td>-</td><td>TBA</td></tr></table>"""
    [ipo] = src.parse_html(html)
    assert (ipo.name, ipo.segment, ipo.price, ipo.gmp) == ("Acme", "SME", 100, 12)
    assert src.open_on([ipo], date(2026, 12, 10)) == [ipo]
    assert src.open_on([ipo], date(2026, 12, 12)) == []


def test_robots_refusal(monkeypatch):
    class Reply:
        status_code = 200
        text = "User-agent: *\nDisallow: /"
        def raise_for_status(self): pass

    monkeypatch.setattr(src.requests, "get", lambda *a, **k: Reply())
    with pytest.raises(PermissionError):
        src.load_url("https://site.example/gmp")


def run(load=demo_ipos, search=demo_search, brain=None):
    return build_graph(load, search, brain or DemoBrain()).invoke({"today": date.today()})


def test_full_graph():
    result = run()
    assert len(result["evaluations"]) == 2
    assert "Top-ranked candidate: Alphaexample Foods Ltd" in result["report"]
    assert all(e.rejected == 1 for e in result["evaluations"])  # the invented cash-flow figure
    assert "999" not in result["report"]
    beta = next(e for e in result["evaluations"] if e.ipo.name.startswith("Betasample"))
    assert not beta.eligible and beta.verified["red_flags"]  # SEBI order blocks it


def test_failed_search_gives_no_candidate():
    def broken(query):
        raise TimeoutError("search down")

    result = run(search=broken)
    assert "No clear candidate" in result["report"]
    assert "search down" in result["report"]


def test_nothing_open():
    assert "No IPOs are open" in run(load=lambda: [])["report"]


def test_debate_prompt_runs_through_langchain():
    from ipo_agents.brain import Debate
    expected = Debate(case_for="For.", case_against="Against.")
    seen = []

    class FakeLLM(RunnableLambda):
        def __init__(self):
            super().__init__(lambda prompt: AIMessage(content=""))

        def with_structured_output(self, schema):
            assert schema is Debate
            return RunnableLambda(lambda prompt: seen.append(prompt.to_string()) or expected)

    evaluation = run()["evaluations"][0]
    assert LLMBrain(llm=FakeLLM()).debate(evaluation) == expected
    assert "QIB subscription: 42.5×" in seen[0] and "medium confidence" in seen[0]


# --- ipowatch-style GMP table (invented rows, same layout as the live page) ---

IPOWATCH_HTML = """<table><thead><tr><th>IPO NAME</th><th>IPO GMP</th><th>TREND</th>
<th>PRICE BAND</th><th>% CHANGE</th><th>DATE</th><th>TYPE</th><th>STATUS</th><th>LAST UPDATED</th>
</tr></thead><tbody>
<tr><td>Opencase Ltd</td><td>+₹23</td><td>↓</td><td>₹225 - ₹240</td><td>+9.58%</td>
<td>8 Dec - 10 Dec</td><td>Mainboard</td><td>Open</td><td>10 Dec 2026</td></tr>
<tr><td>Finished Ltd</td><td>+₹13</td><td>↑</td><td>₹450 - ₹473</td><td>+2.75%</td>
<td>4 Dec - 8 Dec</td><td>Mainboard</td><td>Closed</td><td>10 Dec 2026</td></tr>
<tr><td>Closedearly Ltd</td><td>₹0</td><td>→</td><td>₹64 - ₹66</td><td>0%</td>
<td>8 Dec - 11 Dec</td><td>BSE SME</td><td>Closed</td><td>10 Dec 2026</td></tr>
<tr><td>Upcoming Ltd</td><td>₹5</td><td>↑</td><td>₹81</td><td>+6%</td>
<td>15 Dec - 17 Dec</td><td>NSE Emerge</td><td>Upcoming</td><td>10 Dec 2026</td></tr>
</tbody></table>
<table><tr><th>Company</th><th>List Date</th><th>Issue Price</th><th>List Price</th></tr>
<tr><td>Listed Ltd</td><td>10 Dec 2026</td><td>₹90</td><td>₹96</td></tr></table>"""

TODAY = date(2026, 12, 10)


def test_ipowatch_layout_is_read():
    ipos = src.parse_html(IPOWATCH_HTML, TODAY, source_url="https://gmp.example/page")
    assert [i.name for i in ipos] == ["Opencase Ltd", "Finished Ltd", "Closedearly Ltd", "Upcoming Ltd"]
    first = ipos[0]
    assert (first.price, first.gmp, first.gmp_trend, first.status, first.segment) == (240, 23, "down", "Open", "Mainboard")
    assert (first.open_date, first.close_date) == (date(2026, 12, 8), TODAY)
    assert ipos[2].segment == "BSE SME" and ipos[1].gmp_trend == "up"


def test_only_active_ipos_are_kept():
    """Finished, closed-early and upcoming IPOs are all dropped."""
    ipos = src.parse_html(IPOWATCH_HTML, TODAY)
    assert [i.name for i in src.open_on(ipos, TODAY)] == ["Opencase Ltd"]
    assert src.open_on(ipos, date(2026, 12, 11)) == []  # 'Open' but its last day has passed


@pytest.mark.parametrize("text,today,expected", [
    ("8 Dec - 10 Dec", date(2026, 12, 10), (date(2026, 12, 8), date(2026, 12, 10))),
    ("29 Dec – 2 Jan", date(2026, 12, 30), (date(2026, 12, 29), date(2027, 1, 2))),
    ("29 Dec - 2 Jan", date(2027, 1, 1), (date(2026, 12, 29), date(2027, 1, 2))),
    ("09 Dec 2026 - 11 Dec 2026", date(2026, 12, 10), (date(2026, 12, 9), date(2026, 12, 11))),
])
def test_date_range(text, today, expected):
    assert src.parse_date_range(text, today) == expected


def test_search_prefers_trusted_sites_then_tops_up(monkeypatch):
    from ipo_agents import search as srch
    calls = []

    class Reply:
        def __init__(self, urls): self.urls = urls
        def raise_for_status(self): pass
        def json(self): return {"results": [{"url": u, "content": "text"} for u in self.urls]}

    def post(url, headers, json, timeout):
        calls.append(json.get("include_domains"))
        return Reply(["https://nseindia.com/a"] if json.get("include_domains") else
                     ["https://nseindia.com/a", "https://blog.example/b"])

    monkeypatch.setattr(srch.requests, "post", post)
    found = srch.TavilySearch(api_key="test")("q")
    assert calls[0] == srch.TRUSTED_DOMAINS and calls[1] is None
    assert [s.url for s in found] == ["https://nseindia.com/a", "https://blog.example/b"]
