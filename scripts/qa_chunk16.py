"""QA gate for Chunk 16: intelligent scoring (llm_fit_batch) + /api/hunt.

Exercises api.py's hunt functions directly (no HTTP server needed -- they are
plain Python) for: the static "cvc" zero-Groq-call path, a typed-ICP live
path, a pasted-companies path, and a forced Groq-down fallback for each."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from api import HuntRequest, _hunt_payload, _resolve_hunt_inputs, _run_hunt


def _do_hunt(body: HuntRequest):
    icp, accounts, startups, signals, meta = _resolve_hunt_inputs(body)
    use_llm = meta["universe_source"] != "static"
    store, pipeline = _run_hunt(icp, accounts, startups, signals, use_llm)
    payload = _hunt_payload(pipeline, icp, meta)
    return payload


def _assert_valid_board(payload: dict, label: str) -> None:
    assert payload["leads"], f"{label}: expected at least one lead"
    for lead in payload["leads"]:
        assert lead["account_name"], f"{label}: lead missing account_name"
        assert lead["rationale"], f"{label}: lead missing a rationale ({lead})"
        assert lead["fit_source"] in ("formula", "llm"), lead["fit_source"]
        assert 0 <= lead["score"] <= 100
        assert lead["tier"] in ("A", "B", "C")
    assert payload["metrics"]["leads"], f"{label}: metrics.leads empty"
    print(f"{label}: PASS ({len(payload['leads'])} leads, meta={payload['meta']})")


def main() -> int:
    # 1) Static "cvc" default: zero Groq calls, must exactly match the demo's
    #    known scores (byte-identical formula path).
    static_payload = _do_hunt(HuntRequest(preset="cvc"))
    assert static_payload["meta"] == {
        "icp_source": "static",
        "universe_source": "static",
        "signals_source": "static",
        "news_used": [],
    }
    top = static_payload["leads"][0]
    assert top["account_name"] == "Barclays Ventures" and top["score"] == 100, top
    assert all(l["fit_source"] == "formula" for l in static_payload["leads"])
    _assert_valid_board(static_payload, "static cvc")

    # 2) Typed ICP: live generation + batched LLM-fit scoring (or a clean
    #    fallback if Groq isn't configured in this environment).
    typed_payload = _do_hunt(
        HuntRequest(
            icp_text=(
                "We sell a fleet-management SaaS platform to logistics companies "
                "running large delivery vehicle fleets."
            )
        )
    )
    _assert_valid_board(typed_payload, "typed ICP")

    # 3) Pasted companies: exact names preserved end-to-end into the board.
    seeds = ["Anthropic", "Vercel", "Datadog"]
    seed_payload = _do_hunt(HuntRequest(preset="ai-devtools", companies=seeds))
    names = {l["account_name"] for l in seed_payload["leads"]}
    assert names == set(seeds), f"expected exactly {seeds}, got {names}"
    _assert_valid_board(seed_payload, "pasted companies")

    # 4) Forced Groq-down: every path above must still produce a full,
    #    non-empty, correctly-labeled board -- never a blank/broken hunt.
    real_key = config.GROQ_API_KEY
    config.GROQ_API_KEY = None
    try:
        fb_typed = _do_hunt(
            HuntRequest(icp_text="We sell an analytics platform to retail chains.")
        )
        assert fb_typed["meta"]["universe_source"] == "fallback"
        assert all(l["fit_source"] == "formula" for l in fb_typed["leads"])
        _assert_valid_board(fb_typed, "forced Groq-down (typed ICP)")

        fb_seed = _do_hunt(HuntRequest(preset="b2b-fintech", companies=seeds))
        assert fb_seed["meta"]["universe_source"] == "fallback"
        assert {l["account_name"] for l in fb_seed["leads"]} == set(seeds)
        _assert_valid_board(fb_seed, "forced Groq-down (pasted companies)")

        # static cvc must be entirely unaffected by Groq being down (it never
        # calls it in the first place).
        fb_static = _do_hunt(HuntRequest(preset="cvc"))
        assert fb_static["meta"]["universe_source"] == "static"
        _assert_valid_board(fb_static, "static cvc (Groq down, unaffected)")
    finally:
        config.GROQ_API_KEY = real_key

    print("\nCHUNK 16 QA: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
