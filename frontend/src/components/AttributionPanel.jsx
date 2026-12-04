import {
  humanizeDates,
  authorName,
  clock,
  dateTime,
  slugToSentence,
  fieldShort,
  parseDetail,
} from '../lib/format'

import { EvidenceId } from './EvidenceDialog'

const KIND = {
  metric: 'Metric',
  log: 'Log line',
  span: 'Trace span',
}

function Chip({ k, v }) {
  return (
    <span className="chip">
      <span className="chip-key">{k}</span>
      <span className="chip-value">{v}</span>
    </span>
  )
}

function Detail({ text }) {
  if (!text) return null
  const { lead, metric, pairs } = parseDetail(text)
  return (
    <p className="mt-0.5 flex flex-wrap items-baseline gap-1.5 text-[13px]">
      {metric && <Chip k={metric.key.replace(/_/g, '_​')} v={metric.value} />}
      {lead && <span className="text-[var(--color-muted)]">{lead}</span>}
      {pairs.map((p) => (
        <Chip key={p.key} k={p.key} v={p.value} />
      ))}
    </p>
  )
}

function CauseCard({ cause }) {
  const changeDir =
    Number(cause.current_value) < Number(cause.previous_value)
      ? 'var(--color-bad)'
      : 'var(--color-warn)'
  return (
    <div className="cause-card rounded-lg border border-[var(--color-line)] bg-[var(--color-surface)]">
      <div className="border-b border-[var(--color-line)] px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-sm bg-[var(--color-accent-2)] px-1.5 py-0.5 font-mono text-[11.5px] font-semibold text-[var(--color-accent)]">
            {cause.object.kind}
          </span>
          <span className="font-mono text-[15px] font-semibold text-[var(--color-ink)]">
            {cause.object.name}
          </span>
        </div>
        <p className="mt-1.5 flex flex-wrap items-baseline gap-2 text-[13.5px]">
          <span className="font-mono text-[var(--color-muted)]">
            {cause.field}
          </span>
          <span className="tabular">
            <span className="font-mono" style={{ color: 'var(--color-muted)' }}>
              {cause.previous_value}
            </span>
            {' → '}
            <span
              className="font-mono font-semibold"
              style={{ color: changeDir }}
            >
              {cause.current_value}
            </span>
          </span>
        </p>
      </div>
      <div className="grid grid-cols-2 gap-x-6 gap-y-2 px-4 py-3 text-[13px]">
        <div>
          <span className="text-[var(--color-muted)]">Commit</span>
          <span className="ml-2 font-mono text-[var(--color-ink)]">
            {cause.commit}
          </span>
        </div>
        <div>
          <span className="text-[var(--color-muted)]">Author</span>
          <span className="ml-2 text-[var(--color-ink)]">
            {authorName(cause.author)}
          </span>
        </div>
        <div>
          <span className="text-[var(--color-muted)]">Committed</span>
          <span className="ml-2 font-mono text-[var(--color-ink)]">
            {clock(cause.time)}
          </span>
        </div>
        {cause.merged_at && (
          <div>
            <span className="text-[var(--color-muted)]">Merged</span>
            <span className="ml-2 font-mono text-[var(--color-ink)]">
              {clock(cause.merged_at)}
            </span>
          </div>
        )}
        {cause.synced_at && (
          <div>
            <span className="text-[var(--color-muted)]">Synced</span>
            <span className="ml-2 font-mono text-[var(--color-ink)]">
              {clock(cause.synced_at)}
            </span>
          </div>
        )}
        {cause.change_id && (
          <div>
            <span className="text-[var(--color-muted)]">Change</span>
            <span className="ml-2 font-mono text-[var(--color-ink)]">
              {cause.change_id}
            </span>
          </div>
        )}
      </div>
      {cause.message && (
        <p className="border-t border-[var(--color-line)] px-4 py-2.5 font-mono text-[13px] text-[var(--color-ink-2)]">
          "{cause.message}"
        </p>
      )}
      {cause.fields_changed && cause.fields_changed.length > 1 && (
        <p className="border-t border-[var(--color-line)] px-4 py-2 text-[12.5px] text-[var(--color-muted)]">
          Same commit also changed{' '}
          <span className="font-mono">
            {cause.fields_changed.filter((f) => f !== cause.field).join(', ')}
          </span>
          .
        </p>
      )}
      {cause.is_emergency && (
        <div className="border-t border-[var(--color-bad)]/30 bg-[var(--color-bad-2)] px-4 py-2.5 text-[13px] text-[var(--color-bad)]">
          Emergency change outside normal review. A human must confirm before
          any automated action.
        </div>
      )}
    </div>
  )
}

function EvidenceChain({ evidence }) {
  return (
    <ol className="space-y-0">
      {evidence.map((ref, i) => (
        <li key={`${ref.kind}-${ref.id}`} className="relative pb-3 pl-6">
          {i < evidence.length - 1 && (
            <span
              aria-hidden="true"
              className="absolute left-[7px] top-3 h-full w-px bg-[var(--color-line)]"
            />
          )}
          <span
            aria-hidden="true"
            className="absolute left-1 top-1.5 h-3 w-3 rounded-full border-2 border-[var(--color-accent)] bg-[var(--color-surface)]"
          />
          <div className="flex flex-wrap items-baseline gap-1.5">
            <span className="rounded bg-[var(--color-surface-2)] px-1.5 py-0.5 text-[11px] font-semibold text-[var(--color-muted)]">
              {KIND[ref.kind] || ref.kind}
            </span>
            <EvidenceId id={ref.id} className="font-mono text-[13.5px] font-medium text-[var(--color-ink)]" />
          </div>
          <Detail text={ref.detail} />
        </li>
      ))}
    </ol>
  )
}

export default function AttributionPanel({ attribution }) {
  const attributed = attribution.status === 'ATTRIBUTED'
  return (
    <section
      aria-label="Root cause attribution"
      className="card attribution-panel overflow-hidden"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[var(--color-line)] px-5 py-3">
        <h2 className="text-[15px] font-semibold">Root cause attribution</h2>
        <p className="text-xs text-[var(--color-muted)]">
          {attributed
            ? 'One change explains all of the evidence.'
            : 'The evidence does not support one change — cause stays open.'}
        </p>
      </div>

      <div className="grid grid-cols-1 gap-5 p-5 lg:grid-cols-[minmax(0,8fr)_minmax(0,5fr)]">
        <div className="space-y-3">
          {attribution.cause ? (
            <CauseCard cause={attribution.cause} />
          ) : attribution.non_config_cause ? (
            <div className="rounded-lg border border-[var(--color-line)] bg-[var(--color-surface)] px-4 py-4">
              <p className="text-[12.5px] text-[var(--color-muted)]">
                No configuration change caused this
              </p>
              <h3 className="mt-1 font-mono text-[18px] font-semibold">
                {attribution.non_config_cause.object}
              </h3>
              <p className="mt-2 text-[14px]">
                {humanizeDates(attribution.non_config_cause.reason)}
              </p>
            </div>
          ) : (
            <div className="rounded-lg border border-[var(--color-line)] bg-[var(--color-surface)] px-4 py-4 text-[14px] text-[var(--color-muted)]">
              No cause is supported by the evidence yet.
            </div>
          )}

          {attribution.missing_evidence.length > 0 && (
            <div className="rounded-lg border border-[var(--color-warn)]/40 bg-[var(--color-warn-2)] px-4 py-3">
              <p className="text-[13px] font-semibold text-[var(--color-warn)]">
                Missing evidence
              </p>
              <ul className="mt-1 space-y-0.5 text-[13px] text-[var(--color-ink)]">
                {attribution.missing_evidence.map((gap) => (
                  <li key={gap}>{humanizeDates(gap)}</li>
                ))}
              </ul>
              <p className="mt-1 text-[12.5px] text-[var(--color-muted)]">
                Without it the cause goes to a human instead of being guessed.
              </p>
            </div>
          )}
        </div>

        <div>
          <h3 className="mb-3 text-[13.5px] font-semibold text-[var(--color-ink)]">
            Evidence chain
          </h3>
          <EvidenceChain evidence={attribution.evidence} />

          {attribution.ruled_out.length > 0 && (
            <div className="mt-5">
              <h3 className="mb-2 text-[13.5px] font-semibold text-[var(--color-ink)]">
                Ruled out
              </h3>
              <ul className="space-y-2">
                {attribution.ruled_out.map((item) => (
                  <li
                    key={item.candidate}
                    className="border-t border-[var(--color-line)] pt-2"
                  >
                    <p className="text-[13px] text-[var(--color-ink-2)]">
                      {humanizeDates(item.candidate)}
                    </p>
                    <p className="mt-0.5 text-[12.5px] text-[var(--color-muted)]">
                      {humanizeDates(item.reason)}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
