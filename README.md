# Hunting Loop — a code-native, user-driven GTM engine

Type what you sell and who you want to reach — the engine hunts that market, scores
every account with a written reason, drafts grounded outreach, and gates it against
hallucination before anything would go out:

```
signal → enrich → score (ICP-fit + intent) → personalize → confidence-gate → dispatch/log
```

This is a **template**, not a pitch for one company. Point it at a Corporate Venture
Capital market, an AI dev-tools market, a B2B fintech market, or type your own ICP in
plain English — same engine, same guarantees, different target.

> Why code-native? n8n/Clay/Apollo are visual wrappers around exactly this logic.
> Writing it in code is more transparent, more testable, and free to run.

---

## Two ways to see it

**1. The frontend — type an ICP and watch it hunt (the main artifact)**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py                     # backend on :8000
cd frontend && npm install && npm run dev   # frontend on :5173
```

Open `localhost:5173`. It lands already hunted (a CVC preset, zero setup) so it's
never blank. Type your own ICP, pick a preset, optionally paste real company names,
choose which signal types matter — hit **Hunt** and watch a real, streamed run:
targets appear, get scored with a written rationale, gated, and ranked. Expand any
lead for a live-Groq-drafted opener + landscape report.

**2. `python demo.py` — the zero-setup CLI artifact (no keys, no network)**

```bash
python demo.py
```

Runs the original curated CVC dataset through the same pipeline end-to-end and
prints a per-signal trace, a control-tower summary, and an adversarial **gate
self-test** that names a startup which doesn't exist and shows the gate catching it.
This is the offline regression floor: it must always pass with zero external
dependencies, and `pytest` + this script gate every change to the engine.

```bash
ICP_PATH=data/icp_alt.yaml python demo.py   # same engine, a dev-tools ICP instead
```

---

## What's real, what's generated, what's live (no overclaiming)

The honest middle path for a free, example-driven demo: no fragile scraping, no paid
data provider, but not a hand-curated toy either.

| Capability | Status | Implementation |
|---|---|---|
| Orchestration pipeline, dedupe, dispatch/review routing | **Real** | [pipeline.py](pipeline.py) |
| Confidence gate (hallucination catch) | **Real** | [gate.py](gate.py), [tests/test_gate.py](tests/test_gate.py) |
| ICP-fit + intent-density scoring backbone | **Real** | pure functions — [score.py](score.py) |
| ICP-fit **rationale** (why a lead ranks where it does) | **Real reasoning, generated content** | one batched Groq call scores every account in a hunt at once — [score.py](score.py) `llm_fit_batch` |
| Target universe (accounts + landscape startups) for a typed/preset ICP | **Generated, labeled** | one validated Groq call, curated fallback on any failure — [generate.py](generate.py) |
| Signals for a typed/preset ICP | **Generated, labeled** | validated Groq call, deterministic template fallback — [generate.py](generate.py) |
| Signals for real, user-pasted companies | **Live when available** | free Google News RSS, no API key, relevance-checked, non-load-bearing — [signals/news.py](signals/news.py) |
| Outreach drafting | **Live Groq on expand** | hard timeout + mock-template fallback — [personalize/](personalize/) |
| Storage, orchestration, metrics | **Real** | SQLite (stdlib) — [store.py](store.py), [metrics.py](metrics.py) |
| Enrichment (verified emails, firmographics at scale) | **Illustrative** | `MockEnricher` — [enrich/](enrich/) |
| Cold-email sending at scale | **Not built** | `LogOnlyDispatcher` proves the decision path, not delivery — [dispatch/](dispatch/) |

Every seam above is labeled in the UI itself with a small "how this works" chip:
what it does now (free), and what unlocks the best output (a paid provider).

### It does not break — ever

Every LLM/network path (ICP parsing, universe/signal generation, scoring rationale,
drafting, news lookup) is timeout-wrapped with a validated fallback and a designed
empty/error state. This was proven for real, not just simulated: the Groq free
tier's daily token cap was hit mid-build, and every dependent path — CLI, API,
frontend — degraded to its labeled fallback instead of breaking.

### Production topology (each seam → its real counterpart)

- `MockEnricher` → **Clay / Apollo / ZoomInfo** (verified emails, firmographics, tech-stack)
- Generated universe/signals → **paid signal providers** (funding/hiring/intent data) + your CRM
- Groq free-tier model → **a stronger tuned model behind a gateway**, with retries and guardrails
- `LogOnlyDispatcher` → **Smartlead / HeyReach** warmed-inbox sender with rotation and deliverability monitoring

These are deliberate seams, not gaps: swapping an implementation behind an interface
changes nothing else in the pipeline.

---

## ICP-agnostic, two ways

**Config-level** (the original proof): swap one YAML file, the whole engine
re-targets with zero code changes.

```bash
ICP_PATH=data/icp_alt.yaml python demo.py
```

**Language-level** (the new proof): type a plain-English description of what you
sell and who you target in the frontend's Setup panel — the engine parses it into
the same structured ICP shape, generates a fitting target universe, and hunts it.
No preset, no code change, no restart.

---

## The confidence gate (the interesting part)

Before any draft is dispatched it must clear four checks against the *provided* facts:

- **thesis_relevant** — references the account's real sector/thesis
- **entities_real** — every startup named in the report exists in the enriched set
  (this is the hallucination catch: an invented company routes the draft to review)
- **specific** — contains account/contact-specific tokens, not generic filler
- **clean** — length bounds, no leftover placeholders

Checks combine into a `0..1` confidence; a draft passes only if it clears
`GATE_THRESHOLD` **and** names no fabricated entity. Try it live: the "Run
adversarial test" button in the frontend feeds the gate a draft naming a startup
that doesn't exist and shows it catching it, on demand.

---

## Design

The frontend's cream/glass/dark-strip look is ported from an in-house product
design system (translucent glass cards, a dark `#212121` metric strip with an
orange radial glow, Space Grotesk + Inter, a consistent motion signature) rather
than a generic dashboard theme — chosen deliberately over the engine's original
dark-obsidian skin.

---

## Optional: real LLM + live paths

```bash
# Real (non-template) personalization via Groq free-tier -- no local install
export GROQ_API_KEY=...          # get a free key at console.groq.com
export GROQ_MODEL=llama-3.3-70b-versatile   # model id is env-pinned, never hardcoded
python demo.py                    # PERSONALIZER_PROVIDER stays "mock" here on purpose --
                                   # the CLI regression floor must never depend on a live,
                                   # rate-limited API. The frontend's draft-expand and hunt
                                   # endpoints check GROQ_API_KEY themselves and fall back
                                   # to mock on any failure, independent of this setting.

# Or a local model via Ollama
ollama pull llama3.2
PERSONALIZER_PROVIDER=ollama python demo.py

# Live webhook + scheduler (separate from the frontend's hunt endpoints)
python main.py
curl -X POST localhost:8000/signal -H 'content-type: application/json' -d @data/one_signal.json
```

`SMTPDispatcher` ([dispatch/smtp.py](dispatch/smtp.py)) can send a single test email
to your own address via `SELF_EMAIL` + SMTP env creds — it is a proof of the send
path, not a cold-email sender.

---

## Tests

```bash
pytest            # scorer + gate + demo smoke -- the offline regression floor
```

The `scripts/qa_chunk*.py` files are the per-chunk verification gates used while
building; they're a readable log of what was checked at each stage, including
forced-failure (Groq-down) tests.

---

## Project layout

```
config.py          settings + the ICP_PATH / provider knobs
models.py          pydantic domain models (validated at the boundary)
loaders.py         static data-file loaders (fail-fast validation)
generate.py         parse_icp / generate_universe / generate_signals -- LLM
                    generation with a validated, curated fallback for every call
presets.py          example ICPs (cvc/ai-devtools/b2b-fintech) fed into generate.py
store.py           SQLite persistence
enrich/            Enricher interface + mock (default, injectable universe)
score.py           ICP-fit + density scoring, plus batched LLM-fit + rationale
personalize/       Personalizer interface + mock (default) + groq + ollama
gate.py            the confidence gate
dispatch/          Dispatcher interface + log-only (default) + smtp
signals/            webhook, file/RSS pollers, and the optional real-news adapter
pipeline.py        the orchestrator (injectable scorer)
metrics.py         control-tower summary
api.py             REST layer: the original dashboard + the user-driven hunt API
demo.py            zero-setup end-to-end CLI run   ← the offline regression floor
main.py            FastAPI server mounting both API layers + the live webhook
frontend/          React/Vite/Tailwind v4 app: Setup -> live Hunt -> ranked Board
data/              icp.yaml, icp_alt.yaml, curated accounts/startups/signals,
                    fallback_accounts.json (generic fallback for generated hunts)
tests/             scorer, gate, demo smoke
```

## Requirements

Python **3.9+** (tested on 3.9.6), Node 18+ for the frontend. No paid services
required to run either artifact.
