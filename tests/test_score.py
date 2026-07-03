"""Tests for the scorer -- pure functions, deterministic, ICP-driven."""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from enrich.mock import MockEnricher
from loaders import load_icp, load_signals
from score import icp_fit_score, score_lead, signal_density_score


def _setup():
    enricher = MockEnricher()
    icp = load_icp()
    by_account = defaultdict(list)
    for s in load_signals():
        by_account[s.account_id].append(s)
    return enricher, icp, by_account


def test_full_fit_account_scores_one():
    enricher, icp, _ = _setup()
    acc = enricher.enrich("barclays-ventures")  # BFSI, >$1B, autonomous
    assert icp_fit_score(acc, icp) == 1.0


def test_partial_fit_is_below_one():
    enricher, icp, _ = _setup()
    acc = enricher.enrich("mmc-ventures")  # off-band size + not autonomous
    fit = icp_fit_score(acc, icp)
    assert 0.0 < fit < 1.0


def test_density_in_unit_range_and_monotonic():
    enricher, icp, by_account = _setup()
    one = signal_density_score(by_account["qualcomm-ventures"], icp)  # 1 signal
    two = signal_density_score(by_account["barclays-ventures"], icp)  # 2 signals
    assert 0.0 <= one <= 1.0
    assert 0.0 <= two <= 1.0
    assert two > one  # more (fresh) signals -> higher density


def test_no_signals_is_zero_density():
    _, icp, _ = _setup()
    assert signal_density_score([], icp) == 0.0


def test_scoring_is_deterministic():
    enricher, icp, by_account = _setup()
    acc = enricher.enrich("citi-ventures")
    a = score_lead(acc, by_account["citi-ventures"], icp)
    b = score_lead(acc, by_account["citi-ventures"], icp)
    assert (a.score, a.tier, a.density) == (b.score, b.tier, b.density)


def test_tiers_span_the_sample():
    enricher, icp, by_account = _setup()
    tiers = set()
    for account_id, sigs in by_account.items():
        tiers.add(score_lead(enricher.enrich(account_id), sigs, icp).tier)
    assert {"A", "B", "C"}.issubset(tiers)


def test_alt_icp_reranks_same_accounts():
    """Swapping the ICP alone must change an account's score (ICP-agnostic proof)."""
    enricher, cvc_icp, by_account = _setup()
    alt_icp = load_icp(Path(__file__).resolve().parent.parent / "data" / "icp_alt.yaml")
    acc = enricher.enrich("barclays-ventures")
    cvc = score_lead(acc, by_account["barclays-ventures"], cvc_icp).score
    alt = score_lead(acc, by_account["barclays-ventures"], alt_icp).score
    assert cvc != alt  # BFSI fund scores differently under a dev-tools ICP
