from datetime import date
from urllib.parse import urlsplit

from .models import Evaluation
from .scoring import MIN_SCORE, WEIGHTS, WEIGHTS_NOTE

DISCLAIMER = (
    "> Research aid only, not investment advice. Scores aim at listing-day gains. "
    "A verified quote means the page says it, not that it is true. Read the RHP before applying."
)
PART_NAMES = {"demand": "Demand", "financials": "Financials", "valuation": "Valuation",
              "offer": "Offer", "red_flags": "Red flags"}


def _clean(text: str) -> str:
    return " ".join(text.split()).replace("|", "/")


def why_not(e: Evaluation) -> str:
    red = [f for f in e.verified.get("red_flags", [])]
    if red:
        return "red flag"
    if e.confidence == "low":
        return "too few proven facts"
    if e.score < MIN_SCORE:
        return f"score below {MIN_SCORE}"
    return "ranked lower"


def render(today: date, ranked: list[Evaluation], pick: Evaluation | None, counter: str | None,
           case_for: str | None = None) -> str:
    lines = [f"# IPO research report, {today:%d %b %Y}", "", DISCLAIMER, "",
             f"Weights: {', '.join(f'{p} {w:g}' for p, w in WEIGHTS.items())} ({WEIGHTS_NOTE}).", ""]
    if not ranked:
        lines.append("No IPOs are open on this date.")
        return "\n".join(lines)

    if pick:
        lines += [
            f"## Top-ranked candidate: {pick.ipo.name} ({pick.score}/100, {pick.confidence} confidence)",
            "",
            f"Stage: {pick.stage}.",
            "",
            f"**Case for it:** {_clean(case_for or 'unavailable')}",
            "",
            f"**Case against it:** {_clean(counter or '')}",
        ]
    else:
        lines += [
            "## No clear candidate",
            "",
            f"No IPO had a score of {MIN_SCORE}+, at least medium confidence and no red flag.",
        ]

    header = " | ".join(f"{PART_NAMES[p]} /{w:g}" for p, w in WEIGHTS.items())
    lines += ["", "## Ranking", "",
              "A part with no proven facts shows `?` and is left out of the score; "
              "confidence shows how much is known.", "",
              f"| IPO | Score | {header} | Confidence | Pick? |",
              "|---" * (len(WEIGHTS) + 4) + "|"]
    for e in ranked:
        parts = " | ".join(str(e.parts[p]) if p in e.parts else "?" for p in WEIGHTS)
        verdict = "yes" if pick is e else f"no, {why_not(e)}"
        lines.append(f"| {_clean(e.ipo.name)} | {e.score} | {parts} | {e.confidence} | {verdict} |")

    lines += ["", "## Evidence"]
    for e in ranked:
        i = e.ipo
        gmp = "n/a" if i.gmp is None else f"₹{i.gmp:g} ({i.gmp / i.price:.1%})"
        if i.gmp_trend:
            gmp += f", trend {i.gmp_trend}"
        if i.source_url:
            gmp += f", from [{urlsplit(i.source_url).netloc}]({i.source_url})"
        rhp = f"[RHP]({e.rhp_url})" if e.rhp_url else f"RHP not used ({e.rhp_note or 'unknown reason'})"
        lines += ["", f"### {i.name}", "",
                  f"{i.segment} · ₹{i.price:g} · closes {i.close_date:%d %b} · {e.stage}",
                  "",
                  f"{e.key_facts} · {rhp} · gap search added {e.gaps_filled} · "
                  f"GMP (unofficial, not scored) {gmp}"]
        for part, findings in e.verified.items():
            if part == "red_flags" and not findings:
                continue
            lines += ["", f"**{PART_NAMES.get(part, part.title())}**"]
            if not findings:
                lines.append("- No proven facts.")
            for f in findings:
                reason = f" ({_clean(f.reason)})" if f.reason else ""
                lines.append(f"- ({f.stance}) {_clean(f.claim)}{reason}")
                lines.append(f"  - Proof: \"{_clean(f.quote)}\" [source]({f.url})")
        if e.missing:
            lines += ["", f"_Still unknown: {'; '.join(e.missing)}._"]
        if e.conflicts:
            lines += ["", f"_Sources disagreed (left unknown): {'; '.join(e.conflicts)}._"]
        if e.rejected:
            lines += ["", f"_{e.rejected} item(s) dropped: the proof could not be verified._"]
        for error in e.errors:
            lines += ["", f"_Agent error, {_clean(error)}_"]
    return "\n".join(lines)
