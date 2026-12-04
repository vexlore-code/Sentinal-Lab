import { slugToSentence } from '../lib/format'

export function IncidentSeverityBadge({ severity }) {
  const level = typeof severity === 'string' ? severity : severity?.level
  const tone =
    level === 'SEV-1' ? 'danger' : level === 'SEV-2' ? 'warning' : 'neutral'
  return (
    <span className={`recovery-badge ${tone}`}>{level || 'Not available'}</span>
  )
}

export function DecisionBadge({ decision }) {
  const value = {
    ALLOWED: ['Allowed', 'success'],
    HELD_FOR_APPROVAL: ['Needs approval', 'warning'],
    REFUSED: ['Refused', 'danger'],
  }[decision] || [
    slugToSentence(decision?.toLowerCase()) || 'Not available',
    'neutral',
  ]
  return <span className={`recovery-badge ${value[1]}`}>{value[0]}</span>
}
