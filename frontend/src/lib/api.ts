/**
 * Typed fetch wrappers for the hunting-loop dashboard API (see ../../../api.py).
 * Plain functions, no generic fetch-hook abstraction -- four endpoints don't
 * warrant one.
 */

const API_URL = import.meta.env.VITE_API_URL

export type IcpId = 'cvc' | 'alt'

export interface IcpInfo {
  id: IcpId
  file: string
  market: string
}

export interface Lead {
  account_id: string
  account_name: string
  sector: string
  score: number
  tier: 'A' | 'B' | 'C'
  fit: number
  density: number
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

export interface DashboardState {
  icp: IcpInfo
  traces: TraceEntry[]
  leads: Lead[]
  metrics: Metrics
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

export function getState(): Promise<DashboardState> {
  return request<DashboardState>('/api/state')
}

export function runDemo(icp?: IcpId): Promise<DashboardState> {
  return request<DashboardState>('/api/demo/run', {
    method: 'POST',
    body: JSON.stringify(icp ? { icp } : {}),
  })
}

export function getDraft(accountId: string): Promise<DraftResult> {
  return request<DraftResult>(`/api/draft/${encodeURIComponent(accountId)}`)
}

export function runGateSelfTest(): Promise<SelfTestResult> {
  return request<SelfTestResult>('/api/gate/self-test', { method: 'POST' })
}
