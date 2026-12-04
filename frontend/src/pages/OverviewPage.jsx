import { useId, useState } from 'react'
import IncidentHeadline from '../components/IncidentHeadline'
import LifecycleStepper from '../components/LifecycleStepper'
import TimelineStrip from '../components/TimelineStrip'
import KpiRow from '../components/KpiRow'
import AttributionPanel from '../components/AttributionPanel'
import ExclusionsPanel from '../components/ExclusionsPanel'
import CanaryCard from '../components/CanaryCard'
import ShedRateCard from '../components/ShedRateCard'
import Icon from '../components/Icon'
import ImpactPanel from '../components/ImpactPanel'
import ResourceState from '../components/ResourceState'
import AnalysisPanel from '../components/AnalysisPanel'
import { EvidenceId } from '../components/EvidenceDialog'
import { StatusBadge } from '../components/StatusBadge'
import {
  count,
  times,
  percent,
  ratePercent,
  minutesNote,
  parseDetail,
} from '../lib/format'

function BurnChart({ slo }) {
  const gradientId = useId()
  const [windowType, setWindowType] = useState('short')
  const [active, setActive] = useState(null)
  const tiers = [...slo.tiers].reverse()
  const values = tiers.map((t) => t[`${windowType}_burn`])
  const peak = Math.max(0, ...values)
  const step = 10 ** Math.floor(Math.log10(peak || 1)) / 2
  const max = Math.ceil(peak / step) * step || 1
  const width = 640,
    height = 210
  const points = values.map((value, i) => ({
    x: 10 + (i * (width - 20)) / Math.max(1, values.length - 1),
    y: height - (value / max) * height,
    value,
    tier: tiers[i],
  }))
  const line = points.map((p) => `${p.x},${p.y}`).join(' ')
  const current = active === null ? null : points[active]
  return (
    <section
      className="dashboard-panel burn-panel"
      aria-label="Burn-rate overview"
    >
      <div className="panel-heading">
        <div>
          <h2>Burn-rate overview</h2>
          <p>Your service's burn across evaluated alert windows.</p>
        </div>
        <label className="chart-picker">
          <select
            aria-label="Burn chart window type"
            value={windowType}
            onChange={(e) => {
              setWindowType(e.target.value)
              setActive(null)
            }}
          >
            <option value="short">Short windows</option>
            <option value="long">Long windows</option>
          </select>
        </label>
      </div>
      <div className="burn-chart">
        <div className="chart-y-axis">
          {[1, 0.75, 0.5, 0.25, 0].map((ratio) => (
            <span key={ratio}>{Number((max * ratio).toPrecision(3))}×</span>
          ))}
        </div>
        <div className="chart-plot">
          <div className="chart-grid" aria-hidden="true">
            {[0, 1, 2, 3, 4].map((i) => (
              <i key={i} />
            ))}
          </div>
          <svg
            viewBox={`0 0 ${width} ${height}`}
            preserveAspectRatio="none"
            role="group"
            aria-label={`${windowType} window burn rates. ${slo.long_window_assumption}`}
          >
            <defs>
              <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#ff9a3d" stopOpacity=".85" />
                <stop offset="100%" stopColor="#ff9a3d" stopOpacity=".015" />
              </linearGradient>
            </defs>
            <polygon
              points={`10,${height} ${line} ${width - 10},${height}`}
              fill={`url(#${gradientId})`}
            />
            <polyline
              points={line}
              fill="none"
              stroke="#f28b27"
              strokeWidth="2"
              vectorEffect="non-scaling-stroke"
            />
            {current && (
              <line
                x1={current.x}
                x2={current.x}
                y1={current.y}
                y2={height}
                stroke="#f28b27"
                strokeWidth="1"
                vectorEffect="non-scaling-stroke"
              />
            )}
            {points.map((p, i) => (
              <g key={p.tier.tier}>
                <circle
                  cx={p.x}
                  cy={p.y}
                  r={current === p ? 5 : 3}
                  fill={current === p ? '#f28b27' : 'var(--color-surface)'}
                  stroke="#f28b27"
                  strokeWidth="1.5"
                  vectorEffect="non-scaling-stroke"
                />
                <circle
                  className="chart-point-target"
                  cx={p.x}
                  cy={p.y}
                  r="14"
                  fill="transparent"
                  tabIndex="0"
                  role="button"
                  aria-label={`${p.tier[`${windowType}_window`]} window: ${times(p.value)} burn`}
                  onMouseEnter={() => setActive(i)}
                  onClick={() => setActive(i)}
                  onFocus={() => setActive(i)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      setActive(i)
                    }
                  }}
                />
              </g>
            ))}
          </svg>
          {current && (
            <div
              className="chart-tooltip"
              style={{
                left: `clamp(70px, ${(current.x / width) * 100}%, calc(100% - 70px))`,
                top: 0,
              }}
            >
              <span>
                {current.tier[`${windowType}_window`]} alert window{' '}
                <span className="tooltip-label">Burn</span>
              </span>
              <strong>{times(current.value)}</strong>
              <i />
            </div>
          )}
          <div className="chart-x-axis">
            {tiers.map((t) => (
              <span key={t.tier}>{t[`${windowType}_window`]}</span>
            ))}
          </div>
        </div>
      </div>
      <div className="chart-footnote">
        <span className="legend-dot orange" /> Evaluated burn rate{' '}
        <span>Window comparison · {slo.long_window_mode}</span>
      </div>
    </section>
  )
}

function RequestBreakdown({ slo }) {
  const excluded = (rule) =>
    slo.exclusions
      .filter((e) => e.rule === rule)
      .reduce((sum, e) => sum + e.removed, 0)
  const canary = excluded('canary-route')
  const other = slo.exclusions.reduce((sum, e) => sum + e.removed, 0) - canary
  const parts = [
    {
      label: 'Successful',
      value: slo.indicator.total - slo.indicator.errors,
      color: '#ff9b3f',
    },
    {
      label: 'User-visible failures',
      value: slo.indicator.errors,
      color: '#e94fc1',
    },
    { label: 'Canary excluded', value: canary, color: '#47a5eb' },
    { label: 'Other exclusions', value: other, color: '#7960e8' },
  ]
  const total = parts.reduce((sum, p) => sum + p.value, 0)
  const circumference = 2 * Math.PI * 76
  let offset = 0
  const segments = parts.map((part) => {
    const length = total ? (part.value / total) * circumference : 0
    const segment = { ...part, length, offset }
    offset += length
    return segment
  })
  return (
    <section
      className="dashboard-panel request-panel"
      aria-label="Request breakdown"
    >
      <div className="panel-heading">
        <h2>
          <Icon name="chart" size={18} /> Request breakdown
        </h2>
        <span className="panel-meta">This window</span>
      </div>
      <div className="donut-wrap">
        <svg
          viewBox="0 0 200 200"
          role="img"
          aria-label={parts
            .map((p) => `${p.label}: ${count(p.value)}`)
            .join(', ')}
        >
          <circle
            cx="100"
            cy="100"
            r="76"
            fill="none"
            stroke="var(--color-line)"
            strokeWidth="23"
          />
          {segments
            .filter((s) => s.value > 0)
            .map((s) => (
              <circle
                key={s.label}
                cx="100"
                cy="100"
                r="76"
                fill="none"
                stroke={s.color}
                strokeWidth="23"
                strokeDasharray={`${Math.max(0, s.length - 2)} ${circumference - Math.max(0, s.length - 2)}`}
                strokeDashoffset={-s.offset}
                transform="rotate(-90 100 100)"
              />
            ))}
          <circle
            cx="100"
            cy="100"
            r="89"
            fill="none"
            stroke="var(--color-surface)"
            strokeWidth="1"
          />
        </svg>
        <div className="donut-center">
          <span>Total requests</span>
          <strong className="tabular">{count(total)}</strong>
          <small>
            {slo.window.start.slice(11, 16)}–{slo.window.end.slice(11, 16)} ·
            UTC+6
          </small>
        </div>
      </div>
      <div className="donut-legend">
        {parts.map((part) => (
          <div key={part.label}>
            <span className="legend-dot" style={{ background: part.color }} />
            <span>
              {part.label}: <b>{ratePercent(total ? part.value / total : 0)}</b>
            </span>
          </div>
        ))}
      </div>
    </section>
  )
}

function AlertTable({ slo, setPage }) {
  const [filter, setFilter] = useState('all')
  const [ascending, setAscending] = useState(false)
  const rows = [...slo.tiers]
    .filter(
      (t) => filter === 'all' || (filter === 'firing' ? t.firing : !t.firing),
    )
    .sort((a, b) => (ascending ? a.factor - b.factor : b.factor - a.factor))
  return (
    <section className="dashboard-panel alert-panel">
      <div className="panel-heading">
        <h2>
          <Icon name="clock" size={18} /> Alert windows
        </h2>
        <div className="table-actions">
          <button
            className="button button-small"
            onClick={() => setAscending(!ascending)}
            aria-label={`Sort threshold ${ascending ? 'descending' : 'ascending'}`}
          >
            <Icon name="sort" size={15} />
            <span>Sort</span>
          </button>
          <label className="filter-picker">
            <Icon name="filter" size={15} />
            <select
              aria-label="Filter alert windows"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            >
              <option value="all">All tiers</option>
              <option value="firing">Firing</option>
              <option value="pending">Not firing</option>
            </select>
          </label>
        </div>
      </div>
      <div className="table-scroll">
        <table className="overview-table">
          <thead>
            <tr>
              <th>Alert tier</th>
              <th>Windows</th>
              <th>Threshold</th>
              <th>Status</th>
              <th>Page estimate</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((tier) => (
              <tr key={tier.tier}>
                <td>
                  <span
                    className="legend-dot"
                    style={{
                      background: ['#e94fc1', '#47a5eb', '#ff9b3f', '#7960e8'][
                        slo.tiers.findIndex((t) => t.tier === tier.tier) % 4
                      ],
                    }}
                  />
                  <button className="table-link" onClick={() => setPage('slo')}>
                    Tier {tier.tier} · {tier.action}
                  </button>
                </td>
                <td>
                  {tier.long_window} / {tier.short_window}
                </td>
                <td className="tabular">{times(tier.factor)}</td>
                <td>
                  <span
                    className={`table-status ${tier.firing ? 'danger' : tier.blocked_by_long_window ? 'pending' : 'healthy'}`}
                  >
                    {tier.firing
                      ? 'Firing'
                      : tier.blocked_by_long_window
                        ? 'Long window low'
                        : 'Below threshold'}
                  </span>
                </td>
                <td
                  className="page-estimate"
                  title={tier.page_estimate_text || undefined}
                >
                  {tier.firing
                    ? 'Firing now'
                    : tier.would_page_minutes != null
                      ? `~${minutesNote(tier.would_page_minutes)}`
                      : 'Not at current rate'}
                </td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan="5" className="table-empty">
                  No alert tiers match this filter.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="table-footer">
        <span>Both windows must exceed their threshold.</span>
        <button onClick={() => setPage('slo')}>
          View SLO details <Icon name="chevron" size={13} />
        </button>
      </div>
    </section>
  )
}

function QuickReview({ attribution, onOpenEvidence }) {
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState('all')
  const evidence = attribution.evidence.filter(
    (e) =>
      (kind === 'all' || e.kind === kind) &&
      `${e.id} ${e.detail}`.toLowerCase().includes(query.trim().toLowerCase()),
  )
  const first = evidence[0]
  const detail = first ? parseDetail(first.detail) : null
  const preview = detail
    ? [
        detail.lead,
        detail.metric && `${detail.metric.key}: ${detail.metric.value}`,
        ...detail.pairs.slice(0, 2).map((p) => `${p.key}: ${p.value}`),
      ]
        .filter(Boolean)
        .join(' · ')
    : ''
  const kinds = [
    ['all', 'All', 'grid'],
    ['metric', 'Metrics', 'chart'],
    ['log', 'Logs', 'log'],
    ['span', 'Spans', 'trace'],
  ]
  return (
    <section className="dashboard-panel quick-review">
      <div className="panel-heading">
        <div>
          <h2>Quick review</h2>
          <p>A closer look at the evidence behind the incident.</p>
        </div>
      </div>
      <label className="review-search">
        <Icon name="search" size={16} />
        <input
          aria-label="Search incident evidence"
          placeholder="Find a metric, log or trace…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </label>
      <div className="review-kinds" aria-label="Evidence type">
        {kinds.map(([id, label, icon]) => (
          <button
            key={id}
            className={kind === id ? 'selected' : ''}
            onClick={() => setKind(id)}
            aria-pressed={kind === id}
            title={label}
          >
            <Icon name={icon} size={17} />
            <span>{label}</span>
          </button>
        ))}
      </div>
      <div className="review-result" aria-live="polite">
        <span>
          {evidence.length} evidence{' '}
          {evidence.length === 1 ? 'record' : 'records'}{' '}
          {query ? 'matched' : 'available'}
        </span>
        <p>
          {first
            ? <><EvidenceId id={first.id} /> · {preview}</>
            : 'No matching evidence. Try another search.'}
        </p>
      </div>
      <div className="review-bottom">
        <StatusBadge status={attribution.status} />
        <button
          className="button button-dark"
          onClick={() => onOpenEvidence({ kind, query })}
        >
          Open evidence
        </button>
      </div>
    </section>
  )
}

export default function OverviewPage({
  slo,
  attribution,
  sloResource,
  attributionResource,
  analysisResource,
  reviewControls,
  impactResource,
  incidentResource,
  historyResource,
  setPage,
  onOpenEvidence,
}) {
  return (
    <div className="overview-layout has-recovery-panels">
      <ResourceState title="Service highlights" resource={sloResource}>
        {slo && <KpiRow slo={slo} />}
      </ResourceState>
      <div className="dashboard-grid">
        <ResourceState
          title="Burn-rate overview"
          className="dashboard-panel"
          resource={sloResource}
        >
          {slo && <BurnChart key={slo.scenario} slo={slo} />}
        </ResourceState>
        <ResourceState
          title="Request breakdown"
          className="dashboard-panel"
          resource={sloResource}
        >
          {slo && <RequestBreakdown slo={slo} />}
        </ResourceState>
        <ResourceState
          title="Alert windows"
          className="dashboard-panel"
          resource={sloResource}
        >
          {slo && <AlertTable slo={slo} setPage={setPage} />}
        </ResourceState>
        <ResourceState
          title="Quick review"
          className="dashboard-panel"
          resource={attributionResource}
        >
          {attribution && (
            <QuickReview
              key={attribution.scenario}
              attribution={attribution}
              onOpenEvidence={onOpenEvidence}
            />
          )}
        </ResourceState>
      </div>
      <ImpactPanel resource={impactResource} />
      <AnalysisPanel resource={analysisResource} onOpenEvidence={onOpenEvidence} controls={reviewControls} />
      <div className="overview-details">
        {(slo?.canary || slo?.shed) && (
          <details className="incident-details scenario-context">
            <summary>
              <span>
                <Icon name={slo.canary ? 'activity' : 'shield'} size={17} />
                {slo.canary ? 'Canary health' : 'Mesh rate limiting'}
                <span
                  className={`context-status ${slo.canary?.canary_failures > 0 ? 'danger' : ''}`}
                >
                  {slo.canary
                    ? `${percent(slo.canary.canary_failure_rate, 1)} failing`
                    : `${percent(slo.shed.shed_rate, 1)} shed`}
                </span>
              </span>
              <Icon name="down" size={15} />
            </summary>
            <div className="incident-details-body">
              <CanaryCard canary={slo.canary} />
              <ShedRateCard shed={slo.shed} />
            </div>
          </details>
        )}
        <details className="incident-details">
          <summary>
            <span>
              <Icon name="activity" size={17} /> Incident context & attribution
            </span>
            <span className="details-hint">
              {slo?.title || 'Scenario context'}
              <Icon name="down" size={15} />
            </span>
          </summary>
          <div className="incident-details-body">
            {slo && attribution ? (
              <IncidentHeadline slo={slo} attribution={attribution} />
            ) : (
              <ResourceState
                title="Incident headline"
                resource={!slo ? sloResource : attributionResource}
              />
            )}
            <ResourceState
              title="Incident lifecycle"
              resource={incidentResource}
            >
              {incidentResource.data && (
                <LifecycleStepper
                  status={incidentResource.data.status}
                  events={historyResource.data || []}
                />
              )}
            </ResourceState>
            <div className="context-grid">
              <ResourceState
                title="Root cause attribution"
                resource={attributionResource}
              >
                {attribution && <AttributionPanel attribution={attribution} />}
              </ResourceState>
              {slo && attribution ? (
                <TimelineStrip attribution={attribution} window={slo.window} />
              ) : (
                <ResourceState
                  title="Change and incident timeline"
                  resource={!slo ? sloResource : attributionResource}
                />
              )}
            </div>
          </div>
        </details>
        <ResourceState title="Exclusion analysis" resource={sloResource}>
          {slo && <ExclusionsPanel slo={slo} />}
        </ResourceState>
      </div>
    </div>
  )
}
