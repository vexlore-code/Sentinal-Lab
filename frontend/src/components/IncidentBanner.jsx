import { authorName, clock, fieldShort, ratePercent, slugToSentence, times } from '../lib/format'

const TONES = {
  bad: {
    frame: 'border-bad bg-bad-soft',
    chip: 'bg-bad text-white',
    label: 'Critical',
    value: 'text-bad',
  },
  warn: {
    frame: 'border-warn bg-warn-soft',
    chip: 'bg-warn text-white',
    label: 'Elevated burn',
    value: 'text-warn',
  },
  good: {
    frame: 'border-good bg-good-soft',
    chip: 'bg-good text-white',
    label: 'Within budget',
    value: 'text-good',
  },
}

function severity(burn) {
  if (burn >= 14.4) return 'bad'
  if (burn >= 1) return 'warn'
  return 'good'
}

function changeVerb(previous, current) {
  const before = Number(previous)
  const after = Number(current)
  if (Number.isFinite(before) && Number.isFinite(after)) {
    if (after < before) return 'cut'
    if (after > before) return 'raised'
  }
  return 'changed'
}

function CauseSentence({ attribution }) {
  const cause = attribution.cause
  if (cause) {
    const field = (
      <span className="font-mono text-[0.92em]">{fieldShort(cause.field)}</span>
    )
    return (
      <>
        Likely cause: {field} {changeVerb(cause.previous_value, cause.current_value)}{' '}
        <span className="font-mono">{cause.previous_value}</span> →{' '}
        <span className="font-mono">{cause.current_value}</span> on{' '}
        {cause.object.kind}/{cause.object.name}{' '}
        <span className="text-muted">
          (commit <span className="font-mono">{cause.commit}</span> by {authorName(cause.author)},{' '}
          {clock(cause.time)})
        </span>
        .
      </>
    )
  }
  if (attribution.non_config_cause) {
    const reason = attribution.non_config_cause.reason || attribution.non_config_cause.object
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

export default function IncidentBanner({ slo, attribution }) {
  const burn = slo.indicator.single_window_burn
  const tone = TONES[severity(burn)]
  const attributed = attribution.status === 'ATTRIBUTED'
  const withinBudget = burn < 1

  return (
    <section
      aria-label="Incident headline"
      role="status"
      className={`border-l-4 px-5 py-4 ${tone.frame}`}
    >
      <div className="flex items-start justify-between gap-6">
        <p className="max-w-[1000px] text-[23px] font-medium leading-[1.45] text-ink">
          <span className="font-semibold">{slo.indicator.service}</span> is failing{' '}
          <span className={`font-mono font-semibold tabular ${tone.value}`}>
            {ratePercent(slo.indicator.error_rate)}
          </span>{' '}
          of requests
          {withinBudget ? (
            <>
              , within the error budget at{' '}
              <span className="font-mono font-semibold tabular">{times(burn)}</span>.
            </>
          ) : (
            <>
              , burning the error budget{' '}
              <span className="font-mono font-semibold tabular">{times(burn)}</span> too fast.
            </>
          )}{' '}
          <CauseSentence attribution={attribution} />
        </p>
        <div className="shrink-0 text-right">
          <span className={`inline-block rounded px-2.5 py-1 text-[15px] font-medium ${tone.chip}`}>
            {tone.label}
          </span>
          <p
            className={`mt-2 text-[15px] font-medium ${
              attributed ? 'text-good' : 'text-warn'
            }`}
          >
            {attributed ? 'Attributed' : 'Needs review'}
          </p>
        </div>
      </div>
      <p className="mt-2 text-[16px] text-muted">
        {slugToSentence(attribution.failure_mode)}.{' '}
        {attribution.summary
          ? attribution.summary.charAt(0).toUpperCase() + attribution.summary.slice(1)
          : ''}
      </p>
    </section>
  )
}
