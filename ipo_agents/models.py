from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class IPO(BaseModel):
    name: str
    segment: str = "Mainboard"
    open_date: date
    close_date: date
    price: float = Field(gt=0, description="Upper end of the price band")
    gmp: float | None = None
    previous_gmp: float | None = None
    gmp_trend: Literal["up", "down", "flat"] | None = None  # arrow shown by the GMP site
    status: str | None = None  # e.g. "Open" or "Closed", as the GMP site shows it
    source_url: str | None = None  # page the GMP was read from


class Source(BaseModel):
    url: str
    title: str = ""
    text: str


class Finding(BaseModel):
    claim: str = Field(description="One short factual statement")
    quote: str = Field(description="Text copied exactly from the source that proves the claim")
    url: str = Field(description="URL of the source containing the quote")
    stance: Literal["positive", "negative", "neutral"] = Field(
        description="What this means for an applicant"
    )
    reason: str | None = None  # the scoring rule's verdict, in words


class Evaluation(BaseModel):
    ipo: IPO
    score: float
    parts: dict[str, float]  # points per part; a part with no proven facts is left out
    verified: dict[str, list[Finding]]  # proven facts per part, judged by the scoring rules
    rejected: int
    dropped: dict[str, list[Finding]] = Field(default_factory=dict)  # failed the proof check
    errors: list[str]
    eligible: bool  # no red flag and at least medium confidence
    confidence: Literal["high", "medium", "low"] = "low"
    stage: str = ""  # e.g. "provisional: day 1 of 3 of bidding"
    key_facts: str = ""  # e.g. "8 of 11 key facts proven"
    missing: list[str] = Field(default_factory=list)  # key facts still unknown, in words
    conflicts: list[str] = Field(default_factory=list)  # facts where sources disagreed
    rhp_url: str | None = None
    rhp_note: str | None = None  # why the RHP was not used, if it was not
    gaps_filled: int = 0  # facts found by the gap filler
    origins: dict[str, str] = Field(default_factory=dict)  # section -> "rhp", "web" or "none"
