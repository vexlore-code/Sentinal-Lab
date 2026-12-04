import { useState } from 'react'
import { parseDetail, slugToSentence } from '../lib/format'

const KIND_LABEL = { metric: 'Metric', log: 'Log', span: 'Span' }
const KIND_COLOR = {
  metric: 'var(--color-info)',
  log: 'var(--color-warn)',
  span: 'var(--color-good)',
}

function Chip({ k, v }) {
  return (
    <span className="chip">
      <span className="chip-key">{k}</span>
      <span className="chip-value">{v}</span>
    </span>
  )
}

function EvidenceRow({ ref: ref_ }) {
  const { lead, metric, pairs } = parseDetail(ref_.detail)
  return (
    <tr>
      <td>
        <span
          className="rounded-full px-2 py-0.5 text-[11.5px] font-semibold"
          style={{
            background: KIND_COLOR[ref_.kind] + '22',
            color: KIND_COLOR[ref_.kind],
          }}
        >
          {KIND_LABEL[ref_.kind] || ref_.kind}
        </span>
      </td>
      <td className="font-mono">{ref_.id}</td>
      <td>
        <div className="flex flex-wrap items-baseline gap-1.5">
          {metric && <Chip k={metric.key.replace(/_/g, '_​')} v={metric.value} />}
          {lead && <span className="text-[var(--color-muted)]">{lead}</span>}
          {pairs.slice(0, 4).map((p) => <Chip key={p.key} k={p.key} v={p.value} />)}
          {pairs.length > 4 && <span className="text-[12px] text-[var(--color-muted)]">+{pairs.length - 4} more</span>}
        </div>
      </td>
    </tr>
  )
}

export default function EvidencePage({ attribution }) {
  const [tab, setTab] = useState('all')
  const all = attribution.evidence
  const filtered = tab === 'all' ? all : all.filter((e) => e.kind === tab)
  const counts = { metric: all.filter(e => e.kind === 'metric').length, log: all.filter(e => e.kind === 'log').length, span: all.filter(e => e.kind === 'span').length }

  return (
    <div className="space-y-4">
      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--color-line)] px-5 py-3">
          <h2 className="text-[15px] font-semibold">Evidence explorer</h2>
          <div className="seg">
            {[['all', 'All', all.length], ['metric', 'Metrics', counts.metric], ['log', 'Logs', counts.log], ['span', 'Spans', counts.span]].map(([k, label, n]) => (
              <button key={k} type="button" onClick={() => setTab(k)} className={tab === k ? 'on' : ''}>
                {label} <span className="ml-1 text-[11px] opacity-70">{n}</span>
              </button>
            ))}
          </div>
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
              {filtered.map((e) => <EvidenceRow key={`${e.kind}-${e.id}`} ref={e} />)}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={3} className="py-6 text-center text-[var(--color-muted)]">No evidence of this type for this scenario.</td>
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
                  <td className="text-[var(--color-ink-2)]">{item.candidate}</td>
                  <td className="text-[var(--color-muted)]">{item.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {attribution.missing_evidence.length > 0 && (
        <section className="card border-l-4 border-[var(--color-warn)] px-5 py-4">
          <h2 className="text-[14px] font-semibold text-[var(--color-warn)]">Missing evidence</h2>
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
