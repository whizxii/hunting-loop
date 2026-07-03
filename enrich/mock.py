"""MockEnricher -- the offline, always-works default used by the demo.

It reads the local accounts + startups datasets, guesses missing contact emails
from the company domain (first.last@domain), and attaches the startups most
relevant to each account's sector/thesis. Everything is deterministic so the demo
trace is identical every run.

# PRODUCTION: swap in ClayEnricher / ApolloEnricher behind this same Enricher
# interface -- verified emails, firmographics and tech-stack at scale.
"""

from __future__ import annotations

from typing import Dict, List

from enrich.base import Enricher
from loaders import load_accounts, load_startups
from models import Account, Contact, Startup

# How many relevant startups to attach per account (the landscape-report pool).
MAX_RELEVANT_STARTUPS = 5

# Sector affinity: an account in the key sector also relates to these startup
# sectors. Keeps "software" funds matched to the ai-infra/data-infra/devtools
# universe (and vice versa) without hardcoding per-account rules.
_SECTOR_AFFINITY: Dict[str, List[str]] = {
    "software": ["software", "ai-infra", "data-infra", "devtools", "saas"],
    "ai-infra": ["ai-infra", "software", "data-infra", "devtools"],
    "data-infra": ["data-infra", "ai-infra", "software"],
    "devtools": ["devtools", "software", "ai-infra"],
}


def _guess_email(name: str, domain: str) -> str:
    """Best-effort email-pattern guess: first.last@domain (mock of a real check).

    # PRODUCTION: verify against a real provider or MX/SMTP probe
    # (see enrich/free_partial.py for the free best-effort version).
    """
    if not domain:
        return ""
    parts = [p for p in name.lower().replace(".", "").split() if p]
    if len(parts) < 2:
        return f"{parts[0]}@{domain}" if parts else ""
    return f"{parts[0]}.{parts[-1]}@{domain}"


def _relevant_startups(account: Account, universe: List[Startup]) -> List[Startup]:
    """Pick up to MAX_RELEVANT_STARTUPS startups matching the account's thesis.

    Match rule (deterministic, in dataset order): a startup is relevant if its
    sector is in the account's affinity set, or any of its thesis tags appears in
    the account's thesis text.
    """
    wanted_sectors = _SECTOR_AFFINITY.get(account.sector, [account.sector])
    thesis_text = account.thesis.lower()

    picked: List[Startup] = []
    for startup in universe:
        sector_match = startup.sector in wanted_sectors
        tag_match = any(tag in thesis_text for tag in startup.thesis_tags)
        if sector_match or tag_match:
            picked.append(startup)
        if len(picked) >= MAX_RELEVANT_STARTUPS:
            break
    return picked


class MockEnricher(Enricher):
    """Offline enricher backed by the local datasets."""

    def __init__(self) -> None:
        self._accounts = load_accounts()
        self._startups = load_startups()

    def enrich(self, account_id: str) -> Account:
        if account_id not in self._accounts:
            raise KeyError(f"Unknown account: {account_id}")
        account = self._accounts[account_id]

        contacts = [
            Contact(
                name=c.name,
                role=c.role,
                email=c.email or _guess_email(c.name, account.domain),
                linkedin=c.linkedin,
            )
            for c in account.contacts
        ]
        startups = _relevant_startups(account, self._startups)
        return account.with_enrichment(contacts=contacts, relevant_startups=startups)
