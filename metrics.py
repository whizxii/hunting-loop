"""Control-tower metrics -- the summary a GTM operator would watch.

All figures are read back from the store (real rows), not accumulated in memory,
so the summary reflects exactly what the engine persisted.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict

from store import Store

_RESET = "\033[0m"
_BOLD = "\033[1m"
_DIM = "\033[2m"


def compute(store: Store) -> Dict[str, Any]:
    leads = store.all_leads()
    tier_counts = Counter(l["tier"] for l in leads)
    dispatched = store.count("dispatch_log")
    review = store.count("review_queue")
    decided = dispatched + review
    pass_rate = (dispatched / decided) if decided else 0.0

    return {
        "signals_processed": store.count("signals"),
        "unique_accounts": len(leads),
        "drafts": store.count("drafts"),
        "tier_counts": dict(tier_counts),
        "dispatched": dispatched,
        "review_queued": review,
        "gate_pass_rate": round(pass_rate, 3),
        "leads": leads,
    }


def render(store: Store, color: bool = True) -> str:
    """Return a formatted control-tower summary block."""
    m = compute(store)

    def c(text: str, code: str) -> str:
        return f"{code}{text}{_RESET}" if color else text

    lines = []
    lines.append(c("═" * 62, _DIM))
    lines.append(c("  CONTROL TOWER — hunting loop summary", _BOLD))
    lines.append(c("═" * 62, _DIM))
    lines.append(
        f"  signals processed : {m['signals_processed']:<6}"
        f"unique accounts : {m['unique_accounts']}"
    )
    lines.append(
        f"  drafts generated  : {m['drafts']:<6}"
        f"gate pass-rate  : {int(m['gate_pass_rate'] * 100)}%"
    )
    lines.append(
        f"  dispatched (log)  : {m['dispatched']:<6}"
        f"review-queued   : {m['review_queued']}"
    )

    tiers = m["tier_counts"]
    tier_str = "  ".join(f"{t}:{tiers.get(t, 0)}" for t in ("A", "B", "C"))
    lines.append(f"  tier distribution : {tier_str}")

    lines.append(c("  " + "─" * 60, _DIM))
    lines.append(f"  {'ACCOUNT':<26}{'SCORE':>6}  {'TIER':<5}{'FIT':>6}{'DENSITY':>9}")
    for l in m["leads"]:
        lines.append(
            f"  {l['account_id']:<26}{l['score']:>6}  {l['tier']:<5}"
            f"{l['fit']:>6}{l['density']:>9}"
        )
    lines.append(c("═" * 62, _DIM))
    return "\n".join(lines)
