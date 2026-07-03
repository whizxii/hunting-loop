"""QA gate for Chunk 5: pipeline persists every step, dedupes, metrics compute."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
import metrics
from dispatch.log_only import LogOnlyDispatcher
from enrich.mock import MockEnricher
from loaders import load_icp, load_signals
from personalize.factory import get_personalizer
from pipeline import Pipeline
from store import Store


def main() -> int:
    store = Store(config.BASE_DIR / "_qa_chunk5.db", fresh=True)
    pipe = Pipeline(
        store=store,
        enricher=MockEnricher(),
        personalizer=get_personalizer(),
        dispatcher=LogOnlyDispatcher(store),
        icp=load_icp(),
    )

    signals = load_signals()
    for s in signals:
        trace = pipe.run(s)
        assert trace["status"] == "processed", trace

    # Dedupe: re-running the first signal must be dropped.
    dup = pipe.run(signals[0])
    assert dup["status"] == "duplicate", dup

    # Persistence: rows exist across tables.
    assert store.count("signals") == len(signals)
    assert store.count("drafts") == len(signals)
    # One decision per processed signal (barclays has 2 -> 2 decisions, 1 lead).
    decided = store.count("dispatch_log") + store.count("review_queue")
    assert decided == len(signals), "each processed signal should reach a decision"
    assert store.count("leads") == len({s.account_id for s in signals})

    print(metrics.render(store, color=False))
    m = metrics.compute(store)
    assert 0.0 <= m["gate_pass_rate"] <= 1.0
    assert m["unique_accounts"] == len({s.account_id for s in signals})

    store.close()
    (config.BASE_DIR / "_qa_chunk5.db").unlink()
    print("\nCHUNK 5 QA: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
