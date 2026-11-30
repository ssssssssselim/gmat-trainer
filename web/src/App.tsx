import { useEffect, useState } from 'react'
import './App.css'

type Health = { status: string; db: boolean; items: number | null }

function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetch('/api/health')
      .then((r) => r.json())
      .then(setHealth)
      .catch((e) => setError(String(e)))
  }, [])

  return (
    <main>
      <h1>GMAT Trainer</h1>
      {error && <p>Server not reachable: {error}</p>}
      {health && (
        <p>
          Server: {health.status}. Database: {health.db ? `${health.items} items` : 'not built yet'}.
        </p>
      )}
    </main>
  )
}

export default App
