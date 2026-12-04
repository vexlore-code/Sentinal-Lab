import Icon from './Icon'

export default function EscalationBanner({ incident }) {
  if (incident.status !== 'ESCALATED') return null
  const controllers = [
    ...new Set(
      incident.plan.actions
        .flatMap((action) => action.evidence || [])
        .map((item) => item.controller?.name)
        .filter(Boolean),
    ),
  ]
  const reason = controllers.length
    ? `A self-healing controller (${controllers.join(', ')}) owns this object; fix it through a Git revert PR.`
    : incident.verification?.note ||
      'Automatic handling has stopped. A human must review the evidence bundle before further action.'
  return (
    <div className="recovery-notice danger escalation-banner" role="status">
      <Icon name="alert" size={21} />
      <div>
        <strong>Escalated</strong>
        <p>{reason}</p>
        <span>
          Automatic execution is stopped. The evidence and audit history remain
          available.
        </span>
      </div>
    </div>
  )
}
