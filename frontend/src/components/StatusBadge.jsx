import { slugToSentence } from '../lib/format'

export function StatusBadge({ status }) {
  const tone =
    status === 'ESCALATED'
      ? 'danger'
      : ['NEEDS_REVIEW', 'AWAITING_APPROVAL'].includes(status)
        ? 'warning'
        : ['ATTRIBUTED', 'RESOLVED'].includes(status)
          ? 'success'
          : 'neutral'
  return (
    <span className={`recovery-badge ${tone}`}>
      {slugToSentence(status?.toLowerCase()) || 'Not available'}
    </span>
  )
}

export function SeverityBadge({ burn }) {
  if (burn >= 14.4)
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--color-bad)]/30 bg-[var(--color-bad-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--color-bad)]">
        <span className="h-1.5 w-1.5 rounded-full bg-current" />
        Critical
      </span>
    )
  if (burn >= 1)
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--color-warn)]/30 bg-[var(--color-warn-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--color-warn)]">
        <span className="h-1.5 w-1.5 rounded-full bg-current" />
        Elevated
      </span>
    )
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--color-good)]/30 bg-[var(--color-good-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--color-good)]">
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      Healthy
    </span>
  )
}
