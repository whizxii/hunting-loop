import { useState } from 'react'
import { Info } from 'lucide-react'

interface DisclaimerProps {
  now: string
  unlock: string
}

/** Small, tasteful "what it does now -> what unlocks best output" chip for
 * every mocked/limited seam (scraping, AI model, enrichment). Honesty over
 * hiding it: the point is to be clear about what's real vs. illustrative. */
function Disclaimer({ now, unlock }: DisclaimerProps) {
  const [open, setOpen] = useState(false)

  return (
    <div className="inline-block text-left">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-1 text-[11px] text-maze-gray transition-colors hover:text-brand-orange"
      >
        <Info size={11} />
        how this works
      </button>
      {open && (
        <div className="mt-1.5 max-w-xs rounded-xl border border-white/70 bg-white/70 px-3 py-2 text-[11px] leading-relaxed text-maze-gray">
          <span className="font-medium text-maze-black">Now: </span>
          {now}
          <br />
          <span className="font-medium text-brand-orange">Best output: </span>
          {unlock}
        </div>
      )}
    </div>
  )
}

export default Disclaimer
