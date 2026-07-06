"""Prompt construction + shared facts helpers for personalization.

The prompt hard-constrains the model to use ONLY the facts we pass in (the
account thesis, the recent signals, and the specific startups the enricher
selected). That constraint is what makes the downstream confidence gate
meaningful: if the model invents a startup that isn't in the provided set, the
gate catches it. The mock personalizer reuses the same facts helpers so its
output and the LLM output are structurally identical.
"""

from __future__ import annotations

from typing import Dict, List, Optional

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

# Seller-aware variants -- used only when an ICP with seller context is passed
# (the user-driven hunt flow). The account is a BUYER the seller is reaching
# out to; the provided startups are market context, never the pitch. The
# original constants above are untouched so the CVC dashboard, demo.py, and
# the gate self-test stay byte-identical.
SELLER_OUTPUT_CONTRACT = (
    "Return your answer in EXACTLY this format, nothing else:\n"
    "OPENER:\n"
    "<line 1: reference the single most recent signal, concretely -- the reason to write NOW>\n"
    "<line 2: one insight connecting that signal to the buyer's pain, in plain words>\n"
    "<line 3: one direct, low-friction ask that ends with a question mark>\n"
    "REPORT:\n- <Startup Name> — <one line on why this company's activity is EVIDENCE the "
    "account's problem is urgent, tied to the account's own focus>\n"
    "(one bullet per startup, 3 to 5 bullets)"
)

SELLER_SYSTEM_INSTRUCTION = (
    "You write cold outreach FROM the seller described in SELLER CONTEXT TO the "
    "buyer account below. You are selling the seller's product -- NEVER recommend, "
    "pitch, or suggest evaluating the startups listed in PROVIDED STARTUPS; they are "
    "market context that proves the buyer's problem is real and urgent. "
    "Use ONLY the facts provided below. Do NOT invent companies, people, metrics, "
    "or events. Every company you name MUST be one of the startups listed in "
    "PROVIDED STARTUPS. The opener must earn a reply: signal, insight, then one "
    "clear ask. No filler like 'I hope this finds you well'."
)


def seller_block(icp: Dict) -> str:
    """The seller's own context -- what is being sold and to whom. Only the
    hunt flow has this (parse_icp extracts it); the CVC dashboard does not."""
    persona = icp.get("persona") or {}
    return (
        f"SELLER CONTEXT:\n"
        f"- PRODUCT: {icp.get('product', '')}\n"
        f"- VALUE PROP: {icp.get('value_prop', '')}\n"
        f"- BUYER PERSONA: {', '.join(persona.get('roles', []) or ['decision makers'])}\n"
        f"- BUYER PAIN: {persona.get('pain', '')}"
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


def build_messages(
    account: Account, signals: List[Signal], icp: Optional[Dict] = None
) -> List[Dict[str, str]]:
    """Chat-format messages for the Groq adapter. With an ICP (hunt flow) the
    seller-aware instruction/contract are used; without one (dashboard/demo)
    the original CVC-shaped prompt is byte-identical to before."""
    if icp and icp.get("value_prop"):
        system = SELLER_SYSTEM_INSTRUCTION
        user = f"{seller_block(icp)}\n\n{facts_block(account, signals)}\n\n{SELLER_OUTPUT_CONTRACT}"
    else:
        system = SYSTEM_INSTRUCTION
        user = f"{facts_block(account, signals)}\n\n{OUTPUT_CONTRACT}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def build_prompt(account: Account, signals: List[Signal], icp: Optional[Dict] = None) -> str:
    """Single-string prompt for the Ollama /api/generate adapter."""
    if icp and icp.get("value_prop"):
        return (
            f"{SELLER_SYSTEM_INSTRUCTION}\n\n{seller_block(icp)}\n\n"
            f"{facts_block(account, signals)}\n\n{SELLER_OUTPUT_CONTRACT}"
        )
    return (
        f"{SYSTEM_INSTRUCTION}\n\n{facts_block(account, signals)}\n\n{OUTPUT_CONTRACT}"
    )
