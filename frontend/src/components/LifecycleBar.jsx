const REACHED = ['Detected', 'Attributing']
const FUTURE = ['Planning', 'Executing', 'Verifying', 'Resolved']

function Chevron({ faint = false }) {
  return (
    <span aria-hidden="true" className={faint ? 'text-muted/40' : 'text-muted'}>
      ›
    </span>
  )
}

export default function LifecycleBar({ status }) {
  const decision = status === 'ATTRIBUTED' ? 'Attributed' : 'Needs review'
  const decisionTone =
    status === 'ATTRIBUTED'
      ? 'border-good bg-good-soft text-good'
      : 'border-warn bg-warn-soft text-warn'

  return (
    <section
      aria-label="Incident lifecycle"
      className="flex flex-wrap items-center gap-x-2 gap-y-1 border-b border-line py-2 text-[16px]"
    >
      <span className="text-muted">Lifecycle</span>
      <span className="mx-1 h-4 w-px bg-line" aria-hidden="true" />
      {REACHED.map((step) => (
        <span key={step} className="flex items-center gap-2">
          <span className="text-ink">
            <span aria-hidden="true" className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full bg-accent align-middle" />
            {step}
          </span>
          <Chevron />
        </span>
      ))}
      <span className={`rounded border px-2 py-0.5 font-medium ${decisionTone}`}>{decision}</span>
      <span className="mx-1 h-4 w-px bg-line" aria-hidden="true" />
      {FUTURE.map((step, index) => (
        <span key={step} className="flex items-center gap-2 text-muted/45">
          {step}
          {index < FUTURE.length - 1 && <Chevron faint />}
        </span>
      ))}
      <span className="text-[15px] text-muted/70">not built yet</span>
    </section>
  )
}
