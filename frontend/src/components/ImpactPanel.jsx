import Icon from './Icon'
import ResourceState from './ResourceState'
import { IncidentSeverityBadge } from './RecoveryBadges'
import { count, ratePercent, times } from '../lib/format'

export default function ImpactPanel({ resource }) {
  const impact = resource.data
  return (
    <ResourceState title="Impact overview" resource={resource}>
      <section className="card impact-panel" aria-label="Impact overview">
        <div className="recovery-heading">
          <div>
            <h2>
              <Icon name="network" /> Impact overview
            </h2>
            <p>Measured journeys and the user-visible cost of this incident.</p>
          </div>
          <IncidentSeverityBadge severity={impact?.severity} />
        </div>
        {impact && (
          <>
            <div className="impact-severity">
              <strong>
                Burn {times(impact.severity.burn_rate)} vs page threshold{' '}
                {times(impact.severity.page_threshold)}
              </strong>
              <p>{impact.severity.reason}</p>
            </div>
            {impact.named_component && (
              <div className="component-callout">
                <Icon name="cpu" />
                <div>
                  <span>Named failing component</span>
                  <strong>{impact.named_component}</strong>
                  <p>Impact is confined to this named component.</p>
                </div>
              </div>
            )}
            <div className="impact-rates">
              <div>
                <span>Internal error rate</span>
                <strong>{ratePercent(impact.internal_error_rate)}</strong>
              </div>
              <div>
                <span>User-visible error rate</span>
                <strong>{ratePercent(impact.user_visible_error_rate)}</strong>
              </div>
            </div>
            {impact.amplification && (
              <div className="amplification-panel">
                <h3>Retry amplification</h3>
                <div className="amplification-metrics">
                  <div>
                    <span>Failed-attempt rate</span>
                    <strong>
                      {ratePercent(impact.amplification.failed_attempt_rate)}
                    </strong>
                  </div>
                  <div>
                    <span>Attempts per failed request</span>
                    <strong>
                      {Number(
                        impact.amplification.attempts_per_failed_request?.toFixed(
                          2,
                        ),
                      ) || '—'}
                    </strong>
                  </div>
                  <div>
                    <span>Load amplification</span>
                    <strong>
                      {times(impact.amplification.load_amplification)}
                    </strong>
                  </div>
                </div>
                <p className="counter-line">
                  Source counters: <code>upstream_rq_total</code>{' '}
                  <b>
                    {count(impact.amplification.counters.upstream_rq_total)}
                  </b>
                  <span>·</span>
                  <code>upstream_rq_retry</code>{' '}
                  <b>
                    {count(impact.amplification.counters.upstream_rq_retry)}
                  </b>
                </p>
              </div>
            )}
            <div className="recovery-table-scroll">
              <table className="data">
                <thead>
                  <tr>
                    <th>Affected service</th>
                    <th>Route</th>
                    <th className="text-right">User-visible requests</th>
                    <th className="text-right">Error rate</th>
                  </tr>
                </thead>
                <tbody>
                  {impact.affected.map((row) => (
                    <tr key={`${row.service}-${row.route}`}>
                      <td>{row.service}</td>
                      <td>
                        <code>{row.route}</code>
                      </td>
                      <td className="text-right tabular">
                        {count(row.user_visible_requests)}
                      </td>
                      <td className="text-right tabular">
                        {ratePercent(row.user_visible_error_rate)}
                      </td>
                    </tr>
                  ))}
                  {!impact.affected.length && (
                    <tr>
                      <td colSpan={4}>
                        No affected user-visible routes were measured in this
                        window.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>
    </ResourceState>
  )
}
