"""Web evidence through the Tavily search API."""
import os

import requests

from .models import Source

MAX_CHARS = 6000  # per page, keeps model cost low
MAX_RESULTS = 4

# Official sources and established financial media are searched first.
TRUSTED_DOMAINS = [
    "nseindia.com", "bseindia.com", "sebi.gov.in",
    "chittorgarh.com", "moneycontrol.com", "economictimes.indiatimes.com",
    "livemint.com", "business-standard.com", "thehindubusinessline.com",
    "financialexpress.com", "ndtvprofit.com", "reuters.com",
]
OFFICIAL_DOMAINS = ["sebi.gov.in", "nseindia.com", "bseindia.com"]
MIN_TRUSTED = 2  # below this, top up with an open web search


class TavilySearch:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("TAVILY_API_KEY")
        if not self.api_key:
            raise RuntimeError("Set TAVILY_API_KEY in .env (or run with --demo).")

    def _search(self, query: str, domains: list[str] | None = None) -> list[Source]:
        body = {"query": query, "max_results": MAX_RESULTS, "include_raw_content": True}
        if domains:
            body["include_domains"] = domains
        response = requests.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=body,
            timeout=45,
        )
        response.raise_for_status()
        return [
            Source(
                url=item["url"],
                title=item.get("title") or "",
                text=(item.get("raw_content") or item.get("content") or "")[:MAX_CHARS],
            )
            for item in response.json().get("results", [])
        ]

    def official(self, query: str) -> list[Source]:
        """SEBI, NSE and BSE only: used to find the RHP."""
        return self._search(query, OFFICIAL_DOMAINS)

    def __call__(self, query: str) -> list[Source]:
        sources = self._search(query, TRUSTED_DOMAINS)
        if len(sources) < MIN_TRUSTED:
            seen = {s.url for s in sources}
            sources += [s for s in self._search(query) if s.url not in seen]
        return sources[:MAX_RESULTS]
