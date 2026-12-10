"""Back-test: does the score pick IPOs that list above their issue price?

Reads a history file of past mainboard IPOs (see data/history_template.csv), scores each one
with the same rules as a live run, fits the part weights on the older IPOs, and tests them on
the most recent ones against simple rules. Plain Python: no AI calls, no web searches.

Leakage guard: the facts in the file must be what was known by the close of bidding.
Never fill it from web searches about past IPOs: they return articles about how the IPO
listed, and the test would cheat. Use pre-listing data only (RHP, final-day subscription).
"""
import csv
import json
import math
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .facts import FIELDS, Fact, FactSheet
from .scoring import (MIN_SCORE, STARTING_WEIGHTS, confidence, part_means, signals,
                      weighted_total)
from .sources import parse_date, parse_number

PARTS = list(STARTING_WEIGHTS)
MIN_ROWS = 30         # refuse to fit on fewer than this
ADVISED_ROWS = 100    # warn below this
TEST_SHARE = 0.25     # most recent quarter of the IPOs is kept for testing
REQUIRED = ["name", "segment", "open_date", "close_date", "listing_date", "issue_price", "listing_price"]


@dataclass
class Row:
    name: str
    open_date: date | None
    close_date: date | None
    listing_date: date
    issue_price: float
    listing_price: float
    red_flag: bool
    means: dict[str, float]  # part -> 0..1, only parts with facts
    confident: bool          # at least medium confidence, as in a live run
    qib_x: float | None = None

    @property
    def when(self) -> date:
        """For putting IPOs in time order: bidding open date if known, else listing date."""
        return self.open_date or self.listing_date

    @property
    def gain(self) -> float:
        return self.listing_price / self.issue_price - 1

    @property
    def listed_up(self) -> bool:
        return self.listing_price > self.issue_price


def load_history(path: str, parts: list[str] | None = None) -> tuple[list[Row], list[str]]:
    """Rows to use, and plain-language notes on rows that were skipped.
    With `parts`, only those parts are scored, and a row is usable once all of them are known."""
    rows, notes = [], []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"History file lacks columns: {', '.join(missing)}")
        for number, raw in enumerate(reader, start=2):
            name = (raw.get("name") or "").strip()
            if not name:
                continue
            try:
                if "sme" in (raw.get("segment") or "").lower():
                    notes.append(f"line {number} ({name}): SME IPO, left out (mainboard only)")
                    continue
                date_or_none = lambda text: parse_date(text) if (text or "").strip() else None
                opened, closed = date_or_none(raw["open_date"]), date_or_none(raw["close_date"])
                listed = parse_date(raw["listing_date"])
                bidding_end = closed or opened
                if bidding_end and listed <= bidding_end:
                    notes.append(f"line {number} ({name}): listing date is not after bidding")
                    continue
                issue, listing = parse_number(raw["issue_price"]), parse_number(raw["listing_price"])
                if not issue or issue <= 0 or listing is None:
                    notes.append(f"line {number} ({name}): issue or listing price missing")
                    continue
                facts = {}
                for column in FIELDS:
                    value = parse_number(raw.get(column))
                    if value is not None:
                        facts[column] = Fact(field=column, value=value, quote="history file", url=path)
                sheet = FactSheet(facts=facts)
                means = part_means(signals(sheet))
                if parts:
                    means = {p: m for p, m in means.items() if p in parts}
                    confident = set(parts) <= set(means)
                else:
                    confident = confidence(sheet, set(means), final=True) != "low"
                rows.append(Row(
                    name=name, open_date=opened, close_date=closed, listing_date=listed, issue_price=issue,
                    listing_price=listing,
                    red_flag=(raw.get("red_flag") or "").strip().lower() in {"yes", "y", "1", "true"},
                    means=means,
                    confident=confident,
                    qib_x=facts["qib_x"].value if "qib_x" in facts else None,
                ))
            except (ValueError, KeyError) as exc:
                notes.append(f"line {number} ({name}): {exc}")
    rows.sort(key=lambda r: (r.when, r.name))
    return rows, notes


# --- a small logistic regression, so no extra library is needed ---

def _features(row: Row, fill: dict[str, float], parts: list[str]) -> list[float]:
    return [row.means.get(p, fill[p]) for p in parts]


def fit_logistic(xs: list[list[float]], ys: list[int], l2: float = 0.05,
                 steps: int = 4000, rate: float = 0.5) -> tuple[list[float], float]:
    """Coefficients and intercept that predict P(listed above issue price)."""
    n, d = len(xs), len(xs[0])
    w, b = [0.0] * d, 0.0
    for _ in range(steps):
        gw, gb = [l2 * wi for wi in w], 0.0
        for x, y in zip(xs, ys):
            z = b + sum(wi * xi for wi, xi in zip(w, x))
            p = 1 / (1 + math.exp(-max(min(z, 30), -30)))
            for i in range(d):
                gw[i] += (p - y) * x[i] / n
            gb += (p - y) / n
        w = [wi - rate * g for wi, g in zip(w, gw)]
        b -= rate * gb
    return w, b


def to_weights(coefficients: list[float], parts: list[str] | None = None) -> dict[str, float] | None:
    """Positive coefficients scaled to add up to 100. A part that does not help, or was not
    tested, gets 0. None if no part helps."""
    parts = parts or PARTS
    positive = [max(c, 0.0) for c in coefficients]
    total = sum(positive)
    if total <= 1e-9:
        return None
    weights = {p: 0.0 for p in PARTS}
    weights.update({p: round(100 * c / total, 1) for p, c in zip(parts, positive)})
    weights[max(weights, key=weights.get)] += round(100 - sum(weights.values()), 1)  # rounding
    return weights


def auc(scores: list[float], labels: list[bool]) -> float | None:
    """Chance that a random IPO that listed up scored higher than one that did not (0.5 = coin flip)."""
    up = [s for s, y in zip(scores, labels) if y]
    down = [s for s, y in zip(scores, labels) if not y]
    if not up or not down:
        return None
    wins = sum((u > d) + 0.5 * (u == d) for u in up for d in down)
    return wins / (len(up) * len(down))


@dataclass
class Outcome:
    rule: str
    picks: int
    hit_rate: float | None   # share of picks that listed above issue price
    avg_gain: float | None   # average listing gain of picks


def outcome(rule: str, rows: list[Row], chosen: list[bool]) -> Outcome:
    picked = [r for r, c in zip(rows, chosen) if c]
    if not picked:
        return Outcome(rule, 0, None, None)
    return Outcome(rule, len(picked), sum(r.listed_up for r in picked) / len(picked),
                   sum(r.gain for r in picked) / len(picked))


def model_picks(rows: list[Row], weights: dict[str, float], threshold: float) -> list[bool]:
    """The same rule a live run uses: score >= threshold, medium confidence or better, no red flag."""
    return [r.confident and not r.red_flag and weighted_total(r.means, weights) >= threshold
            for r in rows]


def qib_rule(rows: list[Row]) -> list[bool]:
    return [(r.qib_x or 0) > 10 for r in rows]


@dataclass
class BacktestResult:
    rows: int
    train: int
    test: int
    train_period: str
    test_period: str
    fitted: dict[str, float] | None
    outcomes: list[Outcome]
    auc_starting: float | None
    auc_fitted: float | None
    notes: list[str]
    warnings: list[str]
    beats_baselines: bool
    parts: list[str] = field(default_factory=lambda: list(PARTS))


def run_backtest(path: str, parts: list[str] | None = None) -> BacktestResult:
    if parts and (unknown := set(parts) - set(PARTS)):
        raise ValueError(f"Unknown part(s): {', '.join(sorted(unknown))}. Choose from {', '.join(PARTS)}.")
    used = [p for p in PARTS if p in parts] if parts else list(PARTS)
    rows, notes = load_history(path, used if parts else None)
    if len(rows) < MIN_ROWS:
        raise ValueError(f"Only {len(rows)} usable IPOs in {path}; at least {MIN_ROWS} are needed "
                         f"(over {ADVISED_ROWS} is better).")
    warnings = []
    if len(rows) < ADVISED_ROWS:
        warnings.append(f"Only {len(rows)} IPOs: the fitted weights will be shaky. Over {ADVISED_ROWS} is better.")

    cut = int(len(rows) * (1 - TEST_SHARE))
    train, test = rows[:cut], rows[cut:]
    fill = {p: (sum(r.means[p] for r in train if p in r.means) /
                max(1, sum(p in r.means for r in train))) or 0.5 for p in used}
    labels = [int(r.listed_up) for r in train]
    if len(set(labels)) < 2:
        raise ValueError("The training IPOs all listed the same way (all up or all down); nothing to learn.")
    coefficients, _ = fit_logistic([_features(r, fill, used) for r in train], labels)
    fitted = to_weights(coefficients, used)
    if fitted is None:
        warnings.append("No part of the score helped predict listing gains on the training IPOs.")

    outcomes = [
        outcome("Apply to every IPO", test, [True] * len(test)),
        outcome("Apply only if QIB > 10×", test, qib_rule(test)),
        outcome(f"Score {MIN_SCORE}+ (starting weights)", test, model_picks(test, STARTING_WEIGHTS, MIN_SCORE)),
    ]
    if fitted:
        for threshold in (50, MIN_SCORE, 70):
            outcomes.append(outcome(f"Score {threshold}+ (fitted weights)", test,
                                    model_picks(test, fitted, threshold)))
    ups = [r.listed_up for r in test]
    auc_start = auc([weighted_total(r.means, STARTING_WEIGHTS) for r in test], ups)
    auc_fit = auc([weighted_total(r.means, fitted) for r in test], ups) if fitted else None

    def rate(o: Outcome) -> float:
        return o.hit_rate if o.hit_rate is not None else -1
    best_baseline = max(rate(outcomes[0]), rate(outcomes[1]))
    fitted_main = next((o for o in outcomes if o.rule == f"Score {MIN_SCORE}+ (fitted weights)"), None)
    beats = bool(fitted_main and fitted_main.picks >= 5 and rate(fitted_main) > best_baseline)
    if fitted_main and 0 < fitted_main.picks < 5:
        warnings.append(f"Only {fitted_main.picks} test picks at {MIN_SCORE}+: too few to judge.")

    period = lambda rs: f"{rs[0].when:%b %Y} to {rs[-1].when:%b %Y}"
    return BacktestResult(len(rows), len(train), len(test), period(train), period(test), fitted,
                          outcomes, auc_start, auc_fit, notes, warnings, beats, used)


def render(result: BacktestResult, path: str) -> str:
    pct = lambda x: "n/a" if x is None else f"{x:.0%}"
    gain = lambda x: "n/a" if x is None else f"{x:+.1%}"
    lines = [
        f"# Back-test, {date.today():%d %b %Y}", "",
        f"History file: `{path}`. {result.rows} mainboard IPOs: trained on {result.train} "
        f"({result.train_period}), tested on the {result.test} most recent ({result.test_period}).",
        "", "Target: listing price above the issue price.",
        "" if result.parts == PARTS else f"\nParts tested: **{', '.join(result.parts)} only**. "
        "The other parts are left out, so this is a partial test.", "",
    ]
    for w in result.warnings:
        lines.append(f"> **Warning:** {w}")
    if result.warnings:
        lines.append("")
    lines += ["## Weights", "", "| Part | Starting | Fitted |", "|---|---|---|"]
    for part in PARTS:
        fitted = "n/a" if not result.fitted else f"{result.fitted[part]:g}"
        lines.append(f"| {part} | {STARTING_WEIGHTS[part]} | {fitted} |")
    lines += ["", "## Results on the test IPOs", "",
              "| Rule | IPOs picked | Listed above issue price | Average listing gain |",
              "|---|---|---|---|"]
    for o in result.outcomes:
        lines.append(f"| {o.rule} | {o.picks} | {pct(o.hit_rate)} | {gain(o.avg_gain)} |")
    lines += ["", "Ranking quality (0.5 = coin flip, 1 = perfect): "
              f"starting weights {_num(result.auc_starting)}, fitted weights {_num(result.auc_fitted)}.", ""]
    if result.beats_baselines:
        lines.append(f"**Verdict:** with fitted weights, the {MIN_SCORE}+ picks listed up more often than "
                     "both simple rules on IPOs the model had not seen.")
    else:
        lines.append("**Verdict:** the score did not clearly beat the simple rules on the test IPOs. "
                     "Treat its picks with caution; a simple rule may serve as well.")
    lines += ["", "Past results do not guarantee future ones. The rule thresholds were not fitted, "
              "only the part weights."]
    if result.notes:
        lines += ["", "## Rows left out", ""] + [f"- {n}" for n in result.notes]
    return "\n".join(lines)


def _num(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.2f}"


def save_weights(result: BacktestResult, target: Path) -> None:
    if not result.fitted:
        raise ValueError("No fitted weights to save.")
    if result.parts != PARTS:
        raise ValueError("Weights from a partial back-test (--parts) are not saved: live runs score "
                         "every part. Run the back-test on all parts first.")
    note = (f"fitted by the back-test on {result.train} IPOs ({result.train_period}), "
            f"tested on {result.test}; {'beat' if result.beats_baselines else 'did NOT beat'} the simple rules")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"weights": result.fitted, "note": note, "saved": date.today().isoformat()},
                                 indent=1), encoding="utf-8")
