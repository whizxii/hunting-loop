"""Boundary loaders: read data files and validate into typed models.

This is the one place raw JSON/YAML crosses into the engine, so all validation
happens here and fails fast. Downstream nodes receive only well-formed models.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

import yaml

import config
from models import Account, Signal, Startup


def load_icp(path: Path = None) -> dict:
    """Load and lightly validate the ICP config that re-targets the engine."""
    icp_path = Path(path) if path else config.ICP_PATH
    if not icp_path.exists():
        raise FileNotFoundError(f"ICP file not found: {icp_path}")
    with open(icp_path, "r", encoding="utf-8") as fh:
        icp = yaml.safe_load(fh)

    required = ["target_sectors", "preferred_size_bands", "signal_weights"]
    missing = [k for k in required if k not in icp]
    if missing:
        raise ValueError(f"ICP {icp_path.name} missing required keys: {missing}")
    return icp


def load_accounts() -> Dict[str, Account]:
    """Return accounts keyed by id, validated against the Account model."""
    raw = json.loads(config.ACCOUNTS_PATH.read_text(encoding="utf-8"))
    accounts = [Account.model_validate(item) for item in raw]
    by_id: Dict[str, Account] = {}
    for acc in accounts:
        if acc.id in by_id:
            raise ValueError(f"Duplicate account id: {acc.id}")
        by_id[acc.id] = acc
    return by_id


def load_startups() -> List[Startup]:
    """Return the startup universe, validated against the Startup model."""
    raw = json.loads(config.STARTUPS_PATH.read_text(encoding="utf-8"))
    return [Startup.model_validate(item) for item in raw]


def load_signals() -> List[Signal]:
    """Return the sample signals, validated against the Signal model."""
    raw = json.loads(config.SIGNALS_PATH.read_text(encoding="utf-8"))
    return [Signal.model_validate(item) for item in raw]
