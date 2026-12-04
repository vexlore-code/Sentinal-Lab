import { count, ratePercent, times, percentSmall, percent } from '../lib/format'
import Icon from './Icon'

function MiniChart({ type, values }) {
  const maximum = Math.max(...values, 1)
  if (type === 'bars')
    return (
      <span className="mini-bars" aria-hidden="true">
        {values.map((value, i) => (
          <i key={i} style={{ height: Math.max(4, (value / maximum) * 44) }} />
        ))}
      </span>
    )
  if (type === 'budget')
    return (
      <span className="mini-budget" aria-hidden="true">
        <i />
        <i />
        <i />
        <i />
      </span>
    )
  const line = values
    .map(
      (value, i) =>
        `${i === 0 ? 'M' : 'L'}${4 + (i * 62) / Math.max(1, values.length - 1)} ${44 - (value / maximum) * 40}`,
    )
    .join(' ')
  return (
    <svg
      className="mini-line"
      width="70"
      height="48"
      viewBox="0 0 70 48"
      fill="none"
      aria-hidden="true"
    >
      <path
        d={
          type === 'objective'
            ? 'M5 4v32q0 6 6 6h52M9 15c10-30 18 38 30 16s15-10 23-17M15 25h48'
            : line
        }
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </svg>
  )
}

export default function KpiRow({ slo }) {
  const { indicator, budget } = slo
  const stats = [
    {
      label: 'User-visible error rate',
      icon: 'activity',
      value: ratePercent(indicator.error_rate),
      detail: `${count(indicator.errors)} of ${count(indicator.total)} requests`,
      visual: 'bars',
      badge:
        indicator.single_window_burn >= 1 ? 'Above target' : 'Within target',
      warning: indicator.single_window_burn >= 1,
    },
    {
      label: 'Current burn rate',
      icon: 'flame',
      value: times(indicator.single_window_burn),
      detail: 'Relative to the allowed error rate',
      visual: 'line',
      badge: indicator.single_window_burn >= 1 ? 'Elevated' : 'Healthy',
      warning: indicator.single_window_burn >= 1,
    },
    {
      label: 'Service objective',
      icon: 'shield',
      value: percent(indicator.objective, 1),
      detail: `${budget.window_days}-day window · ${indicator.service}`,
      visual: 'objective',
      badge: 'SLO',
    },
    {
      label: 'Error budget used',
      icon: 'gauge',
      value: percentSmall(budget.consumed_fraction),
      detail: `${percentSmall(budget.remaining_fraction)} remaining`,
      visual: 'budget',
      badge: 'This window',
    },
  ]
  return (
    <div className="kpi-grid">
      {stats.map((stat) => (
        <section className="kpi-card" key={stat.label} aria-label={stat.label}>
          <div className="kpi-label">
            <Icon name={stat.icon} size={16} />
            <span>{stat.label}</span>
            <span className={`stat-tag ${stat.warning ? 'warning' : ''}`}>
              {stat.badge}
            </span>
          </div>
          <div className="kpi-number-row">
            <strong className="tabular">{stat.value}</strong>
            <MiniChart
              type={stat.visual}
              values={[...slo.tiers].reverse().map((t) => t.short_burn)}
            />
          </div>
          <p>{stat.detail}</p>
        </section>
      ))}
    </div>
  )
}
