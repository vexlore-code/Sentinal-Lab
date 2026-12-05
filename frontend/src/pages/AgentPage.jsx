import { useEffect, useState } from 'react'
import { postJson } from '../api'
import useResource from '../hooks/useResource'
import ResourceState from '../components/ResourceState'
import GitRecovery from '../components/GitRecovery'
import Dropdown from '../components/Dropdown'

export default function AgentPage({ incidentResource, onIncidentChange }) {
  const incident = incidentResource.data
  const root = incident
    ? `/incidents/${encodeURIComponent(incident.incident_id)}`
    : null
  const agent = useResource(root && `${root}/agent`)
  const attribution = useResource(
    incident &&
      `${incident.analysis_kind === 'advanced' ? '/advanced' : ''}/scenarios/${incident.scenario}/attribution`,
  )
  const [level, setLevel] = useState('')
  const [actor, setActor] = useState('')
  const [role, setRole] = useState('operator')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [review, setReview] = useState(null)
  const [candidate, setCandidate] = useState('')
  const [edits, setEdits] = useState({})
  const [policyAction, setPolicyAction] = useState('')
  const state = agent.data
  const reloadAgent = agent.reload
  const reloadIncident = incidentResource.reload
  useEffect(() => {
    if (!state?.loop_enabled) return undefined
    const timer = setInterval(() => {
      reloadAgent()
      reloadIncident()
    }, 2000)
    return () => clearInterval(timer)
  }, [state?.loop_enabled, reloadAgent, reloadIncident])
  const rollback = incident?.plan.actions.find(
    (action) => action.ladder_level === 'roll_back',
  )
  function identity() {
    if (!actor.trim() || !role.trim() || !note.trim())
      throw new Error(
        'Enter your name, role, and a reason before changing controls.',
      )
    return { actor: actor.trim(), role: role.trim(), note: note.trim() }
  }
  async function run(path, body, onSuccess) {
    setBusy(true)
    setMessage('')
    try {
      const value = await postJson(
        path,
        typeof body === 'function' ? body() : body,
      )
      onSuccess?.(value)
      agent.reload()
      incidentResource.reload()
      attribution.reload()
      setMessage('Recorded. Refresh the view to inspect worker progress.')
    } catch (error) {
      setMessage(error.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <ResourceState title="Incident" resource={incidentResource}>
      <div className="advanced-page">
        <section className="card advanced-heading">
          <h2>Agent activity</h2>
          <p>
            One bounded step at a time. The model can propose; code checks
            evidence, policy, budgets, and human control.
          </p>
          <p>
            Scenario {incident?.scenario}. Cluster effects remain simulated.
          </p>
        </section>
        <ResourceState title="Agent controls" resource={agent}>
          {state && (
            <>
              <section className="card advanced-section">
                <h3>
                  {state.status} · {state.autonomy}
                </h3>
                <p>
                  Steps {state.steps}/{state.limits.max_agent_steps} · tool
                  calls {state.tool_calls}/{state.limits.max_tool_calls} ·
                  tokens {state.tokens}/{state.limits.max_tokens}
                </p>
                <div className="advanced-controls">
                  <button
                    className="button button-dark"
                    disabled={
                      busy ||
                      state.loop_enabled ||
                      state.kill_switch ||
                      ['STOPPED', 'ESCALATED', 'AWAITING_CLOSURE'].includes(
                        state.status,
                      )
                    }
                    onClick={() => run(`${root}/agent/run`, identity)}
                  >
                    Run bounded loop
                  </button>
                  <button
                    className="button button-dark"
                    disabled={
                      busy ||
                      state.kill_switch ||
                      state.status === 'STOPPED' ||
                      state.status === 'ESCALATED'
                    }
                    onClick={() => run(`${root}/agent/step`)}
                  >
                    Run one step
                  </button>
                  <button
                    className="button"
                    disabled={busy}
                    onClick={() => {
                      agent.reload()
                      incidentResource.reload()
                    }}
                  >
                    Refresh progress
                  </button>
                  <button
                    className="button"
                    disabled={busy}
                    onClick={() =>
                      run(`${root}/post-incident-review`, undefined, setReview)
                    }
                  >
                    Generate incident review
                  </button>
                </div>
              </section>
              <section className="card advanced-section">
                <h3>Recovery checkpoints</h3>
                <p>
                  Incident: {incident?.status}.{' '}
                  {state.loop_enabled
                    ? `Loop phase: ${state.loop_phase}.`
                    : 'Bounded loop is paused or complete.'}
                </p>
                {state.review_question && (
                  <p role="status">{state.review_question}</p>
                )}
                {agent.error && (
                  <p role="status">
                    Progress refresh failed: {agent.error.message}
                  </p>
                )}
                <div className="advanced-controls">
                  <label>
                    Policy-held action
                    <Dropdown
                      label="Policy-held action"
                      className="dropdown-wide"
                      value={policyAction}
                      onChange={setPolicyAction}
                      options={[
                        { value: '', label: 'Choose exact action' },
                        ...(incident?.plan.actions || [])
                        .filter(
                          (action) =>
                            action.decision === 'HELD_FOR_APPROVAL' &&
                            !action.executed,
                        )
                        .map((action) => ({ value: action.action_id, label: action.description })),
                      ]}
                    />
                  </label>
                  <button
                    className="button"
                    disabled={busy || !policyAction}
                    onClick={() =>
                      run(`${root}/actions/${policyAction}/approve`, identity)
                    }
                  >
                    Approve policy action
                  </button>
                  <button
                    className="button"
                    disabled={
                      busy || !incident?.allowed_actions.includes('verify')
                    }
                    onClick={() => run(`${root}/verify`)}
                  >
                    Verify current recovery
                  </button>
                  <button
                    className="button"
                    disabled={
                      busy || !incident?.allowed_actions.includes('close')
                    }
                    onClick={() => run(`${root}/close`, identity)}
                  >
                    Record human closure
                  </button>
                  {incident?.status === 'ESCALATED' && (
                    <button
                      className="button"
                      disabled={busy}
                      onClick={() => run(`${root}/resume`, identity)}
                    >
                      Review next recovery plan
                    </button>
                  )}
                </div>
              </section>
              <section className="card advanced-section">
                <h3>Human controls</h3>
                <div className="advanced-controls">
                  <label>
                    Your name
                    <input
                      value={actor}
                      onChange={(e) => setActor(e.target.value)}
                      maxLength={200}
                    />
                  </label>
                  <label>
                    Role
                    <input
                      value={role}
                      onChange={(e) => setRole(e.target.value)}
                      maxLength={100}
                    />
                  </label>
                  <label>
                    Reason
                    <input
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      maxLength={4000}
                    />
                  </label>
                  <label>
                    Autonomy
                    <Dropdown
                      label="Autonomy"
                      value={level || state.autonomy}
                      onChange={setLevel}
                      options={[
                        { value: 'L0', meta: 'L0', label: 'Observe', description: 'Read telemetry and explain' },
                        { value: 'L1', meta: 'L1', label: 'Suggest', description: 'Propose changes for human review' },
                        { value: 'L2', meta: 'L2', label: 'Act with approval', description: 'Require approval of the exact action' },
                        { value: 'L3', meta: 'L3', label: 'Act within guardrails', description: 'Allow permitted reversible actions' },
                      ]}
                    />
                  </label>
                </div>
                <div className="advanced-controls">
                  <button
                    className="button"
                    disabled={busy}
                    onClick={() =>
                      run(`${root}/agent/control`, () => ({
                        ...identity(),
                        autonomy: level || state.autonomy,
                      }))
                    }
                  >
                    Apply autonomy
                  </button>
                  <button
                    className="button"
                    disabled={busy}
                    onClick={() =>
                      run(`${root}/agent/control`, () => ({
                        ...identity(),
                        autonomy: 'L0',
                        takeover: true,
                      }))
                    }
                  >
                    Take over this incident
                  </button>
                  <button
                    className="button button-danger"
                    disabled={busy}
                    onClick={() => {
                      if (
                        window.confirm(
                          state.kill_switch
                            ? 'Release the kill switch? Agents remain at L0 until explicitly changed.'
                            : 'Stop all agents and set them to L0?',
                        )
                      )
                        run('/agent/kill-switch', () => ({
                          ...identity(),
                          enabled: !state.kill_switch,
                        }))
                    }}
                  >
                    {state.kill_switch
                      ? 'Release global kill switch'
                      : 'Stop all agents'}
                  </button>
                </div>
                <p>
                  L3 never bypasses emergency, ownership, approval, or scope
                  guards. Releasing the kill switch does not restore autonomy
                  automatically.
                </p>
              </section>
              {message && (
                <div className="recovery-notice warning" role="status">
                  {message}
                </div>
              )}
              {state.proposal && (
                <section className="card advanced-section">
                  <h3>Last proposal</h3>
                  <pre className="advanced-json">
                    {JSON.stringify(state.proposal, null, 2)}
                  </pre>
                  <p>
                    Approve policy-held actions on Remediation. L2 also requires
                    approval of the exact proposal below. Writes use the
                    separate worker.
                  </p>
                  <button
                    className="button"
                    disabled={
                      busy ||
                      state.autonomy !== 'L2' ||
                      state.kill_switch ||
                      !state.proposal.action_id
                    }
                    onClick={() => run(`${root}/agent/approve`, identity)}
                  >
                    Approve this L2 proposal
                  </button>
                </section>
              )}
              <section className="card advanced-section">
                <h3>Operator corrections</h3>
                <p>
                  Review an existing candidate. Corrections can influence later
                  rankings only when that field remains supported by evidence.
                </p>
                <div className="advanced-controls">
                  <label>
                    Candidate
                    <Dropdown
                      label="Candidate"
                      className="dropdown-wide"
                      value={candidate}
                      onChange={setCandidate}
                      options={[
                        { value: '', label: 'Select a candidate' },
                        ...(attribution.data?.ranked_candidates || [])
                        .filter(
                          (value) =>
                            value.field &&
                            (value.change_id ||
                              (value.previous != null &&
                                value.current != null)),
                        )
                        .map((value) => ({
                          value: value.change_id || value.id,
                          label: value.object?.name || value.path || value.resource,
                          description: value.field,
                        })),
                      ]}
                    />
                  </label>
                  <button
                    className="button"
                    disabled={busy || !candidate}
                    onClick={() =>
                      run(`${root}/attribution/review`, () => ({
                        ...identity(),
                        change_id: candidate,
                      }))
                    }
                  >
                    Record attribution review
                  </button>
                  <button
                    className="button"
                    disabled={
                      busy || attribution.data?.status !== 'NEEDS_REVIEW'
                    }
                    onClick={() =>
                      run(`${root}/attribution/review`, () => ({
                        ...identity(),
                        confirm_abstention: true,
                      }))
                    }
                  >
                    Confirm insufficient evidence
                  </button>
                </div>
                {rollback && (
                  <details>
                    <summary>Edit pending rollback values</summary>
                    <p>
                      Targets and fields remain fixed. An edit requires a fresh
                      approval and is stored in history.
                    </p>
                    <div className="advanced-controls">
                      {rollback.changes.map((change) => (
                        <label key={change.field}>
                          {change.field}
                          <input
                            value={edits[change.field] ?? change.after}
                            onChange={(e) =>
                              setEdits((current) => ({
                                ...current,
                                [change.field]: e.target.value,
                              }))
                            }
                          />
                        </label>
                      ))}
                      <button
                        className="button"
                        disabled={busy || !Object.keys(edits).length}
                        onClick={() =>
                          run(
                            `${root}/actions/${rollback.action_id}/edit`,
                            () => ({ ...identity(), after_values: edits }),
                            onIncidentChange,
                          )
                        }
                      >
                        Save plan edit
                      </button>
                    </div>
                  </details>
                )}
              </section>
              <section className="card advanced-section">
                <h3>Recorded trajectory</h3>
                <div className="advanced-scroll">
                  <table className="data">
                    <thead>
                      <tr>
                        <th>Time</th>
                        <th>Event / tool</th>
                        <th>Decision</th>
                        <th>Tokens</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[...state.trajectory].reverse().map((entry, index) => (
                        <tr key={`${entry.at}-${index}`}>
                          <td>
                            {new Date(entry.at).toLocaleTimeString('en-GB', {
                              timeZone: 'Asia/Dhaka',
                            })}
                          </td>
                          <td>
                            {entry.event}
                            <br />
                            {entry.tool || entry.actor || ''}
                          </td>
                          <td>
                            {entry.guardrail?.reason ||
                              entry.reason ||
                              entry.note ||
                              entry.reasoning_summary ||
                              entry.result?.state ||
                              'Recorded'}
                          </td>
                          <td>{entry.tokens ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}
        </ResourceState>
        {incident && (
          <GitRecovery
            incident={incident}
            identity={identity}
            onChange={() => {
              agent.reload()
              incidentResource.reload()
            }}
          />
        )}
        {review && (
          <section className="card advanced-section">
            <h3>Post-incident review · {review.generated_by}</h3>
            {review.degraded && <p>{review.degraded_reason}</p>}
            <pre className="advanced-json">{review.post_incident_review}</pre>
          </section>
        )}
      </div>
    </ResourceState>
  )
}
