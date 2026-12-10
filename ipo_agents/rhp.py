"""The RHP (Red Herring Prospectus): the official offer document filed with SEBI.

Finds the PDF on official sites, downloads it (if robots.txt allows), and picks the pages
each extractor needs. Every page becomes its own Source, linked as `<pdf>#page=N`, so a
quote is checked against the exact page it came from.
"""
import io
import re

import requests

from .models import Source
from .sources import USER_AGENT, check_robots
from .verify import mentions

MAX_BYTES = 60 * 1024 * 1024  # RHPs are large; refuse anything bigger than this
PAGE_BUDGET = 14000           # characters of RHP text sent to each extractor

# Phrases that mark the pages an extractor needs, most telling first.
SECTION_KEYWORDS = {
    "financials": ["restated", "revenue from operations", "profit after tax", "profit for the year",
                   "return on net worth", "net worth", "total borrowings", "debt equity",
                   "net cash", "operating activities"],
    "valuation": ["basis for offer price", "basis for the offer price", "basis for issue price",
                  "price/earning", "p/e ratio", "listed peers", "industry peers", "comparison with"],
    "offer": ["offer for sale", "fresh issue", "post-offer", "post-issue", "promoter group",
              "shareholding", "aggregating up to"],
    "red_flags": ["show cause", "sebi", "qualified opinion", "qualification", "emphasis of matter",
                  "criminal", "top ten customers", "top 10 customers", "single customer",
                  "related part", "going concern", "outstanding litigation"],
}


def find_rhp(official_search, company: str) -> str | None:
    """URL of the company's RHP PDF on an official site, or None.
    `official_search(query)` searches SEBI / NSE / BSE only and returns Sources."""
    for query in (f'"{company}" red herring prospectus', f'"{company}" RHP'):
        for source in official_search(query):
            url = source.url.split("#")[0]
            if url.lower().endswith(".pdf") and "draft" not in url.lower():
                return url
    return None


def download(url: str) -> bytes:
    check_robots(url)
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=120, stream=True)
    response.raise_for_status()
    data = bytearray()
    for chunk in response.iter_content(1 << 16):
        data.extend(chunk)
        if len(data) > MAX_BYTES:
            raise ValueError(f"RHP is larger than {MAX_BYTES // 2**20} MB")
    if not data.startswith(b"%PDF"):
        raise ValueError("Downloaded file is not a PDF")
    return bytes(data)


def pdf_pages(data: bytes) -> list[str]:
    from pypdf import PdfReader
    return [page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages]


def pick_pages(pages: list[str], section: str, url: str, company: str,
               budget: int = PAGE_BUDGET) -> list[Source]:
    """The pages that best match the section's keywords, in page order, within the budget.
    A page scores one point per different keyword it contains; ties go to the earlier page."""
    keywords = SECTION_KEYWORDS[section]
    scored = []
    for number, text in enumerate(pages, start=1):
        low = " ".join(text.lower().split())
        hits = sum(k in low for k in keywords)
        if hits >= 2 and not _is_contents(low):
            scored.append((-hits, number, text))
    chosen, used = [], 0
    for _, number, text in sorted(scored):
        if used + len(text) > budget:
            continue
        chosen.append(Source(url=f"{url}#page={number}", title=f"{company} RHP page {number}", text=text))
        used += len(text)
    return sorted(chosen, key=lambda s: int(s.url.rsplit("=", 1)[1]))


def _is_contents(text: str) -> bool:
    """Table-of-contents pages list every section name; skip them."""
    return "table of contents" in text[:400] or len(re.findall(r"\.{5,}", text)) > 8


class RHP:
    """All pages of one RHP, fetched once and shared by the extractors."""

    def __init__(self, url: str, pages: list[str], company: str):
        self.url, self.pages, self.company = url, pages, company

    @classmethod
    def fetch(cls, official_search, company: str) -> "RHP | None":
        """None if no RHP is found, or if its cover pages do not name this company."""
        url = find_rhp(official_search, company)
        if not url:
            return None
        pages = pdf_pages(download(url))
        cover = " ".join(" ".join(pages[:3]).lower().split())
        return cls(url, pages, company) if mentions(cover, company) else None

    def section(self, name: str) -> list[Source]:
        return pick_pages(self.pages, name, self.url, self.company)
