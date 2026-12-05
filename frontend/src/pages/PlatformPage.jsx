import useResource from '../hooks/useResource'
import ResourceState from '../components/ResourceState'

export default function PlatformPage() {
  const status = useResource('/platform/status')
  const value = status.data
  return (
    <ResourceState title="Platform health" resource={status}>
      <div className="advanced-page">
        <section className="card advanced-heading">
          <h2>Platform health</h2>
          <p>
            Operational observations for the API instance serving this request.
            Shared database outcomes cover all instances.
          </p>
          <button className="button" onClick={status.reload}>
            Refresh platform status
          </button>
        </section>
        {value && (
          <>
            <div className="advanced-grid">
              <section className="card advanced-indicator">
                <h3>Worker</h3>
                <strong>
                  {value.dependencies.worker ? 'Available' : 'Heartbeat stale'}
                </strong>
                <p>
                  Database:{' '}
                  {value.dependencies.database ? 'Available' : 'Unavailable'}
                </p>
              </section>
              <section className="card advanced-indicator">
                <h3>Action queue</h3>
                <strong>{value.queue.depth} pending</strong>
                <p>
                  Oldest: {value.queue.oldest_age_seconds.toFixed(1)} seconds.
                  Failed/refused: {value.queue.failed_or_refused}.
                </p>
              </section>
              <section className="card advanced-indicator">
                <h3>Durable outcomes</h3>
                <strong>{value.actions.succeeded} succeeded</strong>
                <p>
                  {value.actions.failed} failed;{' '}
                  {value.queue.notifications_pending} notification records
                  pending.
                </p>
              </section>
              <section className="card advanced-indicator">
                <h3>API request rate</h3>
                <strong>{value.self_slo.request_rate.toFixed(2)}/s</strong>
                <p>
                  {value.self_slo.requests} samples in{' '}
                  {value.self_slo.window_seconds} seconds.
                </p>
              </section>
              <section className="card advanced-indicator">
                <h3>API latency p95</h3>
                <strong>
                  {value.self_slo.latency_p95_seconds == null
                    ? 'No samples'
                    : `${(value.self_slo.latency_p95_seconds * 1000).toFixed(1)} ms`}
                </strong>
                <p>{value.self_slo.latency_method}</p>
              </section>
              <section className="card advanced-indicator">
                <h3>Platform error budget</h3>
                <strong>
                  {value.self_slo.burn_rate == null
                    ? 'No samples'
                    : `${value.self_slo.burn_rate.toFixed(2)}× burn`}
                </strong>
                <p>
                  Objective {(value.self_slo.objective * 100).toFixed(2)}%.
                  Event stream: {value.audit.projection_events} persisted
                  changes.
                </p>
              </section>
            </div>
            <section className="card advanced-section">
              <h3>Alert state</h3>
              <div className="advanced-scroll">
                <table className="data">
                  <thead>
                    <tr>
                      <th>Alert</th>
                      <th>State</th>
                      <th>Condition</th>
                    </tr>
                  </thead>
                  <tbody>
                    {value.alert_definitions.map((alert) => (
                      <tr key={alert.name}>
                        <td>{alert.name}</td>
                        <td>{alert.active ? 'Firing' : 'Clear'}</td>
                        <td>{alert.condition}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p>
                These are evaluated platform alerts. They do not establish a
                production availability SLA.
              </p>
            </section>
          </>
        )}
      </div>
    </ResourceState>
  )
}
