"""History builder, phase A: past IPOs with demand and listing outcomes, for the back-test.

1. Import one or more "seed" tables you saved (CSV or tab-separated, e.g. copied from a
   yearly IPO table or a downloaded dataset). Columns are recognised by common names;
   anything else can be named with a mapping ("Their Column=our_field").
2. Cross-check listing prices against NSE's official daily price files.
3. Write data/history.csv in the back-test's format, plus a build report.

Everything here is information known by listing day at the latest. Nothing is taken from
web searches about past IPOs (those pages mention how the IPO listed).
"""
import csv
import io
import re
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import requests

from .backtest import REQUIRED
from .facts import FIELDS
from .sources import USER_AGENT, parse_date, parse_number

# Our field -> header spellings seen in common sources (compared lowercased, letters/digits only).
ALIASES = {
    "name": ["name", "companyname", "company", "iponame", "ipo", "issuer", "issuername"],
    "segment": ["segment", "type", "category", "board"],
    "open_date": ["opendate", "openingdate", "issueopen", "issueopendate", "biddingopen", "open"],
    "close_date": ["closedate", "closingdate", "issueclose", "issueclosedate", "biddingclose", "close"],
    "listing_date": ["listingdate", "listedon", "dateoflisting", "listing", "date"],
    "issue_price": ["issueprice", "issuepricers", "offerprice", "price", "issuepricers."],
    "listing_price": ["closepriceonlisting", "listingdayclose", "listingclose", "closeonlisting",
                      "listingdaycloseprice", "listingprice"],
    "listing_open": ["openpriceonlisting", "listingdayopen", "listingopen", "openonlisting"],
    "listing_gain_pct": ["gainloss", "gainlossissuepricevsclosepriceonlisting", "listinggain",
                         "listinggains", "listinggainspercent", "listingdaygain", "listinggainpct"],
    "qib_x": ["qib", "qibx", "subscriptionqib", "qibtimes"],
    "nii_x": ["nii", "niix", "hni", "hnix", "subscriptionhni", "subscriptionnii"],
    "retail_x": ["retail", "retailx", "rii", "riix", "subscriptionrii", "subscriptionretail"],
    "total_x": ["total", "totalx", "totalsubscription", "subscriptiontotal", "overall", "overallx"],
    "issue_size": ["issueamount", "issuesize", "issuesizecrores", "issuesizecr", "issueamountcr",
                   "issueamountrscr"],
}
LISTING_BASIS = "close"  # listing gain is measured on the listing-day close price
NAME_NOISE = {"limited", "ltd", "the", "india", "and", "co", "pvt", "private", "ipo", "&"}


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def name_key(name: str) -> str:
    """Company name without legal suffixes and punctuation, for matching across sources."""
    words = [w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in NAME_NOISE]
    return " ".join(words)


@dataclass
class SeedRow:
    values: dict[str, str]
    source: str  # "file.csv line 12"


@dataclass
class Imported:
    rows: list[SeedRow] = field(default_factory=list)
    mapping: dict[str, dict[str, str]] = field(default_factory=dict)  # file -> {their column: our field}
    unused: dict[str, list[str]] = field(default_factory=dict)        # file -> columns not used
    problems: list[str] = field(default_factory=list)                 # rows that could not be read


def read_table(path: str) -> tuple[list[str], list[dict[str, str]]]:
    """Headers and rows of a CSV or tab-separated file (what you get when copying a table
    from a web page). A row with more cells than headers keeps only the cells that fit,
    under the key None, so the caller can report it."""
    text = Path(path).read_text(encoding="utf-8-sig")
    first = text.splitlines()[0] if text.strip() else ""
    delimiter = "\t" if first.count("\t") > first.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    return list(reader.fieldnames or []), list(reader)


def map_columns(headers: list[str], extra: dict[str, str] | None = None) -> dict[str, str]:
    """Their column -> our field. `extra` ("Their Column" -> field) wins over the aliases."""
    extra = {_key(k): v for k, v in (extra or {}).items()}
    mapping, taken = {}, set()
    for header in headers:
        k = _key(header)
        if k in extra:
            mapping[header] = extra[k]
            taken.add(extra[k])
    for ours, spellings in ALIASES.items():
        if ours in taken:
            continue
        for header in headers:
            if header not in mapping and _key(header) in {_key(s) for s in spellings}:
                mapping[header] = ours
                taken.add(ours)
                break
    return mapping


def import_seeds(paths: list[str], extra: dict[str, str] | None = None) -> Imported:
    out = Imported()
    for path in paths:
        headers, table = read_table(path)
        mapping = map_columns(headers, extra)
        out.mapping[path] = mapping
        out.unused[path] = [h for h in headers if h not in mapping]
        for number, raw in enumerate(table, start=2):
            if raw.get(None):
                out.problems.append(f"{Path(path).name} line {number}: more cells than headers "
                                    "(a value with a comma needs quotes); row left out")
                continue
            values = {ours: (raw.get(theirs) or "").strip() for theirs, ours in mapping.items()}
            if values.get("name"):
                out.rows.append(SeedRow(values, f"{Path(path).name} line {number}"))
    return out


# --- NSE official files ---

NSE = "https://nsearchives.nseindia.com"
PAUSE = 1.0  # seconds between NSE downloads, to be polite


class NSEPrices:
    """Listing-day prices from NSE's archive. Each file is downloaded once and cached."""

    def __init__(self, cache: Path, fetch=None):
        self.cache = cache
        self.fetch = fetch or self._download
        self._equities: dict[str, list[tuple[str, date]]] | None = None

    def _download(self, url: str) -> str | None:
        time.sleep(PAUSE)
        response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
        if response.status_code == 404:
            return None  # e.g. a holiday: no price file that day
        response.raise_for_status()
        return response.text

    def _cached(self, name: str, url: str) -> str | None:
        path = self.cache / name
        if path.exists():
            text = path.read_text(encoding="utf-8")
            return text or None
        text = self.fetch(url)
        self.cache.mkdir(parents=True, exist_ok=True)
        path.write_text(text or "", encoding="utf-8")
        return text

    def equities(self) -> dict[str, list[tuple[str, date]]]:
        """name key -> [(symbol, listing date)] for companies NSE lists today."""
        if self._equities is None:
            text = self._cached("EQUITY_L.csv", f"{NSE}/content/equities/EQUITY_L.csv") or ""
            self._equities = {}
            for row in csv.DictReader(io.StringIO(text)):
                row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
                try:
                    listed = parse_date(row["DATE OF LISTING"])
                except (KeyError, ValueError):
                    continue
                self._equities.setdefault(name_key(row.get("NAME OF COMPANY", "")), []).append(
                    (row.get("SYMBOL", ""), listed))
        return self._equities

    def symbol(self, name: str, listed: date) -> str | None:
        """Matched on name AND listing date (within 3 days), so a same-named company cannot match."""
        for symbol, when in self.equities().get(name_key(name), []):
            if abs((when - listed).days) <= 3:
                return symbol
        return None

    def close(self, symbol: str, day: date) -> float | None:
        name = f"sec_bhavdata_full_{day:%d%m%Y}.csv"
        text = self._cached(name, f"{NSE}/products/content/{name}")
        if not text:
            return None
        for row in csv.DictReader(io.StringIO(text)):
            row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
            if row.get("SYMBOL") == symbol and row.get("SERIES") in ("EQ", "BE", "BZ"):
                return parse_number(row.get("CLOSE_PRICE"))
        return None


# --- building the history file ---

HISTORY_COLUMNS = REQUIRED + ["red_flag"] + list(FIELDS) + ["listing_basis", "listing_checked", "seed_source",
                                                           "rhp_status", "rhp_url"]
AGREE_WITHIN = 0.02  # seed and NSE listing prices may differ by up to 2% (rounding, adjustments)


@dataclass
class BuildReport:
    seed_rows: int = 0
    kept: int = 0
    skipped: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    nse_checked: int = 0
    nse_disagreed: list[str] = field(default_factory=list)
    nse_not_found: int = 0
    nse_error: str | None = None
    coverage: dict[str, int] = field(default_factory=dict)


def _listing_price(v: dict[str, str]) -> float | None:
    """Close on listing day; or worked out from the listing gain; never the open price."""
    close = parse_number(v.get("listing_price"))
    if close is not None:
        return close
    gain, issue = parse_number(v.get("listing_gain_pct")), parse_number(v.get("issue_price"))
    if gain is not None and issue:
        return round(issue * (1 + gain / 100), 2)
    return None


def _in_years(day: date, years: tuple[int | None, int | None]) -> bool:
    low, high = years
    return (low is None or day.year >= low) and (high is None or day.year <= high)


def parse_years(text: str | None) -> tuple[int | None, int | None]:
    """'2018-' -> (2018, None); '2018-2025' -> (2018, 2025); '2024' -> (2024, 2024)."""
    if not text:
        return None, None
    low, _, high = text.partition("-")
    low_y = int(low) if low.strip() else None
    high_y = (int(high) if high.strip() else None) if "-" in text else low_y
    return low_y, high_y


def build(imported: Imported, years=(2018, None), nse: NSEPrices | None = None) -> tuple[list[dict], BuildReport]:
    report = BuildReport(seed_rows=len(imported.rows))
    by_key: dict[tuple[str, int], dict] = {}
    for seed in imported.rows:
        v = seed.values
        where = f"{seed.source} ({v['name']})"
        if "sme" in v.get("segment", "").lower() or "emerge" in v.get("segment", "").lower():
            report.skipped.append(f"{where}: SME IPO (mainboard only)")
            continue
        try:
            listed = parse_date(v["listing_date"]) if v.get("listing_date") else None
            opened = parse_date(v["open_date"]) if v.get("open_date") else None
            closed = parse_date(v["close_date"]) if v.get("close_date") else None
        except ValueError as exc:
            report.skipped.append(f"{where}: {exc}")
            continue
        if listed is None:
            report.skipped.append(f"{where}: no listing date")
            continue
        if not _in_years(listed, years):
            continue
        issue = parse_number(v.get("issue_price"))
        if not issue or issue <= 0:
            report.skipped.append(f"{where}: no issue price")
            continue
        row = {c: "" for c in HISTORY_COLUMNS}
        row.update(name=v["name"], segment=v.get("segment") or "Mainboard",
                   open_date=opened.isoformat() if opened else "",
                   close_date=closed.isoformat() if closed else "",
                   listing_date=listed.isoformat(), issue_price=f"{issue:g}",
                   listing_basis=LISTING_BASIS, listing_checked="no", seed_source=seed.source)
        price = _listing_price(v)
        row["listing_price"] = "" if price is None else f"{price:g}"
        for ours in ("qib_x", "nii_x", "retail_x", "total_x", "issue_size"):
            number = parse_number(v.get(ours))
            row[ours] = "" if number is None else f"{number:g}"
        key = (name_key(v["name"]), listed.year)
        if key in by_key:
            report.duplicates.append(f"{where}: also in {by_key[key]['seed_source']}; the fuller row is kept")
            old = by_key[key]
            if sum(bool(x) for x in row.values()) <= sum(bool(x) for x in old.values()):
                continue
        by_key[key] = row

    rows = sorted(by_key.values(), key=lambda r: (r["listing_date"], r["name"]))
    if nse:
        _check_with_nse(rows, nse, report)
    kept = []
    for row in rows:
        if not row["listing_price"]:
            report.skipped.append(f"{row['seed_source']} ({row['name']}): no listing price from the seed or NSE")
            continue
        kept.append(row)
    report.kept = len(kept)
    report.coverage = {c: sum(bool(r[c]) for r in kept) for c in
                       ("open_date", "close_date", "qib_x", "nii_x", "retail_x", "total_x", "issue_size")}
    return kept, report


def _check_with_nse(rows: list[dict], nse: NSEPrices, report: BuildReport) -> None:
    for row in rows:
        try:
            listed = date.fromisoformat(row["listing_date"])
            symbol = nse.symbol(row["name"], listed)
            official = nse.close(symbol, listed) if symbol else None
        except Exception as exc:  # NSE unreachable or refusing: keep seed prices, say so once
            report.nse_error = f"{type(exc).__name__}: {exc}"
            return
        if official is None:
            report.nse_not_found += 1
            continue
        report.nse_checked += 1
        seed = parse_number(row["listing_price"])
        if seed is not None and abs(seed - official) > AGREE_WITHIN * official:
            report.nse_disagreed.append(f"{row['name']}: seed {seed:g}, NSE {official:g} (NSE used)")
        row["listing_price"] = f"{official:g}"
        row["listing_checked"] = "nse"


def write_history(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=HISTORY_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def render(imported: Imported, report: BuildReport, out: Path) -> str:
    lines = [f"# History build, {date.today():%d %b %Y}", "",
             f"Seed rows read: {report.seed_rows}. Mainboard IPOs written to `{out}`: **{report.kept}**.", ""]
    lines += ["## Columns recognised", ""]
    for path, mapping in imported.mapping.items():
        pairs = ", ".join(f"{theirs} → {ours}" for theirs, ours in mapping.items()) or "none"
        lines.append(f"- `{Path(path).name}`: {pairs}")
        if imported.unused.get(path):
            lines.append(f"  - Not used: {', '.join(imported.unused[path])}. "
                         "If one of these is needed, add --map \"Column=field\".")
    lines += ["", "## Listing prices (listing-day close)", ""]
    if report.nse_error:
        lines.append(f"- NSE could not be read ({report.nse_error}); seed prices were used, not cross-checked.")
    else:
        lines.append(f"- Checked against NSE's official daily file: {report.nse_checked}. "
                     f"Not found at NSE (delisted, renamed or BSE-only): {report.nse_not_found}.")
    for d in report.nse_disagreed:
        lines.append(f"- Differed by over 2%: {d}")
    lines += ["", "## How many IPOs have each field", "", "| Field | IPOs |", "|---|---|"]
    lines += [f"| {k} | {v} of {report.kept} |" for k, v in report.coverage.items()]
    if report.duplicates:
        lines += ["", "## Duplicates", ""] + [f"- {d}" for d in report.duplicates]
    if report.skipped or imported.problems:
        lines += ["", "## Rows left out", ""] + [f"- {s}" for s in imported.problems + report.skipped]
    lines += ["", "Financials, valuation and the offer come from past RHPs in phase B. Until then, "
              "run the back-test with `--parts demand`."]
    return "\n".join(lines)
