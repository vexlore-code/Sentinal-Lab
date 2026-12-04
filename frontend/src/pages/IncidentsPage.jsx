import { SeverityBadge, StatusBadge } from '../components/StatusBadge'
import { ratePercent, times, count } from '../lib/format'

function openIncident(slo, attribution) {
  return {
    id: `INC-${slo.scenario}-01`,
    title: slo.title,
    service: slo.indicator.service,
    errorRate: slo.indicator.error_rate,
    burn: slo.indicator.single_window_burn,
    errors: slo.indicator.errors,
    total: slo.indicator.total,
    status: attribution.status,
    window: slo.window,
    cause: attribution.cause
      ? `${attribution.cause.object.kind}/${attribution.cause.object.name}`
      : attribution.non_config_cause?.object || 'Unattributed',
  }
}

export default function IncidentsPage({ slo, attribution }) {
  const inc = openIncident(slo, attribution)
  return (
    <div className="space-y-4">
      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[var(--color-line)] px-5 py-3">
          <h2 className="text-[15px] font-semibold">Incidents</h2>
          <p className="text-xs text-[var(--color-muted)]">
            Open incidents for the selected scenario window
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="data">
            <thead>
              <tr>
                <th>Incident</th>
                <th>Service</th>
                <th>Severity</th>
                <th>Attribution</th>
                <th className="text-right">Error rate</th>
                <th className="text-right">Burn</th>
                <th>Window (UTC+6)</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>
                  <span className="font-mono font-medium">{inc.id}</span>
                  <span className="block text-[12.5px] text-[var(--color-muted)]">
                    {inc.title}
                  </span>
                </td>
                <td className="font-mono">{inc.service}</td>
                <td>
                  <SeverityBadge burn={inc.burn} />
                </td>
                <td>
                  <StatusBadge status={inc.status} />
                </td>
                <td className="text-right font-mono tabular">
                  {ratePercent(inc.errorRate)}
                </td>
                <td className="text-right font-mono tabular">
                  {times(inc.burn)}
                </td>
                <td className="font-mono text-[12.5px]">
                  {inc.window.start.slice(11, 16)}–
                  {inc.window.end.slice(11, 16)}
                  <span className="block text-[11.5px] text-[var(--color-muted)]">
                    {inc.window.start.slice(0, 10)}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="card px-5 py-4">
        <h2 className="text-[15px] font-semibold">Impact summary</h2>
        <p className="mt-2 text-[13.5px] text-[var(--color-ink-2)]">
          {count(inc.errors)} of {count(inc.total)} requests failed during the{' '}
          {slo.window.start.slice(11, 16)}–{slo.window.end.slice(11, 16)}{' '}
          window. At <span className="font-mono">{times(inc.burn)}</span> burn
          the error budget is being consumed{' '}
          {inc.burn >= 1 ? 'faster' : 'slower'} than the objective allows. Cause
          is traced to{' '}
          <span className="font-mono font-medium">{inc.cause}</span>.
        </p>
      </section>

      <section className="card px-5 py-4">
        <h2 className="text-[15px] font-semibold">More incidents</h2>
        <p className="mt-2 text-[13px] text-[var(--color-muted)]">
          Incident list across scenarios and history arrives with R3 (impact)
          and R6 (closure). Currently a single incident is derived per scenario
          from the SLO evaluation.
        </p>
      </section>
    </div>
  )
}
