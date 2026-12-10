"""Structured extraction for one IPO: RHP first, web search as fallback, then the checker.

Each section's work is a separate function so the graph can run sections in parallel.
"""
from dataclasses import dataclass, field

from .brain import EXTRACTORS
from .facts import FIELDS, SECTIONS, ExtractedFact, FactSheet, RedFlag
from .models import IPO, Source
from .rhp import RHP
from .scoring import ALTERNATIVES, KEY_FIELDS, WEIGHTS
from .verify import build_sheet

# Web-search words per section, used when the RHP is missing or has no matching pages.
WEB_QUERIES = {
    "financials": "financials revenue profit after tax net worth borrowings",
    "valuation": "valuation P/E peer comparison price band",
    "offer": "issue size offer for sale fresh issue promoter holding post issue",
    "demand": "subscription status QIB NII retail anchor investors",
    "red_flags": "RHP risks litigation SEBI order auditor qualification customer concentration",
}
FROM_RHP = {"financials", "valuation", "offer", "red_flags"}  # demand is not in the RHP


@dataclass
class SectionResult:
    section: str
    facts: list[ExtractedFact] = field(default_factory=list)
    flags: list[RedFlag] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    origin: str = "none"  # "rhp", "web" or "none"
    error: str | None = None


def extract_section(section: str, ipo: IPO, rhp: RHP | None, search, brain) -> SectionResult:
    result = SectionResult(section)
    try:
        sources = rhp.section(section) if rhp and section in FROM_RHP else []
        result.origin = "rhp" if sources else "none"
        if not sources:
            sources = search(f'"{ipo.name}" IPO {WEB_QUERIES[section]}')
            result.origin = "web" if sources else "none"
        result.sources = sources
        if sources:
            extraction = brain.extract(section, ipo, sources)
            if section == "red_flags":
                result.flags = extraction.red_flags
            else:  # keep only this section's own fields
                result.facts = [f for f in extraction.facts
                                if FIELDS.get(f.field, ("",))[0] == section]
    except Exception as exc:  # one failed extractor must not stop the run
        result.error = f"{type(exc).__name__}: {exc}"
    return result


def fetch_rhp(ipo: IPO, official_search) -> tuple[RHP | None, str | None]:
    """The RHP, or None plus the reason (no RHP is a normal outcome, not an error)."""
    if official_search is None:
        return None, "no official search available"
    try:
        rhp = RHP.fetch(official_search, ipo.name)
        return rhp, None if rhp else "RHP not found on SEBI / NSE / BSE"
    except Exception as exc:
        return None, f"RHP could not be read ({type(exc).__name__}: {exc})"


def combine(ipo: IPO, results: list[SectionResult]) -> FactSheet:
    facts = [f for r in results for f in r.facts]
    flags = [f for r in results for f in r.flags]
    sources = [s for r in results for s in r.sources]
    return build_sheet(facts, flags, sources, ipo.name)


def research(ipo: IPO, search, brain, official_search=None) -> tuple[FactSheet, list[SectionResult], str | None]:
    """Run every extractor one after another (the graph runs them in parallel)."""
    rhp, rhp_note = fetch_rhp(ipo, official_search)
    results = [extract_section(s, ipo, rhp, search, brain) for s in EXTRACTORS]
    return combine(ipo, results), results, rhp_note


# --- gap filler: targeted searches for key facts that are still missing ---

GAP_ROUNDS = 2        # at most this many rounds
GAP_SECTIONS = 3      # at most this many searches (and AI calls) per round


def _key_missing(sheet: FactSheet, section: str) -> list[str]:
    return [name for name in KEY_FIELDS.get(section, [])
            if name not in sheet.facts and ALTERNATIVES.get(name) not in sheet.facts
            and name not in sheet.conflicts]  # a conflict needs a person, not another search


def gap_query(ipo: IPO, missing: list[str]) -> str:
    words = "; ".join(FIELDS[name][2] for name in missing[:3])
    return f'"{ipo.name}" IPO {words}'


def fill_gaps(ipo: IPO, results: list[SectionResult], search, brain,
              rounds: int = GAP_ROUNDS, per_round: int = GAP_SECTIONS, on_round=None):
    """Search again, with words naming the missing facts, and only keep pages not seen before.
    Returns the new fact sheet, all results, and how many facts were added."""
    results = list(results)
    sheet = combine(ipo, results)
    start = len(sheet.facts)
    seen = {(r.section, s.url) for r in results for s in r.sources}  # a page may hold other sections' facts
    order = sorted(SECTIONS, key=lambda sec: -WEIGHTS[sec])  # most important part first
    for number in range(1, rounds + 1):
        targets = [(sec, miss) for sec in order if (miss := _key_missing(sheet, sec))][:per_round]
        if not targets:
            break
        if on_round:
            on_round(number, [sec for sec, _ in targets])
        added = False
        for section, missing in targets:
            result = SectionResult(section, origin="gap")
            try:
                sources = [s for s in search(gap_query(ipo, missing)) if (section, s.url) not in seen]
                if sources:
                    seen.update((section, s.url) for s in sources)
                    result.sources = sources
                    extraction = brain.extract(section, ipo, sources)
                    result.facts = [f for f in extraction.facts if FIELDS.get(f.field, ("",))[0] == section]
                    added = added or bool(result.facts)
            except Exception as exc:
                result.error = f"{type(exc).__name__}: {exc}"
            results.append(result)
        sheet = combine(ipo, results)
        if not added:
            break  # nothing new turned up; another round would only repeat it
    return sheet, results, len(sheet.facts) - start
