"""OllamaPersonalizer -- local, free LLM path (off by default).

Activated when PERSONALIZER_PROVIDER=ollama and a local Ollama server is running
(e.g. `ollama pull llama3.2`). Uses the plain HTTP /api/generate endpoint so it
needs no extra SDK. Model + host come from config.

# PRODUCTION: keep as a low-cost local option; production traffic would route
# through the same interface to a managed endpoint.
"""

from __future__ import annotations

from typing import List, Optional

import config
from models import Account, Draft, Signal
from personalize.base import Personalizer, parse_llm_output
from personalize.prompts import build_prompt


class OllamaPersonalizer(Personalizer):
    name = "ollama"

    def __init__(self) -> None:
        self._host = config.OLLAMA_HOST.rstrip("/")
        self._model = config.OLLAMA_MODEL

    def generate(
        self, account: Account, signals: List[Signal], icp: Optional[dict] = None
    ) -> Draft:
        import requests  # lazy import; only needed on this path

        resp = requests.post(
            f"{self._host}/api/generate",
            json={
                "model": self._model,
                "prompt": build_prompt(account, signals, icp),
                "stream": False,
                "options": {"temperature": 0.4},
            },
            timeout=120,
        )
        resp.raise_for_status()
        text = resp.json().get("response", "")
        draft = parse_llm_output(text, account)
        return draft.model_copy(update={"provider": self.name})
