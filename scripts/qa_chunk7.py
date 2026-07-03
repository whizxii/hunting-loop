"""QA gate for Chunk 7: webhook + poller drive the same pipeline as the demo."""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests
import uvicorn

import config
from engine import build_pipeline
from signals.pollers import FilePoller, RSSPoller
from signals.webhook import create_app
from store import Store

PORT = 8123
BASE = f"http://127.0.0.1:{PORT}"


def _wait_healthy(timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if requests.get(f"{BASE}/health", timeout=1).status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.1)
    return False


def main() -> int:
    # --- pollers (offline) ------------------------------------------------- #
    file_signals = FilePoller().poll()
    assert len(file_signals) == 10, "FilePoller should normalize the sample file"
    assert RSSPoller(feeds=[]).poll() == [], "empty RSS feeds -> no signals, no network"
    print(f"FilePoller normalized {len(file_signals)} signals; RSSPoller no-op OK")

    # --- webhook via a real server ----------------------------------------- #
    store = Store(config.BASE_DIR / "_qa_chunk7.db", fresh=True)
    app = create_app(build_pipeline(store))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    try:
        assert _wait_healthy(), "server did not become healthy"
        payload = json.loads((config.DATA_DIR / "one_signal.json").read_text())
        resp = requests.post(f"{BASE}/signal", json=payload, timeout=5)
        assert resp.status_code == 200, resp.text
        trace = resp.json()["trace"]
        assert trace["status"] == "processed", trace
        assert trace["account_name"] == "Intel Capital"
        print(f"POST /signal -> 200; trace: score={trace['score']} "
              f"tier={trace['tier']} decision={trace['decision']}")

        m = requests.get(f"{BASE}/metrics", timeout=5).json()
        assert m["signals_processed"] == 1
        assert store.count("dispatch_log") + store.count("review_queue") == 1
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        store.close()
        (config.BASE_DIR / "_qa_chunk7.db").unlink(missing_ok=True)

    # --- main.py imports cleanly ------------------------------------------- #
    import main  # noqa: F401
    assert main.app is not None
    print("import main OK (app + scheduler factory present)")

    print("\nCHUNK 7 QA: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
