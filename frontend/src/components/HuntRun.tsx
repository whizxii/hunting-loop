import { Loader2 } from 'lucide-react'
import GlassCard from './primitives/GlassCard'

interface HuntRunProps {
  count: number
}

/** Shown while a hunt is streaming -- the count reflects signals the backend
 * has actually finished processing so far, not a client-side fake stagger. */
function HuntRun({ count }: HuntRunProps) {
  return (
    <GlassCard className="flex items-center gap-3 px-6 py-4">
      <Loader2 size={16} className="animate-spin text-brand-orange" />
      <span className="text-sm text-maze-black">
        Hunting live — <span className="font-display font-semibold">{count}</span> signal
        {count === 1 ? '' : 's'} processed so far
      </span>
    </GlassCard>
  )
}

export default HuntRun
