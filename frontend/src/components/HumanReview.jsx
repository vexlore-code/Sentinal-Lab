import { useState } from 'react'
import { postJson } from '../api'
import { Modal } from './DecisionDialog'

const titles = {
  'analysis/accept': 'Accept analysis',
  'analysis/correct': 'Correct analysis',
  'attribution/confirm': 'Confirm attribution',
  'attribution/correct': 'Correct attribution',
}

export default function HumanReview({ incident, analysis, attribution, identity, onIdentity, onChange }) {
  const [kind, setKind] = useState(null)
  if (!incident || !analysis) return null
  const canAttribute = ['NEEDS_REVIEW', 'PLANNING', 'AWAITING_APPROVAL'].includes(incident.status)
  return (
    <div className="human-review-controls">
      <div className="ai-review-buttons">
        {Object.entries(titles).map(([path, title]) => <button key={path} className="button" disabled={path.startsWith('attribution') && (!canAttribute || !attribution?.ranked_candidates?.length)} onClick={() => setKind(path)}>{title}</button>)}
      </div>
      {incident.analysis_review && <p className="ai-footnote" data-human-review="analysis">Analysis {incident.analysis_review.decision} by {incident.analysis_review.actor}: {incident.analysis_review.note}</p>}
      {incident.attribution_review && <p className="ai-footnote" data-human-review="attribution">Attribution {incident.attribution_review.decision} by {incident.attribution_review.actor}: {incident.attribution_review.note}</p>}
      {kind && <ReviewDialog kind={kind} incident={incident} analysis={analysis} attribution={attribution} identity={identity} onDismiss={() => setKind(null)} onSaved={value => { onIdentity(value.identity); onChange(value.incident); setKind(null) }} />}
    </div>
  )
}

function ReviewDialog({ kind, incident, analysis, attribution, identity, onDismiss, onSaved }) {
  const [actor, setActor] = useState(identity.actor || '')
  const [role, setRole] = useState(identity.role || 'operator')
  const [note, setNote] = useState('')
  const [intent, setIntent] = useState(analysis.output.change_intent)
  const [candidate, setCandidate] = useState(attribution?.ranked_candidates?.[0]?.change_id || '')
  const [objectKind, setObjectKind] = useState('')
  const [objectName, setObjectName] = useState('')
  const [field, setField] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError('')
    const body = { actor: actor.trim(), role: role.trim(), note: note.trim() }
    if (kind === 'analysis/correct') body.change_intent = intent
    if (kind.startsWith('attribution')) {
      if (candidate) body.candidate_change_id = candidate
      else Object.assign(body, { object_kind: objectKind, object_name: objectName, field })
    }
    try {
      const value = await postJson(`/incidents/${encodeURIComponent(incident.incident_id)}/${kind}`, body)
      onSaved({ identity: { actor: body.actor, role: body.role }, incident: value })
    } catch (failure) { setError(failure.message) } finally { setBusy(false) }
  }
  return <Modal title={titles[kind]} onDismiss={onDismiss} busy={busy}>
    <form onSubmit={submit}>
      <label>Your name<input name="actor" required maxLength={200} value={actor} onChange={e => setActor(e.target.value)} /></label>
      <label>Role<input name="role" required maxLength={100} value={role} onChange={e => setRole(e.target.value)} /></label>
      {kind === 'analysis/correct' && <label>Change intent<select name="change_intent" value={intent} onChange={e => setIntent(e.target.value)}><option value="unclear">Unclear</option><option value="likely_mistake">Likely mistake</option><option value="deliberate_mitigation">Deliberate mitigation</option></select></label>}
      {kind.startsWith('attribution') && <>
        <label>Evidence-backed candidate<select name="candidate_change_id" value={candidate} onChange={e => setCandidate(e.target.value)}>{attribution?.ranked_candidates?.map(c => <option key={c.change_id} value={c.change_id}>{c.object.kind}/{c.object.name} · {c.field} · {c.commit}</option>)}<option value="">Enter a known object and field</option></select></label>
        {!candidate && <><label>Object kind<input name="object_kind" required value={objectKind} onChange={e => setObjectKind(e.target.value)} /></label><label>Object name<input name="object_name" required value={objectName} onChange={e => setObjectName(e.target.value)} /></label><label>Field<input name="field" required value={field} onChange={e => setField(e.target.value)} /></label></>}
        <p className="ai-footnote">New arguments require fresh approval. A correction cannot bypass safety guards or invent a target.</p>
      </>}
      <label>Short reason<textarea name="note" required maxLength={4000} rows={3} value={note} onChange={e => setNote(e.target.value)} /></label>
      {error && <div className="recovery-notice warning" role="alert">{error}</div>}
      <div className="dialog-actions"><button type="button" className="button" disabled={busy} onClick={onDismiss}>Cancel</button><button type="submit" className="button button-dark" disabled={busy}>{busy ? 'Saving…' : titles[kind]}</button></div>
    </form>
  </Modal>
}
