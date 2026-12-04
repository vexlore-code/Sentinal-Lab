import { count, percent, percentSmall, ratePercent, times } from '../lib/format'

function Figure({ label, value, tone, children }) {
  return (
    <div className="px-6 py-4">
      <p className="text-[16px] text-muted">{label}</p>
      <p className={`mt-1 font-mono text-[42px] font-semibold leading-none tabular ${tone || 'text-ink'}`}>
        {value}
      </p>
      <p className="mt-2 text-[16px] text-muted">{children}</p>
    </div>
  )
}

export default function KeyNumbers({ slo }) {
  const { indicator, budget } = slo
  const burn = indicator.single_window_burn
  const burnTone = burn >= 14.4 ? 'text-bad' : burn >= 1 ? 'text-warn' : 'text-good'

  return (
    <section
      aria-label="Key numbers"
      className="grid grid-cols-1 divide-y divide-line border-y border-line bg-surface sm:grid-cols-3 sm:divide-x sm:divide-y-0"
    >
      <Figure label="User-visible error rate" value={ratePercent(indicator.error_rate)}>
        {count(indicator.errors)} of {count(indicator.total)} requests
      </Figure>
      <Figure label="Burn rate right now" value={times(burn)} tone={burnTone}>
        allowed error rate {percent(indicator.allowed_error_rate, 3)}
      </Figure>
      <Figure label={`Error budget used, ${Math.round(budget.window_days)} days`} value={percentSmall(budget.consumed_fraction)}>
        {count(budget.observed_failures)} of {count(budget.allowed_failures)} failures
      </Figure>
    </section>
  )
}
