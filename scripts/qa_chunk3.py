"""QA gate for Chunk 3: mock personalizer grounds output in provided facts."""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from enrich.mock import MockEnricher
from loaders import load_signals
from personalize.factory import get_personalizer


def main() -> int:
    enricher = MockEnricher()
    personalizer = get_personalizer()
    print(f"provider: {personalizer.name}")

    by_account = defaultdict(list)
    for s in load_signals():
        by_account[s.account_id].append(s)

    account = enricher.enrich("barclays-ventures")
    draft = personalizer.generate(account, by_account["barclays-ventures"])

    print("\n--- OPENER ---")
    print(draft.opener)
    print("\n--- REPORT ---")
    print(draft.landscape_report)
    print(f"\nnamed_startups: {draft.named_startups}")

    provided = {s.name for s in account.relevant_startups}
    # Every named startup must come from the provided set (no hallucination).
    assert set(draft.named_startups).issubset(provided), "named a non-provided startup"
    assert 3 <= len(draft.named_startups) <= 5, "expected 3-5 startups"
    # Opener must reference the account, not be generic.
    assert account.name in draft.opener, "opener not account-specific"
    # A key thesis token should appear in the opener.
    assert "embedded finance" in draft.opener.lower(), "opener ignores thesis"

    print("\nCHUNK 3 QA: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
