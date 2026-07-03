"""Lead scoring -- pure, deterministic, ICP-driven functions.

Two independent signals combine into a 0..100 lead score and an A/B/C tier:

  * icp_fit_score      -- how well the ACCOUNT matches the ICP (firmographics)
  * signal_density_score -- how much fresh, high-weight INTENT the account shows

Both read the ICP config, so changing the ICP re-ranks every account with no code
change. Recency is measured against config.REFERENCE_DATE (not "now") so results
are identical on every run.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import List

import config
from models import Account, Lead, Signal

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
