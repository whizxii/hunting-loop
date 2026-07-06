"""Lead scoring -- pure, deterministic, ICP-driven functions.

Two independent signals combine into a 0..100 lead score and an A/B/C tier:

  * icp_fit_score      -- how well the ACCOUNT matches the ICP (firmographics)
  * signal_density_score -- how much fresh, high-weight INTENT the account shows

Both read the ICP config, so changing the ICP re-ranks every account with no code
change. Recency is measured against config.REFERENCE_DATE (not "now") so results
are identical on every run.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from typing import Dict, List, Tuple

from pydantic import BaseModel, Field, ValidationError

import config
from models import Account, Lead, Signal

LLM_FIT_TIMEOUT_SECONDS = 12

# --- ICP-fit sub-weights (must sum to 1.0) --------------------------------- #
_SECTOR_W = 0.5
_SIZE_W = 0.25
_BUDGET_W = 0.25
# Partial credit when a dimension does not fully match the ICP.
_SIZE_PARTIAL = 0.4
_BUDGET_MISMATCH = 0.3

# Density saturates: past this summed weight the account is "maximally hot".
_DENSITY_SATURATION = 1.2


def _reference_date() -> date:
    return datetime.strptime(config.REFERENCE_DATE, "%Y-%m-%d").date()


def icp_fit_score(account: Account, icp: dict) -> float:
    """0..1 firmographic fit of the account against the ICP."""
    sector_fit = 1.0 if account.sector in icp["target_sectors"] else 0.0

    size_fit = 1.0 if account.size_band in icp["preferred_size_bands"] else _SIZE_PARTIAL

    prefers_autonomous = icp.get("budget_autonomous_preferred", True)
    budget_fit = 1.0 if account.budget_autonomous == prefers_autonomous else _BUDGET_MISMATCH

    return round(_SECTOR_W * sector_fit + _SIZE_W * size_fit + _BUDGET_W * budget_fit, 4)


def _recency_factor(ts: datetime, ref: date) -> float:
    """Exponential decay by config.RECENCY_HALFLIFE_DAYS; future signals -> 1.0."""
    age_days = max(0, (ref - ts.date()).days)
    return 0.5 ** (age_days / config.RECENCY_HALFLIFE_DAYS)


def signal_density_score(signals: List[Signal], icp: dict) -> float:
    """0..1 intent density: sum of (per-type weight x recency), saturating."""
    if not signals:
        return 0.0
    weights = icp["signal_weights"]
    default = icp.get("default_signal_weight", 0.4)
    ref = _reference_date()

    raw = 0.0
    for sig in signals:
        type_weight = weights.get(sig.signal_type, default)
        raw += type_weight * _recency_factor(sig.ts, ref)

    return round(min(1.0, raw / _DENSITY_SATURATION), 4)


def _tier(score: int) -> str:
    if score >= config.TIER_A_MIN:
        return "A"
    if score >= config.TIER_B_MIN:
        return "B"
    return "C"


def score_lead(account: Account, signals: List[Signal], icp: dict) -> Lead:
    """Blend fit + density into a Lead (0..100 score + tier). Pure function."""
    fit = icp_fit_score(account, icp)
    density = signal_density_score(signals, icp)
    score = round(100 * (config.FIT_WEIGHT * fit + config.DENSITY_WEIGHT * density))
    return Lead(
        account_id=account.id,
        score=score,
        tier=_tier(score),
        fit=fit,
        density=density,
        signals=list(signals),
    )


# --------------------------------------------------------------------------- #
# Intelligent scoring -- adds an LLM-reasoned fit lens + written rationale on
# top of the same deterministic backbone. Used only by the hunt flow
# (api.py's /api/hunt); score_lead()/pipeline.py above are untouched so the
# original demo stays byte-identical.
# --------------------------------------------------------------------------- #
def _formula_rationale(account: Account, icp: dict, fit: float) -> str:
    """A short, honest, deterministic rationale when the LLM lens isn't used."""
    sector_match = "in a target sector" if account.sector in icp.get("target_sectors", []) else "outside the target sectors"
    band_match = "a preferred size band" if account.size_band in icp.get("preferred_size_bands", []) else "an off-band size"
    return (
        f"{account.name} is {sector_match} ({account.sector}) and sits in {band_match} "
        f"({account.size_band}); firmographic fit scored {fit:.2f} against the ICP."
    )


class _LLMFit(BaseModel):
    fit: float = Field(ge=0.0, le=1.0)
    rationale: str


_FIT_SYSTEM = (
    "You score how well a target account fits a seller's Ideal Customer Profile "
    "(ICP) and explain why in one sentence. Respond with a single JSON object, "
    'no prose: {"fit": float 0.0-1.0, "rationale": str (one specific sentence, '
    "referencing the account's own sector/thesis/signals -- not generic filler)}."
)


def _call_fit_json(client, user: str) -> dict:
    resp = client.chat.completions.create(
        model=config.GROQ_MODEL,
        messages=[
            {"role": "system", "content": _FIT_SYSTEM},
            {"role": "user", "content": user},
        ],
        temperature=0.3,
        max_tokens=300,
        response_format={"type": "json_object"},
    )
    text = resp.choices[0].message.content or ""
    return json.loads(text)


def llm_fit(account: Account, signals: List[Signal], icp: dict) -> Tuple[float, str, str]:
    """LLM-reasoned ICP fit (0..1) + a one-sentence written rationale.

    Returns (fit, rationale, fit_source) where fit_source is "llm" on success
    or "formula" if Groq is unavailable/times out/returns invalid JSON -- the
    pure icp_fit_score formula is the fallback, never a broken/blank score.
    """
    formula_fit = icp_fit_score(account, icp)
    if not config.GROQ_API_KEY:
        return formula_fit, _formula_rationale(account, icp, formula_fit), "formula"

    try:
        from groq import Groq

        client = Groq(api_key=config.GROQ_API_KEY)
        signal_lines = "\n".join(
            f"- {s.signal_type} ({s.ts.date().isoformat()}): {s.raw.get('headline', s.raw.get('note', ''))}"
            for s in signals
        ) or "(none)"
        user = (
            f"ICP MARKET: {icp.get('market')}\n"
            f"ICP DESCRIPTION: {icp.get('description')}\n"
            f"ICP TARGET SECTORS: {icp.get('target_sectors')}\n"
            f"ICP PREFERRED SIZE BANDS: {icp.get('preferred_size_bands')}\n\n"
            f"ACCOUNT: {account.name}\n"
            f"SECTOR: {account.sector}\n"
            f"SIZE BAND: {account.size_band}\n"
            f"THESIS/FOCUS: {account.thesis}\n"
            f"RECENT SIGNALS:\n{signal_lines}"
        )

        def _do_call() -> dict:
            return _call_fit_json(client, user)

        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="groq-fit") as pool:
            raw = pool.submit(_do_call).result(timeout=LLM_FIT_TIMEOUT_SECONDS)
        parsed = _LLMFit.model_validate(raw)
        return round(parsed.fit, 4), parsed.rationale, "llm"
    except Exception:
        return formula_fit, _formula_rationale(account, icp, formula_fit), "formula"


def blend_lead(
    account: Account, signals: List[Signal], icp: dict, fit: float, rationale: str, fit_source: str
) -> Lead:
    """Blend a precomputed fit (+ rationale) with the deterministic density
    backbone into a Lead. Shared by score_lead_with_rationale() and the
    batched /api/hunt path so the score formula lives in exactly one place."""
    density = signal_density_score(signals, icp)
    score = round(100 * (config.FIT_WEIGHT * fit + config.DENSITY_WEIGHT * density))
    return Lead(
        account_id=account.id,
        score=score,
        tier=_tier(score),
        fit=fit,
        density=density,
        signals=list(signals),
        rationale=rationale,
        fit_source=fit_source,
    )


def score_lead_with_rationale(
    account: Account, signals: List[Signal], icp: dict, use_llm: bool = True
) -> Lead:
    """Like score_lead(), but the fit component can come from an LLM reasoning
    pass (with a written rationale) instead of the pure formula. The density
    backbone stays identical and deterministic either way; on any LLM failure
    this transparently drops to the same formula score_lead() would produce."""
    if use_llm:
        fit, rationale, fit_source = llm_fit(account, signals, icp)
    else:
        fit = icp_fit_score(account, icp)
        rationale = _formula_rationale(account, icp, fit)
        fit_source = "formula"
    return blend_lead(account, signals, icp, fit, rationale, fit_source)


# --------------------------------------------------------------------------- #
# Batched intelligent scoring -- ONE Groq call scores every account in a hunt
# at once (instead of one call per account), keeping the free tier happy and
# the hunt fast. This is what /api/hunt actually uses.
# --------------------------------------------------------------------------- #
LLM_FIT_BATCH_TIMEOUT_SECONDS = 20


class _LLMFitBatchItem(BaseModel):
    account_id: str
    fit: float = Field(ge=0.0, le=1.0)
    rationale: str


class _LLMFitBatch(BaseModel):
    fits: List[_LLMFitBatchItem] = Field(min_length=1)


_FIT_BATCH_SYSTEM = (
    "You score how well EACH target account fits a seller's Ideal Customer "
    "Profile (ICP) and explain why in one sentence per account. Respond with a "
    'single JSON object, no prose: {"fits": [{"account_id": str (must exactly '
    'match one of the provided ids), "fit": float 0.0-1.0, "rationale": str '
    "(one specific sentence referencing THAT account's own sector/thesis/"
    "signals -- not generic filler, and not identical across accounts)}]}. "
    "Score every account provided, in any order. "
    "CRITICAL -- scores must DISCRIMINATE: you are ranking these accounts "
    "against each other for a rep's limited attention, not grading them in "
    "isolation. Use the full range: the strongest 1-2 accounts should land "
    "0.80-0.95, solid-but-imperfect fits 0.50-0.75, and the weakest accounts "
    "0.15-0.45 -- a board where every account scores the same is useless. "
    "Judge against the ICP's preferred size bands and persona, not just sector. "
    "For weak fits the rationale must say what is MISSING or wrong (off-band "
    "size, tangential thesis, no buying authority), not soften it with praise. "
    "Vary the sentence structure across rationales; do not start every one "
    "with the account's name."
)


def _formula_fit_source(account: Account, icp: dict) -> Tuple[float, str, str]:
    fit = icp_fit_score(account, icp)
    return fit, _formula_rationale(account, icp, fit), "formula"


def llm_fit_batch(
    accounts: Dict[str, Account], signals_by_account: Dict[str, List[Signal]], icp: dict
) -> Dict[str, Tuple[float, str, str]]:
    """Score every account's ICP fit + rationale in ONE Groq call.

    Returns {account_id: (fit, rationale, fit_source)}. If Groq is unavailable,
    times out, or returns invalid JSON, every account falls back to the pure
    formula. If the response is only partially valid, any account missing from
    it still gets the formula fallback -- so a hunt board is never partially
    blank or stuck on a loading state.
    """
    fallback_all = {
        acc_id: _formula_fit_source(acc, icp) for acc_id, acc in accounts.items()
    }
    if not config.GROQ_API_KEY or not accounts:
        return fallback_all

    try:
        from groq import Groq

        client = Groq(api_key=config.GROQ_API_KEY)
        payload = []
        for acc_id, acc in accounts.items():
            sigs = signals_by_account.get(acc_id, [])
            sig_text = "; ".join(
                f"{s.signal_type}: {s.raw.get('headline', s.raw.get('note', ''))}" for s in sigs
            ) or "none"
            payload.append(
                {
                    "account_id": acc_id,
                    "name": acc.name,
                    "sector": acc.sector,
                    "size_band": acc.size_band,
                    "thesis": acc.thesis,
                    "signals": sig_text,
                }
            )
        persona = icp.get("persona") or {}
        user = (
            f"ICP MARKET: {icp.get('market')}\n"
            f"ICP DESCRIPTION: {icp.get('description')}\n"
            f"SELLER PRODUCT: {icp.get('product', '')}\n"
            f"BUYER PERSONA: {', '.join(persona.get('roles', []))} -- pain: {persona.get('pain', '')}\n"
            f"ICP TARGET SECTORS: {icp.get('target_sectors')}\n"
            f"ICP PREFERRED SIZE BANDS: {icp.get('preferred_size_bands')}\n\n"
            f"ACCOUNTS: {json.dumps(payload)}"
        )

        def _do_call() -> dict:
            resp = client.chat.completions.create(
                model=config.GROQ_MODEL,
                messages=[
                    {"role": "system", "content": _FIT_BATCH_SYSTEM},
                    {"role": "user", "content": user},
                ],
                temperature=0.3,
                max_tokens=2200,
                response_format={"type": "json_object"},
            )
            text = resp.choices[0].message.content or ""
            return json.loads(text)

        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="groq-fit-batch") as pool:
            raw = pool.submit(_do_call).result(timeout=LLM_FIT_BATCH_TIMEOUT_SECONDS)
        parsed = _LLMFitBatch.model_validate(raw)

        out = dict(fallback_all)
        for item in parsed.fits:
            if item.account_id in accounts:
                out[item.account_id] = (round(item.fit, 4), item.rationale, "llm")
        return out
    except Exception:
        return fallback_all
