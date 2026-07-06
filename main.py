"""main.py -- the "live" version of the engine.

Runs a FastAPI server (the webhook path) plus an APScheduler job driving the RSS
poller (the scheduled path). Both feed the exact same pipeline as the demo. Also
mounts the dashboard API (see api.py) on its own isolated store/pipeline so the
frontend's replay/reset actions never touch state a real POST /signal caller
relies on.

    python main.py
    curl -X POST localhost:8000/signal -H 'content-type: application/json' -d @data/one_signal.json

By default RSS_FEEDS is empty, so the scheduler is a no-op and nothing hits the
network -- set RSS_FEEDS in the environment to activate live polling.
"""

from __future__ import annotations

from fastapi.middleware.cors import CORSMiddleware

import config
from api import (
    HuntHolder,
    PipelineHolder,
    build_dashboard_pipeline,
    mount_dashboard_api,
    mount_hunt_api,
    prewarm_top_leads,
)
from engine import build_pipeline
from loaders import load_signals
from signals.pollers import RSSPoller
from signals.webhook import create_app
from store import Store

# Module-level app so `uvicorn main:app` also works. Store persists across
# restarts (not wiped on import).
store = Store(config.DB_PATH)
pipeline = build_pipeline(store)
app = create_app(pipeline)

# --- dashboard layer (additive, isolated state) ----------------------------- #
# Runs on its own store/pipeline so the frontend's "Run Demo" / market-switch
# replays never mutate the state the webhook route above relies on.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_dashboard_store, _dashboard_pipeline = build_dashboard_pipeline("cvc")
for _signal in load_signals():
    _dashboard_pipeline.run(_signal)
_holder = PipelineHolder(_dashboard_pipeline, "cvc")
mount_dashboard_api(app, _holder)
prewarm_top_leads(_holder)

# --- hunt layer (additive, isolated state) ---------------------------------- #
# User-driven flow: typed ICP / preset / pasted companies -> a generated (or
# static-cvc) market, scored + run through the same Pipeline. Its own holder,
# so it never touches the dashboard's or the webhook's state.
_hunt_holder = HuntHolder()
mount_hunt_api(app, _hunt_holder)


def start_scheduler() -> "object":
    """Start the background RSS poller. No-op when RSS_FEEDS is empty."""
    from apscheduler.schedulers.background import BackgroundScheduler

    poller = RSSPoller()

    def job() -> None:
        for signal in poller.poll():
            pipeline.run(signal)

    scheduler = BackgroundScheduler()
    scheduler.add_job(job, "interval", seconds=config.POLL_INTERVAL_SECONDS, id="poller")
    scheduler.start()
    return scheduler


if __name__ == "__main__":
    import uvicorn

    scheduler = start_scheduler()
    print(f"[main] serving on http://0.0.0.0:8000  (RSS feeds: {len(config.RSS_FEEDS)})")
    try:
        uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
    finally:
        scheduler.shutdown(wait=False)
