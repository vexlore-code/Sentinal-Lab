import { percent } from '../api'

const KIND_LABEL = { metric: 'Metric', log: 'Log', span: 'Trace span' }

function CauseCard({ attribution }) {
  const cause = attribution.cause
  if (cause) {
    return (
      <div className="mt-4 rounded-xl border border-line bg-canvas p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
          <p className="text-lg font-semibold">
            {cause.object.kind} / {cause.object.name}
          </p>
          <p className="text-[15px] text-muted">
            Changed by {cause.author} at <span className="font-mono">{cause.time}</span>
          </p>
        </div>
        <p className="mt-2 text-[15px]">
          Field <span className="font-mono">{cause.field}</span>:{' '}
          <span className="font-mono">{cause.previous_value}</span> &rarr;{' '}
          <span className="font-mono">{cause.current_value}</span>
        </p>
        <p className="mt-1 text-[15px]">
          Commit <span className="font-mono">{cause.commit}</span>
          {cause.merged_at || cause.synced_at ? (
            <span className="text-muted">
              {' '}
              (merged <span className="font-mono">{cause.merged_at || '—'}</span>, synced{' '}
              <span className="font-mono">{cause.synced_at || '—'}</span>)
            </span>
          ) : null}
        </p>
        {cause.message && <p className="mt-1 text-[15px] text-muted">&ldquo;{cause.message}&rdquo;</p>}
        {cause.is_emergency && (
          <p className="mt-3 rounded-lg bg-bad-soft px-3 py-2 text-[15px] text-bad">
            Emergency change made outside the normal review process. A human must confirm before any
            automated action.
          </p>
        )}
        {cause.fields_changed?.length > 1 && (
          <p className="mt-3 text-[15px] text-muted">
            The same commit also changed{' '}
            {cause.fields_changed.filter((f) => f !== cause.field).join(', ')}.
          </p>
        )}
      </div>
    )
  }
  if (attribution.non_config_cause) {
    return (
      <div className="mt-4 rounded-xl border border-line bg-canvas p-5">
        <p className="text-lg font-semibold">{attribution.non_config_cause.object}</p>
        <p className="mt-1 text-[15px] text-muted">{attribution.non_config_cause.reason}</p>
      </div>
    )
  }
  return (
    <div className="mt-4 rounded-xl border border-line bg-canvas p-5">
      <p className="text-[15px] text-muted">No cause is supported by the evidence.</p>
    </div>
  )
}

export default function AttributionPanel({ attribution }) {
  const attributed = attribution.status === 'ATTRIBUTED'
  return (
    <section className="rounded-xl border border-line bg-surface p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h2 className="text-xl font-semibold">Attribution</h2>
        <span
          className={`rounded-lg px-3 py-1.5 text-[15px] font-medium ${
            attributed ? 'bg-good-soft text-good' : 'bg-warn-soft text-warn'
          }`}
        >
          {attribution.status === 'ATTRIBUTED' ? 'Attributed' : 'Needs review'}
        </span>
      </div>
      <p className="mt-1 text-[15px] text-muted">
        Failure mode <span className="font-mono">{attribution.failure_mode}</span>
        {attribution.flag ? (
          <>
            {' '}
            (flag <span className="font-mono">{attribution.flag}</span>)
          </>
        ) : null}
        {attribution.summary ? ` — ${attribution.summary}` : ''}
      </p>

      <CauseCard attribution={attribution} />

      <div className="mt-6 grid gap-8 lg:grid-cols-2">
        <div>
          <h3 className="text-lg font-semibold">Evidence</h3>
          <ul className="mt-2 space-y-2 text-[15px]">
            {attribution.evidence.map((ref) => (
              <li key={`${ref.kind}-${ref.id}`} className="flex flex-col rounded-lg bg-canvas px-4 py-2.5">
                <span className="font-mono">
                  {KIND_LABEL[ref.kind] || ref.kind} {ref.id}
                </span>
                <span className="text-muted">{ref.detail}</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="text-lg font-semibold">Ruled out</h3>
          <ul className="mt-2 space-y-2 text-[15px]">
            {attribution.ruled_out.map((item) => (
              <li key={item.candidate} className="rounded-lg bg-canvas px-4 py-2.5">
                <span className="font-medium">{item.candidate}</span>
                <span className="mt-0.5 block text-muted">{item.reason}</span>
              </li>
            ))}
          </ul>
          {attribution.missing_evidence.length > 0 && (
            <div className="mt-6">
              <h3 className="text-lg font-semibold">Missing evidence</h3>
              <ul className="mt-2 space-y-1.5 text-[15px]">
                {attribution.missing_evidence.map((gap) => (
                  <li key={gap} className="rounded-lg bg-warn-soft px-4 py-2.5 text-warn">
                    {gap}
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-[15px] text-muted">
                Without this evidence the cause goes to a human for review instead of being guessed.
              </p>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
