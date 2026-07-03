"""Tests for the confidence gate -- the credibility centerpiece.

The essential guarantee: a well-grounded draft passes, and a draft naming a
startup that is NOT in the provided set is caught and routed to review.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import gate
from enrich.mock import MockEnricher
from loaders import load_signals
from models import Draft
from personalize.mock import MockPersonalizer


def _barclays():
    enricher = MockEnricher()
    account = enricher.enrich("barclays-ventures")
    by_account = defaultdict(list)
    for s in load_signals():
        by_account[s.account_id].append(s)
    return account, by_account["barclays-ventures"]


def test_good_draft_passes():
    account, signals = _barclays()
    draft = MockPersonalizer().generate(account, signals)
    result = gate.evaluate(draft, account)
    assert result.passed is True
    assert result.confidence >= 0.9
    assert all(result.checks.values())


def test_hallucinated_startup_is_caught():
    account, signals = _barclays()
    good = MockPersonalizer().generate(account, signals)
    # Inject a fabricated company that is NOT in the provided set.
    bad_report = good.landscape_report + "\n- FinScale AI — invented fintech that does not exist."
    bad = good.model_copy(
        update={
            "landscape_report": bad_report,
            "named_startups": good.named_startups + ["FinScale AI"],
        }
    )
    result = gate.evaluate(bad, account)
    assert result.passed is False
    assert result.checks["entities_real"] is False
    assert any("FinScale AI" in r for r in result.reasons)


def test_generic_draft_fails_specificity():
    account, _ = _barclays()
    generic = Draft(
        account_id=account.id,
        contact=None,
        opener="Hi there, we help companies grow. Let's chat sometime this week.",
        landscape_report="Strategic Landscape:\n- Some Company — does things.",
        named_startups=[],
        provider="mock",
    )
    result = gate.evaluate(generic, account)
    assert result.passed is False


def test_empty_report_routes_to_review():
    account, signals = _barclays()
    good = MockPersonalizer().generate(account, signals)
    empty = good.model_copy(update={"landscape_report": "", "named_startups": []})
    result = gate.evaluate(empty, account)
    assert result.passed is False
    assert result.checks["entities_real"] is False
