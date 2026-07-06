"""MockPersonalizer -- deterministic, template-based, zero-dependency default.

Runs with no LLM at all, so `python demo.py` always works. It uses the same facts
helpers as the LLM adapters, so the shape of its output (a 3-line opener + a 3-5
startup landscape report naming only provided startups) matches what Groq/Ollama
produce -- which means the confidence gate treats all providers identically.

# PRODUCTION: this template is the always-on fallback; set PERSONALIZER_PROVIDER
# to groq or ollama for genuinely generated copy.
"""

from __future__ import annotations

from typing import List, Optional

from models import Account, Draft, Signal
from personalize.base import Personalizer
from personalize.prompts import humanize_signal, most_recent

MAX_REPORT = 5


def _short_product(product: str) -> str:
    """A clean, sentence-embeddable product phrase. The LLM-parsed ICP already
    has a short product name, but the fallback ICP carries the user's raw text
    -- take the first clause, strip a leading 'we sell', and cap the length."""
    first = product.split(".")[0].split("\n")[0].strip()
    lowered = first.lower()
    for prefix in ("we sell ", "we offer ", "we provide ", "we build ", "selling "):
        if lowered.startswith(prefix):
            first = first[len(prefix):]
            break
    first = first.strip()
    # The template says "our {product}", so a leading article would double up
    # ("our an AI-powered..."); drop it.
    for article in ("a ", "an ", "the "):
        if first.lower().startswith(article):
            first = first[len(article):]
            break
    first = first.strip()
    if len(first) > 70:
        first = first[:70].rsplit(" ", 1)[0]
    return first or "our product"


class MockPersonalizer(Personalizer):
    name = "mock"

    def generate(
        self, account: Account, signals: List[Signal], icp: Optional[dict] = None
    ) -> Draft:
        contact = account.contacts[0] if account.contacts else None
        first_name = contact.name.split()[0] if contact else "there"
        trigger = humanize_signal(most_recent(signals)) if signals else "recent activity"

        if icp and icp.get("value_prop"):
            return self._seller_draft(account, contact, first_name, trigger, icp)

        opener = (
            f"Hi {first_name} — noticed {account.name}: \"{trigger}\".\n"
            f"Given your thesis on {account.thesis.rstrip('.').lower()}, "
            f"mapping the live startup landscape fast is exactly the edge that matters.\n"
            f"I put together a short landscape for that thesis — a few standouts below, "
            f"happy to share the full map."
        )

        startups = account.relevant_startups[:MAX_REPORT]
        report_lines = [
            f"- {s.name} — {s.one_liner} (fit: {', '.join(s.thesis_tags) or s.sector})"
            for s in startups
        ]
        report = (
            f"Strategic Landscape — {len(startups)} startups for {account.name}:\n"
            + "\n".join(report_lines)
        )

        return Draft(
            account_id=account.id,
            contact=contact,
            opener=opener,
            landscape_report=report,
            named_startups=[s.name for s in startups],
            provider=self.name,
        )

    def _seller_draft(self, account, contact, first_name: str, trigger: str, icp: dict) -> Draft:
        """Seller-framed fallback template for the hunt flow: the opener sells
        the SELLER's product (signal -> insight -> ask) and the report cites the
        provided startups as market evidence, never as recommendations. Same
        structural contract as the default template so the gate treats both
        identically."""
        product = _short_product(str(icp.get("product", "")))
        pain = str((icp.get("persona") or {}).get("pain", "")).rstrip(".")

        opener = (
            f"Hi {first_name} — saw this on {account.name}: \"{trigger}\".\n"
            f"Moments like that are usually when \"{pain.lower() or 'the manual way'}\" starts to hurt — "
            f"exactly the gap our {product} closes.\n"
            f"Worth 15 minutes this week to see if it maps to how {account.name} works in {account.sector}?"
        )

        startups = account.relevant_startups[:MAX_REPORT]
        report_lines = [
            f"- {s.name} — {s.one_liner} (movement like this in {account.sector} is why the timing matters)"
            for s in startups
        ]
        report = (
            f"Why now — {len(startups)} signals from {account.name}'s ecosystem:\n"
            + "\n".join(report_lines)
        )

        return Draft(
            account_id=account.id,
            contact=contact,
            opener=opener,
            landscape_report=report,
            named_startups=[s.name for s in startups],
            provider=self.name,
        )
