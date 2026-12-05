import { useState } from 'react'
import useResource from '../hooks/useResource'
import { postJson } from '../api'

const phases = {
  PR_PREPARED: ['approve', 'Approve exact Git change'],
  APPROVED: ['ci', 'Check CI'],
  CI_PENDING: ['ci', 'Refresh CI'],
  CI_PASSED: ['sync', 'Check controller sync'],
  WAITING_FOR_SYNC: ['sync', 'Refresh controller sync'],
  SYNC_CONFIRMED: ['verify', 'Verify symptom recovery'],
}

export default function GitRecovery({ incident, identity, onChange }) {
  const config = useResource('/gitops/config')
  const sagas = useResource(`/gitops/incidents/${incident.incident_id}/sagas`)
  const [requestKey, setRequestKey] = useState(() => crypto.randomUUID())
  const [selected, setSelected] = useState({})
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const action = incident.plan.actions.find(
    (value) => value.ladder_level === 'roll_back',
  )
  async function invoke(path, values) {
    setBusy(true)
    setMessage('')
    try {
      const human = identity()
      const result = await postJson(path, { ...human, ...values })
      setMessage(
        result.error
          ? `Human reconciliation required: ${result.error}`
          : `Recorded: ${result.phase}`,
      )
      sagas.reload()
      onChange()
    } catch (error) {
      setMessage(error.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="card advanced-section">
      <h3>Git recovery</h3>
      <button
        className="button"
        disabled={busy}
        onClick={() => {
          setRequestKey(crypto.randomUUID())
          setMessage(
            'New request key prepared. Review exact fields before preparing another change.',
          )
        }}
      >
        Prepare a new attempt
      </button>
      <p>
        {config.data?.mode === 'local'
          ? 'Local Git mode: real isolated commit; CI, sync and cluster effects are simulated.'
          : config.data?.mode === 'github'
            ? 'GitHub mode: review the diff, human approval, CI and controller sync before verification.'
            : 'Git recovery is disabled. Configure a separate desired-state repository in config/agent.yaml and restart the API.'}
      </p>
      {action?.changes.length > 0 && (
        <div>
          <p>
            Select the exact fields to restore. Sibling changes remain intact.
          </p>
          {action.changes.map((change) => (
            <label key={change.field} className="advanced-field">
              <input
                type="checkbox"
                checked={selected[change.field] !== false}
                onChange={(event) =>
                  setSelected((current) => ({
                    ...current,
                    [change.field]: event.target.checked,
                  }))
                }
              />
              {change.field}: {change.before} → {change.after}
            </label>
          ))}
          <button
            className="button"
            disabled={
              busy ||
              !config.data?.enabled ||
              !action.changes.some(
                (change) => selected[change.field] !== false,
              ) ||
              incident.status === 'RESOLVED'
            }
            onClick={() =>
              invoke(`/gitops/incidents/${incident.incident_id}/prepare`, {
                action_id: action.action_id,
                idempotency_key: requestKey,
                fields: action.changes
                  .filter((change) => selected[change.field] !== false)
                  .map((change) => change.field),
              })
            }
          >
            Prepare field-level Git change
          </button>
        </div>
      )}
      <button className="button" disabled={busy} onClick={sagas.reload}>
        Refresh Git progress
      </button>
      {(sagas.data?.sagas || []).map((saga) => (
        <article key={saga.saga_id} className="advanced-section">
          <h4>{saga.phase}</h4>
          {saga.prepared?.url && (
            <a href={saga.prepared.url} target="_blank" rel="noreferrer">
              Open draft pull request
            </a>
          )}
          {saga.prepared?.diff && (
            <details>
              <summary>Review exact diff</summary>
              <pre className="advanced-json">{saga.prepared.diff}</pre>
            </details>
          )}
          {saga.error && (
            <p role="status">
              Outcome requires review: {saga.error}. Reconcile the remote system
              before retrying.
            </p>
          )}
          {['HUMAN_REVIEW', 'FAILED', 'PREPARING'].includes(saga.phase) && (
            <button
              className="button"
              disabled={busy}
              onClick={() =>
                invoke(`/gitops/sagas/${saga.saga_id}/reconcile`, {})
              }
            >
              Reconcile recorded phase
            </button>
          )}
          {phases[saga.phase] && !saga.operation && (
            <button
              className="button button-dark"
              disabled={busy}
              onClick={() =>
                invoke(`/gitops/sagas/${saga.saga_id}/advance`, {
                  stage: phases[saga.phase][0],
                })
              }
            >
              {phases[saga.phase][1]}
            </button>
          )}
          {!['COMPENSATED', 'FAILED', 'HUMAN_REVIEW'].includes(saga.phase) &&
            !saga.operation && (
              <button
                className="button"
                disabled={busy}
                onClick={() =>
                  invoke(`/gitops/sagas/${saga.saga_id}/advance`, {
                    stage: 'compensate',
                  })
                }
              >
                Request compensation
              </button>
            )}
          <details>
            <summary>Phase proofs</summary>
            <pre className="advanced-json">
              {JSON.stringify(saga.proofs, null, 2)}
            </pre>
          </details>
        </article>
      ))}
      {message && <p role="status">{message}</p>}
      {sagas.error && (
        <p role="status">Cannot refresh Git progress: {sagas.error.message}</p>
      )}
    </section>
  )
}
