import { count, percent } from '../lib/format'
import Icon from './Icon'

export default function CanaryCard({ canary }) {
  if (!canary) return null
  const stats = [
    ['Canary requests', count(canary.canary_requests)],
    ['Canary failures', count(canary.canary_failures)],
    ['Canary failure rate', percent(canary.canary_failure_rate, 1)],
    ['Stable failure rate', percent(canary.stable_failure_rate, 2)],
  ]
  const unhealthy = canary.canary_failures > 0
  return (
    <section
      className="dashboard-panel canary-panel"
      aria-label="Canary health"
      style={{
        borderLeft: `3px solid ${unhealthy ? 'var(--color-bad)' : 'var(--color-good)'}`,
      }}
    >
      <div className="panel-heading">
        <h2>
          <Icon name="activity" size={18} /> Canary health
        </h2>
        {canary.version && <span className="panel-meta">{canary.version}</span>}
      </div>
      <div className="canary-stats">
        {stats.map(([label, value]) => (
          <div key={label}>
            <span>{label}</span>
            <strong className="tabular">{value}</strong>
          </div>
        ))}
      </div>
      <p className="canary-summary">{canary.summary}</p>
    </section>
  )
}
