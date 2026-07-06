"""QA gate for Chunk 15: the generation engine (parse_icp/generate_universe/
generate_signals) produces valid, non-empty output for a typed ICP AND falls
back cleanly to the curated dataset when Groq is unavailable."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
import generate
from presets import PRESETS, list_presets


SAMPLE_ICP_TEXT = (
    "We sell a fleet-management SaaS platform to logistics companies running "
    "large delivery vehicle fleets. We target VPs of Operations and Fleet "
    "Directors at mid-size and enterprise logistics companies."
)


def _print_market(label: str, icp: dict, accounts, startups, signals) -> None:
    print(f"\n--- {label} ---")
    print(f"market: {icp['market']} (icp_source={icp.get('icp_source')})")
    print(f"accounts: {len(accounts)} | startups: {len(startups)} | signals: {len(signals)}")
    for acc in list(accounts.values())[:3]:
        print(f"  - {acc.name} ({acc.sector}, {acc.size_band})")


def main() -> int:
    # 1) Live path (uses Groq if a key is configured; still must succeed and
    #    validate even if it silently falls back).
    icp = generate.parse_icp(SAMPLE_ICP_TEXT)
    assert icp["target_sectors"], "icp must have target_sectors"
    assert icp["preferred_size_bands"], "icp must have preferred_size_bands"
    assert icp["persona"]["roles"], "icp must have persona roles"

    market = generate.build_market(icp)
    accounts, startups, signals = market["accounts"], market["startups"], market["signals"]
    assert len(accounts) >= 3, "expected at least a handful of generated accounts"
    assert len(startups) >= 3, "expected at least a handful of landscape startups"
    assert len(signals) >= 1, "expected at least one generated signal"
    for sig in signals:
        assert sig.account_id in accounts, f"signal references unknown account: {sig.account_id}"
    _print_market("typed ICP (live path)", icp, accounts, startups, signals)
    print(f"universe_source={market['universe_source']} signals_source={market['signals_source']}")

    # 2) Seed-companies path: user pastes real company names.
    seeds = ["Acme Logistics", "Northbound Freight", "Cargo Nexus"]
    seed_market = generate.build_market(icp, seed_companies=seeds)
    seed_accounts = seed_market["accounts"]
    assert len(seed_accounts) == len(seeds), "seed path must preserve exact company count"
    names = {a.name for a in seed_accounts.values()}
    assert names == set(seeds), f"seed path must use the exact names given, got {names}"
    _print_market("seed companies", icp, seed_accounts, seed_market["startups"], seed_market["signals"])

    # 3) Presets are all well-formed.
    labels = list_presets()
    assert {p["id"] for p in labels} == set(PRESETS.keys())
    print(f"\npresets: {[p['id'] for p in labels]}")

    # 4) Forced Groq-down fallback: must still produce a valid, non-empty market.
    real_key = config.GROQ_API_KEY
    config.GROQ_API_KEY = None
    try:
        fallback_icp = generate.parse_icp(SAMPLE_ICP_TEXT)
        assert fallback_icp["icp_source"] == "fallback"
        fb_market = generate.build_market(fallback_icp, seed_companies=None)
        assert fb_market["source"] == "fallback"
        assert len(fb_market["accounts"]) >= 3
        assert len(fb_market["startups"]) >= 3
        assert len(fb_market["signals"]) >= 1
        _print_market(
            "forced Groq-down fallback",
            fallback_icp,
            fb_market["accounts"],
            fb_market["startups"],
            fb_market["signals"],
        )

        fb_seed_market = generate.build_market(fallback_icp, seed_companies=seeds)
        assert fb_seed_market["source"] == "fallback"
        assert {a.name for a in fb_seed_market["accounts"].values()} == set(seeds)
        print("forced Groq-down + seed companies: PASS")
    finally:
        config.GROQ_API_KEY = real_key

    print("\nCHUNK 15 QA: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
