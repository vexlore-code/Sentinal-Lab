import { parseDetail } from '../lib/format'
import Icon from './Icon'
import { EvidenceId } from './EvidenceDialog'

const KIND_LABEL = { metric: 'Metric', log: 'Log', span: 'Span' }
const KIND_COLOR = {
  metric: 'var(--color-info)',
  log: 'var(--color-warn)',
  span: 'var(--color-good)',
}
const KIND_BACKGROUND = {
  metric: 'var(--color-info-2)',
  log: 'var(--color-warn-2)',
  span: 'var(--color-good-2)',
}

function Chip({ k, v }) {
  return (
    <span className="chip">
      <span className="chip-key">{k}</span>
      <span className="chip-value">{v}</span>
    </span>
  )
}

function EvidenceRow({ evidence: ref_ }) {
  const { lead, metric, pairs } = parseDetail(ref_.detail)
  return (
    <tr>
      <td>
        <span
          className="rounded-full px-2 py-0.5 text-[11.5px] font-semibold"
          style={{
            background: KIND_BACKGROUND[ref_.kind] || 'var(--color-surface-2)',
            color: KIND_COLOR[ref_.kind],
          }}
        >
          {KIND_LABEL[ref_.kind] || ref_.kind}
        </span>
      </td>
      <td className="font-mono"><EvidenceId id={ref_.id} /></td>
      <td>
        <div className="flex flex-wrap items-baseline gap-1.5">
          {metric && (
            <Chip k={metric.key.replace(/_/g, '_​')} v={metric.value} />
          )}
          {lead && <span className="text-[var(--color-muted)]">{lead}</span>}
          {pairs.slice(0, 4).map((p) => (
            <Chip key={p.key} k={p.key} v={p.value} />
          ))}
          {pairs.length > 4 && (
            <details className="evidence-more">
              <summary>+{pairs.length - 4} more fields</summary>
              <div>
                {pairs.slice(4).map((p) => (
                  <Chip key={p.key} k={p.key} v={p.value} />
                ))}
              </div>
            </details>
          )}
        </div>
      </td>
    </tr>
  )
}

export default function EvidencePage({ attribution, filter, onFilterChange }) {
  const { kind: tab, query } = filter
  const setTab = (kind) => onFilterChange({ ...filter, kind })
  const setQuery = (query) => onFilterChange({ ...filter, query })
  const all = attribution.evidence
  const filtered = all.filter(
    (e) =>
      (tab === 'all' || e.kind === tab) &&
      `${e.id} ${e.detail}`.toLowerCase().includes(query.trim().toLowerCase()),
  )
  const counts = {
    metric: all.filter((e) => e.kind === 'metric').length,
    log: all.filter((e) => e.kind === 'log').length,
    span: all.filter((e) => e.kind === 'span').length,
  }

  return (
    <div className="space-y-4">
      <section className="card evidence-panel overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--color-line)] px-5 py-3">
          <h2 className="text-[15px] font-semibold">Evidence explorer</h2>
          <div className="seg">
            {[
              ['all', 'All', all.length],
              ['metric', 'Metrics', counts.metric],
              ['log', 'Logs', counts.log],
              ['span', 'Spans', counts.span],
            ].map(([k, label, n]) => (
              <button
                key={k}
                type="button"
                onClick={() => setTab(k)}
                aria-pressed={tab === k}
                className={tab === k ? 'on' : ''}
              >
                {label} <span className="ml-1 text-[11px] opacity-70">{n}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="evidence-toolbar">
          <label className="review-search">
            <Icon name="search" size={16} />
            <input
              aria-label="Search evidence records"
              placeholder="Search IDs, metrics, logs or trace details…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <span aria-live="polite">
            {filtered.length} of {all.length} records
          </span>
          {(query || tab !== 'all') && (
            <button
              className="button"
              onClick={() => {
                onFilterChange({ kind: 'all', query: '' })
              }}
            >
              Clear filters
            </button>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="data">
            <thead>
              <tr>
                <th style={{ width: 72 }}>Kind</th>
                <th style={{ width: 100 }}>ID</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((e) => (
                <EvidenceRow key={`${e.kind}-${e.id}`} evidence={e} />
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td
                    colSpan={3}
                    className="py-6 text-center text-[var(--color-muted)]"
                  >
                    No matching evidence. Clear the filters or choose another
                    type.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {attribution.ruled_out.length > 0 && (
        <section className="card overflow-hidden">
          <div className="border-b border-[var(--color-line)] px-5 py-3">
            <h2 className="text-[15px] font-semibold">Ruled-out hypotheses</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="data">
              <thead>
                <tr>
                  <th>Candidate</th>
                  <th>Reason ruled out</th>
                </tr>
              </thead>
              <tbody>
                {attribution.ruled_out.map((item) => (
                  <tr key={item.candidate}>
                    <td className="text-[var(--color-ink-2)]">
                      {item.candidate}
                    </td>
                    <td className="text-[var(--color-muted)]">{item.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {attribution.missing_evidence.length > 0 && (
        <section className="card border-l-4 border-[var(--color-warn)] px-5 py-4">
          <h2 className="text-[14px] font-semibold text-[var(--color-warn)]">
            Missing evidence
          </h2>
          <ul className="mt-2 space-y-1 text-[13.5px]">
            {attribution.missing_evidence.map((gap) => (
              <li key={gap} className="flex items-start gap-2">
                <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--color-warn)]" />
                {gap}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
