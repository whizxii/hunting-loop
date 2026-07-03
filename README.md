# CVC Hunting Loop — a code-native GTM engine

The front half of an automated revenue engine, built in Python instead of no-code tools:

```
signal → enrich → score → personalize → confidence-gate → dispatch/log
```

It ingests buying signals, enriches the account, scores it against an **ICP config
file**, drafts personalized outreach grounded strictly in verified facts, runs a
**confidence gate that catches hallucinations**, and logs the result — with a
control-tower summary at the end. The demo case sells a *CVC (Corporate Venture
Capital) Agentic OS* to corporate venture units, but the engine is **ICP-agnostic**:
swap one YAML file and it hunts a different market with zero code changes.

> Why code-native? n8n/Clay/Apollo are visual wrappers around exactly this logic.
> Writing it in code is more transparent, more testable, and free to run — a
> stronger signal for a technical infrastructure team, and it runs on nothing.

---

## Quick start (zero setup — no keys, no network, no paid services)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python demo.py
```

`demo.py` runs all sample signals through the full loop and prints a per-signal
trace plus a control-tower summary, ending with an adversarial **gate self-test**
that names a startup which doesn't exist and shows the gate routing it to review.

### Re-target the engine with one file swap (the "swap the logo" proof)

```bash
ICP_PATH=data/icp_alt.yaml python demo.py
```

Same code, same accounts — a **developer-tools / AI-infra** ICP instead of CVC.
Watch the ranking reorder: software-sector funds rise, BFSI/semiconductor/pharma/
energy funds fall. Nothing but the ICP file changed.

---

## Architecture

```
FastAPI webhook ─┐
RSS/file poller ─┴─▶ Signal ─▶ Enricher ─▶ Scorer ─▶ Personalizer ─▶ Confidence Gate ─▶ Dispatcher
                     (models)  (mock/free)  (pure fn)  (mock/LLM)      (pass? → dispatch)  (log-only)
                                   │            │           │                 │                │
                                   └────────────┴───────────┴─────────────────┴────────────────┴─▶ SQLite ─▶ Metrics
```

The pipeline is a plain Python function chain (this replaces the n8n graph).
`demo.py` drives the offline path; `main.py` drives the live webhook + scheduler.

---

## What's real vs mocked (no overclaiming)

| Capability | Status | Implementation |
|---|---|---|
| Signal ingestion (webhook + file/RSS poller) | **Real** | [signals/webhook.py](signals/webhook.py), [signals/pollers.py](signals/pollers.py) |
| Orchestration pipeline | **Real** | [pipeline.py](pipeline.py) |
| Storage | **Real** | SQLite, stdlib — [store.py](store.py) |
| Scoring (ICP-fit + signal-density) | **Real** | pure functions — [score.py](score.py) |
| Confidence gate (hallucination catch) | **Real** | [gate.py](gate.py) |
| Metrics / control tower | **Real** | [metrics.py](metrics.py) |
| Personalization | **Real (mock default)** | template default; Groq/Ollama adapters — [personalize/](personalize/) |
| Enrichment (verified emails, firmographics at scale) | **Mocked** | `MockEnricher` default; `FreePartialEnricher` best-effort — [enrich/](enrich/) |
| Cold-email sending at scale | **Mocked** | `LogOnlyDispatcher` default; `SMTPDispatcher` single test-send — [dispatch/](dispatch/) |
| LinkedIn scraping | **Not built** | against ToS; LinkedIn-type signals are represented in the sample data |
| Deliverability infra (warmup, rotation) | **Not built** | noted as the production layer below |

Every external dependency sits behind an interface with a free/mock default, so the
architecture is complete and production-swappable while the demo runs on nothing.

### Production topology (each mock → its real counterpart)

- `MockEnricher` → **Clay / Apollo / ZoomInfo** (verified emails, firmographics, tech-stack)
- mock / Groq personalizer → **a tuned LLM behind a gateway** with retries, structured output, cost controls
- `LogOnlyDispatcher` → **Smartlead / HeyReach** warmed-inbox sender with inbox rotation, per-seat rate limits, deliverability monitoring

These are deliberate seams, not gaps: swapping a class behind an interface changes
nothing else in the pipeline.

---

## The confidence gate (the interesting part)

Before any draft is dispatched it must clear four checks against the *provided* facts:

- **thesis_relevant** — references the account's real sector/thesis
- **entities_real** — every startup named in the report exists in the enriched set
  (this is the hallucination catch: an invented company routes the draft to review)
- **specific** — contains account/contact-specific tokens, not generic filler
- **clean** — length bounds, no leftover placeholders

Checks combine into a `0..1` confidence; a draft passes only if it clears
`GATE_THRESHOLD` **and** names no fabricated entity. See the self-test at the end of
`demo.py`, and [tests/test_gate.py](tests/test_gate.py).

---

## Optional: real LLM + live paths

```bash
# Real (non-template) personalization via Groq free-tier — no local install
export GROQ_API_KEY=...          # get a free key at console.groq.com
export GROQ_MODEL=llama-3.3-70b-versatile   # model id is env-pinned, never hardcoded
export PERSONALIZER_PROVIDER=groq
python demo.py

# Or a local model via Ollama
ollama pull llama3.2
PERSONALIZER_PROVIDER=ollama python demo.py

# Live webhook + scheduler
python main.py
curl -X POST localhost:8000/signal -H 'content-type: application/json' -d @data/one_signal.json
```

`SMTPDispatcher` ([dispatch/smtp.py](dispatch/smtp.py)) can send a single test email
to your own address via `SELF_EMAIL` + SMTP env creds — it is a proof of the send
path, not a cold-email sender.

---

## Tests

```bash
pytest            # scorer + gate + demo smoke
```

The `scripts/qa_chunk*.py` files are the per-stage verification gates used while building.

---

## Project layout

```
config.py          settings + the ICP_PATH / provider knobs
models.py          pydantic domain models (validated at the boundary)
loaders.py         data-file loaders (fail-fast validation)
store.py           SQLite persistence
enrich/            Enricher interface + mock (default) + free-partial
score.py           ICP-fit + signal-density scoring (pure functions)
personalize/       Personalizer interface + mock (default) + groq + ollama
gate.py            the confidence gate
dispatch/          Dispatcher interface + log-only (default) + smtp
pipeline.py        the orchestrator (replaces n8n)
metrics.py         control-tower summary
demo.py            zero-setup end-to-end run   ← the artifact
main.py            live FastAPI server + scheduler
data/              icp.yaml, icp_alt.yaml, accounts / startups / signals
tests/             scorer, gate, demo smoke
```

## Requirements

Python **3.9+** (tested on 3.9.6). No paid services required to run the demo.
