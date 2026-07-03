"""Dispatcher interface.

Sending real cold email at scale needs warmed inboxes, rotation and deliverability
infrastructure -- and carries legal/reputation risk -- so it cannot be built for
free or safely in a demo. Dispatch therefore sits behind this interface with a
log-only default. The pipeline calls dispatch() only for drafts that PASS the gate.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from models import Draft, GateResult


class Dispatcher(ABC):
    """Handle a gate-approved draft. Returns the final decision string."""

    @abstractmethod
    def dispatch(self, draft: Draft, gate_result: GateResult, ts: str) -> str:
        raise NotImplementedError
