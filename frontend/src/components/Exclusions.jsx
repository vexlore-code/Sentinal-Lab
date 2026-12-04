import { count, percent } from '../lib/format'

export default function Exclusions({ slo }) {
  return (
    <details className="exclusions border-y border-line bg-surface">
      <summary className="flex items-baseline gap-3 px-4 py-3 text-[16px]">
        <span aria-hidden="true" className="chevron inline-block text-muted">
          ›
        </span>
        <span className="font-semibold">Exclusions</span>
        <span className="text-muted">
          {slo.exclusions.length} rules remove what they matched, then the indicator is recomputed
          without each rule.
        </span>
      </summary>
      <div className="px-4 pb-4">
        <table className="w-full text-left text-[16px]">
          <thead>
            <tr className="border-y border-line text-muted">
              <th className="py-2 pr-4 font-medium">Rule</th>
              <th className="py-2 pr-4 font-medium">Removed</th>
              <th className="py-2 font-medium">Errors and rate without the rule</th>
            </tr>
          </thead>
          <tbody>
            {slo.exclusions.map((entry) => (
              <tr key={entry.rule} className="border-b border-line/70">
                <td className="py-2 pr-4 font-mono">{entry.rule}</td>
                <td className="py-2 pr-4 font-mono tabular">{count(entry.removed)}</td>
                <td className="py-2 font-mono tabular">
                  {count(entry.sli_without_rule.errors)} of {count(entry.sli_without_rule.total)}{' '}
                  <span className="text-muted">({percent(entry.sli_without_rule.error_rate, 2)})</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}
