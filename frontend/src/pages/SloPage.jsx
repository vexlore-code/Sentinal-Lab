import KpiRow from '../components/KpiRow'
import LadderTable from '../components/LadderTable'
import ExclusionsPanel from '../components/ExclusionsPanel'
import { count, percent, percentSmall, ratePercent, times } from '../lib/format'

export default function SloPage({ slo }) {
  const { indicator, budget } = slo
  return (
    <div className="space-y-4">
      <section className="card px-5 py-4">
        <h2 className="text-[15px] font-semibold">Objective & window</h2>
        <div className="mt-3 grid grid-cols-2 gap-x-8 gap-y-3 text-[13.5px] md:grid-cols-4">
          <div>
            <p className="text-[var(--color-muted)]">Service</p>
            <p className="font-mono">{indicator.service}</p>
          </div>
          <div>
            <p className="text-[var(--color-muted)]">Objective</p>
            <p className="font-mono tabular">
              {percent(indicator.objective, 1)}
            </p>
          </div>
          <div>
            <p className="text-[var(--color-muted)]">Window</p>
            <p className="font-mono">{budget.window_days} days</p>
          </div>
          <div>
            <p className="text-[var(--color-muted)]">Budgeting method</p>
            <p className="font-mono">
              {budget.detail?.split(';')[0]?.trim() || 'occurrences'}
            </p>
          </div>
        </div>
      </section>

      <KpiRow slo={slo} />

      <section className="card overflow-hidden">
        <div className="border-b border-[var(--color-line)] px-5 py-3">
          <h2 className="text-[15px] font-semibold">Error budget detail</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="data">
            <thead>
              <tr>
                <th>Measure</th>
                <th>Value</th>
                <th>Explanation</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Allowed failures (30d)</td>
                <td className="font-mono tabular">
                  {count(budget.allowed_failures)}
                </td>
                <td className="text-[var(--color-muted)]">
                  Objective-implied budget at the observed traffic rate
                </td>
              </tr>
              <tr>
                <td>Observed failures</td>
                <td className="font-mono tabular">
                  {count(budget.observed_failures)}
                </td>
                <td className="text-[var(--color-muted)]">
                  User-visible failures charged to the budget
                </td>
              </tr>
              <tr>
                <td>Consumed</td>
                <td className="font-mono tabular">
                  {percentSmall(budget.consumed_fraction)}
                </td>
                <td className="text-[var(--color-muted)]">
                  Share of the 30-day budget spent in this window
                </td>
              </tr>
              <tr>
                <td>Remaining</td>
                <td className="font-mono tabular">
                  {percentSmall(budget.remaining_fraction)} (
                  {count(budget.remaining)})
                </td>
                <td className="text-[var(--color-muted)]">
                  Budget left after this incident
                </td>
              </tr>
              <tr>
                <td>Single-window burn</td>
                <td className="font-mono tabular">
                  {times(indicator.single_window_burn)}
                </td>
                <td className="text-[var(--color-muted)]">
                  Error rate ÷ allowed error rate
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <LadderTable slo={slo} />
      <ExclusionsPanel slo={slo} />
    </div>
  )
}
