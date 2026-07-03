"""Engine wiring -- one place that assembles the default pipeline.

The live server (main.py / webhook) and any script share this factory so the
component choices (mock enricher, config-selected personalizer, log-only
dispatcher, active ICP) live in exactly one spot.
"""

from __future__ import annotations

from dispatch.log_only import LogOnlyDispatcher
from enrich.mock import MockEnricher
from loaders import load_icp
from personalize.factory import get_personalizer
from pipeline import Pipeline
from store import Store


def build_pipeline(store: Store) -> Pipeline:
    """Assemble the default, free/mock-defaulted pipeline around a store."""
    return Pipeline(
        store=store,
        enricher=MockEnricher(),
        personalizer=get_personalizer(),
        dispatcher=LogOnlyDispatcher(store),
        icp=load_icp(),
    )
