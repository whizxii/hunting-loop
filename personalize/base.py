"""Personalizer interface + shared output parsing.

Every backend (mock template, Groq free-tier API, local Ollama) returns the same
Draft shape. LLM adapters emit the OPENER/REPORT contract from prompts.py; the
`parse_llm_output` helper here turns that text into a Draft and -- importantly --
records which of the *provided* startups were actually named, so the gate can
verify entity grounding.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional

from models import Account, Draft, Signal


class Personalizer(ABC):
    """Produce a personalized Draft from an enriched account + its signals.

    `icp` is optional seller context (product/value_prop/persona from the hunt
    flow's parsed ICP): with it, adapters frame the payload from the seller's
    point of view; without it (dashboard, demo.py, pipeline default) output is
    unchanged from the original CVC-shaped template."""

    name: str = "base"

    @abstractmethod
    def generate(
        self, account: Account, signals: List[Signal], icp: Optional[dict] = None
    ) -> Draft:
        raise NotImplementedError


def parse_llm_output(text: str, account: Account) -> Draft:
    """Parse the OPENER/REPORT contract into a Draft.

    `named_startups` is derived by scanning the text for provided startup names,
    NOT by trusting the model -- so a hallucinated name simply won't appear here
    as 'provided', and the gate's entities_real check will fail on the report.
    """
    opener, report = _split_sections(text)
    provided = {s.name for s in account.relevant_startups}
    named = [name for name in provided if name in report] or [
        name for name in provided if name in text
    ]
    contact = account.contacts[0] if account.contacts else None
    return Draft(
        account_id=account.id,
        contact=contact,
        opener=opener.strip(),
        landscape_report=report.strip(),
        named_startups=named,
        provider="llm",
    )


def _split_sections(text: str) -> tuple:
    """Split model text into (opener, report) on the OPENER:/REPORT: markers."""
    upper = text.upper()
    o_idx = upper.find("OPENER:")
    r_idx = upper.find("REPORT:")
    if o_idx == -1 or r_idx == -1 or r_idx < o_idx:
        # Fallback: treat first paragraph as opener, rest as report.
        parts = text.split("\n\n", 1)
        return (parts[0], parts[1] if len(parts) > 1 else "")
    opener = text[o_idx + len("OPENER:") : r_idx]
    report = text[r_idx + len("REPORT:") :]
    return (opener, report)
