import { useState } from 'react'
import Icon from './Icon'

const PAGES = [
  { id: 'overview', label: 'Dashboard', icon: 'grid' },
  { id: 'incidents', label: 'Incidents', icon: 'alert' },
  { id: 'service-map', label: 'Service map', icon: 'network' },
  { id: 'slo', label: 'SLO & error budgets', icon: 'gauge' },
  { id: 'evidence', label: 'Evidence explorer', icon: 'search' },
]

export function TopBar({
  scenarios,
  selected,
  setSelected,
  health,
  slo,
  setPage,
}) {
  const [query, setQuery] = useState('')
  const results = PAGES.filter((page) =>
    page.label.toLowerCase().includes(query.toLowerCase()),
  )
  function navigate(id) {
    setPage(id)
    setQuery('')
  }
  return (
    <header className="topbar">
      <div className="welcome-copy">
        <h1>Welcome back, operator!</h1>
        <p>A little clarity for your next on-call decision.</p>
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
        <div className="global-search">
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
            disabled={!scenarios.length}
          >
            {!scenarios.length && <option>Loading…</option>}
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
