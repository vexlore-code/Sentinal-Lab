import { useEffect, useState } from 'react'
import { getJson } from './api'
import Sidebar from './components/Sidebar'
import { TopBar } from './components/TopBar'
import OverviewPage from './pages/OverviewPage'
import IncidentsPage from './pages/IncidentsPage'
import SloPage from './pages/SloPage'
import ServiceMapPage from './pages/ServiceMapPage'
import EvidencePageRoute from './pages/EvidencePageRoute'
import Icon from './components/Icon'

function PlaceholderPage({ title, description }) {
  return (
    <div className="card flex h-64 flex-col items-center justify-center gap-2 text-center">
      <p className="text-[16px] font-semibold text-[var(--color-ink)]">
        {title}
      </p>
      <p className="max-w-md text-[13.5px] text-[var(--color-muted)]">
        {description}
      </p>
      <span className="mt-2 rounded-full border border-[var(--color-line)] px-3 py-1 text-[12px] text-[var(--color-muted)]">
        Not yet built — arrives with R3–R17
      </span>
    </div>
  )
}

function ErrorBanner({ error, onRetry }) {
  return (
    <div className="card border-[var(--color-bad)]/40 bg-[var(--color-bad-2)] px-5 py-4">
      <p className="font-semibold text-[var(--color-bad)]">
        {error.status === 404
          ? 'Scenario not found'
          : error.status
            ? 'Unable to load scenario'
            : 'Backend not reachable'}
      </p>
      <p className="mt-1 break-words text-[13.5px] text-[var(--color-ink-2)]">
        {error.message}
      </p>
      <p className="mt-1 text-[13px] text-[var(--color-muted)]">
        {error.status === 404
          ? 'Choose an available scenario from the selector above.'
          : 'Check the connection and try again.'}
      </p>
      <button
        type="button"
        onClick={onRetry}
        className="mt-3 rounded-md border border-[var(--color-bad)]/40 bg-[var(--color-surface)] px-3 py-1.5 text-[13.5px] font-medium text-[var(--color-bad)]"
      >
        Try again
      </button>
    </div>
  )
}

export default function App() {
  const [scenarios, setScenarios] = useState([])
  const [selected, setSelected] = useState(
    () =>
      new URLSearchParams(window.location.search)
        .get('scenario')
        ?.toUpperCase() || '',
  )
  const [slo, setSlo] = useState(null)
  const [attribution, setAttribution] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [page, setPage] = useState('overview')
  const [evidenceFilter, setEvidenceFilter] = useState({
    kind: 'all',
    query: '',
  })
  function openEvidence(filter) {
    setEvidenceFilter(filter)
    setPage('evidence')
  }
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [theme, setTheme] = useState(() => {
    if (typeof window !== 'undefined') {
      return localStorage.getItem('theme') || 'light'
    }
    return 'light'
  })
  const [health, setHealth] = useState(null)

  useEffect(() => {
    if (!selected) return
    const url = new URL(window.location.href)
    url.searchParams.set('scenario', selected)
    window.history.replaceState(null, '', url)
  }, [selected])

  // Apply theme class to <html>
  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    localStorage.setItem('theme', theme)
  }, [theme])

  const toggleTheme = () => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))

  // Check health
  useEffect(() => {
    getJson('/health')
      .then(() => setHealth('ok'))
      .catch(() => setHealth('down'))
  }, [reloadKey])

  // Load scenario list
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
          setError(err)
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [reloadKey])

  // Load selected scenario
  useEffect(() => {
    if (!selected) return undefined
    let cancelled = false
    setLoading(true)
    setError(null)
    Promise.all([
      getJson(`/scenarios/${selected}/slo`),
      getJson(`/scenarios/${selected}/attribution`),
    ])
      .then(([sloBody, attrBody]) => {
        if (cancelled) return
        setSlo(sloBody)
        setAttribution(attrBody)
        setLoading(false)
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err)
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [selected, reloadKey])

  function renderPage() {
    if (error)
      return (
        <ErrorBanner error={error} onRetry={() => setReloadKey((k) => k + 1)} />
      )
    if (loading || !slo || !attribution) {
      return (
        <div className="card flex h-64 items-center justify-center gap-3 text-[var(--color-muted)]">
          <span className="animate-spin">
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            >
              <path d="M21 12a9 9 0 1 1-6.219-8.56" />
            </svg>
          </span>
          <span className="text-[14px]">Loading scenario {selected}…</span>
        </div>
      )
    }
    switch (page) {
      case 'overview':
        return (
          <OverviewPage
            slo={slo}
            attribution={attribution}
            setPage={setPage}
            onOpenEvidence={openEvidence}
          />
        )
      case 'incidents':
        return <IncidentsPage slo={slo} attribution={attribution} />
      case 'service-map':
        return <ServiceMapPage slo={slo} attribution={attribution} />
      case 'slo':
        return <SloPage slo={slo} />
      case 'evidence':
        return (
          <EvidencePageRoute
            key={attribution.scenario}
            attribution={attribution}
            filter={evidenceFilter}
            onFilterChange={setEvidenceFilter}
          />
        )
      default:
        return (
          <PlaceholderPage
            title={
              page.charAt(0).toUpperCase() + page.slice(1).replace(/-/g, ' ')
            }
            description="This module is not yet implemented — it will be added with the corresponding R-stage."
          />
        )
    }
  }

  const PAGE_TITLES = {
    overview: 'Highlights',
    incidents: 'Incidents',
    'service-map': 'Service map',
    slo: 'SLO & Error budgets',
    evidence: 'Evidence explorer',
  }

  return (
    <div className="app-backdrop">
      <a className="skip-link" href="#main-content">
        Skip to dashboard
      </a>
      <div className="app-shell">
        <Sidebar
          activePage={page}
          setPage={setPage}
          collapsed={sidebarCollapsed}
          setCollapsed={setSidebarCollapsed}
          theme={theme}
          toggleTheme={toggleTheme}
          health={health}
        />
        <div className="app-main">
          <TopBar
            scenarios={scenarios}
            selected={selected}
            setSelected={setSelected}
            health={health}
            slo={!loading && slo?.scenario === selected ? slo : null}
            error={error}
            setPage={setPage}
          />
          <main
            id="main-content"
            className={`main-content ${page === 'overview' ? 'overview-content' : ''}`}
            tabIndex={-1}
          >
            <div className="page-heading">
              <h2>{PAGE_TITLES[page] || page}</h2>
              {slo && (
                <span className="window-caption">
                  Scenario {slo.scenario} · {slo.window.start.slice(0, 10)} ·{' '}
                  {slo.window.start.slice(11, 16)}–
                  {slo.window.end.slice(11, 16)}
                </span>
              )}
              <button
                type="button"
                className="button refresh-button"
                onClick={() => setReloadKey((k) => k + 1)}
                disabled={loading}
              >
                <Icon
                  name="refresh"
                  size={15}
                  className={loading ? 'animate-spin' : ''}
                />
                {loading ? 'Refreshing…' : 'Refresh data'}
              </button>
            </div>
            {renderPage()}
            <footer className="main-footer">
              <span>CHA-BAGAN OPS AI</span>
              <span>Clarity at every stage of the incident.</span>
            </footer>
          </main>
        </div>
      </div>
    </div>
  )
}
