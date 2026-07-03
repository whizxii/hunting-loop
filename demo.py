"""demo.py -- the zero-setup, end-to-end run of the hunting loop.

    pip install -r requirements.txt && python demo.py

Loads sample signals, drives each through the full pipeline (enrich -> score ->
personalize -> gate -> dispatch/log), prints a clean per-signal trace and a
control-tower summary, then a gate self-test that visibly catches a hallucinated
draft. No API keys, no network, no paid services -- this terminal output IS the
artifact. Point ICP_PATH at data/icp_alt.yaml to watch the same engine re-target
a different market with zero code changes.
"""

from __future__ import annotations

import os
import sys
import warnings
from collections import defaultdict
from typing import Any, Dict

warnings.filterwarnings("ignore")  # keep the recorded output clean

import config
import metrics
from dispatch.log_only import LogOnlyDispatcher
from enrich.mock import MockEnricher
from gate import evaluate as gate_evaluate
from loaders import load_icp, load_signals
from personalize.factory import get_personalizer
from personalize.mock import MockPersonalizer
from pipeline import Pipeline
from store import Store

# --- tiny ANSI helpers (degrade gracefully when not a TTY / NO_COLOR set) --- #
_USE_COLOR = sys.stdout.isatty() and not os.getenv("NO_COLOR")
_C = {
    "reset": "\033[0m", "bold": "\033[1m", "dim": "\033[2m",
    "green": "\033[32m", "yellow": "\033[33m", "cyan": "\033[36m",
    "red": "\033[31m",
}
_TIER_COLOR = {"A": "green", "B": "yellow", "C": "red"}


def paint(text: str, *codes: str) -> str:
    if not _USE_COLOR:
        return text
    return "".join(_C[c] for c in codes) + text + _C["reset"]


def _banner(lines: list) -> None:
    inner = max(len(l) for l in lines) + 2
    print(paint("╔" + "═" * inner + "╗", "cyan"))
    for line in lines:
        print(paint("║ " + line.ljust(inner - 1) + "║", "cyan", "bold"))
    print(paint("╚" + "═" * inner + "╝", "cyan"))


def _header(icp: dict, provider: str, n_signals: int) -> None:
    _banner([
        "CVC HUNTING LOOP — code-native GTM engine",
        "signal → enrich → score → personalize → gate → dispatch/log",
    ])
    print(f"  ICP / market : {paint(icp['market'], 'bold')}")
    print(f"  ICP file     : {config.ICP_PATH.name}")
    print(f"  personalizer : {provider}   gate threshold: {config.GATE_THRESHOLD}")
    print(f"  signals      : {n_signals}\n")
    print(paint("  LIVE TRACE", "dim"))
    print(paint("  " + "─" * 60, "dim"))


def _trace_line(t: Dict[str, Any]) -> None:
    time = t["ts"][11:16]  # HH:MM from the ISO timestamp
    sig_type = t["signal_type"]

    if t["status"] == "duplicate":
        label = paint("DEDUPE", "dim")
        print(f"  {time}  {label} {sig_type:<15} · {t['account_id']:<20}"
              f" → already seen today, skipped")
        return

    tier_c = _TIER_COLOR.get(t["tier"], "reset")
    score_str = paint(str(t["score"]).rjust(3), tier_c)
    tier_str = paint("Tier " + t["tier"], tier_c)
    verdict = paint("PASS  ✓", "green") if t["gate_passed"] else paint("REVIEW ⚑", "yellow")
    decision = "logged" if t["decision"] == "dispatched" else t["decision"]
    label = paint("SIGNAL", "bold")
    conf = f"{t['confidence']:.2f}"

    print(f"  {time}  {label} {sig_type:<15} · {t['account_name']:<20}"
          f" → enrich {t['contacts']}c"
          f" → score {score_str} ({tier_str})"
          f" → {t['startups']}-startup report"
          f" → gate {verdict} ({conf}) → {decision}")


def _gate_self_test() -> None:
    """Feed the gate a deliberately hallucinated draft to prove it catches it."""
    print("\n" + paint("  GATE SELF-TEST", "bold") + paint("  (adversarial)", "dim"))
    print(paint("  " + "─" * 60, "dim"))

    enricher = MockEnricher()
    account = enricher.enrich("barclays-ventures")
    by_account = defaultdict(list)
    for s in load_signals():
        by_account[s.account_id].append(s)

    good = MockPersonalizer().generate(account, by_account["barclays-ventures"])
    hallucinated = good.model_copy(
        update={
            "landscape_report": good.landscape_report
            + "\n- FinScale AI — invented fintech that is NOT in the provided set."
        }
    )
    result = gate_evaluate(hallucinated, account)
    verdict = paint("REVIEW ⚑", "yellow") if not result.passed else paint("PASS ✓", "green")
    fake = paint('"FinScale AI"', "red")
    reason = paint(result.reasons[0] if result.reasons else "n/a", "dim")
    conf = f"{result.confidence:.2f}"
    print(f"  fed a draft naming {fake} (a company not in the data)")
    print(f"  → gate {verdict} (confidence {conf})")
    print(f"  → reason: {reason}")
    assert not result.passed, "self-test failed: gate did not catch hallucination"


def main() -> int:
    icp = load_icp()
    signals = load_signals()
    personalizer = get_personalizer()

    store = Store(config.DB_PATH, fresh=True)
    pipe = Pipeline(
        store=store,
        enricher=MockEnricher(),
        personalizer=personalizer,
        dispatcher=LogOnlyDispatcher(store),
        icp=icp,
    )

    _header(icp, personalizer.name, len(signals))
    for signal in signals:
        _trace_line(pipe.run(signal))

    print()
    print(metrics.render(store, color=_USE_COLOR))

    _gate_self_test()

    swap_cmd = paint("ICP_PATH=data/icp_alt.yaml python demo.py", "cyan")
    print("\n" + paint("  ICP-agnostic:", "bold")
          + " re-target this same engine with one file swap:")
    print("      " + swap_cmd)
    store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
