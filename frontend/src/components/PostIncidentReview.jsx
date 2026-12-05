import { useState } from 'react'
import { postJson } from '../api'
import { Modal } from './DecisionDialog'

export default function PostIncidentReview({ incident }) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  if (!['RESOLVED', 'ESCALATED'].includes(incident.status)) return null
  async function generate() {
    setOpen(true); setBusy(true); setError(''); setResult(null)
    try { setResult(await postJson(`/incidents/${encodeURIComponent(incident.incident_id)}/post-incident-review`)) }
    catch (failure) { setError(failure.message) } finally { setBusy(false) }
  }
  return <div className="post-incident-review">
    <button className="button" onClick={generate} disabled={busy}>Post-incident review</button>
    {open && <Modal title="Post-incident review" busy={busy} onDismiss={() => setOpen(false)}>
      {busy && <p role="status">Preparing the review within the configured provider deadline…</p>}
      {error && <div className="recovery-notice warning" role="alert">{error}</div>}
      {result && <><p className={`recovery-badge ${result.degraded ? 'warning' : 'success'}`}>{result.degraded ? 'Rules fallback' : 'AI advisory'} · {result.generated_by}</p>{result.degraded && <p className="ai-footnote">{result.degraded_reason}</p>}<pre className="source-record review-text">{result.post_incident_review}</pre></>}
    </Modal>}
  </div>
}
