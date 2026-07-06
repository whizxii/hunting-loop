import { Radar } from 'lucide-react'
import type { HuntIcp } from '../lib/api'

const STAGES = ['signal', 'enrich', 'score', 'personalize', 'gate', 'dispatch']

interface HeaderProps {
  icp: HuntIcp | null
}

function Header({ icp }: HeaderProps) {
  return (
    <header className="flex flex-col gap-3">
      <div className="flex items-center gap-3">
        <div
          className="flex h-10 w-10 items-center justify-center rounded-2xl shadow-[var(--shadow-brand-glow)]"
          style={{ background: 'linear-gradient(135deg, #FF9F43, #FF6B00 50%, #FF3800)' }}
        >
          <Radar size={20} className="text-white" />
        </div>
        <div>
          <h1 className="font-display text-xl font-semibold tracking-tight text-maze-black">Hunting Loop</h1>
          <p className="text-xs tracking-wide text-maze-gray">{STAGES.join('  →  ')}</p>
        </div>
      </div>
      {icp && (
        <p className="text-xs text-maze-gray">
          currently hunting: <span className="text-maze-black">{icp.market}</span>
        </p>
      )}
    </header>
  )
}

export default Header
