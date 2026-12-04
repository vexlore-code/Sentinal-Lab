import { useEffect, useState } from 'react'
import { getJson } from './api'
import LifecycleBar from './components/LifecycleBar'
import IncidentBanner from './components/IncidentBanner'
import TimelineStrip from './components/TimelineStrip'
import KeyNumbers from './components/KeyNumbers'
import Ladder from './components/Ladder'
import AttributionPanel from './components/AttributionPanel'
import Exclusions from './components/Exclusions'
import { dateShort } from './lib/format'

function Message({ title, children, action }) {
  return (
    <section className="border-y border-line bg-surface px-5 py-4">
      <h2 className="text-[18px] font-semibold">{title}</h2>
      <div className="mt-1 text-[16px] text-muted">{children}</div>
      {action}
    </section>
  )
}

export default function App() {
  const [scenarios, setScenarios] = useState([])
  const [selected, setSelected] = useState(
    () => new URLSearchParams(window.location.search).get('scenario')?.toUpperCase() || '',
  )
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

  return (
    <div className="mx-auto max-w-[1280px] px-6 pb-14 pt-4">
      <header className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3 pb-3">
        <div className="flex items-baseline gap-4">
          <h1 className="text-[21px] font-semibold">Incident console</h1>
          <p className="text-[16px] text-muted">CHA-BAGAN OPS AI, payments team</p>
        </div>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          {slo && <p className="text-[16px] text-muted">{dateShort(slo.window.start)}</p>}
          <label className="flex items-center gap-2 text-[16px]">
            <span className="text-muted">Scenario</span>
            <select
              className="rounded border border-line bg-surface px-2 py-1 text-[16px] text-ink"
              value={selected}
              onChange={(event) => setSelected(event.target.value)}
              disabled={scenarios.length === 0}
            >
              {scenarios.length === 0 && <option>Loading…</option>}
              {scenarios.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.id} — {item.title}
                </option>
              ))}
            </select>
          </label>
        </div>
      </header>

      {error && (
        <Message
          title="The backend is not reachable"
          action={
            <button
              type="button"
              className="mt-3 rounded border border-bad/50 bg-surface px-3 py-1.5 text-[16px] font-medium text-bad"
              onClick={() => setReloadKey((key) => key + 1)}
            >
              Try again
            </button>
          }
        >
          <p>{error}</p>
          <p className="mt-1">
            Start it with{' '}
            <span className="font-mono">uvicorn backend.api.main:app --reload --port 8000</span>.
          </p>
        </Message>
      )}

      {loading && !error && <Message title="Loading">Reading the indicator and attribution…</Message>}

      {!loading && !error && slo && attribution && (
        <main className="space-y-4">
          <IncidentBanner slo={slo} attribution={attribution} />
          <LifecycleBar status={attribution.status} />
          <TimelineStrip attribution={attribution} window={slo.window} />
          <KeyNumbers slo={slo} />
          <Ladder slo={slo} />
          <AttributionPanel attribution={attribution} />
          <Exclusions slo={slo} />
        </main>
      )}
    </div>
  )
}
