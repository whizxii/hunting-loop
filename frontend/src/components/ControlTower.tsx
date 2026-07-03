import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import type { Metrics } from '../lib/api'

const TIER_COLOR: Record<'A' | 'B' | 'C', string> = {
  A: 'bg-emerald-500',
  B: 'bg-amber-500',
  C: 'bg-rose-500',
}

interface StatTileProps {
  label: string
  value: number
  suffix?: string
}

function useCountUp(target: number, durationMs = 500): number {
  const [value, setValue] = useState(0)

  useEffect(() => {
    const start = performance.now()
    let frame: number

    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / durationMs)
      setValue(Math.round(target * (1 - (1 - progress) ** 3)))
      if (progress < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [target, durationMs])

  return value
}

function StatTile({ label, value, suffix = '' }: StatTileProps) {
  const displayed = useCountUp(value)
  return (
    <div className="border border-white/10 bg-white/5 rounded-2xl px-4 py-3 flex-1 min-w-[110px]">
      <div className="text-[10px] uppercase tracking-wider text-white/40">{label}</div>
      <div className="font-display text-2xl font-semibold mt-1">
        {displayed}
        {suffix}
      </div>
    </div>
  )
}

interface ControlTowerProps {
  metrics: Metrics
}

function ControlTower({ metrics }: ControlTowerProps) {
  const tierTotal = (metrics.tier_counts.A ?? 0) + (metrics.tier_counts.B ?? 0) + (metrics.tier_counts.C ?? 0)

  return (
    <section className="border border-white/10 bg-white/5 backdrop-blur-md rounded-[28px] p-6 flex flex-col gap-4">
      <div className="flex flex-wrap gap-3">
        <StatTile label="Signals" value={metrics.signals_processed} />
        <StatTile label="Accounts" value={metrics.unique_accounts} />
        <StatTile label="Drafts" value={metrics.drafts} />
        <StatTile label="Gate pass-rate" value={Math.round(metrics.gate_pass_rate * 100)} suffix="%" />
        <StatTile label="Dispatched" value={metrics.dispatched} />
        <StatTile label="Review-queued" value={metrics.review_queued} />
      </div>

      <div>
        <div className="text-[10px] uppercase tracking-wider text-white/40 mb-1.5">
          Tier distribution
        </div>
        <div className="flex h-2.5 rounded-full overflow-hidden bg-white/5">
          {(['A', 'B', 'C'] as const).map((tier) => {
            const count = metrics.tier_counts[tier] ?? 0
            const pct = tierTotal ? (count / tierTotal) * 100 : 0
            return (
              <motion.div
                key={tier}
                initial={{ width: 0 }}
                animate={{ width: `${pct}%` }}
                transition={{ duration: 0.5, ease: 'easeOut' }}
                className={TIER_COLOR[tier]}
                title={`Tier ${tier}: ${count}`}
              />
            )
          })}
        </div>
        <div className="flex gap-4 mt-1.5 text-[11px] text-white/50">
          {(['A', 'B', 'C'] as const).map((tier) => (
            <span key={tier} className="flex items-center gap-1.5">
              <span className={`w-1.5 h-1.5 rounded-full ${TIER_COLOR[tier]}`} />
              Tier {tier}: {metrics.tier_counts[tier] ?? 0}
            </span>
          ))}
        </div>
      </div>
    </section>
  )
}

export default ControlTower
