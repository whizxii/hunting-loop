import { motion } from 'framer-motion'
import { Loader2, Play, Radar } from 'lucide-react'
import type { IcpId, IcpInfo } from '../lib/api'

const STAGES = ['signal', 'enrich', 'score', 'personalize', 'gate', 'dispatch']

const MARKETS: { id: IcpId; label: string }[] = [
  { id: 'cvc', label: 'CVC' },
  { id: 'alt', label: 'Dev-Tools' },
]

interface HeaderProps {
  icp: IcpInfo | null
  isRunning: boolean
  onRunDemo: (icp: IcpId) => void
}

function Header({ icp, isRunning, onRunDemo }: HeaderProps) {
  return (
    <header className="border border-white/10 bg-white/5 backdrop-blur-md rounded-[28px] p-6 flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-2xl bg-gradient-to-br from-brand-orange via-brand-red to-brand-dark flex items-center justify-center shadow-brand-glow">
            <Radar size={20} className="text-white" />
          </div>
          <div>
            <h1 className="font-display font-semibold text-xl tracking-tight">Hunting Loop</h1>
            <p className="text-xs text-white/40 tracking-wide">
              {STAGES.join('  →  ')}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex rounded-full border border-white/15 bg-obsidian-light p-1">
            {MARKETS.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => onRunDemo(m.id)}
                disabled={isRunning}
                className={`px-4 py-1.5 rounded-full text-sm font-medium transition-colors disabled:opacity-50 ${
                  icp?.id === m.id
                    ? 'bg-white text-obsidian'
                    : 'text-white/60 hover:text-white'
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>

          <motion.button
            type="button"
            whileTap={{ scale: 0.96 }}
            onClick={() => onRunDemo(icp?.id ?? 'cvc')}
            disabled={isRunning}
            className="flex items-center gap-2 px-5 py-2 rounded-full font-semibold text-sm bg-gradient-to-br from-brand-orange via-brand-red to-brand-dark shadow-brand-glow disabled:opacity-70"
          >
            {isRunning ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <Play size={16} />
            )}
            {isRunning ? 'Running…' : 'Run Demo'}
          </motion.button>
        </div>
      </div>

      <div className="flex items-center justify-between text-xs text-white/40">
        <span>
          market: <span className="text-white/70">{icp?.market ?? '—'}</span>
        </span>
        <span className="tracking-wide">
          pipeline: deterministic · drafts: live Groq
        </span>
      </div>
    </header>
  )
}

export default Header
