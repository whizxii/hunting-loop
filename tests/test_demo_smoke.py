"""Smoke test: the demo runs end-to-end and produces real, non-empty output.

This guards the single most important requirement -- `python demo.py` works with
zero setup -- by driving the same pipeline the demo uses and asserting on the
persisted results and the rendered summary.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
import metrics
from dispatch.log_only import LogOnlyDispatcher
from enrich.mock import MockEnricher
from loaders import load_icp, load_signals
from personalize.mock import MockPersonalizer
from pipeline import Pipeline
from store import Store


def _run(tmp_path):
    store = Store(tmp_path / "smoke.db", fresh=True)
    pipe = Pipeline(
        store=store,
        enricher=MockEnricher(),
        personalizer=MockPersonalizer(),
        dispatcher=LogOnlyDispatcher(store),
        icp=load_icp(),
    )
    signals = load_signals()
    traces = [pipe.run(s) for s in signals]
    return store, signals, traces


def test_every_signal_is_processed(tmp_path):
    _, signals, traces = _run(tmp_path)
    assert len(traces) == len(signals)
    assert all(t["status"] == "processed" for t in traces)
    assert all(0 <= t["score"] <= 100 for t in traces)


def test_metrics_are_populated(tmp_path):
    store, signals, _ = _run(tmp_path)
    m = metrics.compute(store)
    assert m["signals_processed"] == len(signals)
    assert m["drafts"] == len(signals)
    assert m["unique_accounts"] == len({s.account_id for s in signals})
    rendered = metrics.render(store, color=False)
    assert "CONTROL TOWER" in rendered
    assert "barclays-ventures" in rendered


def test_demo_main_returns_zero(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "demo_main.db")
    import demo
    assert demo.main() == 0
    out = capsys.readouterr().out
    assert "CVC HUNTING LOOP" in out
    assert "GATE SELF-TEST" in out
    assert "FinScale AI" in out  # the hallucination the gate catches
