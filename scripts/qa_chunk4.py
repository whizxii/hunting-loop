"""QA gate for Chunk 4: gate passes a real draft, catches a hallucinated one."""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import gate
from enrich.mock import MockEnricher
from loaders import load_signals
from personalize.mock import MockPersonalizer


def main() -> int:
    enricher = MockEnricher()
    account = enricher.enrich("barclays-ventures")
    by_account = defaultdict(list)
    for s in load_signals():
        by_account[s.account_id].append(s)

    good = MockPersonalizer().generate(account, by_account["barclays-ventures"])
    r_good = gate.evaluate(good, account)
    print(f"REAL draft       -> passed={r_good.passed}  confidence={r_good.confidence}")
    print(f"  checks: {r_good.checks}")

    bad = good.model_copy(
        update={
            "landscape_report": good.landscape_report
            + "\n- FinScale AI — invented fintech that does not exist.",
        }
    )
    r_bad = gate.evaluate(bad, account)
    print(f"\nHALLUCINATED draft -> passed={r_bad.passed}  confidence={r_bad.confidence}")
    print(f"  checks: {r_bad.checks}")
    print(f"  reasons: {r_bad.reasons}")

    assert r_good.passed and not r_bad.passed
    print("\nCHUNK 4 QA: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
