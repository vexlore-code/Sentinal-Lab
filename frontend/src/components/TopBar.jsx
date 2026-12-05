import { useState } from 'react'
import Icon from './Icon'
import { ratePercent, times } from '../lib/format'

const PAGES = [
  { id: 'overview', label: 'Dashboard', icon: 'grid' },
  { id: 'incidents', label: 'Incidents', icon: 'alert' },
  { id: 'service-map', label: 'Service map', icon: 'network' },
  { id: 'slo', label: 'SLO & error budgets', icon: 'gauge' },
  { id: 'evidence', label: 'Evidence explorer', icon: 'search' },
  { id: 'remediation', label: 'Remediation', icon: 'tool' },
  { id: 'audit', label: 'Audit history', icon: 'history' },
]

function incidentSummary(slo, selected, error) {
  if (error)
    return {
      headline: 'Scenario data unavailable',
      detail: 'Try again or choose another scenario.',
    }
  if (!slo) {
    return {
      headline: 'Loading the current incident…',
      detail: 'Reading the latest telemetry for the selected scenario.',
    }
  }
  const { indicator } = slo
  const burn = indicator.single_window_burn
  const withinBudget = burn < 1
  const headline = withinBudget
    ? `Error rate ${ratePercent(indicator.error_rate)} — the error budget is holding.`
    : `Error rate ${ratePercent(indicator.error_rate)} and burning the error budget ${times(burn)} too fast.`
  const detail = `Scenario ${selected || slo.scenario} · ${slo.title} · ${slo.window.start.slice(11, 16)}–${slo.window.end.slice(11, 16)} (+06:00)`
  return { headline, detail }
}

export function TopBar({
  scenarios,
  selected,
  setSelected,
  health,
  slo,
  setPage,
  error,
  busy,
}) {
  const [query, setQuery] = useState('')
  const summary = incidentSummary(slo, selected, error)
  const results = PAGES.filter((page) =>
    page.label.toLowerCase().includes(query.trim().toLowerCase()),
  )
  function navigate(id) {
    setPage(id)
    setQuery('')
  }
  return (
    <header className="topbar">
      <div className="welcome-copy">
        <h1>{summary.headline}</h1>
        <p>{summary.detail}</p>
      </div>
      <div className="topbar-actions">
        <button
          className={`icon-button health-button ${health === 'ok' ? 'is-connected' : ''}`}
          onClick={() => navigate('service-map')}
          aria-label={
            health === 'ok'
              ? 'Backend connected. View service map'
              : 'View service map'
          }
          title={health === 'ok' ? 'Backend connected' : 'Check service map'}
        >
          <Icon name="activity" />
        </button>
        <button
          className="icon-button notification-button"
          onClick={() => navigate('incidents')}
          aria-label="View current incident"
        >
          <Icon name="bell" />
          {slo?.indicator.single_window_burn >= 1 && (
            <span className="notification-dot" />
          )}
        </button>
        <div
          className="global-search"
          onBlur={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget)) setQuery('')
          }}
        >
          <Icon name="search" size={17} />
          <input
            aria-label="Search dashboard pages"
            placeholder="Search pages…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setQuery('')
              if (e.key === 'Enter' && results[0]) navigate(results[0].id)
            }}
          />
          {query && (
            <div className="search-results">
              {results.length ? (
                results.map((page) => (
                  <button key={page.id} onClick={() => navigate(page.id)}>
                    <Icon name={page.icon} size={16} />
                    {page.label}
                  </button>
                ))
              ) : (
                <p>No matching pages.</p>
              )}
            </div>
          )}
        </div>
        <label className="scenario-picker">
          <span>Scenario</span>
          <select
            aria-label="Scenario"
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
            disabled={!scenarios.length || Boolean(busy)}
          >
            {!scenarios.length && <option>Loading…</option>}
            {selected &&
              scenarios.length > 0 &&
              !scenarios.some((s) => s.id === selected) && (
                <option value={selected} disabled>
                  {selected} · unavailable
                </option>
              )}
            {scenarios.map((s) => (
              <option key={s.id} value={s.id}>
                {s.id} · {s.title}
              </option>
            ))}
          </select>
        </label>
      </div>
    </header>
  )
}
