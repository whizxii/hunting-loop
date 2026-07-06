"""Central configuration for the hunting-loop engine.

Every knob the engine needs lives here so no module hardcodes a path, threshold,
or provider name. Values are read from environment variables where it makes sense
(so the demo runs on defaults but can be re-pointed without code changes), and a
`.env` file is loaded automatically if present.

The single most important property of this file: changing ICP_PATH re-targets the
whole engine at a different market, and changing PERSONALIZER_PROVIDER swaps the
LLM backend -- all without touching any node's code.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

try:  # optional convenience: load .env if python-dotenv is installed
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - dotenv is optional at runtime
    pass


# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

# ICP_PATH is THE re-targeting knob. Point it at data/icp_alt.yaml (or any ICP
# file with the same schema) and the entire engine hunts a different market with
# zero code changes:  ICP_PATH=data/icp_alt.yaml python demo.py
ICP_PATH = Path(os.getenv("ICP_PATH", str(DATA_DIR / "icp.yaml")))

ACCOUNTS_PATH = DATA_DIR / "accounts.json"
STARTUPS_PATH = DATA_DIR / "startups.json"
SIGNALS_PATH = DATA_DIR / "sample_signals.json"

# SQLite lives beside the code; the demo recreates it on each run for determinism.
DB_PATH = Path(os.getenv("DB_PATH", str(BASE_DIR / "hunting_loop.db")))


# --------------------------------------------------------------------------- #
# Scoring
# --------------------------------------------------------------------------- #
# Weights blending ICP-fit vs signal-density into the final 0..100 lead score.
FIT_WEIGHT = float(os.getenv("FIT_WEIGHT", "0.6"))
DENSITY_WEIGHT = float(os.getenv("DENSITY_WEIGHT", "0.4"))

# Tier cut-offs on the 0..100 lead score.
TIER_A_MIN = int(os.getenv("TIER_A_MIN", "75"))
TIER_B_MIN = int(os.getenv("TIER_B_MIN", "50"))

# Recency is measured relative to REFERENCE_DATE (NOT datetime.now()) so the demo
# trace is byte-identical every run and signals never silently age out. Half-life
# in days controls how quickly an old signal's weight decays.
REFERENCE_DATE = os.getenv("REFERENCE_DATE", "2026-07-03")
RECENCY_HALFLIFE_DAYS = float(os.getenv("RECENCY_HALFLIFE_DAYS", "30"))


# --------------------------------------------------------------------------- #
# Confidence gate
# --------------------------------------------------------------------------- #
# Drafts scoring >= GATE_THRESHOLD are dispatched; the rest route to review_queue.
GATE_THRESHOLD = float(os.getenv("GATE_THRESHOLD", "0.7"))


# --------------------------------------------------------------------------- #
# Personalization provider
# --------------------------------------------------------------------------- #
# "mock" (default, deterministic, zero-setup), "groq" (free-tier API, needs a
# key), or "ollama" (local model). The demo uses mock so it always runs.
PERSONALIZER_PROVIDER = os.getenv("PERSONALIZER_PROVIDER", "mock").lower()

GROQ_API_KEY: Optional[str] = os.getenv("GROQ_API_KEY")
# Model name is env-pinned, never hardcoded -- providers deprecate model IDs, and
# a dead string baked into the adapter would silently break it in production.
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")


# --------------------------------------------------------------------------- #
# Dispatch
# --------------------------------------------------------------------------- #
# LogOnlyDispatcher is the default and never sends real email. The rate limit is
# a stub for the production seat-rotation layer.
MAX_DISPATCH_PER_DAY = int(os.getenv("MAX_DISPATCH_PER_DAY", "50"))

# Optional single test-send target for SMTPDispatcher (see dispatch/smtp.py).
SELF_EMAIL: Optional[str] = os.getenv("SELF_EMAIL")
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER: Optional[str] = os.getenv("SMTP_USER")
SMTP_PASSWORD: Optional[str] = os.getenv("SMTP_PASSWORD")


# --------------------------------------------------------------------------- #
# HTTP server
# --------------------------------------------------------------------------- #
# Hosts allowed to call the API cross-origin. Defaults cover local dev; the
# deployed frontend's origin is added via this env var, not a code change.
CORS_ORIGINS = [
    o for o in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if o.strip()
]

PORT = int(os.getenv("PORT", "8000"))


# --------------------------------------------------------------------------- #
# Signals (live poller layer)
# --------------------------------------------------------------------------- #
# RSS feeds the live poller reads in main.py. The demo does NOT use these -- it
# reads sample_signals.json so it needs no network.
RSS_FEEDS = [
    f for f in os.getenv("RSS_FEEDS", "").split(",") if f.strip()
]
POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "300"))
