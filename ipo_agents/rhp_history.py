"""History builder, phase B: financials, valuation, offer and red flags from past RHPs.

For each IPO in data/history.csv:
1. find its RHP in SEBI's list "Red Herring Documents filed with ROC" (name + filing date
   before listing), read once and cached;
2. download the PDF (robots.txt checked), keep its text (cached);
3. run the four RHP extractors and the proof checker, with web search switched OFF:
   pages about past IPOs mention how they listed, which would leak the answer;
4. fill only empty columns, keep every proof in data/history_proof.csv.

Each finished IPO is cached, so a rerun or a crash never pays twice.
"""
import csv
import hashlib
import html
import json
import random
import re
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import requests

from .extract import combine, extract_section
from .facts import FIELDS, LABELS
from .history import HISTORY_COLUMNS, name_key
from .models import IPO
from .rhp import RHP, download, pdf_pages
from .sources import USER_AGENT, check_robots, parse_date
from .verify import mentions

SEBI = "https://www.sebi.gov.in"
LIST_URL = f"{SEBI}/sebiweb/home/HomeAction.do?doListing=yes&sid=3&ssid=15&smid=11"
PAGE_URL = f"{SEBI}/sebiweb/ajax/home/getnewslistinfo.jsp"
PAUSE = 1.0
RHP_SECTIONS = ["financials", "valuation", "offer", "red_flags"]
CALLS_PER_IPO = len(RHP_SECTIONS)
MAX_DAYS_BEFORE_LISTING = 90   # an RHP is filed a week or two before bidding opens
MIN_TEXT = 20000               # fewer characters than this: probably a scanned PDF

# Date cell, then the first link: its address (either quote style) and its visible text.
ROW = re.compile(r"<td>\s*([A-Z][a-z]{2} \d{1,2}, \d{4})\s*</td>\s*<td>\s*<a href=['\"]([^'\"]+)['\"](?:[^>'\"]|\"[^\"]*\"|'[^']*')*>([^<]+)")
NOT_RHP = ("corrigendum", "addendum", "abridged", "draft", "notice")


@dataclass
class Entry:
    filed: date
    url: str
    title: str

    @property
    def company(self) -> str:
        name = re.split(r"\s+[-–—]\s+|\s*\bRHP\b|\s*\bRed Herring", self.title, maxsplit=1, flags=re.I)[0]
        return name.strip(" -–—")


def parse_list(page: str) -> list[Entry]:
    out = []
    for when, url, title in ROW.findall(page):
        title = " ".join(html.unescape(title).split())
        low = title.lower()
        if ("rhp" in low or "red herring" in low) and not any(w in low for w in NOT_RHP):
            out.append(Entry(parse_date(when), html.unescape(url), title))
    return out


class SEBIIndex:
    """SEBI's list of RHPs, newest first, read back to `since_year` and cached as JSON."""

    def __init__(self, cache: Path, since_year: int, fetch_page=None):
        self.cache, self.since_year = cache, since_year
        self.fetch_page = fetch_page or self._fetch_page
        self._session: requests.Session | None = None
        self._entries: list[Entry] | None = None

    def _fetch_page(self, number: int) -> str:
        """Page 0 is the list itself; later pages need the session the list page starts."""
        if self._session is None:
            check_robots(LIST_URL)
            self._session = requests.Session()
            self._session.headers["User-Agent"] = USER_AGENT
        time.sleep(PAUSE)
        if number == 0:
            response = self._session.get(LIST_URL, timeout=30)
        else:
            form = {"nextValue": str(number), "next": "n", "search": "", "fromDate": "", "toDate": "",
                    "fromYear": "", "toYear": "", "deptId": "", "sid": "3", "ssid": "15", "smid": "11",
                    "ssidhidden": "15", "intmid": "-1", "sText": "Filings", "ssText": "Public Issues",
                    "smText": "Red Herring Documents filed with ROC", "doDirect": str(number)}
            response = self._session.post(PAGE_URL, data=form, headers={"Referer": LIST_URL}, timeout=30)
        response.raise_for_status()
        return response.text

    def entries(self) -> list[Entry]:
        if self._entries is not None:
            return self._entries
        file = self.cache / "sebi_rhp_index.json"
        if file.exists():
            data = json.loads(file.read_text(encoding="utf-8"))
            if data.get("since_year", 9999) <= self.since_year and data.get("read_on") == date.today().isoformat():
                self._entries = [Entry(date.fromisoformat(e["filed"]), e["url"], e["title"]) for e in data["entries"]]
                return self._entries
        entries, number = [], 0
        while True:
            page = self.fetch_page(number)
            found = parse_list(page)
            raw_dates = [parse_date(d) for d, _, _ in ROW.findall(page)]
            entries += found
            if not raw_dates or min(raw_dates).year < self.since_year:
                break
            total = re.search(r"name='totalpage' value=(\d+)", page)
            number += 1
            if total and number >= int(total.group(1)):
                break
        self.cache.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps({"since_year": self.since_year, "read_on": date.today().isoformat(),
                                    "entries": [{"filed": e.filed.isoformat(), "url": e.url, "title": e.title}
                                                for e in entries]}, indent=1), encoding="utf-8")
        self._entries = entries
        return entries

    def find(self, company: str, listed: date) -> Entry | None:
        """The latest RHP for this company filed within 90 days before listing."""
        key = name_key(company)
        hits = [e for e in self.entries() if name_key(e.company) == key
                and listed - timedelta(days=MAX_DAYS_BEFORE_LISTING) <= e.filed <= listed]
        return max(hits, key=lambda e: e.filed) if hits else None


def pdf_link(entry: Entry, fetch=None) -> str | None:
    """SEBI links to the PDF directly, or to a page that shows it in a frame."""
    if entry.url.lower().endswith(".pdf"):
        return entry.url
    if fetch is None:
        def fetch(url):
            check_robots(url)
            time.sleep(PAUSE)
            response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
            response.raise_for_status()
            return response.text
    match = re.search(r"file=(https?://[^'\"\s]+\.pdf)", fetch(entry.url), re.I)
    return match.group(1) if match else None


# --- per-IPO work, cached ---

@dataclass
class RHPResult:
    status: str                    # "done", "not found", "scanned", "other company", "failed: ..."
    rhp_url: str | None = None
    facts: dict[str, dict] = field(default_factory=dict)   # field -> {value, quote, url}
    flags: list[dict] = field(default_factory=list)        # {kind, detail, quote, url}
    dropped: int = 0
    errors: list[str] = field(default_factory=list)


def _cache_name(company: str, listed: date) -> str:
    return hashlib.sha1(f"{name_key(company)}|{listed}".encode()).hexdigest()[:16] + ".json"


def process(row: dict, index: SEBIIndex, brain, cache: Path, link=pdf_link, get_pdf=None) -> RHPResult:
    """Find, read and extract one IPO's RHP. `get_pdf(url) -> list of page texts`."""
    get_pdf = get_pdf or (lambda url: pdf_pages(download(url)))
    name, listed = row["name"], date.fromisoformat(row["listing_date"])
    entry = index.find(name, listed)
    if entry is None:
        return RHPResult("not found")
    url = link(entry)
    if not url:
        return RHPResult("not found", entry.url)
    text_file = cache / "text" / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".json")
    if text_file.exists():
        pages = json.loads(text_file.read_text(encoding="utf-8"))
    else:
        pages = get_pdf(url)
        text_file.parent.mkdir(parents=True, exist_ok=True)
        text_file.write_text(json.dumps(pages), encoding="utf-8")
    if sum(len(p) for p in pages) < MIN_TEXT:
        return RHPResult("scanned", url)
    cover = " ".join(" ".join(pages[:3]).lower().split())
    if not mentions(cover, name):
        return RHPResult("other company", url)

    opened = date.fromisoformat(row["open_date"]) if row.get("open_date") else listed - timedelta(days=7)
    closed = date.fromisoformat(row["close_date"]) if row.get("close_date") else opened
    ipo = IPO(name=name, open_date=opened, close_date=closed, price=float(row["issue_price"]))
    doc = RHP(url, pages, name)
    no_web = lambda query: []  # never search the web for past IPOs
    results = [extract_section(s, ipo, doc, no_web, brain) for s in RHP_SECTIONS]
    sheet = combine(ipo, results)
    return RHPResult(
        "done", url,
        facts={k: {"value": f.value, "quote": f.quote, "url": f.url} for k, f in sheet.facts.items()},
        flags=[f.model_dump() for f in sheet.red_flags],
        dropped=len(sheet.dropped),
        errors=[f"{r.section}: {r.error}" for r in results if r.error],
    )


def cached_result(row: dict, cache: Path) -> RHPResult | None:
    file = cache / "results" / _cache_name(row["name"], date.fromisoformat(row["listing_date"]))
    if not file.exists():
        return None
    return RHPResult(**json.loads(file.read_text(encoding="utf-8")))


def save_result(row: dict, result: RHPResult, cache: Path) -> None:
    file = cache / "results" / _cache_name(row["name"], date.fromisoformat(row["listing_date"]))
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(result.__dict__, indent=1), encoding="utf-8")


# --- applying results to the history file ---

PROOF_COLUMNS = ["name", "listing_date", "field", "value", "quote", "source"]


def read_history(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for column in HISTORY_COLUMNS:
            row.setdefault(column, "")
    return rows


def apply(row: dict, result: RHPResult) -> list[dict]:
    """Fill empty columns only (seed values win); return proof rows for what was filled."""
    row["rhp_status"] = result.status if not result.errors else f"{result.status}, {len(result.errors)} extractor error(s)"
    row["rhp_url"] = result.rhp_url or ""
    proof = []
    if result.status != "done":
        return proof
    for column, fact in result.facts.items():
        if column in FIELDS and not row.get(column):
            row[column] = f"{fact['value']:g}"
            proof.append({"name": row["name"], "listing_date": row["listing_date"], "field": column,
                          "value": row[column], "quote": fact["quote"], "source": fact["url"]})
    if not row.get("red_flag"):
        row["red_flag"] = "yes" if result.flags else "no"
    for flag in result.flags:
        proof.append({"name": row["name"], "listing_date": row["listing_date"], "field": "red_flag",
                      "value": flag["kind"], "quote": flag["quote"], "source": flag["url"]})
    return proof


def write_rows(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def spot_check(rows: list[dict], proofs: list[dict], count: int = 15, seed: int = 7) -> str:
    """A sheet of random IPOs to compare by hand against the RHP page and NSE."""
    done = [r for r in rows if r.get("rhp_status", "").startswith("done")]
    picked = random.Random(seed).sample(done, min(count, len(done)))
    lines = [f"# Spot-check sheet, {date.today():%d %b %Y}", "",
             f"{len(picked)} IPOs picked at random. For each, open the links and tick the box if the "
             "value matches. If more than one or two are wrong, do not trust the back-test yet.", ""]
    for row in picked:
        lines += [f"## {row['name']} (listed {row['listing_date']})", "",
                  f"- [ ] Issue price ₹{row['issue_price']}, listing-day close ₹{row['listing_price']} "
                  f"(checked with NSE: {row.get('listing_checked') or 'no'})"]
        for p in proofs:
            if p["name"] == row["name"] and p["listing_date"] == row["listing_date"]:
                label = LABELS.get(p["field"], "Red flag")
                lines.append(f"- [ ] {label}: {p['value']} — \"{' '.join(p['quote'].split())}\" "
                             f"([RHP page]({p['source']}))")
        lines.append("")
    return "\n".join(lines)


def coverage(rows: list[dict]) -> str:
    statuses: dict[str, int] = {}
    for r in rows:
        key = (r.get("rhp_status") or "not tried").split(",")[0]
        statuses[key] = statuses.get(key, 0) + 1
    lines = ["| RHP result | IPOs |", "|---|---|"] + [f"| {k} | {v} |" for k, v in sorted(statuses.items())]
    lines += ["", "| Field | IPOs with a value |", "|---|---|"]
    lines += [f"| {LABELS[c]} | {sum(bool(r.get(c)) for r in rows)} of {len(rows)} |" for c in FIELDS]
    return "\n".join(lines)
