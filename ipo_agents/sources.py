"""Where the IPO list comes from: a CSV file, or a web page you are allowed to read."""
import csv
import re
from datetime import date, datetime
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from .models import IPO

USER_AGENT = "ipo-agents/1.0 (personal research)"


def parse_number(text: str | None) -> float | None:
    """'₹120 – ₹127' -> 127.0 (upper band). '₹-3' -> -3.0. '--' -> None."""
    if text is None:
        return None
    cleaned = text.replace(",", "")
    # A minus counts only if it is not a range separator (a digit just before it).
    numbers = re.findall(r"(?<![\d.])(?<!\d )-?\d+(?:\.\d+)?", cleaned)
    if not numbers:
        numbers = re.findall(r"\d+(?:\.\d+)?", cleaned)
    if not numbers:
        return None
    return float(numbers[-1])


def parse_date(text: str) -> date:
    text = text.strip()
    # Day before month throughout, as Indian sources write dates.
    for fmt in ("%Y-%m-%d", "%d %b %Y", "%d-%m-%Y", "%b %d, %Y", "%d %B %Y", "%B %d, %Y",
                "%d/%m/%Y", "%d/%m/%y", "%d-%b-%Y", "%d-%b-%y", "%d-%m-%y", "%b %d %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognised date: {text!r}")


def load_csv(path: str) -> list[IPO]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return [
            IPO(
                name=row["name"].strip(),
                segment=row.get("segment") or "Mainboard",
                open_date=parse_date(row["open_date"]),
                close_date=parse_date(row["close_date"]),
                price=parse_number(row["price"]),
                gmp=parse_number(row.get("gmp")),
                previous_gmp=parse_number(row.get("previous_gmp")),
            )
            for row in csv.DictReader(handle)
            if row.get("name", "").strip()
        ]


def _nearest_year(day_month: str, today: date) -> date:
    """'8 Dec' -> the 8 Dec closest to today (so a Dec-Jan window works)."""
    for fmt in ("%d %b", "%d %B"):
        try:
            parsed = datetime.strptime(f"{day_month.strip()} 2000", f"{fmt} %Y").date()
            break
        except ValueError:
            continue
    else:
        raise ValueError(f"Unrecognised date: {day_month!r}")
    options = [parsed.replace(year=today.year + shift) for shift in (-1, 0, 1)]
    return min(options, key=lambda d: abs(d - today))


def parse_date_range(text: str, today: date) -> tuple[date, date]:
    """'8 Dec - 10 Dec' or '29 Dec – 2 Jan' -> (open, close). Years may be omitted."""
    parts = [p.strip() for p in re.split(r"\s+[-–—]\s+|\s+to\s+", text.strip()) if p.strip()]
    if len(parts) != 2:
        raise ValueError(f"Unrecognised date range: {text!r}")

    def one(part: str) -> date:
        try:
            return parse_date(part)
        except ValueError:
            return _nearest_year(part, today)

    opened, closes = one(parts[0]), one(parts[1])
    if closes < opened:  # e.g. 29 Dec - 2 Jan guessed into the wrong year
        closes = closes.replace(year=closes.year + 1)
    return opened, closes


TRENDS = {"↑": "up", "▲": "up", "↓": "down", "▼": "down", "→": "flat", "-": "flat"}


def _find_column(headers: list[str], match) -> int | None:
    return next((i for i, h in enumerate(headers) if match(h)), None)


def parse_html(html: str, today: date | None = None, source_url: str | None = None) -> list[IPO]:
    """Read every table that has company, price and GMP columns plus open/close dates.

    Dates may be two columns ("Open", "Close") or one range column ("Date": "8 Dec - 10 Dec").
    Optional columns: "Type" (segment), "Status" and "Trend". Columns are found by header
    text, so column order does not matter. Adjust the matchers if your source uses other headings.
    """
    today = today or date.today()
    ipos: list[IPO] = []
    for table in BeautifulSoup(html, "lxml").find_all("table"):
        headers = [th.get_text(" ", strip=True).lower() for th in table.find_all("th")]
        col = {
            "name": _find_column(headers, lambda h: h.startswith(("company", "ipo name")) or h == "ipo"),
            "price": _find_column(headers, lambda h: "price" in h and "list" not in h),
            "gmp": _find_column(headers, lambda h: "gmp" in h and "%" not in h),
            "open": _find_column(headers, lambda h: h.startswith("open")),
            "close": _find_column(headers, lambda h: h.startswith("close")),
            "range": _find_column(headers, lambda h: h in ("date", "dates", "ipo date", "ipo dates")),
            "type": _find_column(headers, lambda h: h in ("type", "segment", "category")),
            "status": _find_column(headers, lambda h: h == "status"),
            "trend": _find_column(headers, lambda h: h == "trend"),
        }
        has_dates = (col["open"] is not None and col["close"] is not None) or col["range"] is not None
        if None in (col["name"], col["price"], col["gmp"]) or not has_dates:
            continue
        heading = table.find_previous(["h2", "h3"])
        default_segment = "SME" if heading and "sme" in heading.get_text().lower() else "Mainboard"
        needed = max(i for i in col.values() if i is not None)
        for row in table.find_all("tr"):
            cells = [td.get_text(" ", strip=True) for td in row.find_all("td")]
            if len(cells) <= needed:
                continue
            cell = lambda key: cells[col[key]] if col[key] is not None else None
            try:
                if col["range"] is not None:
                    open_date, close_date = parse_date_range(cell("range"), today)
                else:
                    open_date, close_date = parse_date(cell("open")), parse_date(cell("close"))
                ipos.append(
                    IPO(
                        name=cell("name"),
                        segment=cell("type") or default_segment,
                        open_date=open_date,
                        close_date=close_date,
                        price=parse_number(cell("price")),
                        gmp=parse_number(cell("gmp")),
                        gmp_trend=TRENDS.get((cell("trend") or "").strip()),
                        status=cell("status"),
                        source_url=source_url,
                    )
                )
            except ValueError:  # row with missing dates or price
                continue
    return ipos


def check_robots(url: str) -> None:
    """Raise PermissionError if the site's robots.txt does not allow fetching `url`."""
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    robots = requests.get(robots_url, headers={"User-Agent": USER_AGENT}, timeout=20)
    if robots.status_code != 404:
        robots.raise_for_status()
        rules = RobotFileParser()
        rules.parse(robots.text.splitlines())
        if not rules.can_fetch(USER_AGENT, url):
            raise PermissionError(f"robots.txt does not allow fetching {url}")


def load_url(url: str, today: date | None = None) -> list[IPO]:
    """Fetch one page, only if the site's robots.txt allows it.

    robots.txt is not the whole story: read the site's terms of use too.
    """
    check_robots(url)
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
    response.raise_for_status()
    ipos = parse_html(response.text, today, source_url=url)
    if not ipos:
        raise RuntimeError(
            "No IPO table found. The page may build its table with JavaScript, "
            "or use different headings. Use --csv instead."
        )
    return ipos


def is_active(ipo: IPO, day: date) -> bool:
    """Open for bidding on `day`: inside its dates, and not marked closed by the source.

    Both checks must pass, so a stale status or a wrong date alone cannot let in a
    finished or upcoming IPO.
    """
    in_window = ipo.open_date <= day <= ipo.close_date
    status_ok = ipo.status is None or ipo.status.strip().lower().startswith("open")
    return in_window and status_ok


def open_on(ipos: list[IPO], day: date) -> list[IPO]:
    return [ipo for ipo in ipos if is_active(ipo, day)]
