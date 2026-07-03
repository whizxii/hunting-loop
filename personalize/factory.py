"""Provider selection: pick a Personalizer from config, always with a safe default.

The demo path resolves to MockPersonalizer (no keys, no network). If the operator
sets PERSONALIZER_PROVIDER=groq (with a key) or =ollama (with a local server), the
matching adapter is used. Any failure to construct a real adapter falls back to the
mock so the loop never breaks mid-run.
"""

from __future__ import annotations

import config
from personalize.base import Personalizer
from personalize.mock import MockPersonalizer


def get_personalizer() -> Personalizer:
    provider = config.PERSONALIZER_PROVIDER

    if provider == "groq" and config.GROQ_API_KEY:
        try:
            from personalize.groq import GroqPersonalizer

            return GroqPersonalizer()
        except Exception as exc:  # pragma: no cover - depends on env
            print(f"[personalize] groq unavailable ({exc}); using mock")

    if provider == "ollama":
        try:
            from personalize.ollama import OllamaPersonalizer

            return OllamaPersonalizer()
        except Exception as exc:  # pragma: no cover - depends on env
            print(f"[personalize] ollama unavailable ({exc}); using mock")

    return MockPersonalizer()
