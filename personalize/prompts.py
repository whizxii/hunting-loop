"""Prompt construction + shared facts helpers for personalization.

The prompt hard-constrains the model to use ONLY the facts we pass in (the
account thesis, the recent signals, and the specific startups the enricher
selected). That constraint is what makes the downstream confidence gate
meaningful: if the model invents a startup that isn't in the provided set, the
gate catches it. The mock personalizer reuses the same facts helpers so its
output and the LLM output are structurally identical.
"""

from __future__ import annotations

from typing import Dict, List

from models import Account, Signal

# The model must return exactly these two labelled blocks so any adapter can
# parse the output the same way.
OUTPUT_CONTRACT = (
    "Return your answer in EXACTLY this format, nothing else:\n"
    "OPENER:\n<three short lines, personalized>\n"
    "REPORT:\n- <Startup Name> — <one-line rationale tied to their thesis>\n"
    "(one bullet per startup, 3 to 5 bullets)"
)

SYSTEM_INSTRUCTION = (
    "You are a GTM research analyst writing precise, non-generic outreach. "
    "Use ONLY the facts provided below. Do NOT invent companies, people, metrics, "
    "or events. Every startup you name MUST be one of the startups listed in "
    "PROVIDED STARTUPS. Keep it concrete and specific to this account."
)


def humanize_signal(signal: Signal) -> str:
    """Turn a signal into a short human phrase for the opener."""
    raw = signal.raw or {}
    if "headline" in raw:
        return str(raw["headline"])
    if "asset" in raw:
        return f"downloaded '{raw['asset']}'"
    if "note" in raw:
        return str(raw["note"])
    return signal.signal_type.replace("_", " ")


def most_recent(signals: List[Signal]) -> Signal:
    return sorted(signals, key=lambda s: s.ts, reverse=True)[0]


def facts_block(account: Account, signals: List[Signal]) -> str:
    """The single source of truth handed to the model (or the mock template)."""
    startup_lines = "\n".join(
        f"- {s.name} ({s.sector}; {', '.join(s.thesis_tags)}): {s.one_liner}"
        for s in account.relevant_startups
    )
    signal_lines = "\n".join(
        f"- [{s.ts.date().isoformat()}] {s.signal_type}: {humanize_signal(s)}"
        for s in sorted(signals, key=lambda s: s.ts, reverse=True)
    )
    contact = account.contacts[0] if account.contacts else None
    contact_line = f"{contact.name} ({contact.role})" if contact else "the ventures team"

    return (
        f"ACCOUNT: {account.name} (parent: {account.parent})\n"
        f"CONTACT: {contact_line}\n"
        f"SECTOR: {account.sector}\n"
        f"THESIS: {account.thesis}\n"
        f"RECENT SIGNALS:\n{signal_lines}\n"
        f"PROVIDED STARTUPS (name only these):\n{startup_lines}"
    )


def build_messages(account: Account, signals: List[Signal]) -> List[Dict[str, str]]:
    """Chat-format messages for the Groq adapter."""
    return [
        {"role": "system", "content": SYSTEM_INSTRUCTION},
        {
            "role": "user",
            "content": f"{facts_block(account, signals)}\n\n{OUTPUT_CONTRACT}",
        },
    ]


def build_prompt(account: Account, signals: List[Signal]) -> str:
    """Single-string prompt for the Ollama /api/generate adapter."""
    return (
        f"{SYSTEM_INSTRUCTION}\n\n{facts_block(account, signals)}\n\n{OUTPUT_CONTRACT}"
    )
