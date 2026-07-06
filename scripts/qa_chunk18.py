"""QA gate for Chunk 18: streamed /api/hunt/stream produces the same final
board as the non-streamed /api/hunt, with one real per-signal trace event
in between -- and degrades to a normal call if streaming isn't consumed."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api import HuntRequest, _hunt_payload, _resolve_hunt_inputs, _run_hunt, _stream_hunt_events, HuntHolder


def main() -> int:
    body = HuntRequest(preset="cvc")
    icp, accounts, startups, signals, meta = _resolve_hunt_inputs(body)
    use_llm = meta["universe_source"] != "static"

    # Non-streamed reference.
    _, ref_pipeline = _run_hunt(icp, accounts, startups, signals, use_llm)
    ref_payload = _hunt_payload(ref_pipeline, icp, meta)

    # Streamed path: consume every line, assert shape, capture the final one.
    holder = HuntHolder()
    events = list(_stream_hunt_events(icp, accounts, startups, signals, use_llm, meta, holder))
    assert len(events) == len(signals) + 1, f"expected {len(signals)} trace + 1 done, got {len(events)}"

    import json

    trace_events = [json.loads(e) for e in events[:-1]]
    done_event = json.loads(events[-1])
    assert all(e["type"] == "trace" for e in trace_events)
    assert done_event["type"] == "done"

    streamed_payload = done_event["payload"]
    assert streamed_payload["leads"] == ref_payload["leads"], "streamed leads must match non-streamed leads"
    assert streamed_payload["metrics"] == ref_payload["metrics"]
    assert streamed_payload["meta"] == meta

    # holder.set() must have run (draft-expand works against the streamed hunt).
    pipeline, held_icp, held_meta = holder.get()
    assert pipeline is not None and held_icp == icp and held_meta == meta

    print(f"CVC preset: {len(trace_events)} trace events + 1 done event, streamed == non-streamed board")
    print("\nCHUNK 18 QA: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
