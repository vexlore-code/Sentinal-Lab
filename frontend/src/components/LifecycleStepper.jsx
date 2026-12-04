import Icon from './Icon'
import { slugToSentence } from '../lib/format'

const BASE_PATH = [
  'DETECTED',
  'ATTRIBUTING',
  'ATTRIBUTED',
  'PLANNING',
  'AWAITING_APPROVAL',
  'EXECUTING',
  'VERIFYING',
  'RESOLVED',
]
export default function LifecycleStepper({ status, events = [] }) {
  const visited = []
  function add(value) {
    if (
      typeof value === 'string' &&
      (BASE_PATH.includes(value) ||
        ['NEEDS_REVIEW', 'ESCALATED'].includes(value)) &&
      visited.at(-1) !== value
    )
      visited.push(value)
  }
  for (const event of events) {
    add(event.before?.status)
    if (event.event_type === 'action_executed') add('EXECUTING')
    add(event.after?.status)
  }
  add(status)
  return (
    <section className="card lifecycle-flow" aria-label="Incident lifecycle">
      <h2>Incident lifecycle</h2>
      {visited.length ? (
        <ol>
          {visited.map((step, index) => {
            const current = index === visited.length - 1
            const tone =
              step === 'ESCALATED'
                ? 'danger'
                : step === 'NEEDS_REVIEW' || step === 'AWAITING_APPROVAL'
                  ? 'warning'
                  : ''
            return (
              <li
                key={`${step}-${index}`}
                className={`${current ? 'current' : 'complete'} ${tone}`}
                aria-current={current ? 'step' : undefined}
              >
                <span className="lifecycle-marker">
                  {current ? (
                    <Icon
                      name={step === 'ESCALATED' ? 'alert' : 'activity'}
                      size={13}
                    />
                  ) : (
                    <Icon name="check" size={13} />
                  )}
                </span>
                <span>{slugToSentence(step.toLowerCase())}</span>
              </li>
            )
          })}
        </ol>
      ) : (
        <p>Not available</p>
      )}
    </section>
  )
}
