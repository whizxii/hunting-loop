"""QA gate for Chunk 2: enrichment + scoring produce sane, deterministic leads."""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from enrich.mock import MockEnricher
from loaders import load_icp, load_signals
from score import score_lead


def main() -> int:
    icp = load_icp()
    enricher = MockEnricher()
    signals = load_signals()

    # Group signals by account (what the pipeline will do per account).
    by_account = defaultdict(list)
    for s in signals:
        by_account[s.account_id].append(s)

    print(f"{'account':<20}{'fit':>6}{'density':>9}{'score':>7}  tier  startups")
    print("-" * 60)
    tiers = defaultdict(int)
    for account_id, sigs in by_account.items():
        account = enricher.enrich(account_id)
        lead = score_lead(account, sigs, icp)
        tiers[lead.tier] += 1
        assert 0 <= lead.score <= 100, "score out of range"
        assert lead.tier in {"A", "B", "C"}
        assert account.relevant_startups, f"no startups for {account_id}"
        # Emails should have been guessed where blank.
        assert all("@" in c.email for c in account.contacts), "email guess failed"
        print(
            f"{account.name:<20}{lead.fit:>6}{lead.density:>9}{lead.score:>7}"
            f"   {lead.tier}    {len(account.relevant_startups)}"
        )

    # Determinism: enriching + scoring twice yields identical scores.
    a = score_lead(enricher.enrich("barclays-ventures"), by_account["barclays-ventures"], icp)
    b = score_lead(enricher.enrich("barclays-ventures"), by_account["barclays-ventures"], icp)
    assert a.score == b.score and a.density == b.density, "scoring not deterministic"

    print(f"\ntier spread: {dict(tiers)}")
    assert len(tiers) >= 2, "expected at least two tiers represented"
    print("CHUNK 2 QA: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
