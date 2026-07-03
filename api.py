"""Dashboard-facing REST layer -- additive and isolated from signals/webhook.py.

Runs its own Store/Pipeline (wired in main.py) so the dashboard's replay/reset
actions never touch state a real POST /signal caller relies on. Four endpoints:

    GET  /api/state             current dashboard state (icp, trace, leads, metrics)
    POST /api/demo/run          replay sample signals, optionally under a different ICP
    GET  /api/draft/{account_id} a LIVE Groq-generated draft for that account (cached)
    POST /api/gate/self-test    the adversarial hallucination-catch demo

The dashboard's own pipeline is deterministic (mock enrich+personalize) so "Run
Demo" and the market switch feel instant and reliable. Only the draft-expand
endpoint touches Groq -- and even then, on failure/timeout it falls back to the
same mock template so a draft view is never empty or broken.
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

import config
import gate
import metrics
from dispatch.log_only import LogOnlyDispatcher
from enrich.mock import MockEnricher
from loaders import load_accounts, load_icp, load_signals
from personalize.mock import MockPersonalizer
from pipeline import Pipeline
from store import Store

GROQ_TIMEOUT_SECONDS = 10
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="groq-draft")

ICP_FILES = {
    "cvc": config.DATA_DIR / "icp.yaml",
    "alt": config.DATA_DIR / "icp_alt.yaml",
}
ICP_LABELS = {
    "cvc": "Corporate Venture Capital (CVC) units",
    "alt": "Developer-tools & AI-infrastructure buyers",
}
_FAKE_STARTUP = "FinScale AI"


class PipelineHolder:
    """Mutable box around the active dashboard Pipeline + its icp id, so
    /api/demo/run can hot-swap both without breaking route closures."""

    def __init__(self, pipeline: Pipeline, icp_id: str) -> None:
        self._pipeline = pipeline
        self._icp_id = icp_id
        self._lock = threading.Lock()

    def get(self) -> Tuple[Pipeline, str]:
        return self._pipeline, self._icp_id

    def set(self, pipeline: Pipeline, icp_id: str) -> None:
        self._pipeline = pipeline
        self._icp_id = icp_id

    @property
    def lock(self) -> threading.Lock:
        return self._lock


def build_dashboard_pipeline(icp_id: str) -> Tuple[Store, Pipeline]:
    """Fresh, isolated Store+Pipeline for the given market -- deterministic
    (mock enrich/personalize) so replay stays instant and byte-stable.

    In-memory SQLite (never a shared on-disk filename): a market switch swaps
    the holder to a brand-new Store while the old one may still have a
    background prewarm thread reading it -- reusing one file path on disk and
    unlink()-ing it out from under a live connection risks a native crash.
    Each in-memory instance is fully isolated, so there's nothing to race on.
    """
    icp = load_icp(path=ICP_FILES[icp_id])
    store = Store(":memory:")
    pipeline = Pipeline(
        store=store,
        enricher=MockEnricher(),
        personalizer=MockPersonalizer(),
        dispatcher=LogOnlyDispatcher(store),
        icp=icp,
    )
    return store, pipeline


def _replay(pipeline: Pipeline) -> None:
    for signal in load_signals():
        pipeline.run(signal)


# --- live-Groq draft cache, keyed by (account_id, icp_id) ------------------ #
_draft_cache: Dict[Tuple[str, str], Dict[str, Any]] = {}
_draft_cache_lock = threading.Lock()


def _generate_live_draft(account_id: str, icp_id: str, store: Store) -> Dict[str, Any]:
    """Generate (or return cached) a live-Groq draft for one account, gated,
    with a hard timeout and a graceful mock fallback on any failure."""
    cache_key = (account_id, icp_id)
    with _draft_cache_lock:
        cached = _draft_cache.get(cache_key)
    if cached is not None:
        return cached

    enricher = MockEnricher()
    try:
        account = enricher.enrich(account_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"unknown account: {account_id}")
    signals = store.signals_for_account(account_id)

    draft = None
    provider = "mock (fallback)"
    if config.GROQ_API_KEY:
        try:
            from personalize.groq import GroqPersonalizer

            future = _executor.submit(GroqPersonalizer().generate, account, signals)
            draft = future.result(timeout=GROQ_TIMEOUT_SECONDS)
            provider = f"groq:{config.GROQ_MODEL}"
        except Exception:
            draft = None

    if draft is None:
        draft = MockPersonalizer().generate(account, signals)
        provider = "mock (fallback)"

    result = gate.evaluate(draft, account)
    payload = {
        "account_id": account_id,
        "opener": draft.opener,
        "report": draft.landscape_report,
        "confidence": result.confidence,
        "decision": "dispatched" if result.passed else "review",
        "reasons": result.reasons,
        "provider": provider,
    }
    with _draft_cache_lock:
        _draft_cache[cache_key] = payload
    return payload


def prewarm_top_leads(holder: PipelineHolder, n: int = 2) -> None:
    """Background, non-blocking: pre-generate live-Groq drafts for the top N
    leads by score so the first draft-expand a viewer clicks is instant."""

    def _run() -> None:
        pipeline, icp_id = holder.get()
        top = metrics.compute(pipeline.store)["leads"][:n]
        for lead in top:
            try:
                _generate_live_draft(lead["account_id"], icp_id, pipeline.store)
            except Exception:
                pass  # best-effort -- the on-demand path still has its own fallback

    threading.Thread(target=_run, daemon=True, name="prewarm").start()


class DemoRunRequest(BaseModel):
    icp: Optional[str] = None  # "cvc" | "alt"; omitted/None keeps the current market


def mount_dashboard_api(app: FastAPI, holder: PipelineHolder) -> None:
    def _icp_info(icp_id: str) -> Dict[str, str]:
        return {"id": icp_id, "file": ICP_FILES[icp_id].name, "market": ICP_LABELS[icp_id]}

    def _leads_with_names(store: Store) -> List[Dict[str, Any]]:
        accounts = load_accounts()
        out = []
        for lead in store.all_leads():
            acc = accounts.get(lead["account_id"])
            out.append(
                {
                    **lead,
                    "account_name": acc.name if acc else lead["account_id"],
                    "sector": acc.sector if acc else "",
                }
            )
        return out

    def _state_payload(pipeline: Pipeline, icp_id: str) -> Dict[str, Any]:
        return {
            "icp": _icp_info(icp_id),
            "traces": pipeline.store.all_traces(),
            "leads": _leads_with_names(pipeline.store),
            "metrics": metrics.compute(pipeline.store),
        }

    @app.get("/api/state")
    def get_state() -> dict:
        pipeline, icp_id = holder.get()
        return _state_payload(pipeline, icp_id)

    @app.post("/api/demo/run")
    def run_demo(body: Optional[DemoRunRequest] = None) -> dict:
        requested = body.icp if body else None
        with holder.lock:
            _, current_icp_id = holder.get()
            icp_id = requested if requested in ICP_FILES else current_icp_id
            _, pipeline = build_dashboard_pipeline(icp_id)
            _replay(pipeline)
            holder.set(pipeline, icp_id)
        prewarm_top_leads(holder)
        return _state_payload(pipeline, icp_id)

    @app.get("/api/draft/{account_id}")
    def get_draft(account_id: str) -> dict:
        pipeline, icp_id = holder.get()
        return _generate_live_draft(account_id, icp_id, pipeline.store)

    @app.post("/api/gate/self-test")
    def gate_self_test() -> dict:
        enricher = MockEnricher()
        account = enricher.enrich("barclays-ventures")
        signals = [s for s in load_signals() if s.account_id == "barclays-ventures"]
        good = MockPersonalizer().generate(account, signals)
        hallucinated = good.model_copy(
            update={
                "landscape_report": good.landscape_report
                + f"\n- {_FAKE_STARTUP} — invented fintech that is NOT in the provided set.",
            }
        )
        result = gate.evaluate(hallucinated, account)
        return {
            "passed": result.passed,
            "confidence": result.confidence,
            "reasons": result.reasons,
            "fake_entity": _FAKE_STARTUP,
        }
