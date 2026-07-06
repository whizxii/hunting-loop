"""Typed domain models for the hunting loop.

These are pydantic v2 models on purpose: signals, accounts and startups enter the
engine from JSON/webhooks (an untrusted system boundary), so we validate and
fail fast there rather than letting a malformed record propagate through the
pipeline. Everything downstream can then trust the shapes.

All models are frozen (immutable). Nodes never mutate an input in place; they
return a new object -- e.g. Account.with_enrichment(...) returns a copy.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class _Frozen(BaseModel):
    """Base for immutable models with light, strict-ish validation."""

    model_config = ConfigDict(frozen=True, extra="ignore")


class Contact(_Frozen):
    """A person at a target account. Email may be blank or a guessed pattern."""

    name: str
    role: str
    email: str = ""
    linkedin: str = ""


class Startup(_Frozen):
    """A company in the mock startup universe.

    The gate verifies that every startup a draft names exists in this set, so
    `name` doubles as the entity the personalizer is allowed to reference.
    """

    name: str
    sector: str
    thesis_tags: List[str] = Field(default_factory=list)
    one_liner: str = ""


class Account(_Frozen):
    """A target account (a CVC unit in the demo).

    `contacts` and `relevant_startups` are populated by the Enricher; a raw
    account loaded from accounts.json starts with contacts and no startups.
    """

    id: str
    name: str
    parent: str
    sector: str
    thesis: str
    size_band: str
    budget_autonomous: bool = False
    domain: str = ""
    contacts: List[Contact] = Field(default_factory=list)
    relevant_startups: List[Startup] = Field(default_factory=list)

    def with_enrichment(
        self,
        contacts: List[Contact],
        relevant_startups: List[Startup],
    ) -> "Account":
        """Return a NEW account with enrichment attached (never mutate self)."""
        return self.model_copy(
            update={"contacts": contacts, "relevant_startups": relevant_startups}
        )


class Signal(_Frozen):
    """An inbound buying/intent signal mapped to an account."""

    account_id: str
    signal_type: str
    source: str
    ts: datetime
    raw: Dict[str, Any] = Field(default_factory=dict)

    def dedupe_key(self) -> str:
        """Idempotency key: same account + type on the same calendar day == dup."""
        return f"{self.account_id}:{self.signal_type}:{self.ts.date().isoformat()}"


class Lead(_Frozen):
    """A scored account: fit + density blended into a 0..100 score and a tier."""

    account_id: str
    score: int
    tier: str
    fit: float
    density: float
    signals: List[Signal] = Field(default_factory=list)
    rationale: Optional[str] = None
    fit_source: str = "formula"  # "formula" | "llm" | "llm (fallback)"


class Draft(_Frozen):
    """A personalized outreach artifact produced by a Personalizer."""

    account_id: str
    contact: Optional[Contact]
    opener: str
    landscape_report: str
    named_startups: List[str] = Field(default_factory=list)
    provider: str = "mock"


class GateResult(_Frozen):
    """Output of the confidence gate: pass/fail plus the per-check breakdown."""

    passed: bool
    confidence: float
    checks: Dict[str, bool] = Field(default_factory=dict)
    reasons: List[str] = Field(default_factory=list)
