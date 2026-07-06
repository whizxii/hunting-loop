/**
 * Typed fetch wrappers for the hunting-loop API (see ../../../api.py).
 * Plain functions, no generic fetch-hook abstraction.
 */

const API_URL = import.meta.env.VITE_API_URL

export type SourceKind = 'static' | 'llm' | 'fallback'

export interface HuntPreset {
  id: string
  label: string
  tagline: string
  mode: 'static' | 'generated'
}

export interface SignalTypeOption {
  id: string
  label: string
}

export interface HuntOptions {
  presets: HuntPreset[]
  signal_types: SignalTypeOption[]
}

export interface HuntIcp {
  market: string
  product: string
  description: string
  target_sectors: string[]
}

export interface HuntLead {
  account_id: string
  account_name: string
  sector: string
  score: number
  tier: 'A' | 'B' | 'C'
  fit: number
  density: number
  rationale: string | null
  fit_source: 'formula' | 'llm'
}

export type TraceEntry =
  | {
      status: 'duplicate'
      account_id: string
      signal_type: string
      ts: string
    }
  | {
      status: 'processed'
      account_id: string
      account_name: string
      signal_type: string
      ts: string
      contacts: number
      startups: number
      score: number
      tier: 'A' | 'B' | 'C'
      provider: string
      gate_passed: boolean
      confidence: number
      decision: string
      reasons: string[]
    }

export interface Metrics {
  signals_processed: number
  unique_accounts: number
  drafts: number
  tier_counts: Partial<Record<'A' | 'B' | 'C', number>>
  dispatched: number
  review_queued: number
  gate_pass_rate: number
}

export interface HuntMeta {
  icp_source: SourceKind
  universe_source: SourceKind
  signals_source: SourceKind
  news_used: string[]
}

export interface HuntState {
  icp: HuntIcp
  traces: TraceEntry[]
  leads: HuntLead[]
  metrics: Metrics
  meta: HuntMeta
}

export interface HuntRequestBody {
  icp_text?: string
  preset?: string
  companies?: string[]
  signal_types?: string[]
}

export interface DraftResult {
  account_id: string
  opener: string
  report: string
  confidence: number
  decision: 'dispatched' | 'review'
  reasons: string[]
  provider: string
}

export interface SelfTestResult {
  passed: boolean
  confidence: number
  reasons: string[]
  fake_entity: string
}

function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message
  return 'Unexpected error'
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  try {
    const res = await fetch(`${API_URL}${path}`, {
      headers: { 'content-type': 'application/json' },
      ...init,
    })
    if (!res.ok) {
      const body = await res.json().catch(() => ({}))
      throw new Error(body.detail ?? `${path} failed: HTTP ${res.status}`)
    }
    return (await res.json()) as T
  } catch (error: unknown) {
    throw new Error(errorMessage(error))
  }
}

export function getHuntOptions(): Promise<HuntOptions> {
  return request<HuntOptions>('/api/hunt/options')
}

export function runHunt(body: HuntRequestBody): Promise<HuntState> {
  return request<HuntState>('/api/hunt', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

type HuntStreamEvent =
  | { type: 'trace'; trace: TraceEntry }
  | { type: 'done'; payload: HuntState }

/**
 * Consumes the newline-delimited-JSON hunt stream, calling onTrace for each
 * signal as the backend actually processes it (real progress, not a fake
 * client-side stagger) and resolving with the final board. Any structural
 * failure (unsupported streaming, network hiccup, malformed line) rejects --
 * callers should fall back to the plain runHunt() so a hunt never stalls.
 */
export async function runHuntStream(
  body: HuntRequestBody,
  onTrace: (trace: TraceEntry) => void,
): Promise<HuntState> {
  const res = await fetch(`${API_URL}/api/hunt/stream`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok || !res.body) {
    throw new Error(`hunt stream failed: HTTP ${res.status}`)
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let finalState: HuntState | null = null

  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    let newlineIndex = buffer.indexOf('\n')
    while (newlineIndex !== -1) {
      const line = buffer.slice(0, newlineIndex).trim()
      buffer = buffer.slice(newlineIndex + 1)
      if (line) {
        const event = JSON.parse(line) as HuntStreamEvent
        if (event.type === 'trace') onTrace(event.trace)
        else finalState = event.payload
      }
      newlineIndex = buffer.indexOf('\n')
    }
  }

  if (!finalState) throw new Error('hunt stream ended without a final board')
  return finalState
}

export function getHuntDraft(accountId: string): Promise<DraftResult> {
  return request<DraftResult>(`/api/hunt/draft/${encodeURIComponent(accountId)}`)
}

export function runGateSelfTest(): Promise<SelfTestResult> {
  return request<SelfTestResult>('/api/gate/self-test', { method: 'POST' })
}
