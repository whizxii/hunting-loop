import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Flag, Loader2, ShieldAlert } from 'lucide-react'
import GlassCard from './primitives/GlassCard'
import { runGateSelfTest, type SelfTestResult } from '../lib/api'

function GateSelfTest() {
  const [result, setResult] = useState<SelfTestResult | null>(null)
  const [isRunning, setIsRunning] = useState(false)

  const handleRun = (): void => {
    setIsRunning(true)
    runGateSelfTest()
      .then(setResult)
      .catch(() => setResult(null))
      .finally(() => setIsRunning(false))
  }

  return (
    <GlassCard className="flex flex-col gap-3 p-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <div className="text-[11px] uppercase tracking-wider text-maze-gray">
            Gate self-test — adversarial
          </div>
          <p className="mt-1 text-sm text-maze-black/70">
            Feed the gate a draft naming a startup that doesn't exist. It should catch it.
          </p>
        </div>
        <button
          type="button"
          onClick={handleRun}
          disabled={isRunning}
          className="flex shrink-0 items-center gap-2 rounded-full border border-maze-black/15 px-4 py-2 text-sm font-medium transition-colors hover:bg-maze-black/5 disabled:opacity-60"
        >
          {isRunning ? <Loader2 size={14} className="animate-spin" /> : <ShieldAlert size={14} />}
          Run adversarial test
        </button>
      </div>

      <AnimatePresence>
        {result && (
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            className="flex flex-col gap-1.5 rounded-2xl border border-amber-500/30 bg-amber-500/5 px-4 py-3 text-sm"
          >
            <div className="flex items-center gap-2 font-medium text-amber-700">
              <Flag size={14} />
              fed a draft naming "{result.fake_entity}" (not in the data)
            </div>
            <div className="text-maze-black/70">
              gate {result.passed ? 'PASS' : 'REVIEW'} (confidence {result.confidence.toFixed(2)})
            </div>
            {result.reasons.map((reason) => (
              <div key={reason} className="text-xs text-maze-gray">
                → {reason}
              </div>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </GlassCard>
  )
}

export default GateSelfTest
