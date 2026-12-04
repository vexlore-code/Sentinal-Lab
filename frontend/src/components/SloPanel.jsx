import { count, percent, times } from '../api'

function BudgetBar({ consumed }) {
  const width = Math.min(Math.max(consumed * 100, 0.75), 100)
  return (
    <div className="h-2.5 w-full overflow-hidden rounded-full bg-line">
      <div className="h-full rounded-full bg-accent" style={{ width: `${width}%` }} />
    </div>
  )
}

export default function SloPanel({ slo }) {
  const { indicator, budget, tiers, exclusions, long_window_mode, long_window_assumption, window } = slo
  return (
    <section className="rounded-xl border border-line bg-surface p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 className="text-xl font-semibold">Service level indicator</h2>
        <p className="text-[15px] text-muted">
          {indicator.service} · objective <span className="font-mono">{percent(indicator.objective)}</span> ·
          measured at the edge, {window.start} to {window.end}
        </p>
      </div>

      <div className="mt-6 grid gap-8 md:grid-cols-3">
        <div>
          <p className="text-[15px] text-muted">User-visible error rate</p>
          <p className="mt-1 font-mono text-5xl tabular text-ink">{percent(indicator.error_rate)}</p>
          <p className="mt-1 font-mono text-[15px] tabular text-muted">
            {count(indicator.errors)} / {count(indicator.total)} requests
          </p>
        </div>
        <div>
          <p className="text-[15px] text-muted">Burn rate, single window</p>
          <p className="mt-1 font-mono text-5xl tabular text-bad">{times(indicator.single_window_burn, 1)}</p>
          <p className="mt-1 text-[15px] text-muted">
            allowed rate <span className="font-mono">{percent(indicator.allowed_error_rate, 3)}</span>
          </p>
        </div>
        <div>
          <p className="text-[15px] text-muted">Error budget, {budget.window_days} days</p>
          <p className="mt-1 font-mono text-5xl tabular text-ink">{percent(budget.consumed_fraction)}</p>
          <p className="mt-1 font-mono text-[15px] tabular text-muted">
            {count(budget.observed_failures)} of {count(Math.round(budget.allowed_failures))} failures
          </p>
          <div className="mt-3">
            <BudgetBar consumed={budget.consumed_fraction} />
          </div>
          <p className="mt-1 text-[15px] text-muted">{percent(budget.remaining_fraction)} remaining</p>
        </div>
      </div>

      <div className="mt-8">
        <h3 className="text-lg font-semibold">Burn-rate ladder</h3>
        <p className="mt-1 text-[15px] text-muted">
          A tier fires only when both its long and short window burn. Long-window mode: {long_window_mode}.
        </p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-[15px]">
            <thead>
              <tr className="border-b border-line text-muted">
                <th className="py-2 pr-4 font-medium">Tier</th>
                <th className="py-2 pr-4 font-medium">Long window</th>
                <th className="py-2 pr-4 font-medium">Short window</th>
                <th className="py-2 pr-4 font-medium">Threshold</th>
                <th className="py-2 pr-4 font-medium">Long burn</th>
                <th className="py-2 pr-4 font-medium">Short burn</th>
                <th className="py-2 pr-4 font-medium">Fired</th>
                <th className="py-2 font-medium">Note</th>
              </tr>
            </thead>
            <tbody>
              {tiers.map((tier) => {
                const note = tier.firing
                  ? 'Page'
                  : tier.blocked_by_long_window && tier.would_page_minutes != null
                    ? `Would page in about ${Math.max(1, Math.round(tier.would_page_minutes))} min if the current rate continues`
                    : 'Below threshold'
                return (
                  <tr key={tier.tier} className="border-b border-line/60">
                    <td className="py-2 pr-4 font-mono tabular">{tier.tier}</td>
                    <td className="py-2 pr-4 font-mono">{tier.long_window}</td>
                    <td className="py-2 pr-4 font-mono">{tier.short_window}</td>
                    <td className="py-2 pr-4 font-mono tabular">{times(tier.factor, 1)}</td>
                    <td className="py-2 pr-4 font-mono tabular">{times(tier.long_burn)}</td>
                    <td className="py-2 pr-4 font-mono tabular">{times(tier.short_burn)}</td>
                    <td className="py-2 pr-4">
                      {tier.firing ? (
                        <span className="rounded-md bg-bad-soft px-2 py-0.5 text-bad">Yes</span>
                      ) : (
                        <span className="text-muted">No</span>
                      )}
                    </td>
                    <td className="py-2 text-muted">{note}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-[15px] text-muted">{long_window_assumption}</p>
      </div>

      <div className="mt-8">
        <h3 className="text-lg font-semibold">Exclusions</h3>
        <p className="mt-1 text-[15px] text-muted">
          Each rule removes what it matched, and the indicator is recomputed without that rule.
        </p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-[15px]">
            <thead>
              <tr className="border-b border-line text-muted">
                <th className="py-2 pr-4 font-medium">Rule</th>
                <th className="py-2 pr-4 font-medium">Removed</th>
                <th className="py-2 font-medium">SLI without the rule</th>
              </tr>
            </thead>
            <tbody>
              {exclusions.map((entry) => (
                <tr key={entry.rule} className="border-b border-line/60">
                  <td className="py-2 pr-4 font-mono">{entry.rule}</td>
                  <td className="py-2 pr-4 font-mono tabular">{count(entry.removed)}</td>
                  <td className="py-2 font-mono tabular">
                    {count(entry.sli_without_rule.errors)} / {count(entry.sli_without_rule.total)} errors (
                    {percent(entry.sli_without_rule.error_rate)})
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}
