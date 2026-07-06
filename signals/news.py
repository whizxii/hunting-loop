"""Optional, free, real news signal adapter -- Google News RSS, no API key.

The one genuinely-live data source in the hunt flow: when a user pastes real
company names, this looks up one recent real headline per company and labels
it `source="live:news"` so the UI can show it's real, not generated. It is
deliberately non-load-bearing -- any failure (network down, no results,
malformed feed, timeout) returns nothing for that company, and the caller
(generate.build_market) keeps the generated signal instead. A hunt never
depends on this succeeding.

# PRODUCTION: swap in a paid signal provider (funding/hiring/intent data) for
# full coverage and structured event types, not just headline text.
"""

from __future__ import annotations

import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Dict, List, Optional

from models import Signal

NEWS_TIMEOUT_SECONDS = 5

# Google News RSS is a keyword search, not a company-verification API -- for
# an obscure or made-up name it will still return its closest keyword match,
# which can be entirely unrelated. Requiring a real word from the company
# name to actually appear in the headline is a cheap, meaningful relevance
# gate: it's what keeps a "live" label honest rather than presenting an
# unrelated headline as if it were about that company.
_STOPWORDS = {"inc", "llc", "ltd", "co", "corp", "corporation", "company", "group", "the", "and"}


def _significant_words(name: str) -> List[str]:
    words = re.findall(r"[a-zA-Z]{3,}", name.lower())
    return [w for w in words if w not in _STOPWORDS]


def _is_relevant(company_name: str, headline: str) -> bool:
    significant = _significant_words(company_name)
    if not significant:
        return True  # nothing meaningful to check against -- don't over-block
    low = headline.lower()
    return any(word in low for word in significant)


def _fetch_one(account_id: str, company_name: str) -> Optional[Signal]:
    try:
        import feedparser  # lazy: only needed on this network path

        query = urllib.parse.quote(company_name)
        url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
        feed = feedparser.parse(url)
        if not feed.entries:
            return None
        entry = feed.entries[0]
        headline = str(entry.get("title", "")).strip()
        if not headline or not _is_relevant(company_name, headline):
            return None
        return Signal(
            account_id=account_id,
            signal_type="portfolio_news",
            source="live:news",
            ts=datetime.now(),
            raw={"headline": headline, "link": entry.get("link", ""), "generated": False},
        )
    except Exception:
        return None


def fetch_real_signals(companies: Dict[str, str]) -> Dict[str, Signal]:
    """Best-effort, parallel, per-company real news lookup.

    `companies` maps account_id -> company name. Returns {account_id: Signal}
    only for companies where a real headline was found within the timeout;
    missing entries mean "use the generated signal instead," never an error.
    """
    if not companies:
        return {}

    results: Dict[str, Signal] = {}
    with ThreadPoolExecutor(max_workers=min(8, len(companies)), thread_name_prefix="news-fetch") as pool:
        futures = {
            pool.submit(_fetch_one, account_id, name): account_id
            for account_id, name in companies.items()
        }
        for future, account_id in futures.items():
            try:
                signal = future.result(timeout=NEWS_TIMEOUT_SECONDS)
            except Exception:
                signal = None
            if signal is not None:
                results[account_id] = signal
    return results
