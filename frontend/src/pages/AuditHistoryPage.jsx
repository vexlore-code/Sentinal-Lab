import Icon from '../components/Icon'
import ResourceState from '../components/ResourceState'
import { StatusBadge } from '../components/StatusBadge'
import { slugToSentence } from '../lib/format'

const timeFormatter = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Dhaka',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hour12: false,
})
export function historyTime(value) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : timeFormatter.format(date)
}
function HistoryValue({ value }) {
  if (value == null)
    return <span className="empty-history-value">No earlier value</span>
  return (
    <pre>
      {typeof value === 'string' ? value : JSON.stringify(value, null, 2)}
    </pre>
  )
}
export default function AuditHistoryPage({
  incidentResource,
  historyResource,
}) {
  const incident = incidentResource.data
  return (
    <div className="recovery-page audit-page">
      <ResourceState title="Selected incident" resource={incidentResource}>
        {incident && (
          <section className="card recovery-heading audit-intro">
            <div>
              <h2>
                <Icon name="history" /> Incident audit history
              </h2>
              <p>
                Scenario {incident.scenario} · newest events first · times in
                UTC+6
              </p>
              <code>{incident.incident_id}</code>
            </div>
            <StatusBadge status={incident.status} />
          </section>
        )}
      </ResourceState>
      <ResourceState title="Audit history" resource={historyResource}>
        {historyResource.data && (
          <section className="card audit-events" aria-label="Audit history">
            <div className="recovery-heading">
              <h2>Recorded events</h2>
              <span className="panel-meta">
                {historyResource.data.length} events
              </span>
            </div>
            {historyResource.data.length ? (
              <ol className="audit-timeline">
                {[...historyResource.data].reverse().map((event, index) => (
                  <li
                    key={`${event.at}-${event.event_type}-${index}`}
                    data-event-type={event.event_type}
                  >
                    <span
                      className={`audit-event-dot ${event.event_type.includes('refused') || event.event_type.includes('escalated') ? 'warning' : ''}`}
                    >
                      <Icon
                        name={
                          event.event_type.includes('replayed')
                            ? 'refresh'
                            : 'check'
                        }
                        size={12}
                      />
                    </span>
                    <article>
                      <div className="audit-event-heading">
                        <h3>
                          {slugToSentence(
                            event.event_type.replaceAll('_', ' '),
                          )}
                        </h3>
                        <time dateTime={event.at} title={event.at}>
                          {historyTime(event.at)}
                        </time>
                      </div>
                      <p className="audit-actor">
                        {event.actor}{' '}
                        <span>· {event.role.replaceAll('_', ' ')}</span>
                      </p>
                      <p className="audit-note">{event.note}</p>
                      {(event.before != null || event.after != null) && (
                        <details className="audit-change">
                          <summary>Before → after</summary>
                          <div>
                            <section>
                              <h4>Before</h4>
                              <HistoryValue value={event.before} />
                            </section>
                            <section>
                              <h4>After</h4>
                              <HistoryValue value={event.after} />
                            </section>
                          </div>
                        </details>
                      )}
                      <span className="audit-record">
                        Record <code>{event.record_id}</code>
                      </span>
                    </article>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="verification-empty">
                No history events have been recorded.
              </p>
            )}
          </section>
        )}
      </ResourceState>
    </div>
  )
}
