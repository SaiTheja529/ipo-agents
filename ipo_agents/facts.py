"""The fact sheet: a fixed list of numbers each IPO is measured on.

Agents only copy numbers (with a quote and link). Code converts units, checks them and,
later, scores them. A field nobody could prove stays missing ("unknown").
"""
from typing import Literal

from pydantic import BaseModel, Field

# name: (section that reports it, unit it is stored in, what it means)
FIELDS: dict[str, tuple[str, str, str]] = {
    # Restated financials. "latest" = most recent full financial year in the RHP.
    "revenue_latest": ("financials", "crore", "Revenue from operations, latest full year"),
    "revenue_prev": ("financials", "crore", "Revenue from operations, one year before latest"),
    "revenue_2y_ago": ("financials", "crore", "Revenue from operations, two years before latest"),
    "pat_latest": ("financials", "crore", "Profit after tax, latest full year (negative if loss)"),
    "pat_prev": ("financials", "crore", "Profit after tax, one year before latest"),
    "pat_2y_ago": ("financials", "crore", "Profit after tax, two years before latest"),
    "ronw_pct": ("financials", "percent", "Return on net worth, latest full year"),
    "debt_equity": ("financials", "ratio", "Total debt divided by equity, latest"),
    "ocf_latest": ("financials", "crore", "Net cash from operating activities, latest full year"),
    # Valuation
    "pe_issue": ("valuation", "times", "P/E at the upper price band"),
    "pe_peer_median": ("valuation", "times", "Median P/E of the listed peers named in the RHP"),
    "market_cap": ("valuation", "crore", "Market capitalisation at the upper price band"),
    # The offer
    "issue_size": ("offer", "crore", "Total issue size"),
    "ofs_pct": ("offer", "percent", "Offer for sale as a share of the total issue"),
    "promoter_post_pct": ("offer", "percent", "Promoter holding after the issue"),
    # Demand (only known while or after bidding)
    "qib_x": ("demand", "times", "QIB portion subscription, times"),
    "nii_x": ("demand", "times", "NII portion subscription, times"),
    "retail_x": ("demand", "times", "Retail portion subscription, times"),
    "total_x": ("demand", "times", "Overall subscription, times"),
    "anchor_amount": ("demand", "crore", "Amount raised from anchor investors"),
}

# Short names for display.
LABELS = {
    "revenue_latest": "Revenue, latest year", "revenue_prev": "Revenue, year before",
    "revenue_2y_ago": "Revenue, two years before", "pat_latest": "Profit after tax, latest year",
    "pat_prev": "Profit after tax, year before", "pat_2y_ago": "Profit after tax, two years before",
    "ronw_pct": "Return on net worth", "debt_equity": "Debt to equity",
    "ocf_latest": "Operating cash flow, latest year", "pe_issue": "P/E at upper band",
    "pe_peer_median": "Peer median P/E", "market_cap": "Market cap at upper band",
    "issue_size": "Issue size", "ofs_pct": "Offer for sale share", "promoter_post_pct": "Promoter holding after issue",
    "qib_x": "QIB subscription", "nii_x": "NII subscription", "retail_x": "Retail subscription",
    "total_x": "Overall subscription", "anchor_amount": "Anchor investment",
}

SECTIONS = ("financials", "valuation", "offer", "demand")

FLAG_KINDS = (
    "regulatory_action",        # SEBI / RBI / other regulator order against company or promoters
    "auditor_qualification",    # qualified opinion, emphasis of matter, going-concern doubt
    "criminal_case_promoter",   # criminal proceedings against promoters or directors
    "customer_concentration",   # one customer, or top few, give most revenue
    "related_party_dependence", # large share of business with related parties
)

Unit = Literal["crore", "lakh", "million", "billion", "percent", "times", "ratio"]

# Money is stored in ₹ crore. 1 crore = 100 lakh = 10 million.
TO_CRORE = {"crore": 1.0, "lakh": 0.01, "million": 0.1, "billion": 100.0}


class ExtractedFact(BaseModel):
    """What an extractor agent returns. `value` is the number exactly as written in the quote."""
    field: str = Field(description="One of the field names listed in the instructions")
    value: float = Field(description="The number exactly as it appears in the quote, no conversion")
    unit: Unit = Field(description="Unit used in the quote for this number")
    quote: str = Field(description="Text copied exactly from the source that contains the number")
    url: str = Field(description="URL of the source containing the quote")


class RedFlag(BaseModel):
    kind: Literal[FLAG_KINDS] = Field(description="Type of red flag")  # type: ignore[valid-type]
    detail: str = Field(description="One short sentence on what the problem is")
    quote: str = Field(description="Text copied exactly from the source that proves it")
    url: str = Field(description="URL of the source containing the quote")


class Extraction(BaseModel):
    facts: list[ExtractedFact] = Field(default_factory=list, max_length=20)
    red_flags: list[RedFlag] = Field(default_factory=list, max_length=8)


class Fact(BaseModel):
    """A checked fact, in the field's standard unit."""
    field: str
    value: float
    quote: str
    url: str


class FactSheet(BaseModel):
    facts: dict[str, Fact] = Field(default_factory=dict)
    red_flags: list[RedFlag] = Field(default_factory=list)
    conflicts: dict[str, list[Fact]] = Field(default_factory=dict)  # sources disagreed
    dropped: list[ExtractedFact | RedFlag] = Field(default_factory=list)  # failed the check

    def missing(self, section: str | None = None) -> list[str]:
        return [name for name, (sec, _, _) in FIELDS.items()
                if name not in self.facts and (section is None or sec == section)]

    def coverage(self) -> float:
        return len(self.facts) / len(FIELDS)


def to_standard(fact: ExtractedFact) -> float | None:
    """Convert to the field's stored unit; None if the unit makes no sense for the field."""
    if fact.field not in FIELDS:
        return None
    target = FIELDS[fact.field][1]
    if target == "crore":
        factor = TO_CRORE.get(fact.unit)
        return None if factor is None else round(fact.value * factor, 4)
    return fact.value if fact.unit == target or {fact.unit, target} <= {"times", "ratio"} else None


def field_guide(section: str) -> str:
    """Field list for one section, written into an extractor's instructions."""
    return "\n".join(f"- {name}: {meaning}" for name, (sec, _, meaning) in FIELDS.items() if sec == section)
