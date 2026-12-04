import { useState } from 'react'
import { count, percent } from '../lib/format'

export default function ExclusionsPanel({ slo }) {
  const [open, setOpen] = useState(false)
  const rules = slo.exclusions
  const maxRemoved = Math.max(...rules.map((r) => r.removed), 1)

  return (
    <section aria-label="Exclusion analysis" className="card overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-controls="exclusion-table"
        className="flex w-full items-center justify-between gap-3 px-5 py-3 text-left"
      >
        <span className="text-[15px] font-semibold">Exclusion analysis</span>
        <span className="flex items-center gap-2 text-[13px] text-[var(--color-muted)]">
          {rules.length} rules · what each removes from the indicator
          <svg
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            style={{
              transform: open ? 'rotate(90deg)' : 'none',
              transition: 'transform 120ms ease',
            }}
          >
            <polyline points="9 18 15 12 9 6" />
          </svg>
        </span>
      </button>
      {open && (
        <div id="exclusion-table" className="overflow-x-auto">
          <table className="data">
            <thead>
              <tr>
                <th>Rule</th>
                <th>Removed</th>
                <th className="w-[30%]">Share of removed</th>
                <th>Errors without rule</th>
                <th>Rate without rule</th>
              </tr>
            </thead>
            <tbody>
              {rules.map((entry) => {
                const width = (entry.removed / maxRemoved) * 100
                const rateChanged =
                  Math.abs(
                    entry.sli_without_rule.error_rate -
                      slo.indicator.error_rate,
                  ) > 1e-9
                return (
                  <tr key={entry.rule}>
                    <td className="font-mono">{entry.rule}</td>
                    <td className="font-mono tabular">
                      {count(entry.removed)}
                    </td>
                    <td>
                      <div className="h-2 rounded-full bg-[var(--color-line-2)]">
                        <div
                          className="h-full rounded-full bg-[var(--color-accent)]"
                          style={{ width: `${width}%` }}
                        />
                      </div>
                    </td>
                    <td className="font-mono tabular">
                      {count(entry.sli_without_rule.errors)} /{' '}
                      {count(entry.sli_without_rule.total)}
                    </td>
                    <td
                      className={`font-mono tabular ${rateChanged ? 'text-[var(--color-warn)] font-medium' : 'text-[var(--color-muted)]'}`}
                    >
                      {percent(entry.sli_without_rule.error_rate, 2)}
                      {rateChanged && (
                        <span className="ml-1 text-[11px]">changed</span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
