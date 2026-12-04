import { useEffect, useState } from 'react'
import { getJson } from './api'
import LifecycleBar from './components/LifecycleBar'
import SloPanel from './components/SloPanel'
import AttributionPanel from './components/AttributionPanel'

function StatusCard({ title, children, tone = 'neutral' }) {
  const tones = {
    neutral: 'border-line bg-surface',
    error: 'border-bad/30 bg-bad-soft',
  }
  return (
    <section className={`rounded-xl border p-6 ${tones[tone]}`}>
      <h2 className={`text-lg font-semibold ${tone === 'error' ? 'text-bad' : ''}`}>{title}</h2>
      <div className="mt-2 text-[15px] text-muted">{children}</div>
    </section>
  )
}

export default function App() {
  const [scenarios, setScenarios] = useState([])
  const [selected, setSelected] = useState('')
  const [slo, setSlo] = useState(null)
  const [attribution, setAttribution] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let cancelled = false
    getJson('/scenarios')
      .then((body) => {
        if (cancelled) return
        setScenarios(body.scenarios)
        setSelected((current) => current || body.scenarios[0]?.id || '')
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message)
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [reloadKey])

  useEffect(() => {
    if (!selected) return undefined
    let cancelled = false
    setLoading(true)
    setError(null)
    Promise.all([
      getJson(`/scenarios/${selected}/slo`),
      getJson(`/scenarios/${selected}/attribution`),
    ])
      .then(([sloBody, attributionBody]) => {
        if (cancelled) return
        setSlo(sloBody)
        setAttribution(attributionBody)
        setLoading(false)
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message)
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [selected, reloadKey])

  const current = scenarios.find((item) => item.id === selected)

  return (
    <div className="mx-auto max-w-6xl px-4 pb-12 pt-8 md:px-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Incident commander</h1>
          <p className="text-[15px] text-muted">
            CHA-BAGAN OPS AI · observe and attribute first, then plan and repair.
          </p>
        </div>
        <label className="flex items-center gap-3 text-[15px]">
          <span className="text-muted">Scenario</span>
          <select
            className="rounded-lg border border-line bg-surface px-3 py-2 text-[15px] text-ink"
            value={selected}
            onChange={(event) => setSelected(event.target.value)}
            disabled={scenarios.length === 0}
          >
            {scenarios.length === 0 && <option>No scenarios loaded</option>}
            {scenarios.map((item) => (
              <option key={item.id} value={item.id}>
                {item.id} — {item.title}
              </option>
            ))}
          </select>
        </label>
      </header>

      <main className="mt-6 space-y-6">
        {error && (
          <StatusCard title="The backend is not reachable" tone="error">
            <p>{error}</p>
            <p className="mt-1">
              Start it with <span className="font-mono">uvicorn backend.api.main:app --reload --port 8000</span>.
            </p>
            <button
              type="button"
              className="mt-3 rounded-lg border border-bad/40 bg-surface px-4 py-2 text-[15px] text-bad"
              onClick={() => setReloadKey((key) => key + 1)}
            >
              Try again
            </button>
          </StatusCard>
        )}

        {loading && !error && (
          <StatusCard title="Loading">
            <p>Fetching the indicator and attribution{current ? ` for scenario ${current.id}` : ''}…</p>
          </StatusCard>
        )}

        {!loading && !error && slo && attribution && (
          <>
            <LifecycleBar status={attribution.status} />
            <SloPanel slo={slo} />
            <AttributionPanel attribution={attribution} />
          </>
        )}
      </main>
    </div>
  )
}
