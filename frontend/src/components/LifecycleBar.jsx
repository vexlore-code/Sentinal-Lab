const STEPS = [
  { key: 'detected', label: 'Detected' },
  { key: 'attributing', label: 'Attributing' },
  { key: 'attributed', label: 'Attributed' },
  { key: 'review', label: 'Needs review' },
  { key: 'planning', label: 'Planning' },
  { key: 'executing', label: 'Executing' },
  { key: 'verifying', label: 'Verifying' },
  { key: 'resolved', label: 'Resolved' },
  { key: 'escalated', label: 'Escalated' },
]

function stepState(step, status) {
  if (step.key === 'attributed') return status === 'ATTRIBUTED' ? 'current' : 'pending'
  if (step.key === 'review') return status === 'NEEDS_REVIEW' ? 'current' : 'pending'
  if (step.key === 'detected' || step.key === 'attributing') return 'reached'
  return 'not-built'
}

const STYLES = {
  current: 'border-accent bg-accent text-white',
  reached: 'border-accent/40 bg-surface text-ink',
  pending: 'border-line bg-surface text-muted',
  'not-built': 'border-dashed border-line bg-transparent text-muted',
}

export default function LifecycleBar({ status }) {
  return (
    <section aria-label="Incident lifecycle" className="rounded-xl border border-line bg-surface px-5 py-4">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-2">
        {STEPS.map((step, index) => {
          const state = stepState(step, status)
          return (
            <div key={step.key} className="flex items-center gap-2">
              {index > 0 && (
                <span aria-hidden="true" className="text-muted">
                  &rsaquo;
                </span>
              )}
              <span
                className={`rounded-lg border px-3 py-1.5 text-[15px] ${STYLES[state]} ${
                  state === 'current' ? 'font-medium' : ''
                }`}
              >
                {step.label}
              </span>
            </div>
          )
        })}
      </div>
      <p className="mt-3 text-[15px] text-muted">
        Planning onward is not built yet. This checkpoint covers detection and attribution.
      </p>
    </section>
  )
}
