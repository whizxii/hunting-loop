"""Generation engine -- turns a user's plain-language ICP into a hunt.

This is the honest "free + it's an example" middle path described in the build
plan: instead of fragile live scraping or a hand-curated dataset, one validated
Groq call generates a realistic target universe (and another generates plausible
signals) for whatever market the user describes. Every generated payload is
pydantic-validated; ANY failure (no key, timeout, malformed JSON, bad schema)
drops to a curated, fully-deterministic fallback -- so a hunt never comes back
blank or broken, it just quietly uses the offline path instead.

# PRODUCTION: replace generate_universe/generate_signals with real signal
# providers (funding/hiring/intent data) + your CRM; keep parse_icp as the
# input layer regardless of where the universe comes from.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field, ValidationError

import config
from loaders import load_startups
from models import Account, Contact, Signal, Startup

GENERATION_TIMEOUT_SECONDS = 20

# The five canonical signal categories the whole engine (score.py, gate.py,
# the frontend toggles) already understands. Generation reuses this exact
# vocabulary instead of inventing a new one per ICP, so a custom ICP's
# signal_weights and the UI's toggle list always line up.
CANONICAL_SIGNAL_TYPES = [
    "new_fund",
    "new_hire",
    "competitor_tool",
    "report_download",
    "portfolio_news",
]

SIGNAL_TYPE_LABELS: Dict[str, str] = {
    "new_fund": "Funding raised",
    "new_hire": "Key hire",
    "competitor_tool": "Evaluating a competitor",
    "report_download": "Content engagement",
    "portfolio_news": "Market / portfolio news",
}

# Generic, sector-agnostic company-size vocabulary used by generated (non-CVC)
# ICPs. Kept separate from icp.yaml's CVC-specific "AUM" bands.
GENERIC_SIZE_BANDS = [
    "Startup (<$10M rev)",
    "Growth ($10M-$100M rev)",
    "Mid-Market ($100M-$500M rev)",
    "Enterprise (>$500M rev)",
]

FALLBACK_ACCOUNTS_PATH = config.DATA_DIR / "fallback_accounts.json"


def _reference_date() -> datetime:
    return datetime.strptime(config.REFERENCE_DATE, "%Y-%m-%d")


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "account"


def _groq_client():
    """Lazily build a Groq client, or None if unavailable. Never raises."""
    if not config.GROQ_API_KEY:
        return None
    try:
        from groq import Groq

        return Groq(api_key=config.GROQ_API_KEY)
    except Exception:
        return None


def _call_json(client: Any, system: str, user: str, max_tokens: int = 1800) -> Optional[dict]:
    """One Groq chat call, expected to return a single JSON object. Returns
    None (never raises) on any network/parsing/timeout failure."""
    from concurrent.futures import ThreadPoolExecutor

    def _do_call() -> dict:
        resp = client.chat.completions.create(
            model=config.GROQ_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.5,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
        text = resp.choices[0].message.content or ""
        return json.loads(text)

    try:
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="groq-gen") as pool:
            future = pool.submit(_do_call)
            return future.result(timeout=GENERATION_TIMEOUT_SECONDS)
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# 1) parse_icp -- free text -> structured ICP dict (same shape as load_icp)
# --------------------------------------------------------------------------- #
class _ParsedICP(BaseModel):
    market: str
    product: str
    description: str
    target_sectors: List[str] = Field(min_length=1, max_length=8)
    preferred_size_bands: List[str] = Field(min_length=1, max_length=4)
    budget_autonomous_preferred: bool = True
    signal_weights: Dict[str, float] = Field(default_factory=dict)
    default_signal_weight: float = 0.4
    persona_roles: List[str] = Field(min_length=1, max_length=5)
    persona_pain: str
    value_prop: str


_ICP_SYSTEM = (
    "You turn a seller's plain-language description of what they sell and who they "
    "target into a structured Ideal Customer Profile (ICP) for a GTM targeting engine. "
    "Respond with a single JSON object, no prose, matching this schema exactly:\n"
    '{"market": str, "product": str, "description": str, '
    '"target_sectors": [3-6 short lowercase-ish sector tags relevant to the buyer, '
    'e.g. "software", "BFSI", "semiconductor", "pharma", "energy", "ai-infra", '
    '"devtools", "data-infra", "saas"], '
    f'"preferred_size_bands": [2-3 bands drawn from exactly this list: {GENERIC_SIZE_BANDS}], '
    '"budget_autonomous_preferred": bool (does the buyer persona typically have '
    "autonomous purchasing power, i.e. can they buy without a lengthy procurement "
    'committee?), "signal_weights": {five keys exactly '
    f'{CANONICAL_SIGNAL_TYPES}, each a float 0..1 for how much that signal type '
    "matters for THIS specific ICP -- re-weight them, don't just copy defaults}, "
    '"default_signal_weight": float 0..1, "persona_roles": [2-4 buyer job titles], '
    '"persona_pain": str (1-2 sentences), "value_prop": str (1-2 sentences, written '
    "from the seller's point of view)}"
)


def _fallback_icp(text: str) -> dict:
    clean = (text or "").strip()
    return {
        "market": "General B2B buyers",
        "product": clean[:120] or "Your product",
        "description": clean or "A general-purpose target market.",
        "target_sectors": ["software", "ai-infra", "devtools", "BFSI", "data-infra"],
        "preferred_size_bands": GENERIC_SIZE_BANDS[1:],
        "budget_autonomous_preferred": True,
        "signal_weights": {
            "competitor_tool": 0.9,
            "report_download": 0.8,
            "new_hire": 0.6,
            "portfolio_news": 0.5,
            "new_fund": 0.4,
        },
        "default_signal_weight": 0.4,
        "persona": {
            "roles": ["Head of Product", "VP Engineering", "Director of Operations"],
            "pain": "Manually tracking buying signals across a fragmented market.",
        },
        "value_prop": (
            "An agentic hunting loop that continuously maps the market and surfaces "
            "the highest-fit accounts."
        ),
        "icp_source": "fallback",
    }


_icp_cache: Dict[str, dict] = {}
_icp_cache_lock = threading.Lock()


def parse_icp(text: str) -> dict:
    """Turn free-form ICP text into the structured dict shape load_icp() produces.

    Validated end-to-end; on any failure (no key, timeout, bad JSON, schema
    mismatch) returns a generic-but-honest fallback ICP instead of raising.

    Cached per exact input text: without this, re-hunting the same preset or
    the same typed ICP would call Groq again each time AND (since the LLM
    isn't deterministic) produce a slightly different icp dict -- which would
    also bust build_market's cache downstream. Caching here is what makes a
    repeated hunt during a demo/recording actually Groq-call-free.
    """
    key = hashlib.sha256(text.encode()).hexdigest()
    with _icp_cache_lock:
        cached = _icp_cache.get(key)
    if cached is not None:
        return cached

    result = _parse_icp_uncached(text)
    with _icp_cache_lock:
        _icp_cache[key] = result
    return result


def _parse_icp_uncached(text: str) -> dict:
    client = _groq_client()
    if client is not None:
        raw = _call_json(client, _ICP_SYSTEM, f"SELLER DESCRIPTION:\n{text}", max_tokens=900)
        if raw is not None:
            try:
                parsed = _ParsedICP.model_validate(raw)
                bands = [b for b in parsed.preferred_size_bands if b in GENERIC_SIZE_BANDS]
                weights = {
                    k: max(0.0, min(1.0, float(v)))
                    for k, v in parsed.signal_weights.items()
                    if k in CANONICAL_SIGNAL_TYPES
                }
                return {
                    "market": parsed.market,
                    "product": parsed.product,
                    "description": parsed.description,
                    "target_sectors": parsed.target_sectors,
                    "preferred_size_bands": bands or GENERIC_SIZE_BANDS[1:],
                    "budget_autonomous_preferred": parsed.budget_autonomous_preferred,
                    "signal_weights": weights or _fallback_icp(text)["signal_weights"],
                    "default_signal_weight": max(0.0, min(1.0, parsed.default_signal_weight)),
                    "persona": {"roles": parsed.persona_roles, "pain": parsed.persona_pain},
                    "value_prop": parsed.value_prop,
                    "icp_source": "llm",
                }
            except (ValidationError, TypeError, ValueError):
                pass
    return _fallback_icp(text)


# --------------------------------------------------------------------------- #
# 2) generate_universe -- ICP (+ optional named companies) -> accounts+startups
# --------------------------------------------------------------------------- #
class _GenAccount(BaseModel):
    name: str
    sector: str = ""
    thesis: str = ""
    size_band: str = ""
    budget_autonomous: bool = True
    domain: str = ""
    contact_name: str = ""
    contact_role: str = ""


class _GenStartup(BaseModel):
    name: str
    sector: str = ""
    thesis_tags: List[str] = Field(default_factory=list)
    one_liner: str = ""


class _GenUniverse(BaseModel):
    accounts: List[_GenAccount] = Field(min_length=1)
    startups: List[_GenStartup] = Field(min_length=1)


_UNIVERSE_SYSTEM = (
    "You generate a realistic-sounding example target universe for a GTM "
    "targeting engine demo. Respond with a single JSON object, no prose, "
    'matching: {"accounts": [{"name": str, "sector": str, "thesis": str (1 '
    "sentence on what this buyer cares about / is struggling with, relevant to "
    'the seller\'s product), "size_band": str, "budget_autonomous": bool, '
    '"domain": str (a plausible fictional domain, lowercase, e.g. '
    '"acme.com"), "contact_name": str, "contact_role": str}], '
    '"startups": [{"name": str, "sector": str, "thesis_tags": [1-3 short tags], '
    '"one_liner": str}]}. '
    "Companies in `accounts` are the BUYERS being hunted (target the ICP's "
    "market). Companies in `startups` are OTHER products/vendors in the "
    "account's landscape that a landscape report could reference -- generate "
    "12-16 of them spanning the ICP's target sectors. Every account's sector "
    "AND every startup's sector MUST be exactly one of the provided "
    "target_sectors (do not invent new sector names). "
    "CRITICAL -- the accounts must span a realistic FIT SPECTRUM, like a real "
    "prospect list would: roughly half should be strong fits (preferred size "
    "band, thesis squarely about the seller's problem space), a few partial "
    "fits (size_band outside the preferred bands -- pick from the full "
    "size-band list provided -- or a thesis only adjacent to the problem), and "
    "1-2 weak fits (plausibly in the market but with a thesis about a "
    "different priority, or budget_autonomous=false where the ICP prefers "
    "autonomous buyers). Real prospect lists are not uniformly perfect; "
    "uniform accounts make the demo's scoring useless. "
    "All companies must be clearly fictional (do not use real company names) "
    "unless the user explicitly supplied real names to use verbatim."
)


def _load_fallback_accounts() -> List[dict]:
    return json.loads(FALLBACK_ACCOUNTS_PATH.read_text(encoding="utf-8"))


def _fallback_universe(icp: dict, seed_companies: Optional[List[str]]) -> Tuple[Dict[str, Account], List[Startup]]:
    startups = load_startups()
    if seed_companies:
        accounts: Dict[str, Account] = {}
        sector = icp["target_sectors"][0] if icp.get("target_sectors") else "software"
        band = icp["preferred_size_bands"][0] if icp.get("preferred_size_bands") else GENERIC_SIZE_BANDS[1]
        for name in seed_companies:
            acc_id = _slugify(name)
            accounts[acc_id] = Account(
                id=acc_id,
                name=name,
                parent=name,
                sector=sector,
                thesis=icp.get("description", "")[:200],
                size_band=band,
                budget_autonomous=bool(icp.get("budget_autonomous_preferred", True)),
                domain=f"{_slugify(name)}.com",
                contacts=[Contact(name="GTM Team", role="Decision Maker")],
            )
        return accounts, startups

    raw = _load_fallback_accounts()
    wanted = set(icp.get("target_sectors", []))
    matched = [a for a in raw if a["sector"] in wanted] or raw
    accounts = {}
    for item in matched:
        acc = Account.model_validate(item)
        accounts[acc.id] = acc
    return accounts, startups


def generate_universe(
    icp: dict, seed_companies: Optional[List[str]] = None, n: int = 8
) -> Tuple[Dict[str, Account], List[Startup], str]:
    """Generate (or fall back to) a target-account universe + landscape startups.

    Returns accounts keyed by id (never mutated after construction), a flat
    startup list, and the source actually used ("llm" or "fallback") -- so the
    caller can label the result honestly regardless of why the fallback fired.
    """
    client = _groq_client()
    if client is None:
        accounts, startups = _fallback_universe(icp, seed_companies)
        return accounts, startups, "fallback"

    if seed_companies:
        count_instruction = (
            f"Use EXACTLY these {len(seed_companies)} company names, in this order, "
            f"for `accounts` (do not invent extra ones, do not rename them): "
            f"{seed_companies}."
        )
    else:
        count_instruction = f"Generate exactly {n} accounts."

    user = (
        f"ICP MARKET: {icp.get('market')}\n"
        f"SELLER PRODUCT: {icp.get('product')}\n"
        f"SELLER DESCRIPTION: {icp.get('description')}\n"
        f"TARGET SECTORS: {icp.get('target_sectors')}\n"
        f"PREFERRED SIZE BANDS: {icp.get('preferred_size_bands')}\n"
        f"FULL SIZE-BAND LIST (partial/weak fits may use any of these): {GENERIC_SIZE_BANDS}\n"
        f"{count_instruction}"
    )
    raw = _call_json(client, _UNIVERSE_SYSTEM, user, max_tokens=2400)
    if raw is None:
        accounts, startups = _fallback_universe(icp, seed_companies)
        return accounts, startups, "fallback"

    try:
        parsed = _GenUniverse.model_validate(raw)
    except (ValidationError, TypeError, ValueError):
        accounts, startups = _fallback_universe(icp, seed_companies)
        return accounts, startups, "fallback"

    bands = icp.get("preferred_size_bands") or GENERIC_SIZE_BANDS[1:]
    sectors = icp.get("target_sectors") or ["software"]

    def _snap_sector(raw: str, idx: int) -> str:
        """Keep an exact target_sectors match; otherwise try a loose substring
        match; otherwise round-robin over target_sectors (never invent a new,
        unscoreable taxonomy) so icp_fit_score can still match on sector."""
        if raw in sectors:
            return raw
        low = raw.lower()
        for s in sectors:
            if low and (low in s.lower() or s.lower() in low):
                return s
        return sectors[idx % len(sectors)]

    accounts: Dict[str, Account] = {}
    names = seed_companies if seed_companies else None
    for idx, gen in enumerate(parsed.accounts):
        name = names[idx] if names and idx < len(names) else gen.name
        acc_id = _slugify(name)
        if acc_id in accounts:
            acc_id = f"{acc_id}-{idx}"
        accounts[acc_id] = Account(
            id=acc_id,
            name=name,
            parent=name,
            sector=_snap_sector(gen.sector, idx),
            thesis=gen.thesis or icp.get("description", "")[:200],
            # Accept any known band (not just preferred ones): off-band accounts
            # are the deliberate partial/weak fits that give scoring something
            # to actually discriminate on. Unknown strings still snap to a
            # preferred band so icp_fit_score never sees an unscoreable value.
            size_band=gen.size_band
            if (gen.size_band in bands or gen.size_band in GENERIC_SIZE_BANDS)
            else bands[0],
            budget_autonomous=gen.budget_autonomous,
            domain=gen.domain or f"{acc_id}.com",
            contacts=[
                Contact(name=gen.contact_name or "GTM Team", role=gen.contact_role or "Decision Maker")
            ],
        )
        if names and idx + 1 >= len(names):
            break

    startups = [
        Startup(name=s.name, sector=_snap_sector(s.sector, idx), thesis_tags=s.thesis_tags, one_liner=s.one_liner)
        for idx, s in enumerate(parsed.startups)
        if s.name
    ]
    if not accounts or not startups:
        fb_accounts, fb_startups = _fallback_universe(icp, seed_companies)
        return fb_accounts, fb_startups, "fallback"
    return accounts, startups, "llm"


# --------------------------------------------------------------------------- #
# 3) generate_signals -- accounts -> plausible recent buying signals
# --------------------------------------------------------------------------- #
class _GenSignal(BaseModel):
    account_id: str
    signal_type: str
    days_ago: int = Field(ge=0, le=60)
    headline: str = ""


class _GenSignals(BaseModel):
    signals: List[_GenSignal] = Field(min_length=1)


_SIGNALS_SYSTEM = (
    "You generate plausible, realistic-sounding recent buying-intent signals for "
    "a GTM targeting engine demo. Respond with a single JSON object, no prose: "
    '{"signals": [{"account_id": str (must be one of the provided ids exactly), '
    '"signal_type": str (must be one of the provided signal types exactly), '
    '"days_ago": int (0-45), "headline": str (one short, specific, plausible '
    "sentence, e.g. an announcement or activity)}]}. Generate 1-2 signals per "
    "account. All content must be clearly fictional/illustrative."
)


def _fallback_signals(accounts: Dict[str, Account], icp: dict, allowed_types: List[str]) -> List[Signal]:
    ref = _reference_date()
    weights = icp.get("signal_weights", {})
    default = icp.get("default_signal_weight", 0.4)
    signals: List[Signal] = []
    for acc in accounts.values():
        ranked = sorted(allowed_types, key=lambda t: weights.get(t, default), reverse=True)
        chosen = ranked[:2] if len(ranked) >= 2 else ranked
        seed = int(hashlib.md5(acc.id.encode()).hexdigest(), 16)
        for i, sig_type in enumerate(chosen):
            days_ago = (seed >> (i * 8)) % 21 + i * 3
            headline = _template_headline(acc, sig_type)
            signals.append(
                Signal(
                    account_id=acc.id,
                    signal_type=sig_type,
                    source="generated:template",
                    ts=ref - timedelta(days=days_ago),
                    raw={"headline": headline, "generated": True},
                )
            )
    return signals


def _template_headline(acc: Account, sig_type: str) -> str:
    templates = {
        "new_fund": f"{acc.name} announced new budget allocated toward {acc.sector} initiatives",
        "new_hire": f"{acc.name} hired a new leader focused on {acc.sector}",
        "competitor_tool": f"{acc.name} is evaluating a competing tool in this space",
        "report_download": f"{acc.name}'s team downloaded a relevant category report",
        "portfolio_news": f"Recent news activity involving {acc.name}'s wider ecosystem",
    }
    return templates.get(sig_type, f"{acc.name} showed renewed activity")


def generate_signals(
    icp: dict, accounts: Dict[str, Account], allowed_types: Optional[List[str]] = None
) -> Tuple[List[Signal], str]:
    """Generate (or fall back to) plausible recent signals for each account.

    `allowed_types` restricts generation to a subset of CANONICAL_SIGNAL_TYPES
    (the frontend's signal-type toggles); defaults to all five. Returns the
    signals plus the source actually used ("llm" or "fallback").
    """
    allowed = [t for t in (allowed_types or CANONICAL_SIGNAL_TYPES) if t in CANONICAL_SIGNAL_TYPES]
    if not allowed:
        allowed = list(CANONICAL_SIGNAL_TYPES)
    if not accounts:
        return [], "fallback"

    client = _groq_client()
    if client is None:
        return _fallback_signals(accounts, icp, allowed), "fallback"

    ids = list(accounts.keys())
    user = (
        f"ACCOUNTS: {json.dumps([{'id': a.id, 'name': a.name, 'sector': a.sector, 'thesis': a.thesis} for a in accounts.values()])}\n"
        f"ALLOWED SIGNAL TYPES: {allowed}"
    )
    raw = _call_json(client, _SIGNALS_SYSTEM, user, max_tokens=2000)
    if raw is None:
        return _fallback_signals(accounts, icp, allowed), "fallback"

    try:
        parsed = _GenSignals.model_validate(raw)
    except (ValidationError, TypeError, ValueError):
        return _fallback_signals(accounts, icp, allowed), "fallback"

    ref = _reference_date()
    signals: List[Signal] = []
    for gen in parsed.signals:
        if gen.account_id not in ids or gen.signal_type not in allowed:
            continue
        signals.append(
            Signal(
                account_id=gen.account_id,
                signal_type=gen.signal_type,
                source="generated:llm",
                ts=ref - timedelta(days=gen.days_ago),
                raw={"headline": gen.headline or "recent activity", "generated": True},
            )
        )
    if not signals:
        return _fallback_signals(accounts, icp, allowed), "fallback"
    return signals, "llm"


# --------------------------------------------------------------------------- #
# Orchestration + caching -- one hash-keyed entry point for the API layer
# --------------------------------------------------------------------------- #
_market_cache: Dict[str, Dict[str, Any]] = {}
_market_cache_lock = threading.Lock()


def _cache_key(icp: dict, seed_companies: Optional[List[str]], allowed_types: Optional[List[str]]) -> str:
    payload = json.dumps(
        {"icp": icp, "seed": seed_companies or [], "types": sorted(allowed_types or [])},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def build_market(
    icp: dict, seed_companies: Optional[List[str]] = None, allowed_types: Optional[List[str]] = None
) -> Dict[str, Any]:
    """Generate (or fetch cached) accounts + startups + signals for an ICP.

    Cached per (icp, seed_companies, allowed_types) hash so re-running the same
    hunt during a demo/recording is stable and Groq-call-free the second time.
    """
    key = _cache_key(icp, seed_companies, allowed_types)
    with _market_cache_lock:
        cached = _market_cache.get(key)
    if cached is not None:
        return cached

    accounts, startups, universe_source = generate_universe(icp, seed_companies=seed_companies)
    signals, signals_source = generate_signals(icp, accounts, allowed_types=allowed_types)

    # Optional, non-load-bearing real signal: only worth trying for real,
    # user-pasted company names (a generated fictional company would never
    # turn up real news). Any failure here is silent -- the generated signal
    # for that account is simply kept.
    news_used: List[str] = []
    if seed_companies:
        from signals.news import fetch_real_signals

        real_signals = fetch_real_signals({acc_id: acc.name for acc_id, acc in accounts.items()})
        if real_signals:
            signals = [
                sig
                for sig in signals
                if not (sig.account_id in real_signals and sig.signal_type == "portfolio_news")
            ]
            signals.extend(real_signals.values())
            news_used = list(real_signals.keys())

    result = {
        "accounts": accounts,
        "startups": startups,
        "signals": signals,
        "universe_source": universe_source,
        "signals_source": signals_source,
        "news_used": news_used,
        "source": "llm" if universe_source == "llm" and signals_source == "llm" else "fallback",
    }
    with _market_cache_lock:
        _market_cache[key] = result
    return result
