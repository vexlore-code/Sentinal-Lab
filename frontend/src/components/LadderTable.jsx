import { times, minutesNote } from '../lib/format'

function tierState(tier) {
  if (tier.firing)
    return {
      bar: 'var(--color-bad)',
      label: 'Firing',
      cls: 'text-[var(--color-bad)] font-semibold',
    }
  if (tier.would_page_minutes != null && tier.would_page_minutes < 60)
    return {
      bar: 'var(--color-warn)',
      label: `Pages in about ${minutesNote(tier.would_page_minutes)}`,
      cls: 'text-[var(--color-warn)] font-medium',
    }
  if (tier.would_page_minutes != null)
    return {
      bar: 'var(--color-accent)',
      label: `Pages in about ${minutesNote(tier.would_page_minutes)}`,
      cls: 'text-[var(--color-ink)]',
    }
  return {
    bar: 'var(--color-line)',
    label: 'Below threshold',
    cls: 'text-[var(--color-muted)]',
  }
}

function MiniBurnBar({ label, value, factor, color }) {
  const scale = Math.max(value, factor) * 1.15
  const width = Math.min(100, (value / scale) * 100)
  const tick = Math.min(99.5, (factor / scale) * 100)
  return (
    <div
      className="flex items-center gap-2"
      title={`${label} burn ${times(value)} vs threshold ${factor}×`}
    >
      <span className="w-8 shrink-0 text-[11px] text-[var(--color-muted)]">
        {label}
      </span>
      <div className="relative h-2 flex-1 rounded-full bg-[var(--color-line-2)]">
        <div
          className="h-full rounded-full"
          style={{ width: `${width}%`, background: color }}
        />
        <span
          aria-hidden="true"
          className="absolute -top-0.5 h-3 w-[2px] bg-[var(--color-ink)]/60"
          style={{ left: `${tick}%` }}
        />
      </div>
      <span className="w-10 shrink-0 text-right font-mono text-[11.5px] tabular text-[var(--color-ink)]">
        {times(value)}
      </span>
    </div>
  )
}

export default function LadderTable({ slo }) {
  return (
    <section aria-label="Burn-rate ladder" className="card overflow-hidden">
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[var(--color-line)] px-5 py-3">
        <h2 className="text-[15px] font-semibold">Burn-rate ladder</h2>
        <p className="text-xs text-[var(--color-muted)]">
          A tier fires only when the long and short windows both burn past its
          factor.
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="data">
          <thead>
            <tr>
              <th>Tier</th>
              <th>Long / short window</th>
              <th>Threshold</th>
              <th className="w-[26%]">Long-window burn</th>
              <th className="w-[26%]">Short-window burn</th>
              <th>Action</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {slo.tiers.map((tier) => {
              const state = tierState(tier)
              const barColor = tier.firing
                ? 'var(--color-bad)'
                : 'var(--color-accent)'
              return (
                <tr key={tier.tier}>
                  <td className="font-mono font-medium">{tier.tier}</td>
                  <td className="font-mono text-[13px]">
                    {tier.long_window} / {tier.short_window}
                  </td>
                  <td className="font-mono tabular">{times(tier.factor)}</td>
                  <td>
                    <MiniBurnBar
                      label="1h+"
                      value={tier.long_burn}
                      factor={tier.factor}
                      color={barColor}
                    />
                  </td>
                  <td>
                    <MiniBurnBar
                      label="now"
                      value={tier.short_burn}
                      factor={tier.factor}
                      color={barColor}
                    />
                  </td>
                  <td className="capitalize text-[var(--color-ink-2)]">
                    {tier.action}
                  </td>
                  <td>
                    <span
                      className={`flex items-center gap-1.5 text-[12.5px] ${state.cls}`}
                    >
                      <span
                        aria-hidden="true"
                        className="inline-block h-2 w-2 rounded-full"
                        style={{ background: state.bar }}
                      />
                      {state.label}
                    </span>
                    {tier.blocked_by_long_window && !tier.firing && (
                      <span className="mt-0.5 block text-[11px] text-[var(--color-muted)]">
                        Long window below factor
                      </span>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="border-t border-[var(--color-line)] bg-[var(--color-surface-2)] px-5 py-2.5 text-xs text-[var(--color-muted)]">
        {slo.long_window_assumption}
      </p>
    </section>
  )
}
