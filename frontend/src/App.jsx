import { useEffect, useState } from 'react'
import { postJson } from './api'
import useResource from './hooks/useResource'
import Sidebar from './components/Sidebar'
import { TopBar } from './components/TopBar'
import OverviewPage from './pages/OverviewPage'
import IncidentsPage from './pages/IncidentsPage'
import SloPage from './pages/SloPage'
import ServiceMapPage from './pages/ServiceMapPage'
import EvidencePageRoute from './pages/EvidencePageRoute'
import RemediationPage from './pages/RemediationPage'
import AuditHistoryPage from './pages/AuditHistoryPage'
import AgentPage from './pages/AgentPage'
import AdvancedPage from './pages/AdvancedPage'
import PlatformPage from './pages/PlatformPage'
import ResourceState from './components/ResourceState'
import { Modal } from './components/DecisionDialog'
import Icon from './components/Icon'

export default function App() {
  const [requestedScenario, setSelected] = useState(
    () =>
      new URLSearchParams(window.location.search)
        .get('scenario')
        ?.toUpperCase() || '',
  )
  const [reloadKey, setReloadKey] = useState(0)
  const [page, setPage] = useState('overview')
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [theme, setTheme] = useState(
    () => localStorage.getItem('theme') || 'light',
  )
  const [evidenceFilter, setEvidenceFilter] = useState({
    kind: 'all',
    query: '',
  })
  const [busy, setBusy] = useState(null)
  const [identity, setIdentity] = useState({ actor: '', role: 'operator' })
  const [resetOpen, setResetOpen] = useState(false)
  const [resetError, setResetError] = useState('')
  const scenarios = useResource('/scenarios', reloadKey)
  const health = useResource('/health', reloadKey)
  const selected = requestedScenario || scenarios.data?.scenarios[0]?.id || ''
  const base = selected ? `/scenarios/${encodeURIComponent(selected)}` : null
  const slo = useResource(base && `${base}/slo`, reloadKey)
  const attribution = useResource(base && `${base}/attribution`, reloadKey)
  const impact = useResource(base && `${base}/impact`, reloadKey)
  const incident = useResource(base && `${base}/incident`, reloadKey)
  const history = useResource(
    incident.data?.incident_id
      ? `/incidents/${encodeURIComponent(incident.data.incident_id)}/history`
      : null,
    reloadKey,
  )

  useEffect(() => {
    window.scrollTo(0, 0)
    document.getElementById('main-content')?.scrollTo(0, 0)
  }, [page, selected, reloadKey])

  useEffect(() => {
    if (!selected) return
    const url = new URL(window.location.href)
    url.searchParams.set('scenario', selected)
    window.history.replaceState(null, '', url)
  }, [selected])
  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    localStorage.setItem('theme', theme)
  }, [theme])
  function onIncidentChange(value) {
    incident.setData(value)
    history.reload()
  }
  function openEvidence(filter) {
    setEvidenceFilter(filter)
    setPage('evidence')
  }
  async function resetDemo() {
    setBusy('reset')
    setResetError('')
    try {
      await postJson('/demo/reset')
      try {
        for (const key of Object.keys(sessionStorage))
          if (key.startsWith('recovery-key:')) sessionStorage.removeItem(key)
      } catch {
        /* Data reload still succeeds without storage access. */
      }
      setReloadKey((value) => value + 1)
      setResetOpen(false)
    } catch (error) {
      setResetError(error.message)
    } finally {
      setBusy(null)
    }
  }
  const pageTitles = {
    overview: 'Highlights',
    incidents: 'Incidents',
    'service-map': 'Service map',
    slo: 'SLO & error budgets',
    evidence: 'Evidence explorer',
    remediation: 'Remediation',
    audit: 'Audit history',
    agent: 'Agent activity',
    advanced: 'Advanced telemetry',
    platform: 'Platform health',
  }
  function renderPage() {
    switch (page) {
      case 'platform':
        return <PlatformPage />
      case 'advanced':
        return <AdvancedPage />
      case 'agent':
        return (
          <AgentPage
            key={`${selected}-${reloadKey}`}
            incidentResource={incident}
            onIncidentChange={onIncidentChange}
          />
        )
      case 'overview':
        return (
          <OverviewPage
            slo={slo.data}
            attribution={attribution.data}
            sloResource={slo}
            attributionResource={attribution}
            impactResource={impact}
            incidentResource={incident}
            historyResource={history}
            setPage={setPage}
            onOpenEvidence={openEvidence}
          />
        )
      case 'remediation':
        return (
          <RemediationPage
            key={`${selected}-${reloadKey}`}
            incidentResource={incident}
            historyResource={history}
            onIncidentChange={onIncidentChange}
            busy={busy}
            setBusy={setBusy}
            identity={identity}
            setIdentity={setIdentity}
          />
        )
      case 'audit':
        return (
          <AuditHistoryPage
            incidentResource={incident}
            historyResource={history}
          />
        )
      case 'slo':
        return (
          <ResourceState title="SLO & error budgets" resource={slo}>
            {slo.data && <SloPage slo={slo.data} />}
          </ResourceState>
        )
      case 'evidence':
        return (
          <ResourceState title="Evidence explorer" resource={attribution}>
            {attribution.data && (
              <EvidencePageRoute
                attribution={attribution.data}
                filter={evidenceFilter}
                onFilterChange={setEvidenceFilter}
              />
            )}
          </ResourceState>
        )
      case 'service-map':
        return (
          <ResourceState title="Service map" resource={attribution}>
            {attribution.data && (
              <ResourceState title="Service indicators" resource={slo}>
                {slo.data && !['advanced','platform'].includes(page) && (
                  <ServiceMapPage
                    slo={slo.data}
                    attribution={attribution.data}
                  />
                )}
              </ResourceState>
            )}
          </ResourceState>
        )
      case 'incidents':
        return (
          <ResourceState title="Incident indicators" resource={slo}>
            {slo.data && (
              <ResourceState
                title="Incident attribution"
                resource={attribution}
              >
                {attribution.data && (
                  <IncidentsPage
                    slo={slo.data}
                    attribution={attribution.data}
                  />
                )}
              </ResourceState>
            )}
          </ResourceState>
        )
      default:
        return (
          <div className="card resource-state">
            <h2>{pageTitles[page] || page}</h2>
            <p>This module is not available yet.</p>
          </div>
        )
    }
  }
  return (
    <div className="app-backdrop">
      <a className="skip-link" href="#main-content">
        Skip to dashboard
      </a>
      <div
        className={`app-shell ${['overview', 'remediation', 'audit'].includes(page) ? 'recovery-shell' : ''}`}
      >
        <Sidebar
          activePage={page}
          setPage={setPage}
          collapsed={sidebarCollapsed}
          setCollapsed={setSidebarCollapsed}
          theme={theme}
          toggleTheme={() =>
            setTheme((value) => (value === 'dark' ? 'light' : 'dark'))
          }
          health={health.error ? 'down' : health.data ? 'ok' : null}
          onReset={() => {
            setResetError('')
            setResetOpen(true)
          }}
          busy={busy}
        />
        <div className="app-main">
          <TopBar
            context={page === 'advanced' ? {headline:'Advanced telemetry and recovery',detail:'Select an advanced scenario and observation window below.'} : page === 'platform' ? {headline:'Platform health',detail:'API, worker, queue and self-SLO observations.'} : undefined}
            scenarios={scenarios.data?.scenarios || []}
            selected={selected}
            setSelected={setSelected}
            health={health.error ? 'down' : health.data ? 'ok' : null}
            slo={slo.data}
            error={slo.error}
            setPage={setPage}
            busy={busy}
          />
          <main
            id="main-content"
            className={`main-content ${page === 'overview' ? 'overview-content' : ''}`}
            tabIndex={-1}
          >
            <div className="page-heading">
              <h2>{pageTitles[page] || page}</h2>
              {slo.data && !['advanced','platform'].includes(page) && (
                <span className="window-caption">
                  Scenario {slo.data.scenario} ·{' '}
                  {slo.data.window.start.slice(0, 10)} ·{' '}
                  {slo.data.window.start.slice(11, 16)}–
                  {slo.data.window.end.slice(11, 16)}
                </span>
              )}
              <button
                className="button refresh-button"
                onClick={() => setReloadKey((value) => value + 1)}
                disabled={Boolean(busy)}
              >
                <Icon name="refresh" size={15} />
                Refresh data
              </button>
            </div>
            {scenarios.error && (
              <div className="recovery-notice warning" role="status">
                Scenarios: Not available.{' '}
                <button className="button" onClick={scenarios.reload}>
                  Try again
                </button>
              </div>
            )}
            {renderPage()}
            <footer className="main-footer">
              <span>Cha-Bagan Ops AI</span>
              <span>Clarity at every stage of the incident.</span>
            </footer>
          </main>
        </div>
        {resetOpen && (
          <Modal
            title="Reset demo?"
            busy={busy === 'reset'}
            onDismiss={() => setResetOpen(false)}
          >
            <p className="reset-description">
              This clears the saved demo incidents, actions and history, then
              reseeds every scenario. The current demo progress will be
              replaced.
            </p>
            {resetError && (
              <div className="recovery-notice warning" role="alert">
                Not available. {resetError}
              </div>
            )}
            <div className="dialog-actions">
              <button
                className="button"
                disabled={Boolean(busy)}
                onClick={() => setResetOpen(false)}
              >
                Cancel
              </button>
              <button
                className="button button-danger"
                disabled={Boolean(busy)}
                onClick={resetDemo}
              >
                {busy === 'reset' ? 'Resetting…' : 'Reset demo'}
              </button>
            </div>
          </Modal>
        )}
      </div>
    </div>
  )
}
