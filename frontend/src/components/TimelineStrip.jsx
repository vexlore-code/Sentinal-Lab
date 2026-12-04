import { clock, minutesNote } from '../lib/format'

function buildEvents(cause) {
  const events = []
  if (cause?.time) {
    events.push({ id: 'committed', label: 'Committed', time: cause.time })
    if (cause.merged_at && cause.merged_at !== cause.time) {
      events.push({ id: 'merged', label: 'Merged', time: cause.merged_at })
    }
    if (cause.synced_at) {
      events.push({ id: 'synced', label: 'Synced to the mesh', time: cause.synced_at })
    }
  }
  return events
}

function pct(time, min, span) {
  return ((Date.parse(time) - min) / span) * 100
}

export default function TimelineStrip({ attribution, window }) {
  const cause = attribution.cause
  const events = buildEvents(cause)
  const start = Date.parse(window.start)
  const end = Date.parse(window.end)
  const first = cause?.time ? Date.parse(cause.time) : start
  const pad = 4 * 60 * 1000
  const min = Math.min(first, start) - pad
  const max = end + pad
  const span = Math.max(max - min, 1)
  const leadTime = cause?.time ? minutesNote((start - first) / 60000) : null

  const positions = events.map((event) => ({ ...event, left: pct(event.time, min, span) }))
  const startLeft = pct(window.start, min, span)
  const endLeft = pct(window.end, min, span)
  const bandLeft = Math.max(0, startLeft)
  const bandWidth = Math.max(0.8, endLeft - startLeft)

  const AXIS = events.length > 0 ? 104 : 44
  const HEIGHT = events.length > 0 ? 132 : 72

  return (
    <section aria-label="Change and incident timeline" className="border-b border-line pb-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6">
        <h2 className="text-[18px] font-semibold">Cause before errors</h2>
        <p className="text-[16px] text-muted">
          {!cause
            ? 'No configuration change is in the evidence for this window.'
            : leadTime
              ? `The change landed ${leadTime} before the incident window opened.`
              : 'The change landed as the incident window opened.'}
        </p>
      </div>

      <div className="relative mt-1" style={{ height: HEIGHT }} role="img" aria-label="Timeline of the change and the incident window">
        {!cause && (
          <p className="absolute left-0 top-0 text-[16px] text-muted">
            The evidence names where it failed, not what changed.
          </p>
        )}
        {positions.map((event, index) => {
          const alignRight = event.left > 78
          return (
            <div
              key={event.id}
              className="absolute -translate-y-full whitespace-nowrap"
              style={{
                left: `${event.left}%`,
                top: AXIS - 6 - (positions.length - 1 - index) * 26,
                transform: alignRight ? 'translate(-100%, -100%)' : 'translate(-2%, -100%)',
              }}
            >
              <p className="text-[16px]">
                <span className="text-ink">{event.label}</span>{' '}
                <span className="font-mono tabular text-muted">{clock(event.time)}</span>
              </p>
            </div>
          )
        })}

        <div
          aria-hidden="true"
          className="absolute left-0 right-0 h-0.5 bg-line"
          style={{ top: AXIS }}
        />
        {positions.length > 1 && (
          <div
            aria-hidden="true"
            className="absolute h-0.5 bg-accent"
            style={{
              top: AXIS,
              left: `${positions[0].left}%`,
              width: `${positions[positions.length - 1].left - positions[0].left}%`,
            }}
          />
        )}
        {positions.map((event) => (
          <span
            key={`dot-${event.id}`}
            aria-hidden="true"
            className="absolute h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent"
            style={{ left: `${event.left}%`, top: AXIS }}
          />
        ))}

        <div
          aria-hidden="true"
          className="absolute h-2 -translate-y-1/2 rounded-sm bg-bad"
          style={{ left: `${bandLeft}%`, width: `${bandWidth}%`, top: AXIS }}
        />

        <div
          className="absolute whitespace-nowrap"
          style={{
            left: `${startLeft}%`,
            top: AXIS + 8,
            transform: startLeft > 78 ? 'translateX(-100%)' : 'translateX(-2%)',
          }}
        >
          <p className="text-[16px] text-bad">Errors begin</p>
          <p className="font-mono text-[15px] tabular text-muted">{clock(window.start)}</p>
        </div>
        {endLeft > 90 ? null : (
          <p
            className="absolute whitespace-nowrap font-mono text-[15px] tabular text-muted"
            style={{ left: `${endLeft}%`, top: AXIS + 8, transform: 'translateX(-100%)' }}
          >
            {clock(window.end)}
          </p>
        )}
      </div>
    </section>
  )
}
