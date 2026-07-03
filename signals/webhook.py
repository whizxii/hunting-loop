"""FastAPI webhook -- the event-driven entry point to the pipeline.

    POST /signal   accepts a Signal JSON, runs the full loop, returns the trace
    GET  /health   liveness check
    GET  /metrics  current control-tower numbers

FastAPI validates the incoming body against the Signal model, so malformed
payloads are rejected at the boundary before the pipeline ever sees them.
"""

from __future__ import annotations

from fastapi import FastAPI

import metrics
from models import Signal
from pipeline import Pipeline


def create_app(pipeline: Pipeline) -> FastAPI:
    app = FastAPI(title="CVC Hunting Loop", version="1.0")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/signal")
    def ingest(signal: Signal) -> dict:
        trace = pipeline.run(signal)
        return {"status": "ok", "trace": trace}

    @app.get("/metrics")
    def get_metrics() -> dict:
        return metrics.compute(pipeline.store)

    return app
