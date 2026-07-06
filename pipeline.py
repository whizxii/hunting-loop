"""Pipeline orchestrator -- the plain-Python replacement for an n8n graph.

`Pipeline.run(signal)` drives one signal through the whole hunting loop:

    dedupe -> persist signal -> enrich -> score -> personalize -> gate
           -> dispatch (pass) or review-queue (fail) -> return a trace

Every step is written to the store so metrics are computed from real rows. The
function returns a trace dict the demo renders as a single readable line. All
collaborators (enricher, personalizer, dispatcher, ICP) are injected, so swapping
a mock for a production provider changes nothing here.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List

import gate
from dispatch.base import Dispatcher
from enrich.base import Enricher
from models import Account, Lead, Signal
from personalize.base import Personalizer
from score import score_lead
from store import Store

ScoreFn = Callable[[Account, List[Signal], dict], Lead]


class Pipeline:
    def __init__(
        self,
        store: Store,
        enricher: Enricher,
        personalizer: Personalizer,
        dispatcher: Dispatcher,
        icp: dict,
        score_fn: ScoreFn = score_lead,
    ) -> None:
        self.store = store
        self.enricher = enricher
        self.personalizer = personalizer
        self.dispatcher = dispatcher
        self.icp = icp
        # Injectable so /api/hunt can swap in the LLM-reasoned scorer
        # (score.blend_lead + a precomputed fit map) without touching this
        # orchestration; the demo and dashboard keep the pure formula default.
        self.score_fn = score_fn

    def run(self, signal: Signal) -> Dict[str, Any]:
        ts = signal.ts.isoformat()

        # 1) Dedupe: same account + signal_type + day is idempotent.
        key = signal.dedupe_key()
        if self.store.signal_seen(key):
            trace = {
                "status": "duplicate",
                "account_id": signal.account_id,
                "signal_type": signal.signal_type,
                "ts": ts,
            }
            self.store.save_trace(trace)
            return trace
        self.store.save_signal(signal)

        # 2) Enrich (contacts + relevant startups).
        account = self.enricher.enrich(signal.account_id)
        self.store.save_account(account)
        all_signals = self.store.signals_for_account(signal.account_id)

        # 3) Score against the ICP (uses the account's full signal history).
        lead = self.score_fn(account, all_signals, self.icp)
        self.store.save_lead(lead)

        # 4) Personalize.
        draft = self.personalizer.generate(account, all_signals)
        self.store.save_draft(draft)

        # 5) Gate.
        result = gate.evaluate(draft, account)

        # 6) Dispatch or route to review.
        if result.passed:
            decision = self.dispatcher.dispatch(draft, result, ts)
        else:
            self.store.queue_review(draft, result, ts)
            decision = "review"

        trace = {
            "status": "processed",
            "account_id": account.id,
            "account_name": account.name,
            "signal_type": signal.signal_type,
            "ts": ts,
            "contacts": len(account.contacts),
            "startups": len(draft.named_startups),
            "score": lead.score,
            "tier": lead.tier,
            "provider": draft.provider,
            "gate_passed": result.passed,
            "confidence": result.confidence,
            "decision": decision,
            "reasons": result.reasons,
        }
        self.store.save_trace(trace)
        return trace
