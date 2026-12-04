import {
  authorName,
  clock,
  fieldShort,
  ratePercent,
  slugToSentence,
  times,
} from '../lib/format'
import { SeverityBadge, StatusBadge } from './StatusBadge'

function changeVerb(previous, current) {
  const before = Number(previous),
    after = Number(current)
  if (Number.isFinite(before) && Number.isFinite(after)) {
    if (after < before) return 'cut'
    if (after > before) return 'raised'
  }
  return 'changed'
}

function CauseSentence({ attribution }) {
  const cause = attribution.cause
  if (cause) {
    return (
      <>
        Likely cause:{' '}
        <span className="font-mono text-[0.92em]">
          {fieldShort(cause.field)}
        </span>{' '}
        {changeVerb(cause.previous_value, cause.current_value)}{' '}
        <span className="font-mono">{cause.previous_value}</span> →{' '}
        <span className="font-mono">{cause.current_value}</span> on{' '}
        {cause.object.kind}/{cause.object.name}{' '}
        <span className="text-[var(--color-muted)]">
          (commit <span className="font-mono">{cause.commit}</span> by{' '}
          {authorName(cause.author)}, {clock(cause.time)})
        </span>
        .
      </>
    )
  }
  if (attribution.non_config_cause) {
    const reason =
      attribution.non_config_cause.reason || attribution.non_config_cause.object
    return (
      <>
        Likely cause: {reason.charAt(0).toUpperCase() + reason.slice(1)}
        {reason.endsWith('.') ? '' : '.'}
      </>
    )
  }
  const missing = attribution.missing_evidence || []
  const article = /^[aeiou]/i.test(missing[0] || '') ? 'an ' : 'a '
  return (
    <>
      The cause is not proven
      {missing.length > 0
        ? `: the evidence is missing ${article}${missing.join(', ').toLowerCase()}.`
        : ' by the evidence.'}{' '}
      A human must review before any action.
    </>
  )
}

export default function IncidentHeadline({ slo, attribution }) {
  const burn = slo.indicator.single_window_burn
  const withinBudget = burn < 1
  const tone =
    burn >= 14.4
      ? 'var(--color-bad)'
      : burn >= 1
        ? 'var(--color-warn)'
        : 'var(--color-good)'

  return (
    <section
      aria-label="Incident headline"
      role="status"
      className="card relative overflow-hidden px-5 py-4"
      style={{ borderLeft: `3px solid ${tone}` }}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-[var(--color-muted)]">
            {slo.title}
          </span>
          <StatusBadge status={attribution.status} />
          <SeverityBadge burn={burn} />
        </div>
        <span className="font-mono text-xs tabular text-[var(--color-muted)]">
          {slo.window.start.slice(0, 10)} · {slo.window.start.slice(11, 16)}–
          {slo.window.end.slice(11, 16)} (+06:00)
        </span>
      </div>

      <p className="mt-2 max-w-[1100px] text-[19px] font-medium leading-[1.5] text-[var(--color-ink)]">
        <span className="font-semibold">{slo.indicator.service}</span> is
        failing{' '}
        <span
          className="font-mono font-semibold tabular"
          style={{ color: tone }}
        >
          {ratePercent(slo.indicator.error_rate)}
        </span>{' '}
        of requests
        {withinBudget ? (
          <>
            {' '}
            — within the error budget at{' '}
            <span className="font-mono font-semibold tabular">
              {times(burn)}
            </span>
            .
          </>
        ) : (
          <>
            {' '}
            — burning the error budget{' '}
            <span className="font-mono font-semibold tabular">
              {times(burn)}
            </span>{' '}
            too fast.
          </>
        )}{' '}
        <CauseSentence attribution={attribution} />
      </p>

      <p className="mt-1.5 text-[13px] text-[var(--color-muted)]">
        {slugToSentence(attribution.failure_mode)}.{' '}
        {attribution.summary
          ? attribution.summary.charAt(0).toUpperCase() +
            attribution.summary.slice(1)
          : ''}
      </p>
    </section>
  )
}
