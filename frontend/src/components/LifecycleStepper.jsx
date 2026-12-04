export default function LifecycleStepper({ status }) {
  const steps = [
    { id: 'detected', label: 'Detected', state: 'done' },
    { id: 'attributed', label: 'Attributed', state: status === 'ATTRIBUTED' ? 'done' : 'current' },
    { id: 'planning', label: 'Planning', state: 'future' },
    { id: 'executing', label: 'Executing', state: 'future' },
    { id: 'verifying', label: 'Verifying', state: 'future' },
    { id: 'closed', label: 'Closed', state: 'future' },
  ]
  const tone = { done: 'var(--color-accent)', current: 'var(--color-accent)', future: 'var(--color-line)' }

  return (
    <section aria-label="Incident lifecycle" className="card flex flex-wrap items-center gap-x-3 gap-y-2 px-5 py-3">
      {steps.map((step, i) => (
        <span key={step.id} className="flex items-center gap-2">
          <span
            className="flex h-5 w-5 items-center justify-center rounded-full border text-[10px] font-bold"
            style={{
              borderColor: tone[step.state],
              color: tone[step.state],
              background: step.state === 'future' ? 'transparent' : 'var(--color-accent-2)',
            }}
          >
            {step.state === 'done' ? '✓' : i + 1}
          </span>
          <span className={`text-xs font-medium ${step.state === 'future' ? 'text-[var(--color-muted)] opacity-60' : 'text-[var(--color-ink)]'}`}>
            {step.label}
          </span>
          {i < steps.length - 1 && (
            <span className="mx-0.5 h-px w-5 bg-[var(--color-line)]" aria-hidden="true" />
          )}
        </span>
      ))}
      <span className="ml-auto rounded-full bg-[var(--color-surface-2)] px-2 py-0.5 text-[11px] text-[var(--color-muted)]">
        Planning → Closure arrive with R4–R6
      </span>
    </section>
  )
}
