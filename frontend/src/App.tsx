import { useEffect, useState } from 'react'
import AmbientBlobs from './components/primitives/AmbientBlobs'
import Reveal from './components/primitives/Reveal'
import ControlTower from './components/ControlTower'
import GateSelfTest from './components/GateSelfTest'
import Header from './components/Header'
import HuntRun from './components/HuntRun'
import LeadsTable from './components/LeadsTable'
import SetupPanel from './components/SetupPanel'
import TraceFeed from './components/TraceFeed'
import {
  getHuntOptions,
  runHunt,
  runHuntStream,
  type HuntOptions,
  type HuntRequestBody,
  type HuntState,
  type TraceEntry,
} from './lib/api'

const LEGEND = [
  'real: scoring reasoning / gate / orchestration',
  'generated (free + example): target universe / signals',
  'drafts: live Groq on expand',
]

function App() {
  const [options, setOptions] = useState<HuntOptions | null>(null)
  const [state, setState] = useState<HuntState | null>(null)
  const [activePreset, setActivePreset] = useState<string | null>('cvc')
  const [error, setError] = useState<string | null>(null)
  const [isHunting, setIsHunting] = useState(false)
  const [liveTraces, setLiveTraces] = useState<TraceEntry[]>([])

  useEffect(() => {
    getHuntOptions()
      .then(setOptions)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'failed to load options'))

    runHunt({ preset: 'cvc' })
      .then(setState)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'failed to load'))
  }, [])

  const handleHunt = (body: HuntRequestBody): void => {
    setIsHunting(true)
    setError(null)
    setActivePreset(body.preset ?? null)
    setLiveTraces([])

    runHuntStream(body, (trace) => setLiveTraces((prev) => [...prev, trace]))
      .then(setState)
      .catch(() => {
        // Streaming unsupported or interrupted -- the hunt itself still
        // completes via the plain, non-streamed endpoint. Never stalls.
        return runHunt(body).then(setState)
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'failed to hunt'))
      .finally(() => setIsHunting(false))
  }

  return (
    <div className="min-h-screen px-4 py-6 font-body text-maze-black sm:px-8">
      <AmbientBlobs />
      <div className="mx-auto flex max-w-5xl flex-col gap-5">
        <Header icp={state?.icp ?? null} />

        <SetupPanel
          options={options}
          activePreset={activePreset}
          isHunting={isHunting}
          onHunt={handleHunt}
        />

        {error && (
          <div className="rounded-2xl border border-rose-500/30 bg-rose-500/5 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        {isHunting && (
          <>
            <Reveal viewport={false}>
              <HuntRun count={liveTraces.length} />
            </Reveal>
            {liveTraces.length > 0 && (
              <Reveal viewport={false} delay={0.06}>
                <TraceFeed traces={liveTraces} />
              </Reveal>
            )}
          </>
        )}

        {!isHunting && state && (
          <>
            <Reveal viewport={false}>
              <ControlTower metrics={state.metrics} />
            </Reveal>
            <Reveal viewport={false} delay={0.06}>
              <TraceFeed traces={state.traces} />
            </Reveal>
            <Reveal viewport={false} delay={0.12}>
              <LeadsTable leads={state.leads} newsAccountIds={state.meta.news_used} />
            </Reveal>
            <Reveal viewport={false} delay={0.18}>
              <GateSelfTest />
            </Reveal>
          </>
        )}

        <footer className="flex flex-wrap justify-center gap-x-4 gap-y-1 py-2 text-[11px] text-maze-gray/70">
          {LEGEND.map((item) => (
            <span key={item}>{item}</span>
          ))}
        </footer>
      </div>
    </div>
  )
}

export default App
