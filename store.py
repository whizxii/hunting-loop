"""SQLite persistence for the hunting loop.

Every pipeline step is written here so the control-tower metrics are computed
from real stored rows, not from in-memory state. The schema is intentionally
small and denormalized -- this is an engine artifact, not an OLTP system.

`Store` owns one connection. Complex nested fields (signal lists, gate checks)
are stored as JSON text; callers get plain dicts back and rehydrate into models
where needed.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from models import Draft, GateResult, Lead, Signal

_SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    sector      TEXT,
    payload     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS signals (
    dedupe_key  TEXT PRIMARY KEY,
    account_id  TEXT NOT NULL,
    signal_type TEXT NOT NULL,
    source      TEXT,
    ts          TEXT NOT NULL,
    payload     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS leads (
    account_id  TEXT PRIMARY KEY,
    score       INTEGER NOT NULL,
    tier        TEXT NOT NULL,
    fit         REAL,
    density     REAL,
    payload     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS drafts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id  TEXT NOT NULL,
    provider    TEXT,
    opener      TEXT,
    report      TEXT,
    payload     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dispatch_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id  TEXT NOT NULL,
    contact     TEXT,
    confidence  REAL,
    decision    TEXT NOT NULL,
    opener      TEXT,
    report      TEXT,
    ts          TEXT
);

CREATE TABLE IF NOT EXISTS review_queue (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id  TEXT NOT NULL,
    confidence  REAL,
    reasons     TEXT,
    opener      TEXT,
    report      TEXT,
    ts          TEXT
);

CREATE TABLE IF NOT EXISTS trace_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id  TEXT NOT NULL,
    signal_type TEXT,
    ts          TEXT,
    payload     TEXT NOT NULL
);
"""


class Store:
    """Thin typed wrapper over a single SQLite connection."""

    def __init__(self, db_path: Path, fresh: bool = False) -> None:
        self.db_path = Path(db_path)
        if fresh and self.db_path.exists():
            self.db_path.unlink()
        # check_same_thread=False: FastAPI runs sync endpoints in a threadpool, so
        # the connection is used from worker threads. Fine at this (low-concurrency,
        # demo) scale; production would use a real pooled database.
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # --- accounts ---------------------------------------------------------- #
    def save_account(self, account: Any) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO accounts (id, name, sector, payload) VALUES (?,?,?,?)",
            (account.id, account.name, account.sector, account.model_dump_json()),
        )
        self.conn.commit()

    # --- signals ----------------------------------------------------------- #
    def signal_seen(self, dedupe_key: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM signals WHERE dedupe_key = ?", (dedupe_key,)
        ).fetchone()
        return row is not None

    def signals_for_account(self, account_id: str) -> List[Signal]:
        """All stored signals for an account (so density reflects the full set)."""
        rows = self.conn.execute(
            "SELECT payload FROM signals WHERE account_id = ? ORDER BY ts",
            (account_id,),
        ).fetchall()
        return [Signal.model_validate_json(r["payload"]) for r in rows]

    def save_signal(self, signal: Any) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO signals "
            "(dedupe_key, account_id, signal_type, source, ts, payload) "
            "VALUES (?,?,?,?,?,?)",
            (
                signal.dedupe_key(),
                signal.account_id,
                signal.signal_type,
                signal.source,
                signal.ts.isoformat(),
                signal.model_dump_json(),
            ),
        )
        self.conn.commit()

    # --- leads ------------------------------------------------------------- #
    def save_lead(self, lead: Lead) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO leads "
            "(account_id, score, tier, fit, density, payload) VALUES (?,?,?,?,?,?)",
            (
                lead.account_id,
                lead.score,
                lead.tier,
                lead.fit,
                lead.density,
                lead.model_dump_json(),
            ),
        )
        self.conn.commit()

    def all_leads(self) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT account_id, score, tier, fit, density FROM leads ORDER BY score DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    # --- drafts ------------------------------------------------------------ #
    def save_draft(self, draft: Draft) -> None:
        self.conn.execute(
            "INSERT INTO drafts (account_id, provider, opener, report, payload) "
            "VALUES (?,?,?,?,?)",
            (
                draft.account_id,
                draft.provider,
                draft.opener,
                draft.landscape_report,
                draft.model_dump_json(),
            ),
        )
        self.conn.commit()

    # --- dispatch / review ------------------------------------------------- #
    def log_dispatch(
        self, draft: Draft, gate: GateResult, ts: str
    ) -> None:
        contact = draft.contact.name if draft.contact else ""
        self.conn.execute(
            "INSERT INTO dispatch_log "
            "(account_id, contact, confidence, decision, opener, report, ts) "
            "VALUES (?,?,?,?,?,?,?)",
            (
                draft.account_id,
                contact,
                gate.confidence,
                "dispatched",
                draft.opener,
                draft.landscape_report,
                ts,
            ),
        )
        self.conn.commit()

    def queue_review(self, draft: Draft, gate: GateResult, ts: str) -> None:
        self.conn.execute(
            "INSERT INTO review_queue "
            "(account_id, confidence, reasons, opener, report, ts) "
            "VALUES (?,?,?,?,?,?)",
            (
                draft.account_id,
                gate.confidence,
                json.dumps(gate.reasons),
                draft.opener,
                draft.landscape_report,
                ts,
            ),
        )
        self.conn.commit()

    # --- trace log ----------------------------------------------------------- #
    def save_trace(self, trace: Dict[str, Any]) -> None:
        """Append pipeline.run()'s own return dict, verbatim, as the trace feed.

        This is the single source of truth for a replayable trace -- avoids
        fragile post-hoc joins across signals/leads/drafts/dispatch_log, whose
        keys aren't 1:1 (leads is upserted, so history there is lost).
        """
        self.conn.execute(
            "INSERT INTO trace_log (account_id, signal_type, ts, payload) VALUES (?,?,?,?)",
            (
                trace.get("account_id", ""),
                trace.get("signal_type", ""),
                trace.get("ts", ""),
                json.dumps(trace),
            ),
        )
        self.conn.commit()

    def all_traces(self) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT payload FROM trace_log ORDER BY id ASC"
        ).fetchall()
        return [json.loads(r["payload"]) for r in rows]

    # --- account-scoped draft lookups (dashboard draft-expand) -------------- #
    def latest_dispatch(self, account_id: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute(
            "SELECT account_id, contact, confidence, decision, opener, report, ts "
            "FROM dispatch_log WHERE account_id = ? ORDER BY id DESC LIMIT 1",
            (account_id,),
        ).fetchone()
        return dict(row) if row else None

    def latest_review(self, account_id: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute(
            "SELECT account_id, confidence, reasons, opener, report, ts "
            "FROM review_queue WHERE account_id = ? ORDER BY id DESC LIMIT 1",
            (account_id,),
        ).fetchone()
        return dict(row) if row else None

    # --- counts (used by metrics) ------------------------------------------ #
    def count(self, table: str) -> int:
        # table name is internal (never user input) -> safe to interpolate.
        row = self.conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()
        return int(row["c"])
