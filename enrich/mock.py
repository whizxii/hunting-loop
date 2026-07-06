"""MockEnricher -- the offline, always-works default used by the demo.

It reads the local accounts + startups datasets, guesses missing contact emails
from the company domain (first.last@domain), and attaches the startups most
relevant to each account's sector/thesis. Everything is deterministic so the demo
trace is identical every run.

# PRODUCTION: swap in ClayEnricher / ApolloEnricher behind this same Enricher
# interface -- verified emails, firmographics and tech-stack at scale.
"""

from __future__ import annotations

from typing import Dict, List, Optional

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
    """Offline enricher backed by a company universe.

    Defaults to the local curated datasets (accounts.json/startups.json) for
    backward compatibility with the demo/tests; the hunt flow instead injects
    a generated universe (generate.build_market) so the same enrichment logic
    (email guessing, sector/thesis matching) works for any user-typed ICP.
    """

    def __init__(
        self,
        accounts: Optional[Dict[str, Account]] = None,
        startups: Optional[List[Startup]] = None,
    ) -> None:
        self._accounts = accounts if accounts is not None else load_accounts()
        self._startups = startups if startups is not None else load_startups()

    @property
    def accounts(self) -> Dict[str, Account]:
        return self._accounts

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
