import ResourceState from './ResourceState'
import { EvidenceId } from './EvidenceDialog'

const intentLabel = {
  likely_mistake: 'Likely mistake',
  deliberate_mitigation: 'Deliberate mitigation',
  unclear: 'Intent unclear',
}

export default function AnalysisPanel({ resource, onOpenEvidence, controls }) {
  const result = resource?.data
  const output = result?.output
  return (
    <ResourceState title="AI analysis" resource={resource}>
      {output && (
        <section className="card ai-analysis-panel" aria-label="AI analysis">
          <div className="panel-heading">
            <div>
              <h2>AI analysis</h2>
              <p>{result.adapter} · {result.model} · Advisory only</p>
            </div>
            <span className={`recovery-badge ${result.status === 'ai' ? 'success' : 'warning'}`}>
              {result.status_label}
            </span>
          </div>
          {result.validation.reason && (
            <p className="recovery-notice warning" role="status">{result.validation.reason}</p>
          )}
          {result.input_warnings?.length > 0 && <div className="recovery-notice warning injection-notice" role="status"><strong>Suspected prompt injection</strong><p>Instruction-like text was ignored as instructions and preserved as evidence.</p><ul>{result.input_warnings.map(w => <li key={`${w.kind}-${w.id}`}>{w.kind}: <EvidenceId id={w.id} /> · {w.handling}</li>)}</ul></div>}
          {result.source_note && <p className="ai-footnote">{result.source_note}</p>}
          <p className="ai-narrative">{output.narrative}</p>
          <div className="ai-analysis-grid">
            <div>
              <h3>Change intent: {intentLabel[output.change_intent]}</h3>
              <p>{output.change_intent_reason}</p>
              <h3>Log interpretation</h3>
              <p>{output.log_interpretation}</p>
            </div>
            <div>
              <h3>Owner assessment</h3>
              <p>Caller: <strong>{output.owner_assessment.caller || 'Not established'}</strong> · Callee: <strong>{output.owner_assessment.callee || 'Not established'}</strong></p>
              <p>Constrained service: <strong>{output.owner_assessment.constrained_service || 'Not established'}</strong></p>
              <p>{output.owner_assessment.reason}</p>
            </div>
          </div>
          {output.unknowns.length > 0 && (
            <div className="ai-unknowns"><h3>What remains unknown</h3><ul>{output.unknowns.map((item, i) => <li key={i}>{item}</li>)}</ul></div>
          )}
          {output.question_for_operator && <p className="ai-question"><strong>Question for the operator:</strong> {output.question_for_operator}</p>}
          <div className="ai-evidence-chips" aria-label="Cited evidence">
            {output.cited_evidence_ids.map(id => <EvidenceId key={id} id={id} className="button" />)}
          </div>
          <p className="ai-footnote">Rules and safety guards decide what may run. This explanation cannot grant approval or weaken a refusal.</p>
          {controls}
        </section>
      )}
    </ResourceState>
  )
}

export function AnalysisIntent({ resource }) {
  const result = resource?.data
  if (!result?.output) return null
  return <aside className="recovery-notice warning ai-intent-context"><strong>Advisory change intent: {intentLabel[result.output.change_intent]}</strong><p>{result.output.change_intent_reason}</p><span>{result.status_label} · Safety decisions remain unchanged.</span></aside>
}
