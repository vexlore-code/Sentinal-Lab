import Icon from './Icon'
import { count, percentSmall, ratePercent } from '../lib/format'

export default function VerificationCard({
  incident,
  busy,
  onVerify,
  onClose,
}) {
  const verification = incident.verification
  const canVerify = incident.allowed_actions.includes('verify')
  const canClose = incident.allowed_actions.includes('close')
  return (
    <section
      className="card verification-card"
      aria-label="Recovery verification"
    >
      <div className="recovery-heading">
        <div>
          <h2>
            <Icon name="shield" /> Recovery verification
          </h2>
          <p>
            A completed action and a recovered service are separate outcomes.
          </p>
        </div>
        <span className="recovery-badge neutral">Simulated cluster</span>
      </div>
      {incident.prior_remediation && (
        <div className="prior-remediation">
          <strong>Earlier remediation on record</strong>
          <p>
            {incident.prior_remediation.action.replaceAll('_', ' ')} on{' '}
            <code>{incident.prior_remediation.target}</code> restored{' '}
            <code>{incident.prior_remediation.applied_value}</code>.
          </p>
          <p>{incident.prior_remediation.note}</p>
          <span>
            This prior attempt is ready for verification; it will not be
            executed again.
          </span>
        </div>
      )}
      {verification ? (
        <>
          <dl className="verification-results">
            <div>
              <dt>Cause removed</dt>
              <dd
                className={
                  verification.cause_removed ? 'result-good' : 'result-bad'
                }
              >
                {verification.cause_removed ? 'Yes' : 'No'}
              </dd>
            </div>
            <div>
              <dt>Symptom resolved</dt>
              <dd
                className={
                  verification.symptom_resolved ? 'result-good' : 'result-bad'
                }
              >
                {verification.symptom_resolved ? 'Yes' : 'No'}
              </dd>
            </div>
            <div>
              <dt>Observed error rate</dt>
              <dd>{ratePercent(verification.observed_error_rate)}</dd>
            </div>
            <div>
              <dt>Target error rate</dt>
              <dd>{ratePercent(verification.target_error_rate)}</dd>
            </div>
          </dl>
          <p className="verification-note">{verification.note}</p>
        </>
      ) : (
        <p className="verification-empty">
          {canVerify
            ? 'Execution is recorded. Verify the observed error rate before closing.'
            : 'No verification recorded. An action must execute before its recovery can be checked.'}
        </p>
      )}
      {incident.status === 'RESOLVED' && (
        <div className="resolution-summary">
          <Icon name="check" />
          <div>
            <strong>Incident resolved</strong>
            <p>
              Error budget consumed:{' '}
              <b>{percentSmall(incident.budget_consumed)}</b>
              {incident.budget_consumed_failures != null && (
                <>
                  {' '}
                  · {count(incident.budget_consumed_failures)} user-visible
                  failures
                </>
              )}
            </p>
            {incident.closure && (
              <p>
                Closed by {incident.closure.actor} · {incident.closure.note}
              </p>
            )}
          </div>
        </div>
      )}
      <div className="verification-actions">
        <button
          className="button button-dark"
          onClick={onVerify}
          disabled={busy || !canVerify}
        >
          {busy === 'verify' ? 'Verifying…' : 'Verify recovery'}
        </button>
        <button
          className="button"
          onClick={onClose}
          disabled={Boolean(busy) || !canClose}
        >
          Close incident
        </button>
        {!canVerify &&
          !canClose &&
          incident.status !== 'RESOLVED' &&
          incident.status !== 'ESCALATED' && (
            <span>Waiting for an execution.</span>
          )}
      </div>
    </section>
  )
}
