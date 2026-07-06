import { useEffect, useRef, useState } from 'react'

interface Metric {
  label: string
  value: number
  suffix?: string
}

interface DarkMetricStripProps {
  metrics: Metric[]
}

/** Count-up on value change, eased with requestAnimationFrame. */
function useCountUp(target: number, duration = 700): number {
  const [value, setValue] = useState(target)
  const prev = useRef(target)

  useEffect(() => {
    const from = prev.current
    const to = target
    if (from === to) return
    let raf = 0
    const start = performance.now()

    const tick = (now: number): void => {
      const t = Math.min(1, (now - start) / duration)
      const eased = 1 - (1 - t) * (1 - t) * (1 - t)
      setValue(Math.round(from + (to - from) * eased))
      if (t < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    prev.current = to
    return () => cancelAnimationFrame(raf)
  }, [target, duration])

  return value
}

function MetricTile({ label, value, suffix = '' }: Metric) {
  const animated = useCountUp(value)
  return (
    <div className="flex flex-col gap-1.5">
      <span className="font-display text-3xl font-bold tabular-nums tracking-tight text-white sm:text-4xl">
        {animated}
        {suffix}
      </span>
      <span className="text-[11px] uppercase tracking-wider text-white/50">{label}</span>
    </div>
  )
}

/** The pilot system's dark #212121 metric block: an orange radial glow behind
 * big Space Grotesk numbers over gray labels -- the cream<->dark rhythm. */
function DarkMetricStrip({ metrics }: DarkMetricStripProps) {
  return (
    <div className="dark-strip rounded-[24px] px-6 py-8 sm:px-10 sm:py-10">
      <div className="relative grid grid-cols-2 gap-6 sm:grid-cols-4">
        {metrics.map((m) => (
          <MetricTile key={m.label} {...m} />
        ))}
      </div>
    </div>
  )
}

export default DarkMetricStrip
