import { useEffect, useState } from 'react'
import { getState, type DashboardState } from './lib/api'

function App() {
  const [state, setState] = useState<DashboardState | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getState()
      .then(setState)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'failed to load'))
  }, [])

  if (error) {
    return <div className="p-8 text-brand-red font-body">Error: {error}</div>
  }

  return (
    <div className="min-h-screen bg-obsidian text-white font-body p-8">
      <h1 className="font-display text-2xl mb-4">CVC Hunting Loop — data check</h1>
      <pre className="text-xs bg-obsidian-light p-4 rounded-xl overflow-auto">
        {state ? JSON.stringify(state, null, 2) : 'loading...'}
      </pre>
    </div>
  )
}

export default App
