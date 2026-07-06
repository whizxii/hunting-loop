"""REST layer -- additive and isolated from signals/webhook.py.

Two independent, isolated API surfaces live here, each wired in main.py with
its own holder so none of them share state:

  Dashboard (original, CVC-only, kept as-is):
    GET  /api/state              current dashboard state (icp, trace, leads, metrics)
    POST /api/demo/run           replay sample signals, optionally under a different ICP
    GET  /api/draft/{account_id} a LIVE Groq-generated draft for that account (cached)
    POST /api/gate/self-test     the adversarial hallucination-catch demo

  Hunt (user-driven -- typed ICP / preset / pasted companies / signal toggles):
    GET  /api/hunt/options       presets + signal-type vocabulary for the setup UI
    POST /api/hunt                run a hunt, return the full board
    POST /api/hunt/stream         same hunt, streamed as newline-delimited JSON
                                   trace events + a final board event
    GET  /api/hunt/draft/{id}    a LIVE Groq draft for an account in the CURRENT hunt

Both pipelines are deterministic (mock enrich, formula OR batched-LLM score,
mock personalize) so replaying/hunting itself is instant and reliable. Only
the draft-expand endpoints touch Groq -- and even then, on failure/timeout
they fall back to the same mock template so a draft view is never empty or
broken.
"""

from __future__ import annotations

import json
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Iterator, List, Optional, Tuple

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import config
import gate
import generate
import metrics
from dispatch.log_only import LogOnlyDispatcher
from enrich.mock import MockEnricher
from loaders import load_accounts, load_icp, load_signals, load_startups
from models import Account, Draft, GateResult, Signal, Startup
from personalize.mock import MockPersonalizer
from pipeline import Pipeline
from presets import PRESETS, get_preset, list_presets
from score import blend_lead, llm_fit_batch, score_lead_with_rationale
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


def _personalize_and_gate(
    account: Any, signals: List[Signal], icp: Optional[dict] = None
) -> Dict[str, Any]:
    """Shared core: live-Groq draft (hard timeout + mock fallback) then gate.

    Used by both the original dashboard draft-expand and the newer hunt
    draft-expand so there is exactly one place that owns "try Groq, fall back
    to the mock template, then run the confidence gate."

    `icp` (hunt flow only) carries the seller's context so the draft sells the
    SELLER's product to this account instead of defaulting to the CVC-shaped
    landscape framing; the dashboard passes None and is unchanged.
    """
    draft = None
    provider = "mock (fallback)"
    if config.GROQ_API_KEY:
        try:
            from personalize.groq import GroqPersonalizer

            future = _executor.submit(GroqPersonalizer().generate, account, signals, icp)
            draft = future.result(timeout=GROQ_TIMEOUT_SECONDS)
            provider = f"groq:{config.GROQ_MODEL}"
        except Exception:
            draft = None

    if draft is None:
        draft = MockPersonalizer().generate(account, signals, icp)
        provider = "mock (fallback)"

    result = gate.evaluate(draft, account)
    return {
        "account_id": account.id,
        "opener": draft.opener,
        "report": draft.landscape_report,
        "confidence": result.confidence,
        "decision": "dispatched" if result.passed else "review",
        "reasons": result.reasons,
        "provider": provider,
    }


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

    payload = _personalize_and_gate(account, signals)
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


# --------------------------------------------------------------------------- #
# /api/hunt -- the user-driven flow: typed ICP / preset / pasted companies /
# signal-type toggles -> a fresh generated (or static-cvc) market, scored with
# an LLM-reasoned fit + rationale, run through the same Pipeline. Additive and
# isolated from the dashboard's own holder/routes above.
# --------------------------------------------------------------------------- #
class HuntRequest(BaseModel):
    icp_text: Optional[str] = None
    preset: Optional[str] = None
    companies: Optional[List[str]] = None
    signal_types: Optional[List[str]] = None


class HuntHolder:
    """Mutable box around the single 'current hunt' -- its pipeline, resolved
    ICP dict, and generation metadata -- plus a draft cache that is wiped
    every time a new hunt runs (accounts/ids are only meaningful within the
    hunt that produced them, so nothing should leak across hunts)."""

    def __init__(self) -> None:
        self._pipeline: Optional[Pipeline] = None
        self._icp: Optional[dict] = None
        self._meta: Dict[str, Any] = {}
        self._draft_cache: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._draft_cache_lock = threading.Lock()

    def set(self, pipeline: Pipeline, icp: dict, meta: Dict[str, Any]) -> None:
        self._pipeline = pipeline
        self._icp = icp
        self._meta = meta
        with self._draft_cache_lock:
            self._draft_cache = {}

    def get(self) -> Tuple[Optional[Pipeline], Optional[dict], Dict[str, Any]]:
        return self._pipeline, self._icp, self._meta

    def get_cached_draft(self, account_id: str) -> Optional[Dict[str, Any]]:
        with self._draft_cache_lock:
            return self._draft_cache.get(account_id)

    def cache_draft(self, account_id: str, payload: Dict[str, Any]) -> None:
        with self._draft_cache_lock:
            self._draft_cache[account_id] = payload

    @property
    def lock(self) -> threading.Lock:
        return self._lock


def _resolve_hunt_inputs(
    body: HuntRequest,
) -> Tuple[dict, Dict[str, Account], List[Startup], List[Signal], Dict[str, Any]]:
    """Turn a hunt request into (icp, accounts, startups, signals, meta).

    The bare "cvc" preset with no overrides needs zero Groq calls -- it's the
    instant, always-reliable default the app lands on already hunted. Any
    customization (typed ICP, a non-cvc preset, pasted companies, or signal
    toggles) routes through generate.build_market, which has its own
    validated-fallback safety net.
    """
    preset_id = body.preset if body.preset in PRESETS else None
    companies = [c.strip() for c in (body.companies or []) if c.strip()] or None
    signal_types = [t for t in (body.signal_types or []) if t in generate.CANONICAL_SIGNAL_TYPES] or None
    icp_text = (body.icp_text or "").strip() or None

    use_static = preset_id == "cvc" and not icp_text and not companies and not signal_types
    if use_static:
        icp = dict(load_icp(path=ICP_FILES["cvc"]), icp_source="static")
        meta = {"icp_source": "static", "universe_source": "static", "signals_source": "static", "news_used": []}
        return icp, load_accounts(), load_startups(), load_signals(), meta

    if icp_text:
        icp = generate.parse_icp(icp_text)
    elif preset_id and preset_id != "cvc":
        icp = generate.parse_icp(get_preset(preset_id)["icp_text"])
    elif preset_id == "cvc":
        icp = dict(load_icp(path=ICP_FILES["cvc"]), icp_source="static")
    else:
        icp = generate.parse_icp("")

    market = generate.build_market(icp, seed_companies=companies, allowed_types=signal_types)
    meta = {
        "icp_source": icp.get("icp_source", "llm"),
        "universe_source": market["universe_source"],
        "signals_source": market["signals_source"],
        "news_used": market.get("news_used", []),
    }
    return icp, market["accounts"], market["startups"], market["signals"], meta


def _run_hunt(
    icp: dict, accounts: Dict[str, Account], startups: List[Startup], signals: List[Signal], use_llm_scoring: bool
) -> Tuple[Store, Pipeline]:
    """Assemble a fresh isolated Store+Pipeline for one hunt and replay its
    signals through it. The static "cvc" default skips the batched LLM-fit
    call (use_llm_scoring=False) so the landing view stays Groq-call-free and
    instant; every other hunt gets the LLM-reasoned fit + rationale lens."""
    pipeline = _build_hunt_pipeline(icp, accounts, startups, signals, use_llm_scoring)
    for sig in signals:
        pipeline.run(sig)
    return pipeline.store, pipeline


def _build_hunt_pipeline(
    icp: dict, accounts: Dict[str, Account], startups: List[Startup], signals: List[Signal], use_llm_scoring: bool
) -> Pipeline:
    """Assemble (but do not run) a fresh isolated Pipeline for one hunt --
    shared by the non-streamed and streamed /api/hunt paths."""
    store = Store(":memory:")
    enricher = MockEnricher(accounts=accounts, startups=startups)

    if use_llm_scoring:
        signals_by_account: Dict[str, List[Signal]] = defaultdict(list)
        for sig in signals:
            signals_by_account[sig.account_id].append(sig)
        fit_map = llm_fit_batch(accounts, signals_by_account, icp)

        def scorer(account, sigs, icp_):
            fit, rationale, fit_source = fit_map[account.id]
            return blend_lead(account, sigs, icp_, fit, rationale, fit_source)
    else:

        def scorer(account, sigs, icp_):
            return score_lead_with_rationale(account, sigs, icp_, use_llm=False)

    return Pipeline(
        store=store,
        enricher=enricher,
        personalizer=MockPersonalizer(),
        dispatcher=LogOnlyDispatcher(store),
        icp=icp,
        score_fn=scorer,
    )


def _hunt_payload(pipeline: Pipeline, icp: dict, meta: Dict[str, Any]) -> Dict[str, Any]:
    accounts = pipeline.enricher.accounts
    leads = []
    for lead in pipeline.store.all_leads():
        acc = accounts.get(lead["account_id"])
        leads.append(
            {
                **lead,
                "account_name": acc.name if acc else lead["account_id"],
                "sector": acc.sector if acc else "",
            }
        )
    return {
        "icp": {
            "market": icp.get("market"),
            "product": icp.get("product"),
            "description": icp.get("description"),
            "target_sectors": icp.get("target_sectors"),
        },
        "traces": pipeline.store.all_traces(),
        "leads": leads,
        "metrics": metrics.compute(pipeline.store),
        "meta": meta,
    }


def _generate_hunt_draft(account_id: str, holder: HuntHolder) -> Dict[str, Any]:
    """Live-Groq draft-expand for the CURRENT hunt's universe (not the static
    dashboard one) -- same timeout+fallback+gate core, cached per hunt."""
    pipeline, icp, meta = holder.get()
    if pipeline is None:
        raise HTTPException(status_code=409, detail="no hunt has run yet")

    cached = holder.get_cached_draft(account_id)
    if cached is not None:
        return cached

    try:
        account = pipeline.enricher.enrich(account_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"unknown account: {account_id}")
    signals = pipeline.store.signals_for_account(account_id)

    # Seller-aware drafting only for user-driven hunts; the static CVC preset
    # keeps its original (and correct-for-CVC) landscape framing.
    seller_icp = icp if icp and meta.get("icp_source") != "static" else None
    payload = _personalize_and_gate(account, signals, seller_icp)
    holder.cache_draft(account_id, payload)
    return payload


def prewarm_hunt_top_leads(holder: HuntHolder, n: int = 2) -> None:
    """Background, non-blocking: pre-generate live-Groq drafts for the top N
    leads of the CURRENT hunt so the first draft-expand click is instant."""

    def _run() -> None:
        pipeline, _, _ = holder.get()
        if pipeline is None:
            return
        top = metrics.compute(pipeline.store)["leads"][:n]
        for lead in top:
            try:
                _generate_hunt_draft(lead["account_id"], holder)
            except Exception:
                pass  # best-effort -- the on-demand path still has its own fallback

    threading.Thread(target=_run, daemon=True, name="hunt-prewarm").start()


def _stream_hunt_events(
    icp: dict,
    accounts: Dict[str, Account],
    startups: List[Startup],
    signals: List[Signal],
    use_llm_scoring: bool,
    meta: Dict[str, Any],
    holder: HuntHolder,
) -> Iterator[str]:
    """Newline-delimited JSON events for the live hunt visualization.

    Yields one `{"type": "trace", "trace": ...}` per signal as the pipeline
    actually processes it (real progress, not a client-side stagger fake),
    then a final `{"type": "done", "payload": ...}` with the full board. Runs
    the exact same Pipeline/scoring as the non-streamed path -- this is a
    presentation-layer difference only.
    """
    pipeline = _build_hunt_pipeline(icp, accounts, startups, signals, use_llm_scoring)
    for sig in signals:
        trace = pipeline.run(sig)
        yield json.dumps({"type": "trace", "trace": trace}) + "\n"

    with holder.lock:
        holder.set(pipeline, icp, meta)
    prewarm_hunt_top_leads(holder)
    yield json.dumps({"type": "done", "payload": _hunt_payload(pipeline, icp, meta)}) + "\n"


def mount_hunt_api(app: FastAPI, holder: HuntHolder) -> None:
    @app.get("/api/hunt/options")
    def hunt_options() -> dict:
        return {
            "presets": list_presets(),
            "signal_types": [
                {"id": t, "label": generate.SIGNAL_TYPE_LABELS[t]} for t in generate.CANONICAL_SIGNAL_TYPES
            ],
        }

    @app.post("/api/hunt")
    def run_hunt(body: HuntRequest) -> dict:
        icp, accounts, startups, signals, meta = _resolve_hunt_inputs(body)
        use_llm_scoring = meta["universe_source"] != "static"
        with holder.lock:
            store, pipeline = _run_hunt(icp, accounts, startups, signals, use_llm_scoring)
            holder.set(pipeline, icp, meta)
        prewarm_hunt_top_leads(holder)
        return _hunt_payload(pipeline, icp, meta)

    @app.post("/api/hunt/stream")
    def run_hunt_stream(body: HuntRequest) -> StreamingResponse:
        icp, accounts, startups, signals, meta = _resolve_hunt_inputs(body)
        use_llm_scoring = meta["universe_source"] != "static"
        return StreamingResponse(
            _stream_hunt_events(icp, accounts, startups, signals, use_llm_scoring, meta, holder),
            media_type="application/x-ndjson",
        )

    @app.get("/api/hunt/draft/{account_id}")
    def get_hunt_draft(account_id: str) -> dict:
        return _generate_hunt_draft(account_id, holder)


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
