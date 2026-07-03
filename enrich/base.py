"""Enricher interface.

Enrichment is the one part of the loop that genuinely cannot be built for free at
production scale -- verified emails, firmographics and tech-stack data need a paid
provider (Clay / Apollo / ZoomInfo). So enrichment sits behind this interface with
a free/mock default, and production swaps in a paid implementation without any
other node changing.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from models import Account


class Enricher(ABC):
    """Takes an account id and returns a fully-populated Account.

    "Populated" means: contacts attached (with best-known emails) and the 3-5
    startups from the universe most relevant to the account's thesis -- the
    material the personalizer needs and the gate later verifies.
    """

    @abstractmethod
    def enrich(self, account_id: str) -> Account:
        """Return an enriched Account, or raise KeyError if unknown."""
        raise NotImplementedError
