"""Signal pollers -- the scheduled entry points to the pipeline.

FilePoller reads a local JSON file (the demo/offline path -- no network).
RSSPoller reads public RSS feeds and best-effort maps entries to known accounts
by matching the account/parent name in the headline. Both normalize to Signal,
so downstream nodes never know or care where a signal came from.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import config
from loaders import load_accounts
from models import Signal


class FilePoller:
    """Read signals from a local JSON file (offline, deterministic)."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else config.SIGNALS_PATH

    def poll(self) -> List[Signal]:
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        return [Signal.model_validate(item) for item in raw]


class RSSPoller:
    """Best-effort RSS -> Signal, mapping headlines to known accounts.

    # PRODUCTION: replace name-matching with a resolver that maps entities to
    # CRM accounts, and expand to more signal types than portfolio_news.
    """

    def __init__(self, feeds: Optional[List[str]] = None) -> None:
        self.feeds = feeds if feeds is not None else config.RSS_FEEDS
        self._accounts = load_accounts()

    def _match_account(self, title: str) -> Optional[str]:
        low = title.lower()
        for account_id, acc in self._accounts.items():
            if acc.name.lower() in low or acc.parent.lower() in low:
                return account_id
        return None

    def poll(self) -> List[Signal]:
        import feedparser  # lazy: only needed on the network path

        signals: List[Signal] = []
        for url in self.feeds:
            parsed = feedparser.parse(url)
            for entry in parsed.entries:
                title = entry.get("title", "")
                account_id = self._match_account(title)
                if not account_id:
                    continue
                signals.append(
                    Signal(
                        account_id=account_id,
                        signal_type="portfolio_news",
                        source=f"rss:{url}",
                        ts=datetime.now(),
                        raw={"headline": title, "link": entry.get("link", "")},
                    )
                )
        return signals
