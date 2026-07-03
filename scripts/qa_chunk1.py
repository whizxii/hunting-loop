"""QA gate for Chunk 1: data + models + store all wire up correctly."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from loaders import load_accounts, load_icp, load_signals, load_startups
from store import Store


def main() -> int:
    icp = load_icp()
    accounts = load_accounts()
    startups = load_startups()
    signals = load_signals()

    print(f"icp market        : {icp['market']}")
    print(f"accounts loaded   : {len(accounts)}")
    print(f"startups loaded   : {len(startups)}")
    print(f"signals loaded    : {len(signals)}")

    # Count assertions (~10 / ~30 / ~8).
    assert 8 <= len(accounts) <= 15, "expected ~10 accounts"
    assert 25 <= len(startups) <= 35, "expected ~30 startups"
    assert 6 <= len(signals) <= 12, "expected ~8 signals"

    # Referential integrity: every signal maps to a known account.
    orphans = [s.account_id for s in signals if s.account_id not in accounts]
    assert not orphans, f"signals reference unknown accounts: {orphans}"

    # Every startup must carry a sector tag (the gate relies on it).
    untagged = [s.name for s in startups if not s.sector]
    assert not untagged, f"startups missing sector: {untagged}"

    # Store round-trip on a throwaway DB.
    tmp_db = config.BASE_DIR / "_qa_chunk1.db"
    store = Store(tmp_db, fresh=True)
    first = next(iter(accounts.values()))
    store.save_account(first)
    store.save_signal(signals[0])
    assert store.count("accounts") == 1
    assert store.signal_seen(signals[0].dedupe_key()) is True
    store.close()
    tmp_db.unlink()

    print("\nCHUNK 1 QA: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
