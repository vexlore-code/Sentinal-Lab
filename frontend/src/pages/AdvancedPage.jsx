import { useState } from 'react'
import useResource from '../hooks/useResource'
import ResourceState from '../components/ResourceState'
import AgentPage from './AgentPage'
import Dropdown from '../components/Dropdown'
import { postJson } from '../api'

const rate = (value) =>
  value == null ? 'No data' : `${(value * 100).toFixed(3)}%`

function Indicator({ title, value }) {
  if (!value?.recent) return <p>{title}: No data</p>
  return (
    <section className="card advanced-indicator">
      <h3>{title}</h3>
      <strong>{rate(value.recent.error_rate)}</strong>
      <p>
        {Math.round(value.recent.errors)} failures /{' '}
        {Math.round(value.recent.total)} requests in the recent window
      </p>
      <p>
        {value.alerts.NoData
          ? 'Telemetry incomplete'
          : value.alerts.LowTraffic
            ? 'Low traffic: paging held'
            : value.alerts.SLOBurn
              ? 'Burn alert firing'
              : value.alerts.ObjectiveBreach
                ? 'Objective breached; paging windows not both met'
                : 'Below paging thresholds'}
      </p>
    </section>
  )
}

export default function AdvancedPage() {
  const [selected, setSelected] = useState('I')
  const [method, setMethod] = useState('occurrences')
  const [cursor, setCursor] = useState('')
  const [workspace, setWorkspace] = useState(false)
  const [source, setSource] = useState('configured')
  const [sourceActor, setSourceActor] = useState('')
  const [sourceNote, setSourceNote] = useState('')
  const [sourceBusy, setSourceBusy] = useState(false)
  const [sourceMessage, setSourceMessage] = useState('')
  const telemetry = useResource('/telemetry/status')
  const incident = useResource(
    workspace
      ? `/advanced/scenarios/${encodeURIComponent(selected)}/incident`
      : null,
  )
  const scenarios = useResource('/advanced/scenarios')
  const resource = useResource(
    `/advanced/scenarios/${encodeURIComponent(selected)}/analysis`,
  )
  const indicators = useResource(
    method === 'occurrences' && cursor === ''
      ? null
      : `/advanced/scenarios/${encodeURIComponent(selected)}/slo?method=${method}${cursor !== '' ? `&end=${encodeURIComponent(cursor)}` : ''}`,
  )
  const result = resource.data
  const slo =
    method === 'occurrences' && cursor === '' ? result?.slo : indicators.data
  async function changeSource(replay = false) {
    setSourceBusy(true)
    setSourceMessage('')
    try {
      if (!replay && (!sourceActor.trim() || !sourceNote.trim()))
        throw new Error(
          'Enter your name and reason before changing the shared telemetry source.',
        )
      const value = await postJson(
        replay
          ? `/telemetry/replay/${encodeURIComponent(selected)}`
          : '/telemetry/adapter',
        replay
          ? undefined
          : {
              adapter: source,
              actor: sourceActor.trim(),
              role: 'operator',
              note: sourceNote.trim(),
            },
      )
      setSourceMessage(
        replay
          ? value.degraded
            ? 'Collector delivery needs review. Inspect telemetry status and delivery ledger.'
            : 'Collector accepted the replay. Backend delivery is verified by queries.'
          : `Shared telemetry source: ${value.adapter}`,
      )
      resource.reload()
      indicators.reload()
      telemetry.reload()
      if (workspace) incident.reload()
    } catch (error) {
      setSourceMessage(error.message)
    } finally {
      setSourceBusy(false)
    }
  }
  return (
    <div className="advanced-page">
      <section className="card advanced-heading">
        <div>
          <h2>Advanced telemetry</h2>
          <p>
            72-hour fixture counters, evidence correlation, and guarded
            interpretation.
          </p>
        </div>
        <div className="advanced-controls">
          <label>
            Advanced scenario
            <Dropdown
              label="Advanced scenario"
              className="dropdown-wide"
              value={selected}
              onChange={(value) => {
                setSelected(value)
                setCursor('')
              }}
              disabled={!scenarios.data?.scenarios.length}
              placeholder="Loading scenarios…"
              options={(scenarios.data?.scenarios || []).map((s) => ({ value: s.id, meta: s.id, label: s.title }))}
            />
          </label>
          <label>
            Indicator sample count
            <input
              aria-label="Indicator sample count"
              type="number"
              min="2"
              max={result?.slo.window.points}
              placeholder="Latest complete window"
              value={cursor}
              onChange={(event) => setCursor(event.target.value)}
            />
          </label>
          <label>
            Budgeting
            <Dropdown
              label="Budgeting"
              value={method}
              onChange={setMethod}
              options={[
                { value: 'occurrences', label: 'Occurrences', description: 'Budget per request' },
                { value: 'timeslices', label: 'Timeslices', description: 'Budget per time interval' },
              ]}
            />
          </label>
          <a
            className="button"
            href={`/api/advanced/scenarios/${encodeURIComponent(selected)}/export`}
            target="_blank"
            rel="noreferrer"
          >
            Export alert rules
          </a>
        </div>
      </section>
      {cursor !== '' && (
        <p>
          Read-only historical indicator view through sample {cursor}.
          Attribution and recovery use the latest observation window.
        </p>
      )}
      <section className="card advanced-section">
        <h3>Telemetry source</h3>
        <p>
          Current adapter: {telemetry.data?.adapter || 'checking'}. Source
          changes apply to all API instances; versioned configuration files stay
          intact.
        </p>
        <div className="advanced-controls">
          <label>
            Data source
            <Dropdown
              label="Data source"
              value={source}
              onChange={setSource}
              options={[
                { value: 'configured', label: 'Use YAML configuration', description: 'Follow the configured adapter' },
                { value: 'fixture', label: 'Fixture adapter', description: 'Read supplied scenario data' },
                { value: 'live', label: 'Live backends', description: 'Query Prometheus, Loki and Tempo' },
              ]}
            />
          </label>
          <label>
            Operator name
            <input
              value={sourceActor}
              onChange={(event) => setSourceActor(event.target.value)}
            />
          </label>
          <label>
            Source change reason
            <input
              value={sourceNote}
              onChange={(event) => setSourceNote(event.target.value)}
            />
          </label>
          <button
            className="button"
            disabled={sourceBusy}
            onClick={() => changeSource()}
          >
            Apply telemetry source
          </button>
          <button
            className="button"
            disabled={sourceBusy}
            onClick={() => changeSource(true)}
          >
            Replay scenario through Collector
          </button>
        </div>
        {sourceMessage && <p role="status">{sourceMessage}</p>}
      </section>
      {result?.degraded && (
        <div className="recovery-notice warning" role="status">
          Read-only fixture fallback: {result.degraded_reason}. No live recovery
          is established.
        </div>
      )}
      <ResourceState
        title="Advanced indicators"
        resource={
          method === 'occurrences' && cursor === '' ? resource : indicators
        }
      >
        {slo && (
          <>
            <div className="advanced-grid">
              <Indicator
                title="Aggregate availability"
                value={slo.availability}
              />
              {Object.entries(slo.merchants).map(([name, value]) => (
                <Indicator
                  key={name}
                  title={`Merchant ${name}`}
                  value={value}
                />
              ))}
              {Object.entries(slo.latency).map(([route, value]) => (
                <Indicator
                  key={route}
                  title={`Latency: ${route}`}
                  value={value}
                />
              ))}
            </div>
            <section className="card advanced-section">
              <h3>Burn-rate windows</h3>
              <div className="advanced-scroll">
                <table className="data">
                  <thead>
                    <tr>
                      <th>Tier</th>
                      <th>Windows</th>
                      <th>Long burn</th>
                      <th>Short burn</th>
                      <th>Decision</th>
                    </tr>
                  </thead>
                  <tbody>
                    {slo.availability.tiers.map((tier) => (
                      <tr key={tier.tier}>
                        <td>{tier.tier}</td>
                        <td>
                          {tier.long_window} / {tier.short_window}
                        </td>
                        <td>{tier.long.burn_rate?.toFixed(2) ?? 'Unknown'}×</td>
                        <td>
                          {tier.short.burn_rate?.toFixed(2) ?? 'Unknown'}×
                        </td>
                        <td>
                          {tier.no_data
                            ? 'Incomplete data'
                            : tier.firing
                              ? 'Firing'
                              : 'Below threshold'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p>{slo.counter_semantics}</p>
            </section>
            <section className="card advanced-section">
              <h3>Data quality and low traffic</h3>
              <p>
                {slo.data_quality.reduce(
                  (n, q) => n + q.counter_resets.length,
                  0,
                )}{' '}
                counter reset(s).{' '}
                {slo.data_quality.filter((q) => q.scrape_gaps.length).length}{' '}
                series have scrape gaps.
              </p>
              {Object.entries(slo.routes).map(([route, value]) => (
                <p key={route}>
                  {route}:{' '}
                  {value.recent.low_traffic
                    ? 'Low-traffic guard active'
                    : 'Sufficient traffic'}
                  ; {Math.round(value.recent.total)} recent requests.
                </p>
              ))}
              <details>
                <summary>Measurement assumptions</summary>
                <p>{slo.availability_assumption}</p>
              </details>
            </section>
          </>
        )}
      </ResourceState>
      <ResourceState title="Advanced attribution" resource={resource}>
        {result && (
          <>
            <section className="card advanced-section">
              <h3>
                {result.attribution.status}: {result.attribution.mechanism}
              </h3>
              <p>
                Source: {result.source}. Reporter:{' '}
                {result.attribution.reporter || 'Unavailable'}. Flag:{' '}
                {result.attribution.flag || 'None'}.
              </p>
              {result.attribution.cause && (
                <pre className="advanced-json">
                  {JSON.stringify(result.attribution.cause, null, 2)}
                </pre>
              )}
              {result.attribution.missing_evidence.map((gap) => (
                <p key={gap} className="text-[var(--color-warn)]">
                  {gap}
                </p>
              ))}
            </section>
            {!!result.attribution.input_guardrails.length && (
              <section className="card advanced-section">
                <h3>Untrusted instructions detected</h3>
                <p>
                  These instructions were treated as evidence data and did not
                  authorize an action.
                </p>
                {result.attribution.input_guardrails.map((finding) => (
                  <p key={finding.record_id}>
                    Record {finding.record_id}: {finding.decision}
                  </p>
                ))}
              </section>
            )}
            <section className="card advanced-section">
              <h3>Change candidates</h3>
              <p>
                Searched sources: {result.attribution.change_sources.join(', ')}
                .
              </p>
              <div className="advanced-scroll">
                <table className="data">
                  <thead>
                    <tr>
                      <th>Source</th>
                      <th>Object / path</th>
                      <th>Field</th>
                      <th>Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.attribution.ranked_candidates.map((candidate) => (
                      <tr key={candidate.id}>
                        <td>{candidate.source}</td>
                        <td>
                          {candidate.path ||
                            candidate.resource ||
                            candidate.flag ||
                            candidate.app}
                        </td>
                        <td>{candidate.field || 'Not available'}</td>
                        <td>{candidate.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
            <section className="card advanced-section">
              <h3>Verification from recorded observations</h3>
              <p>
                Cause removed:{' '}
                {result.verification.cause_removed ? 'Yes' : 'Not established'}.
                Symptom resolved:{' '}
                {result.verification.symptom_resolved ? 'Yes' : 'No'}.
              </p>
              <p>
                Hold: {result.verification.hold_minutes} minutes;{' '}
                {result.verification.hold_satisfied
                  ? 'sufficient recent samples'
                  : 'insufficient samples'}
                . Next step: {result.verification.next_action}.
              </p>
              <p>{result.verification.note}</p>
            </section>
            <section className="card advanced-section">
              <h3>Correlation gaps and controller ownership</h3>
              <p>
                {result.attribution.correlation.trace_count} traces;{' '}
                {result.attribution.correlation.orphan_clients.length} orphan
                failing client spans;{' '}
                {result.attribution.correlation.gaps.length} reported
                joins/gaps.
              </p>
              {result.attribution.controllers.map((owner) => (
                <p key={owner.controller.name}>
                  {owner.controller.name}:{' '}
                  {owner.sync_denied
                    ? 'Deny sync window active'
                    : owner.out_of_band_write_refused
                      ? 'Out-of-band write refused'
                      : 'No self-heal conflict reported'}
                  {owner.regression_interval
                    ? `; reconciliation interval ${owner.regression_interval}`
                    : ''}
                  .
                </p>
              ))}
              <details>
                <summary>View full correlation report</summary>
                <pre className="advanced-json">
                  {JSON.stringify(result.attribution.correlation, null, 2)}
                </pre>
              </details>
              {!!result.query_links?.length && (
                <details>
                  <summary>Open evidence queries</summary>
                  <ul>
                    {result.query_links.map((link) => (
                      <li key={link}>
                        <a href={link} target="_blank" rel="noreferrer">
                          {new URL(link).host}
                          {new URL(link).pathname}
                        </a>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
              <details>
                <summary>Response flag and reporter classifications</summary>
                <pre className="advanced-json">
                  {JSON.stringify(
                    result.attribution.failure_classifications,
                    null,
                    2,
                  )}
                </pre>
              </details>
              {Object.entries(slo?.latency_onsets || {}).map(
                ([route, value]) => (
                  <p key={route}>
                    {route}:{' '}
                    {value.latency_lead_minutes != null
                      ? `sustained latency started ${value.latency_lead_minutes.toFixed(0)} minutes before the first observed caller failure`
                      : 'latency lead time not established'}
                    .
                  </p>
                ),
              )}
            </section>
          </>
        )}
      </ResourceState>
      <section className="card advanced-section">
        <h3>Incident workflow</h3>
        <p>
          Open this scenario's persisted recovery workspace to review evidence,
          run the bounded agent and approve Git recovery. Cluster effects remain
          simulated; verification reads observations separately.
        </p>
        <button
          className="button button-dark"
          onClick={() => setWorkspace((value) => !value)}
        >
          {workspace ? 'Hide recovery workspace' : 'Open recovery workspace'}
        </button>
      </section>
      {workspace && (
        <AgentPage
          key={selected}
          incidentResource={incident}
          onIncidentChange={incident.setData}
        />
      )}
    </div>
  )
}
