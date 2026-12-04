export function StatusBadge({ status }) {
  const map = {
    ATTRIBUTED: { label: 'Attributed', cls: 'bg-[var(--color-good-2)] text-[var(--color-good)] border-[var(--color-good)]/30' },
    NEEDS_REVIEW: { label: 'Needs review', cls: 'bg-[var(--color-warn-2)] text-[var(--color-warn)] border-[var(--color-warn)]/30' },
  }
  const { label, cls } = map[status] || { label: status, cls: 'bg-[var(--color-surface-2)] text-[var(--color-muted)] border-[var(--color-line)]' }
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-wide ${cls}`}>
      <span className="inline-block h-1.5 w-1.5 rounded-full bg-current opacity-80" />
      {label}
    </span>
  )
}

export function SeverityBadge({ burn }) {
  if (burn >= 14.4) return <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--color-bad)]/30 bg-[var(--color-bad-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--color-bad)]"><span className="h-1.5 w-1.5 rounded-full bg-current" />Critical</span>
  if (burn >= 1)    return <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--color-warn)]/30 bg-[var(--color-warn-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--color-warn)]"><span className="h-1.5 w-1.5 rounded-full bg-current" />Elevated</span>
  return <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--color-good)]/30 bg-[var(--color-good-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--color-good)]"><span className="h-1.5 w-1.5 rounded-full bg-current" />Healthy</span>
}
