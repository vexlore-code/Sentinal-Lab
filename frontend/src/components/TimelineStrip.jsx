import { clock, minutesNote } from '../lib/format'

function buildEvents(cause) {
  const events = []
  if (cause?.time) {
    events.push({ id: 'committed', label: 'Committed', time: cause.time })
    if (cause.merged_at && cause.merged_at !== cause.time)
      events.push({ id: 'merged', label: 'Merged', time: cause.merged_at })
    if (cause.synced_at)
      events.push({ id: 'synced', label: 'Synced', time: cause.synced_at })
  }
  return events
}

function pct(time, min, span) { return ((Date.parse(time) - min) / span) * 100 }

export default function TimelineStrip({ attribution, window }) {
  const cause = attribution.cause
  const events = buildEvents(cause)
  const start = Date.parse(window.start), end = Date.parse(window.end)
  const first = cause?.time ? Date.parse(cause.time) : start
  const pad = 4 * 60000
  const min = Math.min(first, start) - pad
  const max = end + pad
  const span = Math.max(max - min, 1)
  const leadTime = cause?.time ? minutesNote((start - first) / 60000) : null
  const positions = events.map((e) => ({ ...e, left: pct(e.time, min, span) }))
  const startLeft = pct(window.start, min, span)
  const endLeft = pct(window.end, min, span)
  const AXIS = events.length > 0 ? 88 : 44

  return (
    <section aria-label="Change and incident timeline" className="card px-5 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[15px] font-semibold">Cause before errors</h2>
        <p className="text-[13px] text-[var(--color-muted)]">
          {!cause
            ? 'No configuration change is in the evidence for this window.'
            : leadTime
              ? `The change landed ${leadTime} before the incident window opened.`
              : 'The change landed as the incident window opened.'}
        </p>
      </div>

      <div className="relative mt-3" style={{ height: AXIS + 44 }} role="img" aria-label="Timeline">
        {!cause && (
          <p className="absolute text-[13px] text-[var(--color-muted)]">The evidence names where it failed, not what changed.</p>
        )}

        {positions.map((ev, i) => {
          const right = ev.left > 78
          return (
            <div
              key={ev.id}
              className="absolute whitespace-nowrap"
              style={{
                left: `${ev.left}%`,
                top: AXIS - 6 - (positions.length - 1 - i) * 24,
                transform: right ? 'translate(-100%, -100%)' : 'translate(-2%, -100%)',
              }}
            >
              <span className="text-[13px] text-[var(--color-ink)]">{ev.label}</span>{' '}
              <span className="font-mono text-[12.5px] tabular text-[var(--color-muted)]">{clock(ev.time)}</span>
            </div>
          )
        })}

        <div className="absolute left-0 right-0 h-px bg-[var(--color-line)]" style={{ top: AXIS }} />

        {positions.length > 1 && (
          <div
            className="absolute h-0.5 bg-[var(--color-accent)]"
            style={{ top: AXIS, left: `${positions[0].left}%`, width: `${positions[positions.length-1].left - positions[0].left}%` }}
          />
        )}
        {positions.map((ev) => (
          <span
            key={`dot-${ev.id}`}
            aria-hidden="true"
            className="absolute h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-[var(--color-accent)] bg-[var(--color-surface)]"
            style={{ left: `${ev.left}%`, top: AXIS }}
          />
        ))}

        <div
          className="absolute h-2.5 -translate-y-1/2 rounded-sm bg-[var(--color-bad)]/80"
          style={{ left: `${Math.max(0, startLeft)}%`, width: `${Math.max(0.8, endLeft - startLeft)}%`, top: AXIS }}
        />

        <div
          className="absolute whitespace-nowrap"
          style={{ left: `${startLeft}%`, top: AXIS + 10, transform: startLeft > 78 ? 'translateX(-100%)' : 'translateX(-2%)' }}
        >
          <p className="text-[13px] font-medium text-[var(--color-bad)]">Errors begin</p>
          <p className="font-mono text-[12px] tabular text-[var(--color-muted)]">{clock(window.start)}</p>
        </div>

        {endLeft <= 90 && (
          <p
            className="absolute whitespace-nowrap font-mono text-[12px] tabular text-[var(--color-muted)]"
            style={{ left: `${endLeft}%`, top: AXIS + 10, transform: 'translateX(-100%)' }}
          >
            {clock(window.end)}
          </p>
        )}
      </div>
    </section>
  )
}
