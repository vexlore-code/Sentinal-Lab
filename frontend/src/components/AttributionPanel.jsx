import { authorName, clock, humanizeDates, parseDetail } from '../lib/format'

const KIND = { metric: 'Metric', log: 'Log', span: 'Span' }

function Detail({ text }) {
  const { lead, metric, pairs } = parseDetail(text)
  return (
    <div className="mt-1">
      {metric && (
        <p className="flex flex-wrap items-baseline gap-x-2">
          <span className="break-all font-mono text-[16px]">{metric.key}</span>
          <span className="font-mono text-[16px] font-medium tabular">{metric.value}</span>
        </p>
      )}
      {lead && <p className="text-[16px]">{lead}</p>}
      {pairs.length > 0 && (
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {pairs.map((pair, index) => (
            <span key={`${pair.key}-${index}`} className="chip max-w-full">
              <span className="chip-key">{pair.key}:</span>
              <span className="chip-value">{pair.value}</span>
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

function CauseCard({ cause }) {
  const rows = [
    ['Changed by', authorName(cause.author)],
    ['Commit', cause.commit],
    ['Change', cause.change_id],
    ['Committed', clock(cause.time)],
  ]
  if (cause.merged_at) rows.push(['Merged', clock(cause.merged_at)])
  if (cause.synced_at) rows.push(['Synced', clock(cause.synced_at)])

  return (
    <div className="border-y border-ink bg-surface px-5 py-4">
      <p className="text-[15px] text-muted">
        <span className="chip">{cause.object.kind}</span>
      </p>
      <h3 className="mt-1 font-mono text-[21px] font-semibold">{cause.object.name}</h3>
      <p className="mt-3 font-mono text-[15px] text-muted">{cause.field}</p>
      <p className="mt-1 flex flex-wrap items-baseline gap-x-3">
        <span className="font-mono text-[32px] font-semibold tabular">{cause.previous_value}</span>
        <span className="text-[24px] text-muted">→</span>
        <span className="font-mono text-[32px] font-semibold tabular">{cause.current_value}</span>
      </p>

      <dl className="mt-3 grid grid-cols-[112px_1fr] gap-x-3 gap-y-1 text-[16px]">
        {rows.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-muted">{label}</dt>
            <dd className="font-mono">{value}</dd>
          </div>
        ))}
      </dl>

      {cause.message && (
        <p className="mt-3 border-l-2 border-line pl-3 text-[16px] text-ink">{cause.message}</p>
      )}

      {cause.fields_changed?.length > 1 && (
        <p className="mt-2 text-[16px] text-muted">
          Same commit also changed{' '}
          <span className="font-mono">
            {cause.fields_changed.filter((field) => field !== cause.field).join(', ')}
          </span>
          .
        </p>
      )}

      {cause.is_emergency && (
        <p className="mt-3 border-l-4 border-bad bg-bad-soft px-3 py-2 text-[16px] text-bad">
          Emergency change outside normal review. A human must confirm before any automated action.
        </p>
      )}
    </div>
  )
}

function NonConfigCard({ cause }) {
  return (
    <div className="border-y border-ink bg-surface px-5 py-4">
      <p className="text-[15px] text-muted">No configuration change caused this</p>
      <h3 className="mt-1 font-mono text-[21px] font-semibold">{cause.object}</h3>
      <p className="mt-2 text-[16px]">
        {humanizeDates(cause.reason)}
        {cause.reason.endsWith('.') ? '' : '.'}
      </p>
    </div>
  )
}

export default function AttributionPanel({ attribution }) {
  const attributed = attribution.status === 'ATTRIBUTED'
  return (
    <section aria-label="Attribution">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 className="text-[18px] font-semibold">Attribution</h2>
        <p className="text-[16px] text-muted">
          {attributed
            ? 'One change explains all of the evidence.'
            : 'The evidence does not support one change, so the cause stays open.'}
        </p>
      </div>

      <div className="mt-2 grid grid-cols-1 gap-x-8 gap-y-4 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <div>
          {attribution.cause ? (
            <CauseCard cause={attribution.cause} />
          ) : attribution.non_config_cause ? (
            <NonConfigCard cause={attribution.non_config_cause} />
          ) : (
            <div className="border-y border-line bg-surface px-5 py-4 text-[16px] text-muted">
              No cause is supported by the evidence yet.
            </div>
          )}

          {attribution.missing_evidence.length > 0 && (
            <div className="mt-3 border-l-4 border-warn bg-warn-soft px-4 py-3">
              <p className="text-[16px] font-medium text-warn">Missing evidence</p>
              <ul className="mt-1 space-y-0.5 text-[16px] text-ink">
                {attribution.missing_evidence.map((gap) => (
                  <li key={gap}>{humanizeDates(gap)}</li>
                ))}
              </ul>
              <p className="mt-1 text-[16px] text-muted">
                Without it the cause goes to a human instead of being guessed.
              </p>
            </div>
          )}
        </div>

        <div>
          <h3 className="text-[16px] font-semibold">Evidence chain</h3>
          <ol className="mt-2 space-y-0">
            {attribution.evidence.map((ref, index) => (
              <li key={`${ref.kind}-${ref.id}`} className="relative pb-3 pl-6">
                {index < attribution.evidence.length - 1 && (
                  <span
                    aria-hidden="true"
                    className="absolute left-[5px] top-3 h-full w-px bg-line"
                  />
                )}
                <span
                  aria-hidden="true"
                  className="absolute left-0 top-2 h-2.5 w-2.5 rounded-full border-2 border-accent bg-surface"
                />
                <p className="flex flex-wrap items-baseline gap-x-2">
                  <span className="text-[15px] text-muted">{KIND[ref.kind] || ref.kind}</span>
                  <span className="font-mono text-[16px] font-medium">{ref.id}</span>
                </p>
                <Detail text={ref.detail} />
              </li>
            ))}
          </ol>
        </div>
      </div>

      {attribution.ruled_out.length > 0 && (
        <div className="mt-5">
          <h3 className="text-[16px] font-semibold">Ruled out</h3>
          <ul className="mt-2 grid grid-cols-1 gap-x-8 gap-y-2 md:grid-cols-2">
            {attribution.ruled_out.map((item) => (
              <li key={item.candidate} className="border-t border-line pt-2">
                <p className="text-[16px]">{humanizeDates(item.candidate)}</p>
                <p className="mt-0.5 text-[16px] text-muted">{humanizeDates(item.reason)}</p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
