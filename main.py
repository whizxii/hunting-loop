"""main.py -- the "live" version of the engine.

Runs a FastAPI server (the webhook path) plus an APScheduler job driving the RSS
poller (the scheduled path). Both feed the exact same pipeline as the demo.

    python main.py
    curl -X POST localhost:8000/signal -H 'content-type: application/json' -d @data/one_signal.json

By default RSS_FEEDS is empty, so the scheduler is a no-op and nothing hits the
network -- set RSS_FEEDS in the environment to activate live polling.
"""

from __future__ import annotations

import config
from engine import build_pipeline
from signals.pollers import RSSPoller
from signals.webhook import create_app
from store import Store

# Module-level app so `uvicorn main:app` also works. Store persists across
# restarts (not wiped on import).
store = Store(config.DB_PATH)
pipeline = build_pipeline(store)
app = create_app(pipeline)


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
