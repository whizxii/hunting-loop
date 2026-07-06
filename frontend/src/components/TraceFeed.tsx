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
import Disclaimer from './primitives/Disclaimer'
import GlassCard from './primitives/GlassCard'
import type { TraceEntry } from '../lib/api'

const SIGNAL_ICON: Record<string, LucideIcon> = {
  new_fund: TrendingUp,
  new_hire: UserPlus,
  competitor_tool: Swords,
  report_download: FileDown,
  portfolio_news: Newspaper,
}

const TIER_TEXT: Record<'A' | 'B' | 'C', string> = {
  A: 'text-emerald-600',
  B: 'text-amber-600',
  C: 'text-rose-600',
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
        className="flex items-center gap-3 rounded-xl border border-maze-black/5 bg-white/20 px-4 py-2.5 text-sm text-maze-gray"
      >
        <span className="w-10 font-mono text-[10px] tabular-nums">{formatTime(entry.ts)}</span>
        <span className="rounded-full border border-maze-black/10 px-2 py-0.5 text-[10px] uppercase tracking-wider">
          dedupe
        </span>
        <span>{entry.signal_type}</span>
        <span className="text-maze-black/20">·</span>
        <span>{entry.account_id}</span>
        <span className="ml-auto text-maze-black/20">already seen today, skipped</span>
      </motion.div>
    )
  }

  const Icon = SIGNAL_ICON[entry.signal_type] ?? Zap
  const tierColor = TIER_TEXT[entry.tier]

  return (
    <motion.div
      {...rowMotion}
      className="flex items-center gap-3 rounded-xl border border-maze-black/10 bg-white/40 px-4 py-3 text-sm transition-colors hover:bg-white/60"
    >
      <span className="w-10 font-mono text-[10px] tabular-nums text-maze-gray">{formatTime(entry.ts)}</span>
      <Icon size={15} className="shrink-0 text-maze-gray" />
      <span className="w-32 truncate font-medium text-maze-black">{entry.account_name}</span>
      <span className="hidden text-maze-gray sm:inline">{entry.signal_type}</span>

      <span className={`ml-auto font-display font-semibold ${tierColor}`}>{entry.score}</span>
      <span className={`text-[10px] uppercase tracking-wider ${tierColor}`}>tier {entry.tier}</span>

      <span
        className={`flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] ${
          entry.gate_passed ? 'border-emerald-500/30 text-emerald-600' : 'border-amber-500/30 text-amber-600'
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
    <GlassCard className="flex flex-col gap-3 p-6">
      <div className="flex items-center justify-between gap-3">
        <div className="text-[11px] uppercase tracking-wider text-maze-gray">Live trace</div>
        <Disclaimer
          now="Demo generates a realistic signal set, plus samples free public news for companies you paste in."
          unlock="Production connects paid signal sources (funding/hiring/intent data) and your CRM for full coverage."
        />
      </div>
      <div className="flex max-h-[420px] flex-col gap-2 overflow-y-auto pr-1">
        <AnimatePresence mode="popLayout">
          {traces.length === 0 ? (
            <div className="py-8 text-center text-sm text-maze-gray">Run a hunt to see the trace.</div>
          ) : (
            traces.map((entry, i) => (
              <TraceRow key={`${entry.account_id}-${entry.ts}-${i}`} entry={entry} index={i} />
            ))
          )}
        </AnimatePresence>
      </div>
    </GlassCard>
  )
}

export default TraceFeed
