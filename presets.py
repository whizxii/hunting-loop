"""Example ICPs a user can pick instead of typing their own.

`cvc` is special: it points at the original curated dataset (data/icp.yaml +
accounts.json + startups.json + sample_signals.json) and needs zero Groq calls,
so it's the instant, always-reliable default the app lands on already hunted.
The other presets are just canned example inputs to the SAME generative flow a
custom typed ICP goes through (generate.build_market) -- they exist to make the
tool feel alive immediately, not to be a special code path.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, TypedDict


class Preset(TypedDict):
    id: str
    label: str
    tagline: str
    mode: str  # "static" | "generated"
    icp_text: Optional[str]
    seed_companies: Optional[List[str]]


PRESETS: Dict[str, Preset] = {
    "cvc": {
        "id": "cvc",
        "label": "Corporate Venture Capital",
        "tagline": "CVC units sourcing startups against a parent-company thesis.",
        "mode": "static",
        "icp_text": None,
        "seed_companies": None,
    },
    "ai-devtools": {
        "id": "ai-devtools",
        "label": "AI Dev-Tools & Infra",
        "tagline": "An AI observability platform selling to engineering leaders.",
        "mode": "generated",
        "icp_text": (
            "We sell an AI observability and evaluation platform that helps "
            "engineering teams monitor, debug and improve LLM-powered products in "
            "production. We target VPs of Engineering, Heads of Platform and "
            "AI/ML leads at companies building AI features into their product."
        ),
        "seed_companies": None,
    },
    "b2b-fintech": {
        "id": "b2b-fintech",
        "label": "B2B Fintech Infrastructure",
        "tagline": "Embedded payments & compliance infra selling to banks and fintechs.",
        "mode": "generated",
        "icp_text": (
            "We sell embedded payments and regulatory-compliance infrastructure to "
            "banks, fintechs and BFSI innovation teams who need to launch new "
            "financial products faster without building the plumbing themselves."
        ),
        "seed_companies": None,
    },
}


def list_presets() -> List[Dict[str, Any]]:
    return [
        {"id": p["id"], "label": p["label"], "tagline": p["tagline"], "mode": p["mode"]}
        for p in PRESETS.values()
    ]


def get_preset(preset_id: str) -> Preset:
    if preset_id not in PRESETS:
        raise KeyError(f"unknown preset: {preset_id}")
    return PRESETS[preset_id]
