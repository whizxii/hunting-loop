"""LogOnlyDispatcher -- the default. Writes the draft to SQLite, never sends.

This is the safe, free default: an approved draft is logged to `dispatch_log` as
if it were queued for send, but no email leaves the machine. A simple per-run rate
limit stands in for the production seat/rotation layer.

# PRODUCTION: swap in a warmed-inbox sender (Smartlead / HeyReach) with per-seat
# rate limits, inbox rotation and deliverability tracking behind this interface.
"""

from __future__ import annotations

import config
from dispatch.base import Dispatcher
from models import Draft, GateResult
from store import Store


class LogOnlyDispatcher(Dispatcher):
    def __init__(self, store: Store) -> None:
        self._store = store
        self._sent = 0

    def dispatch(self, draft: Draft, gate_result: GateResult, ts: str) -> str:
        # Rate-limit stub: over the daily cap, hold for review instead of sending.
        if self._sent >= config.MAX_DISPATCH_PER_DAY:
            self._store.queue_review(draft, gate_result, ts)
            return "rate_limited"
        self._store.log_dispatch(draft, gate_result, ts)
        self._sent += 1
        return "dispatched"
