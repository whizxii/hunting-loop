import DarkMetricStrip from './primitives/DarkMetricStrip'
import type { Metrics } from '../lib/api'

interface ControlTowerProps {
  metrics: Metrics
}

const TIER_COLOR: Record<'A' | 'B' | 'C', string> = {
  A: '#34d399',
  B: '#fbbf24',
  C: '#fb7185',
}

const TIERS: Array<'A' | 'B' | 'C'> = ['A', 'B', 'C']

function ControlTower({ metrics }: ControlTowerProps) {
  const total = TIERS.reduce((sum, t) => sum + (metrics.tier_counts[t] ?? 0), 0) || 1

  return (
    <div className="flex flex-col gap-3">
      <DarkMetricStrip
        metrics={[
          { label: 'Signals processed', value: metrics.signals_processed },
          { label: 'Unique accounts', value: metrics.unique_accounts },
          { label: 'Drafts generated', value: metrics.drafts },
          { label: 'Gate pass rate', value: Math.round(metrics.gate_pass_rate * 100), suffix: '%' },
        ]}
      />
      <div className="dark-strip rounded-[24px] px-6 py-5 sm:px-10">
        <div className="relative flex flex-wrap items-center gap-3">
          <span className="shrink-0 text-[11px] uppercase tracking-wider text-white/50">Tier mix</span>
          <div className="flex h-2 min-w-[80px] flex-1 overflow-hidden rounded-full bg-white/10">
            {TIERS.map((t) => {
              const count = metrics.tier_counts[t] ?? 0
              if (count === 0) return null
              return (
                <div
                  key={t}
                  style={{ width: `${(count / total) * 100}%`, background: TIER_COLOR[t] }}
                  className="h-full transition-all"
                />
              )
            })}
          </div>
          <div className="flex gap-3">
            {TIERS.map((t) => (
              <span key={t} className="text-[11px] font-medium" style={{ color: TIER_COLOR[t] }}>
                {t}:{metrics.tier_counts[t] ?? 0}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

export default ControlTower
