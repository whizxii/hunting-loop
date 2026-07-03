"""FreePartialEnricher -- best-effort enrichment with only free tools.

This is the honest "what you CAN do for free" implementation: scrape the company
domain, guess the email pattern (first.last@domain), and verify the domain can
receive mail via an MX lookup. It is deliberately fragile and rate-limited -- it
is NOT the demo default and needs network access.

# PRODUCTION: swap in ClayEnricher / ApolloEnricher for verified emails,
# firmographics and tech-stack at scale. Startup discovery is likewise a paid
# data problem; here we still draw the relevant set from the local universe.
"""

from __future__ import annotations

from typing import List

from enrich.base import Enricher
from enrich.mock import _guess_email, _relevant_startups
from loaders import load_accounts, load_startups
from models import Account, Contact, Startup


class FreePartialEnricher(Enricher):
    def __init__(self, timeout: float = 5.0) -> None:
        self._accounts = load_accounts()
        self._startups = load_startups()
        self._timeout = timeout

    def enrich(self, account_id: str) -> Account:
        if account_id not in self._accounts:
            raise KeyError(f"Unknown account: {account_id}")
        account = self._accounts[account_id]
        domain = account.domain

        mx_ok = self._verify_mx(domain)
        _ = self._scrape_title(domain)  # best-effort; result not required downstream

        contacts: List[Contact] = []
        for c in account.contacts:
            email = c.email or _guess_email(c.name, domain)
            # Only surface a guessed email if the domain can actually receive mail.
            contacts.append(
                Contact(
                    name=c.name,
                    role=c.role,
                    email=email if (email and mx_ok) else "",
                    linkedin=c.linkedin,
                )
            )

        startups: List[Startup] = _relevant_startups(account, self._startups)
        return account.with_enrichment(contacts=contacts, relevant_startups=startups)

    def _verify_mx(self, domain: str) -> bool:
        if not domain:
            return False
        try:
            import dns.resolver

            answers = dns.resolver.resolve(domain, "MX")
            return len(answers) > 0
        except Exception:
            return False

    def _scrape_title(self, domain: str) -> str:
        if not domain:
            return ""
        try:
            import requests
            from bs4 import BeautifulSoup

            resp = requests.get(f"https://{domain}", timeout=self._timeout)
            soup = BeautifulSoup(resp.text, "html.parser")
            return soup.title.string.strip() if soup.title and soup.title.string else ""
        except Exception:
            return ""
