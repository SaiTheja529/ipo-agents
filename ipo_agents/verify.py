"""The 'proof' agent. Plain code, no LLM, so it cannot be talked into anything."""
import re
from urllib.parse import urlsplit

from .facts import ExtractedFact, Fact, FactSheet, RedFlag, to_standard
from .models import Finding, Source

# Words that do not identify a company. Everything else in its name must be on the page.
LEGAL = {"limited", "ltd", "ipo", "the", "private", "pvt", "and", "co", "inc"}
OFFICIAL = ("sebi.gov.in", "nseindia.com", "bseindia.com")
AGREE_WITHIN = 0.05  # two sources agree if they differ by at most 5%


def _squash(text: str) -> str:
    return " ".join(text.lower().split())


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))


def _values(text: str) -> set[float]:
    return {float(n) for n in _numbers(text)}


def domain(url: str) -> str:
    host = urlsplit(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def mentions(page: str, company: str) -> bool:
    """The first two distinctive words of the company name appear on the page as whole words.
    (Two, not one, so "Shree Ram Twistex" does not match a page about "Shree Cement".)"""
    words = [w for w in re.findall(r"[a-z0-9]+", company.lower()) if w not in LEGAL][:2]
    words = words or [company.lower()]
    found = set(re.findall(r"[a-z0-9]+", page))
    return all(w in found for w in words)


def _page(url: str, sources: list[Source], company: str) -> str | None:
    """The squashed text of the cited page, if it was a source and is about this company."""
    for source in sources:
        if source.url == url:
            page = _squash(f"{source.title} {source.text}")
            if mentions(page, company):
                return page
    return None


def _quote_on(quote: str, url: str, sources: list[Source], company: str) -> bool:
    quote = _squash(quote)
    page = _page(url, sources, company)
    return len(quote) >= 20 and page is not None and quote in page


def is_proven(finding: Finding, sources: list[Source], company: str) -> bool:
    """True only if the quote really is on the cited page, about this company,
    and every number in the claim is in the quote."""
    return (_quote_on(finding.quote, finding.url, sources, company)
            and _numbers(finding.claim) <= _numbers(finding.quote))


def check_fact(fact: ExtractedFact, sources: list[Source], company: str) -> Fact | None:
    """A fact passes if its quote is on the page and its number is in the quote."""
    value = to_standard(fact)
    if value is None or not _quote_on(fact.quote, fact.url, sources, company):
        return None
    if abs(fact.value) not in _values(fact.quote):
        return None
    return Fact(field=fact.field, value=value, quote=fact.quote, url=fact.url)


def check_flag(flag: RedFlag, sources: list[Source], company: str) -> bool:
    return _quote_on(flag.quote, flag.url, sources, company)


def _agree(a: float, b: float) -> bool:
    return abs(a - b) <= AGREE_WITHIN * max(abs(a), abs(b), 1e-9)


def _trust(fact: Fact) -> int:
    return 0 if domain(fact.url).endswith(OFFICIAL) else 1


def build_sheet(extracted: list[ExtractedFact], flags: list[RedFlag],
                sources: list[Source], company: str) -> FactSheet:
    """Check every fact and flag, then merge: one value per field, official sources first.
    If sources disagree by more than 5%, the field is left unknown and listed as a conflict."""
    sheet = FactSheet()
    by_field: dict[str, list[Fact]] = {}
    for item in extracted:
        checked = check_fact(item, sources, company)
        if checked is None:
            sheet.dropped.append(item)
        else:
            by_field.setdefault(checked.field, []).append(checked)
    for field, facts in by_field.items():
        facts.sort(key=_trust)
        if all(_agree(f.value, facts[0].value) for f in facts):
            sheet.facts[field] = facts[0]
        else:
            sheet.conflicts[field] = facts
    seen = set()
    for flag in flags:
        key = (flag.kind, _squash(flag.quote))
        if key in seen:
            continue
        if check_flag(flag, sources, company):
            seen.add(key)
            sheet.red_flags.append(flag)
        else:
            sheet.dropped.append(flag)
    return sheet
