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
import ResourceState from './components/ResourceState'
import { Modal } from './components/DecisionDialog'
import Icon from './components/Icon'
import HumanReview from './components/HumanReview'
import { EvidenceProvider } from './components/EvidenceDialog'
import AgentActivityPage from './pages/AgentActivityPage'

export default function App() {
  const [selected, setSelected] = useState(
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
  const scenarios = useResource('/scenarios?include_extensions=true', reloadKey)
  const health = useResource('/health', reloadKey)
  const agentSettings = useResource('/agent/settings', reloadKey)
  const base = selected ? `/scenarios/${encodeURIComponent(selected)}` : null
  const slo = useResource(base && `${base}/slo`, reloadKey)
  const attribution = useResource(base && `${base}/attribution`, reloadKey)
  const analysis = useResource(base && `${base}/analysis`, reloadKey)
  const impact = useResource(base && `${base}/impact`, reloadKey)
  const incident = useResource(base && `${base}/incident`, reloadKey)
  const history = useResource(
    incident.data?.incident_id
      ? `/incidents/${encodeURIComponent(incident.data.incident_id)}/history`
      : null,
    reloadKey,
  )
  const reloadIncident = incident.reload
  useEffect(() => {
    if (analysis.data?.budget_stopped) reloadIncident()
  }, [analysis.data?.analysis_id, analysis.data?.budget_stopped, reloadIncident])

  useEffect(() => {
    window.scrollTo(0, 0)
    document.getElementById('main-content')?.scrollTo(0, 0)
  }, [page, selected, reloadKey])

  useEffect(() => {
    if (!selected && scenarios.data?.scenarios.length)
      setSelected(scenarios.data.scenarios[0].id)
  }, [scenarios.data, selected])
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
  }
  function renderPage() {
    switch (page) {
      case 'overview':
        return (
          <OverviewPage
            slo={slo.data}
            attribution={attribution.data}
            sloResource={slo}
            attributionResource={attribution}
            analysisResource={analysis}
            reviewControls={<HumanReview incident={incident.data} analysis={analysis.data} attribution={attribution.data} identity={identity} onIdentity={setIdentity} onChange={value => { onIncidentChange(value); attribution.reload(); analysis.reload() }} />}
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
            analysisResource={analysis}
            busy={busy}
            agentSettings={agentSettings.data}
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
      case 'agent':
        return <AgentActivityPage scenario={selected} incidentResource={incident} analysisResource={analysis} settingsResource={agentSettings} identity={identity} onIdentity={setIdentity} onSettingsChange={value => { agentSettings.setData(value); analysis.reload(); history.reload() }} onAnalysisChange={value => { analysis.setData(value); history.reload() }} />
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
                {slo.data && (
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
    <EvidenceProvider scenario={selected}>
    <div className="app-backdrop">
      <a className="skip-link" href="#main-content">
        Skip to dashboard
      </a>
      <div
        className={`app-shell ${['overview', 'remediation', 'audit', 'agent'].includes(page) ? 'recovery-shell' : ''}`}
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
          health={health.data ? 'ok' : health.error ? 'down' : null}
          onReset={() => {
            setResetError('')
            setResetOpen(true)
          }}
          busy={busy}
        />
        <div className="app-main">
          <TopBar
            scenarios={scenarios.data?.scenarios || []}
            selected={selected}
            setSelected={setSelected}
            health={health.data ? 'ok' : health.error ? 'down' : null}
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
              {slo.data && (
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
            {agentSettings.data?.kill_switch && <div className="recovery-notice warning global-kill-notice" role="status"><strong>Kill switch on.</strong> Every incident is in L0 observe mode. Execution is refused and recorded.</div>}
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
    </EvidenceProvider>
  )
}
