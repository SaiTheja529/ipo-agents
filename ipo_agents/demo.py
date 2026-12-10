"""Offline demo with invented companies: no API keys, no network."""
from datetime import date, timedelta

from .facts import ExtractedFact, Extraction, RedFlag
from .models import IPO, Source


def demo_ipos():
    today = date.today()
    window = {"open_date": today - timedelta(days=1), "close_date": today + timedelta(days=2)}
    return [
        IPO(name="Alphaexample Foods Ltd", price=100, gmp=18, previous_gmp=12, gmp_trend="up", status="Open", **window),
        IPO(name="Betasample Motors Ltd", price=250, gmp=60, previous_gmp=75, gmp_trend="down", status="Open", **window),
    ]


# Invented pages. Each fact: (field, value as written, unit, exact quote from the page).
PAGES = {
    "Alphaexample": {
        "financials": (
            "Alphaexample Foods revenue from operations rose to Rs 412.6 crore in FY26 from Rs 351.2 crore "
            "in FY25. Profit after tax was Rs 38.5 crore in FY26 against Rs 29.1 crore in FY25. Return on "
            "net worth stood at 21.4% and the debt to equity ratio was 0.32 times.",
            [("revenue_latest", 412.6, "crore", "revenue from operations rose to Rs 412.6 crore in FY26"),
             ("revenue_prev", 351.2, "crore", "from Rs 351.2 crore in FY25"),
             ("pat_latest", 38.5, "crore", "Profit after tax was Rs 38.5 crore in FY26"),
             ("pat_prev", 29.1, "crore", "against Rs 29.1 crore in FY25"),
             ("ronw_pct", 21.4, "percent", "Return on net worth stood at 21.4%"),
             ("debt_equity", 0.32, "times", "the debt to equity ratio was 0.32 times")],
        ),
        "valuation": (
            "Alphaexample Foods is priced at a P/E of 28.4 times at the upper band, against a peer median "
            "P/E of 41 times.",
            [("pe_issue", 28.4, "times", "priced at a P/E of 28.4 times at the upper band"),
             ("pe_peer_median", 41, "times", "against a peer median P/E of 41 times")],
        ),
        "offer": (
            "The Alphaexample Foods issue of Rs 600 crore has an offer for sale making up 35% of the issue. "
            "Promoters will hold 68.2% after the issue.",
            [("issue_size", 600, "crore", "issue of Rs 600 crore has an offer for sale"),
             ("ofs_pct", 35, "percent", "offer for sale making up 35% of the issue"),
             ("promoter_post_pct", 68.2, "percent", "Promoters will hold 68.2% after the issue")],
        ),
        "demand": (
            "By day two the Alphaexample Foods QIB portion was subscribed 42.5 times and the issue overall "
            "18.3 times. Anchor investors put in Rs 180 crore.",
            [("qib_x", 42.5, "times", "QIB portion was subscribed 42.5 times"),
             ("total_x", 18.3, "times", "the issue overall 18.3 times"),
             ("anchor_amount", 180, "crore", "Anchor investors put in Rs 180 crore")],
        ),
        "red_flags": ("Alphaexample Foods disclosed no material pending litigation.", []),
    },
    "Betasample": {
        "financials": (
            "Betasample Motors revenue from operations fell to Rs 820 crore in FY26 from Rs 905.3 crore in "
            "FY25. It reported a loss after tax of Rs (46.2) crore in FY26. The debt to equity ratio was "
            "1.85 times.",
            [("revenue_latest", 820, "crore", "revenue from operations fell to Rs 820 crore in FY26"),
             ("revenue_prev", 905.3, "crore", "from Rs 905.3 crore in FY25"),
             ("pat_latest", -46.2, "crore", "reported a loss after tax of Rs (46.2) crore in FY26"),
             ("debt_equity", 1.85, "times", "The debt to equity ratio was 1.85 times")],
        ),
        "valuation": ("Betasample Motors has no earnings, so no P/E is given.", []),
        "offer": (
            "The Betasample Motors issue is entirely an offer for sale: 100% of the Rs 1,450 crore issue. "
            "Promoters will hold 51% after the issue.",
            [("ofs_pct", 100, "percent", "entirely an offer for sale: 100% of the Rs 1,450 crore issue"),
             ("issue_size", 1450, "crore", "100% of the Rs 1,450 crore issue"),
             ("promoter_post_pct", 51, "percent", "Promoters will hold 51% after the issue")],
        ),
        "demand": (
            "On day two the Betasample Motors QIB portion was subscribed 0.9 times and the issue overall "
            "1.4 times.",
            [("qib_x", 0.9, "times", "QIB portion was subscribed 0.9 times"),
             ("total_x", 1.4, "times", "the issue overall 1.4 times")],
        ),
        "red_flags": (
            "SEBI passed an order against Betasample Motors promoters in 2025 over disclosure lapses.",
            [],
        ),
    },
}
FLAGS = {"Betasample": [RedFlag(kind="regulatory_action", detail="SEBI order against the promoters in 2025",
                                quote="SEBI passed an order against Betasample Motors promoters in 2025",
                                url="")]}


def _section(query: str) -> str:
    q = query.lower()
    for word, section in (("subscription", "demand"), ("litigation", "red_flags"), ("p/e", "valuation"),
                          ("offer for sale", "offer"), ("promoter", "offer")):
        if word in q:
            return section
    return "financials"


def demo_search(query: str):
    name = query.split('"')[1]
    company, section = name.split()[0], _section(query)
    return [Source(url=f"https://{section.replace('_', '-')}.example/{company.lower()}",
                   title=f"{name} IPO", text=PAGES[company][section][0])]


class DemoBrain:
    def extract(self, section, ipo, sources):
        company = ipo.name.split()[0]
        url = sources[0].url
        facts = [ExtractedFact(field=f, value=v, unit=u, quote=q, url=url)
                 for f, v, u, q in PAGES[company][section][1]]
        if section == "financials":
            # Deliberately invented fact, to show the checker throwing it out.
            facts.append(ExtractedFact(field="ocf_latest", value=999, unit="crore", url=url,
                                       quote="operating cash flow tripled to Rs 999 crore"))
        flags = [f.model_copy(update={"url": url}) for f in FLAGS.get(company, [])] \
            if section == "red_flags" else []
        return Extraction(facts=facts, red_flags=flags)

    def debate(self, evaluation):
        from .brain import Debate
        return Debate(
            case_for="Demo text: institutions bid heavily, profit is growing and the price is below peers.",
            case_against="Demo text: bidding is not final, so demand may still change, and the RHP was not read.",
        )
