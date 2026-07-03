import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Flag, Loader2, ShieldAlert } from 'lucide-react'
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
    <section className="border border-white/10 bg-white/5 backdrop-blur-md rounded-[28px] p-6 flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <div>
          <div className="text-[10px] uppercase tracking-wider text-white/40">
            Gate self-test — adversarial
          </div>
          <p className="text-sm text-white/60 mt-1">
            Feed the gate a draft naming a startup that doesn't exist. It should catch it.
          </p>
        </div>
        <button
          type="button"
          onClick={handleRun}
          disabled={isRunning}
          className="flex items-center gap-2 px-4 py-2 rounded-full text-sm font-medium border border-white/15 hover:bg-white/10 transition-colors disabled:opacity-60 shrink-0"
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
            className="border border-amber-500/30 bg-amber-500/10 rounded-2xl px-4 py-3 text-sm flex flex-col gap-1.5"
          >
            <div className="flex items-center gap-2 text-amber-300 font-medium">
              <Flag size={14} />
              fed a draft naming "{result.fake_entity}" (not in the data)
            </div>
            <div className="text-white/70">
              gate {result.passed ? 'PASS' : 'REVIEW'} (confidence {result.confidence.toFixed(2)})
            </div>
            {result.reasons.map((reason) => (
              <div key={reason} className="text-white/50 text-xs">
                → {reason}
              </div>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  )
}

export default GateSelfTest
