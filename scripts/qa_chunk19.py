"""QA gate for Chunk 19: optional real news adapter -- real when possible,
silent and non-load-bearing when not, and never used for generated (non-seed)
companies."""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import generate
from signals.news import fetch_real_signals


def main() -> int:
    # 1) Direct adapter: a real, well-known company should resolve; a
    #    nonsense name should not -- and neither should ever raise.
    t0 = time.time()
    results = fetch_real_signals({"apple": "Apple Inc", "nonexistent": "Zzqxvthisisnotarealcompany123"})
    elapsed = time.time() - t0
    print(f"fetch_real_signals: {elapsed:.2f}s, resolved {list(results.keys())}")
    assert elapsed < 10, "must stay snappy even with a miss in the batch"
    assert "nonexistent" not in results
    if "apple" in results:
        sig = results["apple"]
        assert sig.source == "live:news"
        assert sig.raw.get("headline")
        print(f"  apple -> {sig.raw['headline']!r}")
    else:
        print("  (network unavailable in this environment -- adapter degraded silently, as designed)")

    # 2) build_market: seed companies get a chance at a real signal; generated
    #    (non-seed) accounts never do, and a total network failure must not
    #    break the hunt.
    icp = generate.parse_icp("We sell embedded payments infrastructure to banks and fintechs.")
    market = generate.build_market(icp, seed_companies=["Apple Inc", "Totally Fake Company Ltd 99"])
    assert isinstance(market["news_used"], list)
    for acc_id in market["news_used"]:
        assert acc_id in market["accounts"], "news_used must only reference real hunt accounts"
    print(f"build_market news_used: {market['news_used']}")

    no_seed_market = generate.build_market(icp, seed_companies=None)
    assert no_seed_market["news_used"] == [], "generated (non-seed) accounts must never get a news lookup"

    print("\nCHUNK 19 QA: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
