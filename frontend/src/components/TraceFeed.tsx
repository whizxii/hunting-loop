import { motion, AnimatePresence } from 'framer-motion'
import {
  CheckCircle2,
  FileDown,
  Flag,
  Newspaper,
  Swords,
  TrendingUp,
  UserPlus,
  Zap,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { TraceEntry } from '../lib/api'

const SIGNAL_ICON: Record<string, LucideIcon> = {
  new_fund: TrendingUp,
  new_hire: UserPlus,
  competitor_tool: Swords,
  report_download: FileDown,
  portfolio_news: Newspaper,
}

const TIER_TEXT: Record<'A' | 'B' | 'C', string> = {
  A: 'text-emerald-400',
  B: 'text-amber-400',
  C: 'text-rose-400',
}

function formatTime(ts: string): string {
  const match = ts.match(/T(\d{2}:\d{2})/)
  return match ? match[1] : ts
}

interface TraceRowProps {
  entry: TraceEntry
  index: number
}

function TraceRow({ entry, index }: TraceRowProps) {
  const rowMotion = {
    initial: { opacity: 0, y: 10 },
    animate: { opacity: 1, y: 0 },
    transition: { delay: index * 0.06, duration: 0.3, ease: 'easeOut' as const },
  }

  if (entry.status === 'duplicate') {
    return (
      <motion.div
        {...rowMotion}
        className="flex items-center gap-3 px-4 py-2.5 rounded-xl border border-white/5 bg-white/[0.02] text-white/40 text-sm"
      >
        <span className="text-[10px] font-mono tabular-nums w-10">{formatTime(entry.ts)}</span>
        <span className="text-[10px] uppercase tracking-wider border border-white/10 rounded-full px-2 py-0.5">
          dedupe
        </span>
        <span>{entry.signal_type}</span>
        <span className="text-white/25">·</span>
        <span>{entry.account_id}</span>
        <span className="text-white/25 ml-auto">already seen today, skipped</span>
      </motion.div>
    )
  }

  const Icon = SIGNAL_ICON[entry.signal_type] ?? Zap
  const tierColor = TIER_TEXT[entry.tier]

  return (
    <motion.div
      {...rowMotion}
      className="flex items-center gap-3 px-4 py-3 rounded-xl border border-white/10 bg-white/5 hover:bg-white/[0.07] transition-colors text-sm"
    >
      <span className="text-[10px] font-mono tabular-nums text-white/40 w-10">
        {formatTime(entry.ts)}
      </span>
      <Icon size={15} className="text-white/50 shrink-0" />
      <span className="font-medium text-white/90 w-32 truncate">{entry.account_name}</span>
      <span className="text-white/30 hidden sm:inline">{entry.signal_type}</span>

      <span className={`font-display font-semibold ml-auto ${tierColor}`}>
        {entry.score}
      </span>
      <span className={`text-[10px] uppercase tracking-wider ${tierColor}`}>
        tier {entry.tier}
      </span>

      <span
        className={`flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full border ${
          entry.gate_passed
            ? 'border-emerald-500/30 text-emerald-400'
            : 'border-amber-500/30 text-amber-400'
        }`}
      >
        {entry.gate_passed ? <CheckCircle2 size={11} /> : <Flag size={11} />}
        {entry.confidence.toFixed(2)}
      </span>
    </motion.div>
  )
}

interface TraceFeedProps {
  traces: TraceEntry[]
}

function TraceFeed({ traces }: TraceFeedProps) {
  return (
    <section className="border border-white/10 bg-white/5 backdrop-blur-md rounded-[28px] p-6 flex flex-col gap-3">
      <div className="text-[10px] uppercase tracking-wider text-white/40">Live trace</div>
      <div className="flex flex-col gap-2 max-h-[420px] overflow-y-auto pr-1">
        <AnimatePresence mode="popLayout">
          {traces.length === 0 ? (
            <div className="text-white/30 text-sm py-8 text-center">
              Click "Run Demo" to hunt.
            </div>
          ) : (
            traces.map((entry, i) => (
              <TraceRow key={`${entry.account_id}-${entry.ts}-${i}`} entry={entry} index={i} />
            ))
          )}
        </AnimatePresence>
      </div>
    </section>
  )
}

export default TraceFeed
