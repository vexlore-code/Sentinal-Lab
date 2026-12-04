import Icon from './Icon'

const NAV = [
  { id: 'overview', label: 'Dashboard', icon: 'grid' },
  { id: 'incidents', label: 'Incidents', icon: 'alert' },
  { id: 'service-map', label: 'Service map', icon: 'network' },
  { id: 'slo', label: 'SLO & error budgets', icon: 'gauge' },
  { id: 'evidence', label: 'Evidence explorer', icon: 'search' },
  { id: 'remediation', label: 'Remediation', icon: 'tool' },
  { id: 'agent', label: 'Agent activity', icon: 'cpu', disabled: true },
  { id: 'audit', label: 'Audit history', icon: 'history' },
]

export default function Sidebar({
  activePage,
  setPage,
  collapsed,
  setCollapsed,
  theme,
  toggleTheme,
  health,
  onReset,
  busy,
}) {
  return (
    <aside className={`sidebar ${collapsed ? 'is-collapsed' : ''}`}>
      <div className="sidebar-brand">
        <button
          className="brand-home"
          onClick={() => setPage('overview')}
          aria-label="CHA-BAGAN dashboard"
        >
          <span className="brand-mark">
            <i />
            <i />
            <i />
          </span>
          <span className="brand-name">
            CHA-BAGAN<span>Ops AI</span>
          </span>
        </button>
        <button
          className="collapse-button"
          onClick={() => setCollapsed(!collapsed)}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!collapsed}
        >
          <Icon name="panel" size={16} />
        </button>
      </div>
      <nav className="sidebar-nav" aria-label="Main navigation">
        {NAV.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`nav-link ${activePage === item.id ? 'active' : ''}`}
            disabled={item.disabled}
            title={item.disabled ? `${item.label} — coming soon` : item.label}
            aria-label={
              item.disabled ? `${item.label} — coming soon` : item.label
            }
            aria-current={activePage === item.id ? 'page' : undefined}
            onClick={() => setPage(item.id)}
          >
            <Icon name={item.icon} size={17} />
            <span className="nav-label">{item.label}</span>
            {item.disabled && <span className="nav-soon">Soon</span>}
          </button>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <div className="workspace-card">
          <div className="workspace-title">
            <Icon name="shield" size={17} /> Your on-call workspace{' '}
            <span>Live</span>
          </div>
          <p>Observe. Understand. Recover.</p>
          <div className="workspace-status">
            <span
              className={`connection-dot ${health === 'ok' ? 'connected' : ''}`}
            />
            {health === 'ok'
              ? 'Backend connected'
              : health === 'down'
                ? 'Backend offline'
                : 'Connecting…'}
          </div>
          <button
            className="button button-dark"
            onClick={() => setPage('service-map')}
          >
            View service map
          </button>
        </div>
        <button
          type="button"
          className="theme-control"
          onClick={toggleTheme}
          aria-label={
            theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'
          }
        >
          <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={17} />
          <span className="nav-label">Dark mode</span>
          <span
            className={`theme-switch ${theme === 'dark' ? 'on' : ''}`}
            aria-hidden="true"
          >
            <i />
          </span>
        </button>
        <button
          type="button"
          className="theme-control reset-demo-button"
          onClick={onReset}
          disabled={Boolean(busy)}
          aria-label="Reset demo"
        >
          <Icon name="refresh" size={17} />
          <span className="nav-label">Reset demo</span>
        </button>
        <div className="workspace-caption">
          <Icon name="shield" size={16} />
          <span className="nav-label">Evidence before action</span>
        </div>
      </div>
      <div className="sidebar-profile">
        <span className="profile-avatar">OC</span>
        <div className="profile-name">
          On-call engineer<span>Incident commander</span>
        </div>
        <Icon name="more" size={17} />
      </div>
    </aside>
  )
}
