"""Scores are computed in code from the checked fact sheet, so the same facts always give
the same score. The AI never judges whether a number is good or bad: the rules below do.

The target is a listing-day gain. The thresholds inside the rules are reasoned starting
values. The part weights start as reasoned values too; `python main.py --backtest` can fit
them on past IPOs and, with --save, write them to data/weights.json, which is used if present.
GMP is not scored (SEBI advisory, 23 Nov 2026); it is shown only as a side note.
"""
import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from datetime import date, timedelta

from .facts import FIELDS, LABELS, Fact, FactSheet, RedFlag
from .models import IPO, Finding

STARTING_WEIGHTS = {"demand": 40, "financials": 25, "valuation": 20, "offer": 15}
MIN_SCORE = 60
WEIGHTS_FILE = Path(os.environ.get("IPO_WEIGHTS_FILE", "data/weights.json"))


def load_weights(path: Path = WEIGHTS_FILE) -> tuple[dict[str, float], str]:
    """Fitted weights if the back-test saved some, else the starting weights."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        weights = {part: float(data["weights"][part]) for part in STARTING_WEIGHTS}
        if abs(sum(weights.values()) - 100) > 0.5 or min(weights.values()) < 0:
            raise ValueError("weights must be 0 or more and add up to 100")
        return weights, data.get("note", f"fitted by the back-test ({path})")
    except FileNotFoundError:
        return dict(STARTING_WEIGHTS), "starting weights, not yet back-tested"


WEIGHTS, WEIGHTS_NOTE = load_weights()

# Fields that matter most. Confidence = how many of these are proven.
KEY_FIELDS = {
    "demand": ["qib_x", "total_x"],
    "financials": ["revenue_latest", "revenue_prev", "pat_latest", "ronw_pct", "debt_equity"],
    "valuation": ["pe_issue", "pe_peer_median"],
    "offer": ["ofs_pct", "promoter_post_pct"],
}
ALTERNATIVES = {"revenue_prev": "revenue_2y_ago", "pe_issue": "market_cap"}  # either one will do


def ramp(x: float, bad: float, good: float) -> float:
    """0 at `bad`, 1 at `good`, straight line between, clipped. Works either way round."""
    if good == bad:
        return 1.0 if x >= good else 0.0
    return min(max((x - bad) / (good - bad), 0.0), 1.0)


def _log(x: float) -> float:
    return math.log10(max(x, 0.01))


@dataclass
class Signal:
    part: str
    value: float          # 0 = bad, 1 = good
    text: str             # plain-language reason
    fields: list[str] = field(default_factory=list)


def signals(sheet: FactSheet) -> list[Signal]:
    v = {name: fact.value for name, fact in sheet.facts.items()}
    out: list[Signal] = []

    def add(part, value, text, *fields):
        out.append(Signal(part, round(value, 3), text, list(fields)))

    # Demand: subscription multiples, on a log scale (10x -> 100x matters less than 1x -> 10x).
    for name, full_at, label in (("qib_x", 50, "QIB"), ("nii_x", 30, "NII"),
                                 ("retail_x", 10, "Retail"), ("total_x", 30, "Overall")):
        if name in v:
            add("demand", ramp(_log(v[name]), 0, math.log10(full_at)),
                f"{label} subscription {v[name]:g}× (full marks at {full_at}×)", name)
    if "anchor_amount" in v and v.get("issue_size", 0) > 0:
        share = v["anchor_amount"] / v["issue_size"]
        add("demand", ramp(share, 0, 0.3), f"Anchor investors took {share:.0%} of the issue (full marks at 30%)",
            "anchor_amount", "issue_size")

    # Financials
    if "revenue_latest" in v:
        if v.get("revenue_2y_ago", 0) > 0:
            growth = (v["revenue_latest"] / v["revenue_2y_ago"]) ** 0.5 - 1
            add("financials", ramp(growth, -0.05, 0.30), f"Revenue grew {growth:.0%} a year over two years (full marks at 30%)",
                "revenue_latest", "revenue_2y_ago")
        elif v.get("revenue_prev", 0) > 0:
            growth = v["revenue_latest"] / v["revenue_prev"] - 1
            add("financials", ramp(growth, -0.05, 0.30), f"Revenue grew {growth:.0%} in the latest year (full marks at 30%)",
                "revenue_latest", "revenue_prev")
    if "pat_latest" in v:
        if v["pat_latest"] <= 0:
            add("financials", 0.0, "Loss-making in the latest year", "pat_latest")
        elif v.get("pat_prev", 0) > 0:
            growth = v["pat_latest"] / v["pat_prev"] - 1
            add("financials", ramp(growth, -0.10, 0.30), f"Profit grew {growth:.0%} in the latest year (full marks at 30%)",
                "pat_latest", "pat_prev")
        else:
            add("financials", 0.6, "Profitable in the latest year", "pat_latest")
    if "ronw_pct" in v:
        add("financials", ramp(v["ronw_pct"], 5, 25), f"Return on net worth {v['ronw_pct']:g}% (full marks at 25%, none at 5%)", "ronw_pct")
    if "debt_equity" in v:
        add("financials", ramp(v["debt_equity"], 2.0, 0.3), f"Debt is {v['debt_equity']:g}× equity (full marks at 0.3× or less, none at 2×)", "debt_equity")
    if "ocf_latest" in v:
        positive = v["ocf_latest"] > 0
        add("financials", 1.0 if positive else 0.0,
            "Operating cash flow positive" if positive else "Operating cash flow negative", "ocf_latest")

    # Valuation
    if "pat_latest" in v and v["pat_latest"] <= 0:
        add("valuation", 0.0, "No profit, so the price is not backed by earnings", "pat_latest")
    else:
        pe, pe_fields = v.get("pe_issue"), ["pe_issue"]
        if pe is None and "market_cap" in v and v.get("pat_latest", 0) > 0:
            pe, pe_fields = v["market_cap"] / v["pat_latest"], ["market_cap", "pat_latest"]
        if pe is not None and v.get("pe_peer_median", 0) > 0:
            rel = pe / v["pe_peer_median"]
            add("valuation", ramp(rel, 1.5, 0.7),
                f"P/E {pe:.1f} vs peer median {v['pe_peer_median']:g}: {rel:.2f}× peers (full marks at 0.7× or less)",
                *pe_fields, "pe_peer_median")
        elif pe is not None:
            add("valuation", ramp(pe, 60, 15), f"P/E {pe:.1f} (no peer median to compare)", *pe_fields)

    # The offer
    if "ofs_pct" in v:
        add("offer", ramp(v["ofs_pct"], 100, 0),
            f"{v['ofs_pct']:g}% of the issue is existing owners selling (full marks at 0%, none at 100%)", "ofs_pct")
    if "promoter_post_pct" in v:
        add("offer", ramp(v["promoter_post_pct"], 35, 70),
            f"Promoters keep {v['promoter_post_pct']:g}% after the issue (full marks at 70%, none at 35%)", "promoter_post_pct")
    return out


def stage(ipo: IPO, today: date) -> tuple[str, bool]:
    """Plain label for where bidding stands, and whether demand data is final."""
    if today < ipo.open_date:
        return "bidding not yet open", False
    if today > ipo.close_date:
        return "bidding closed", True
    days = [ipo.open_date + timedelta(d) for d in range((ipo.close_date - ipo.open_date).days + 1)]
    weekdays = [d for d in days if d.weekday() < 5] or days
    number = sum(d <= today for d in weekdays)
    if today == ipo.close_date:
        return f"final day of bidding (day {number} of {len(weekdays)})", True
    return f"provisional: day {number} of {len(weekdays)} of bidding", False


def key_coverage(sheet: FactSheet) -> tuple[int, int]:
    have = sum(name in sheet.facts or ALTERNATIVES.get(name) in sheet.facts
               for names in KEY_FIELDS.values() for name in names)
    return have, sum(len(names) for names in KEY_FIELDS.values())


def confidence(sheet: FactSheet, parts_known: set[str], final: bool) -> str:
    have, total = key_coverage(sheet)
    share = have / total
    if share >= 0.8 and parts_known == set(WEIGHTS) and final:
        return "high"
    if share >= 0.5 and {"demand", "financials"} <= parts_known:
        return "medium"
    return "low"


@dataclass
class Scored:
    score: float
    parts: dict[str, float]          # points per part; parts with no facts are left out
    signals: list[Signal]
    confidence: str
    stage: str
    blocked_by: list[RedFlag]


def part_means(sigs: list[Signal]) -> dict[str, float]:
    """Average rule value (0-1) per part; parts with no signals are left out."""
    means = {}
    for part in STARTING_WEIGHTS:
        values = [s.value for s in sigs if s.part == part]
        if values:
            means[part] = sum(values) / len(values)
    return means


def weighted_total(means: dict[str, float], weights: dict[str, float]) -> float:
    """0-100 over the parts that are known (unknown parts are left out, not half-marked)."""
    known = sum(weights[p] for p in means)
    return 100 * sum(weights[p] * m for p, m in means.items()) / known if known else 0.0


def score(ipo: IPO, sheet: FactSheet, today: date, weights: dict[str, float] | None = None) -> Scored:
    weights = weights or WEIGHTS
    sigs = signals(sheet)
    means = part_means(sigs)
    label, final = stage(ipo, today)
    return Scored(
        score=round(weighted_total(means, weights), 1),
        parts={p: round(m * weights[p], 1) for p, m in means.items()},
        signals=sigs,
        confidence=confidence(sheet, set(means), final),
        stage=label,
        blocked_by=list(sheet.red_flags),
    )


# --- turning facts into readable, proven points for the report and the app ---

def show(fact: Fact) -> str:
    unit = FIELDS[fact.field][1]
    if unit == "crore":
        return f"₹{fact.value:,.2f} crore"
    if unit == "percent":
        return f"{fact.value:g}%"
    return f"{fact.value:g}×" if unit == "times" else f"{fact.value:g}"


def stance(value: float) -> str:
    return "positive" if value >= 0.6 else "negative" if value <= 0.4 else "neutral"


def explain(sheet: FactSheet, sigs: list[Signal]) -> dict[str, list[Finding]]:
    """Each proven fact becomes one point, judged by the rule that uses it."""
    out: dict[str, list[Finding]] = {part: [] for part in WEIGHTS}
    for name, fact in sheet.facts.items():
        part = FIELDS[name][0]
        rule = next((s for s in sigs if name in s.fields and s.part == part), None)
        out[part].append(Finding(claim=f"{LABELS[name]}: {show(fact)}", quote=fact.quote, url=fact.url,
                                 stance=stance(rule.value) if rule else "neutral",
                                 reason=rule.text if rule else None))
    out["red_flags"] = [Finding(claim=f.detail, quote=f.quote, url=f.url, stance="negative",
                                reason=f"Red flag: {f.kind.replace('_', ' ')}. Blocks this IPO from being the pick.")
                        for f in sheet.red_flags]
    return out
