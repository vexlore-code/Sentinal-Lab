import { minutesNote, times } from '../lib/format'

function tierState(tier) {
  if (tier.firing) {
    return { bar: 'bg-bad', label: 'Firing', text: 'text-bad font-medium' }
  }
  if (tier.would_page_minutes != null && tier.would_page_minutes < 60) {
    return {
      bar: 'bg-accent/50',
      label: `Would page in about ${minutesNote(tier.would_page_minutes)}`,
      text: 'text-warn font-medium',
    }
  }
  if (tier.would_page_minutes != null) {
    return {
      bar: 'bg-accent/50',
      label: `Would page in about ${minutesNote(tier.would_page_minutes)}`,
      text: 'text-ink',
    }
  }
  return { bar: 'bg-accent/50', label: 'Below threshold', text: 'text-muted' }
}

function Bar({ label, value, factor, scale, barClass }) {
  const width = `${Math.min(100, (value / scale) * 100)}%`
  const tick = `${Math.min(99.5, (factor / scale) * 100)}%`
  return (
    <div className="flex items-center gap-3">
      <span className="w-12 shrink-0 text-[15px] text-muted">{label}</span>
      <div className="relative h-2.5 flex-1 rounded-sm bg-line/70">
        <div className={`h-full rounded-sm ${barClass}`} style={{ width }} />
        <span
          aria-hidden="true"
          className="absolute -top-1 h-[18px] w-[2px] bg-ink/75"
          style={{ left: tick }}
        />
      </div>
    </div>
  )
}

export default function Ladder({ slo }) {
  return (
    <section aria-label="Burn-rate ladder">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 className="text-[18px] font-semibold">Burn-rate ladder</h2>
        <p className="text-[16px] text-muted">
          A tier fires only when both its long and short window clear the threshold. The dark tick
          marks the threshold.
        </p>
      </div>

      <div className="mt-2 border-t border-line">
        {slo.tiers.map((tier) => {
          const state = tierState(tier)
          const scale = Math.max(tier.long_burn, tier.short_burn, tier.factor) * 1.15
          return (
            <div
              key={tier.tier}
              className="grid grid-cols-1 items-center gap-x-6 gap-y-2 border-b border-line/80 py-3 md:grid-cols-[168px_minmax(0,1fr)_128px_228px]"
            >
              <div>
                <p className="text-[16px] font-semibold">Tier {tier.tier}</p>
                <p className="text-[15px] text-muted">
                  {tier.long_window} long, {tier.short_window} short
                </p>
                <p className="font-mono text-[15px] text-muted">threshold {times(tier.factor)}</p>
              </div>

              <div className="space-y-1.5">
                <Bar
                  label="long"
                  value={tier.long_burn}
                  factor={tier.factor}
                  scale={scale}
                  barClass={state.bar}
                />
                <Bar
                  label="short"
                  value={tier.short_burn}
                  factor={tier.factor}
                  scale={scale}
                  barClass={state.bar}
                />
              </div>

              <div className="whitespace-nowrap font-mono text-[16px] tabular md:text-right">
                <p className="text-muted">long {times(tier.long_burn)}</p>
                <p className="text-ink">short {times(tier.short_burn)}</p>
              </div>

              <div className="flex flex-wrap items-baseline gap-x-2 md:justify-end md:text-right">
                <span className={`text-[16px] ${state.text}`}>{state.label}</span>
              </div>
            </div>
          )
        })}
      </div>

      <p className="mt-2 text-[16px] text-muted">{slo.long_window_assumption}</p>
    </section>
  )
}
