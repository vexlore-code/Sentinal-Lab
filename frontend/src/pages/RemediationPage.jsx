import { useState } from 'react'
import { postJson } from '../api'
import Icon from '../components/Icon'
import { StatusBadge } from '../components/StatusBadge'
import {
  DecisionBadge,
  IncidentSeverityBadge,
} from '../components/RecoveryBadges'
import ResourceState from '../components/ResourceState'
import LifecycleStepper from '../components/LifecycleStepper'
import DecisionDialog from '../components/DecisionDialog'
import VerificationCard from '../components/VerificationCard'
import EscalationBanner from '../components/EscalationBanner'
import { AnalysisIntent } from '../components/AnalysisPanel'
import PostIncidentReview from '../components/PostIncidentReview'
import RevertPrDraft from '../components/RevertPrDraft'
import { slugToSentence } from '../lib/format'

function executionKey(incidentId, actionId) {
  return `recovery-key:${incidentId}:${actionId}`
}
function storedKey(incidentId, actionId) {
  try {
    return sessionStorage.getItem(executionKey(incidentId, actionId)) || ''
  } catch {
    return ''
  }
}
function guardLabel(value) {
  return value?.replaceAll('-', ' ') || 'Safety'
}
function GuardEvidence({ action }) {
  const findings = action.evidence?.length
    ? action.evidence
    : action.approval_evidence || []
  return (
    findings.length > 0 && (
      <details className="guard-evidence" open={action.decision !== 'ALLOWED'}>
        <summary>
          {action.decision === 'ALLOWED'
            ? 'Approval evidence'
            : 'Guard evidence'}
        </summary>
        <ul>
          {findings.map((evidence, index) => (
            <li key={`${evidence.guard}-${index}`}>
              <strong>{guardLabel(evidence.guard)}</strong>
              <p>{evidence.reason}</p>
              <dl>
                {evidence.author && (
                  <div>
                    <dt>Author</dt>
                    <dd>{evidence.author}</dd>
                  </div>
                )}
                {evidence.age_minutes != null && (
                  <div>
                    <dt>Change age</dt>
                    <dd>{evidence.age_minutes} minutes ago</dd>
                  </div>
                )}
                {evidence.message && (
                  <div>
                    <dt>Commit message</dt>
                    <dd>{evidence.message}</dd>
                  </div>
                )}
                {evidence.pattern && (
                  <div>
                    <dt>Emergency pattern</dt>
                    <dd>
                      <code>{evidence.pattern}</code>
                      {evidence.match && (
                        <>
                          {' '}
                          · matches <code>{evidence.match}</code>
                        </>
                      )}
                    </dd>
                  </div>
                )}
                {evidence.controller?.name && (
                  <div>
                    <dt>Controller</dt>
                    <dd>
                      {evidence.controller.name} · self-heal{' '}
                      {evidence.controller.self_heal ? 'enabled' : 'disabled'} ·{' '}
                      {evidence.controller.path}
                    </dd>
                  </div>
                )}
                {evidence.commit && (
                  <div>
                    <dt>Commit</dt>
                    <dd>
                      <code>{evidence.commit}</code>
                    </dd>
                  </div>
                )}
              </dl>
            </li>
          ))}
        </ul>
      </details>
    )
  )
}

export default function RemediationPage({
  incidentResource,
  historyResource,
  analysisResource,
  agentSettings,
  onIncidentChange,
  busy,
  setBusy,
  identity,
  setIdentity,
}) {
  const incident = incidentResource.data
  const [dialog, setDialog] = useState(null)
  const [notice, setNotice] = useState(null)
  const [keys, setKeys] = useState({})
  const [results, setResults] = useState({})
  const root = incident
    ? `/incidents/${encodeURIComponent(incident.incident_id)}`
    : ''

  async function run(operation, path, body) {
    if (busy) return null
    setBusy(operation)
    setNotice(null)
    try {
      const response = await postJson(path, body)
      onIncidentChange(response.incident || response)
      return response
    } catch (error) {
      if (!error.status || error.status >= 500)
        error.message = 'Not available. Check the connection and try again.'
      setNotice({ tone: 'warning', text: error.message })
      historyResource.reload()
      throw error
    } finally {
      setBusy(null)
    }
  }
  async function decide(values) {
    const path =
      dialog.kind === 'close'
        ? `${root}/close`
        : `${root}/actions/${encodeURIComponent(dialog.action.action_id)}/${dialog.kind}`
    const result = await run(dialog.kind, path, values)
    if (result) {
      setIdentity({ actor: values.actor, role: values.role })
      setDialog(null)
      setNotice({
        tone: 'success',
        text:
          dialog.kind === 'close'
            ? 'Incident closed with the verified recovery and budget recorded.'
            : dialog.kind === 'approve'
              ? 'Human approval recorded. The action is ready to execute.'
              : 'Action rejected. The incident is awaiting review.',
      })
    }
  }
  async function execute(action, replay = false) {
    let key =
      keys[action.action_id] ||
      storedKey(incident.incident_id, action.action_id)
    if (!key && !replay) {
      key = crypto.randomUUID()
      try {
        sessionStorage.setItem(
          executionKey(incident.incident_id, action.action_id),
          key,
        )
      } catch {
        /* The in-memory key still permits replay. */
      }
    }
    if (!key) return
    setKeys((current) => ({ ...current, [action.action_id]: key }))
    try {
      const response = await run(
        `execute:${action.action_id}`,
        `${root}/actions/${encodeURIComponent(action.action_id)}/execute`,
        { idempotency_key: key },
      )
      if (response) {
        setResults((current) => ({
          ...current,
          [action.action_id]: response.result,
        }))
        setNotice({
          tone: 'success',
          text:
            response.result === 'replayed'
              ? 'Replayed: no second effect. Recorded in history.'
              : 'Execution recorded in the simulated cluster. Verify recovery next.',
        })
      }
    } catch {
      /* The notice retains the refusal and the same key for a safe retry. */
    }
  }
  async function verify() {
    try {
      await run('verify', `${root}/verify`)
    } catch {
      /* Render the refusal inline. */
    }
  }

  return (
    <ResourceState title="Remediation plan" resource={incidentResource}>
      {incident && (
        <div className="recovery-page remediation-page">
          <section className="card recovery-heading incident-summary">
            <div>
              <h2>
                <Icon name="tool" /> Recovery plan
              </h2>
              <p>
                Scenario {incident.scenario} · {incident.plan.actions.length}{' '}
                actions, least to most invasive
              </p>
              <code>{incident.incident_id}</code>
            </div>
            <div className="incident-badges">
              <IncidentSeverityBadge severity={incident.severity} />
              <StatusBadge status={incident.status} />
            </div>
          </section>
          <EscalationBanner incident={incident} />
          <RevertPrDraft key={incident.incident_id} incident={incident} onDrafted={historyResource.reload} />
          <AnalysisIntent resource={analysisResource} />
          <PostIncidentReview incident={incident} />
          <LifecycleStepper
            status={incident.status}
            events={historyResource.data || []}
          />
          {notice && (
            <div className={`recovery-notice ${notice.tone}`} role="status">
              {notice.text}
            </div>
          )}
          <VerificationCard
            incident={incident}
            busy={busy}
            onVerify={verify}
            onClose={() => setDialog({ kind: 'close' })}
          />
          <ol className="recovery-ladder" aria-label="Ordered recovery ladder">
            {[...incident.plan.actions]
              .sort((a, b) => a.ladder_rank - b.ladder_rank)
              .map((action) => {
                const key =
                  keys[action.action_id] ||
                  storedKey(incident.incident_id, action.action_id)
                const canExecute =
                  !agentSettings?.kill_switch &&
                  !['L0', 'L1'].includes(agentSettings?.autonomy_level) &&
                  (agentSettings?.autonomy_level !== 'L2' || action.approved_by) &&
                  incident.allowed_actions.includes('execute') &&
                  action.decision === 'ALLOWED' &&
                  !action.executed
                const canApprove =
                  ['AWAITING_APPROVAL', 'PLANNING'].includes(incident.status) &&
                  ((incident.allowed_actions.includes('approve') && action.decision === 'HELD_FOR_APPROVAL') ||
                    (agentSettings?.autonomy_level === 'L2' && action.decision === 'ALLOWED' && !action.approved_by && !action.executed))
                const canReject =
                  incident.allowed_actions.includes('reject') &&
                  action.decision === 'HELD_FOR_APPROVAL'
                return (
                  <li
                    className="card recovery-action"
                    key={action.action_id}
                    data-action-level={action.ladder_level}
                  >
                    <div
                      className="action-rank"
                      aria-label={`Ladder rank ${action.ladder_rank}`}
                    >
                      {action.ladder_rank}
                    </div>
                    <div className="action-content">
                      <div className="recovery-heading">
                        <div>
                          <h3>{slugToSentence(action.ladder_level)}</h3>
                          <p>{action.description}</p>
                        </div>
                        <DecisionBadge decision={action.decision} />
                      </div>
                      <p className="action-target">
                        <span>Target</span>
                        <code>{action.target}</code>
                      </p>
                      {action.recommended && action.decision !== 'REFUSED' && <span className="recovery-badge success">Recommended</span>}
                      {action.cause_note && <p className="ai-footnote">{action.cause_note}</p>}
                      <div className="action-classifications">
                        <span className="classification-chip">
                          {slugToSentence(action.idempotency_class)}
                        </span>
                        <span
                          className="classification-chip"
                          title={action.reversibility_note}
                        >
                          Reversible: {action.reversible ? 'yes' : 'no'}
                          <span className="classification-note">
                            {action.reversibility_note}
                          </span>
                        </span>
                        <span className="classification-chip">
                          Blast radius: {action.blast_radius}
                        </span>
                      </div>
                      {action.decision !== 'ALLOWED' && (
                        <div
                          className={`action-guard ${action.decision === 'REFUSED' ? 'danger' : 'warning'}`}
                        >
                          <strong>
                            {action.decision === 'REFUSED' ? 'Refused' : 'Held'}{' '}
                            by {guardLabel(action.guard)} guard
                          </strong>
                          <p>{action.reason}</p>
                        </div>
                      )}
                      <GuardEvidence action={action} />
                      {action.approved_by && (
                        <p className="approved-by">
                          <Icon name="check" size={15} /> Approved by{' '}
                          {action.approved_by}
                        </p>
                      )}
                      <div className="action-controls">
                        {(action.decision === 'HELD_FOR_APPROVAL' || (agentSettings?.autonomy_level === 'L2' && action.decision === 'ALLOWED' && !action.approved_by && !action.executed)) && (
                          <>
                            <button
                              className="button button-dark"
                              disabled={Boolean(busy) || !canApprove}
                              onClick={() =>
                                setDialog({ kind: 'approve', action })
                              }
                            >
                              Approve
                            </button>
                            <button
                              className="button"
                              disabled={Boolean(busy) || !canReject}
                              onClick={() =>
                                setDialog({ kind: 'reject', action })
                              }
                            >
                              Reject
                            </button>
                          </>
                        )}
                        <button
                          className="button"
                          disabled={Boolean(busy) || !canExecute}
                          onClick={() => execute(action)}
                        >
                          {busy === `execute:${action.action_id}`
                            ? 'Submitting…'
                            : action.executed
                              ? 'Executed'
                              : 'Execute'}
                        </button>
                        {key && (
                          <button
                            className="button replay-button"
                            disabled={Boolean(busy) || !action.executed}
                            onClick={() => execute(action, true)}
                          >
                            Submit again with same key
                          </button>
                        )}
                        {action.executed && (
                          <button
                            className="button review-verification-button"
                            onClick={() =>
                              document
                                .querySelector('.verification-card')
                                ?.scrollIntoView({ block: 'start' })
                            }
                          >
                            Review verification
                          </button>
                        )}
                      </div>
                      {key && (
                        <div className="idempotency-key">
                          <span>Idempotency key</span>
                          <code>{key}</code>
                        </div>
                      )}
                      {results[action.action_id] === 'replayed' && (
                        <p className="replay-result" role="status">
                          Replayed: no second effect. Recorded in history.
                        </p>
                      )}
                    </div>
                  </li>
                )
              })}
          </ol>
          {dialog && (
            <DecisionDialog
              kind={dialog.kind}
              action={dialog.action}
              identity={identity}
              onDismiss={() => setDialog(null)}
              onSubmit={decide}
            />
          )}
        </div>
      )}
    </ResourceState>
  )
}
