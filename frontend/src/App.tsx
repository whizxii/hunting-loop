import { useEffect, useState } from 'react'
import ControlTower from './components/ControlTower'
import GateSelfTest from './components/GateSelfTest'
import Header from './components/Header'
import LeadsTable from './components/LeadsTable'
import TraceFeed from './components/TraceFeed'
import { getState, runDemo, type DashboardState, type IcpId } from './lib/api'

const LEGEND = [
  'real: scoring / gate / orchestration',
  'mocked (free-default): enrichment / dispatch',
  'drafts: live Groq on expand',
]

function App() {
  const [state, setState] = useState<DashboardState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isRunning, setIsRunning] = useState(false)

  useEffect(() => {
    getState()
      .then(setState)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'failed to load'))
  }, [])

  const handleRunDemo = (icp: IcpId): void => {
    setIsRunning(true)
    setError(null)
    runDemo(icp)
      .then(setState)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'failed to run demo'))
      .finally(() => setIsRunning(false))
  }

  return (
    <div className="min-h-screen bg-obsidian text-white font-body px-4 py-6 sm:px-8">
      <div className="max-w-5xl mx-auto flex flex-col gap-5">
        <Header icp={state?.icp ?? null} isRunning={isRunning} onRunDemo={handleRunDemo} />

        {error && (
          <div className="border border-rose-500/30 bg-rose-500/10 text-rose-300 rounded-2xl px-4 py-3 text-sm">
            {error}
          </div>
        )}

        {state && (
          <>
            <ControlTower metrics={state.metrics} />
            <TraceFeed traces={state.traces} />
            <LeadsTable leads={state.leads} />
            <GateSelfTest />
          </>
        )}

        <footer className="flex flex-wrap gap-x-4 gap-y-1 justify-center text-[11px] text-white/30 py-2">
          {LEGEND.map((item) => (
            <span key={item}>{item}</span>
          ))}
        </footer>
      </div>
    </div>
  )
}

export default App
