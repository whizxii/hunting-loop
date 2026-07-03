"""MockPersonalizer -- deterministic, template-based, zero-dependency default.

Runs with no LLM at all, so `python demo.py` always works. It uses the same facts
helpers as the LLM adapters, so the shape of its output (a 3-line opener + a 3-5
startup landscape report naming only provided startups) matches what Groq/Ollama
produce -- which means the confidence gate treats all providers identically.

# PRODUCTION: this template is the always-on fallback; set PERSONALIZER_PROVIDER
# to groq or ollama for genuinely generated copy.
"""

from __future__ import annotations

from typing import List

from models import Account, Draft, Signal
from personalize.base import Personalizer
from personalize.prompts import humanize_signal, most_recent

MAX_REPORT = 5


class MockPersonalizer(Personalizer):
    name = "mock"

    def generate(self, account: Account, signals: List[Signal]) -> Draft:
        contact = account.contacts[0] if account.contacts else None
        first_name = contact.name.split()[0] if contact else "there"
        trigger = humanize_signal(most_recent(signals)) if signals else "recent activity"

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
