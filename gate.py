"""Confidence gate -- the AI-engineering credibility centerpiece.

Before any draft is dispatched it must clear four checks against the *provided*
facts. The most important, `entities_real`, extracts every company named in the
landscape report and verifies it exists in the enriched startup set for that
account -- so an LLM that invents a plausible-sounding startup is caught and the
draft is routed to human review instead of sent.

The four checks combine into a 0..1 confidence. A draft passes only if confidence
clears config.GATE_THRESHOLD AND it names no hallucinated entity (a fabricated
company is disqualifying on its own).
"""

from __future__ import annotations

import re
from typing import List, Set

import config
from models import Account, Draft, GateResult

# Weights per check (sum to 1.0). entities_real carries the most weight because
# entity grounding is the failure mode that matters most for cold outreach.
_WEIGHTS = {
    "thesis_relevant": 0.3,
    "entities_real": 0.4,
    "specific": 0.2,
    "clean": 0.1,
}

_STOPWORDS = {
    "and", "for", "the", "with", "into", "across", "their", "your", "from",
    "that", "this", "platforms", "tech",
}

_PLACEHOLDER_MARKERS = [
    "{", "}", "TODO", "PLACEHOLDER", "lorem", "XXXX", "OPENER:", "REPORT:",
]


def _thesis_keywords(thesis: str) -> Set[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z\-]{3,}", thesis.lower())
    return {w for w in words if w not in _STOPWORDS}


def _named_entities(report: str) -> List[str]:
    """Extract the company named in each report bullet.

    A bullet looks like `- <Company> — <rationale>` (em dash) or `- <Company> - ...`.
    We take the text before the first dash separator as the entity.
    """
    entities: List[str] = []
    for line in report.splitlines():
        line = line.strip()
        if not line.startswith("- "):
            continue
        body = line[2:]
        for sep in ("—", " - ", " – "):  # em dash, hyphen, en dash
            if sep in body:
                body = body.split(sep)[0]
                break
        entity = body.strip().rstrip(".:")
        if entity:
            entities.append(entity)
    return entities


def evaluate(draft: Draft, account: Account) -> GateResult:
    """Score a draft's trustworthiness against the provided facts."""
    text = f"{draft.opener}\n{draft.landscape_report}"
    lower = text.lower()
    provided = {s.name for s in account.relevant_startups}
    reasons: List[str] = []

    # 1) thesis_relevant -----------------------------------------------------
    keywords = _thesis_keywords(account.thesis)
    thesis_relevant = any(k in lower for k in keywords) or account.sector.lower() in lower
    if not thesis_relevant:
        reasons.append("does not reference the account's thesis or sector")

    # 2) entities_real (hallucination catch) ---------------------------------
    named = _named_entities(draft.landscape_report)
    hallucinated = [e for e in named if e not in provided]
    entities_real = bool(named) and not hallucinated
    if not named:
        reasons.append("no startups named in the report")
    if hallucinated:
        reasons.append(f"names startups not in the provided set: {hallucinated}")

    # 3) specific ------------------------------------------------------------
    contact_names = [c.name for c in account.contacts]
    specific = account.name in text or any(n in text for n in contact_names)
    if not specific:
        reasons.append("not specific to this account (no account/contact reference)")

    # 4) clean ---------------------------------------------------------------
    has_placeholder = any(m.lower() in lower for m in _PLACEHOLDER_MARKERS)
    good_length = 20 <= len(draft.opener) <= 1500 and len(draft.landscape_report) >= 20
    clean = good_length and not has_placeholder
    if has_placeholder:
        reasons.append("contains leftover placeholder/marker text")
    if not good_length:
        reasons.append("opener/report length outside acceptable bounds")

    checks = {
        "thesis_relevant": thesis_relevant,
        "entities_real": entities_real,
        "specific": specific,
        "clean": clean,
    }
    confidence = round(sum(_WEIGHTS[k] for k, ok in checks.items() if ok), 4)

    # entities_real is a hard requirement: a fabricated company always routes.
    passed = confidence >= config.GATE_THRESHOLD and entities_real

    return GateResult(
        passed=passed, confidence=confidence, checks=checks, reasons=reasons
    )
