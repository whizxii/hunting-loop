"""GroqPersonalizer -- zero-install "real LLM" path via the Groq free-tier API.

Activated when PERSONALIZER_PROVIDER=groq and GROQ_API_KEY is set. Needs no local
model download, so it's the easiest way to show genuine (non-template) generation
in the recording. The model id is read from config.GROQ_MODEL (env-pinned) so a
deprecated model name never gets baked into the code.

# PRODUCTION: swap in a provider-agnostic LLM gateway with retries, structured
# output, and cost controls behind this same Personalizer interface.
"""

from __future__ import annotations

from typing import List, Optional

import config
from models import Account, Draft, Signal
from personalize.base import Personalizer, parse_llm_output
from personalize.prompts import build_messages


class GroqPersonalizer(Personalizer):
    name = "groq"

    def __init__(self) -> None:
        if not config.GROQ_API_KEY:
            raise RuntimeError("GROQ_API_KEY is not set")
        # Imported lazily so the package installs/runs without the SDK present.
        from groq import Groq

        self._client = Groq(api_key=config.GROQ_API_KEY)
        self._model = config.GROQ_MODEL

    def generate(
        self, account: Account, signals: List[Signal], icp: Optional[dict] = None
    ) -> Draft:
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=build_messages(account, signals, icp),
            temperature=0.4,
            max_tokens=600,
        )
        text = resp.choices[0].message.content or ""
        draft = parse_llm_output(text, account)
        return draft.model_copy(update={"provider": self.name})
