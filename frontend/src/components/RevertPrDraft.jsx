import { useState } from 'react'
import { getJson } from '../api'
import { Modal } from './DecisionDialog'
import './RevertPrDraft.css'

export default function RevertPrDraft({ incident, onDrafted }) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const applicable = incident.status === 'ESCALATED' && incident.plan.actions.some(action =>
    action.ladder_level === 'roll_back' && action.decision === 'REFUSED' &&
    action.evidence?.some(f => f.guard === 'self-heal-ownership' && f.decision === 'REFUSED'))
  if (!applicable) return null

  async function load() {
    setOpen(true)
    setBusy(true)
    setError('')
    try {
      setDraft(await getJson(`/incidents/${encodeURIComponent(incident.incident_id)}/revert-pr-draft`))
      onDrafted()
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }
  return <section className="card revert-pr-draft">
    <h3>GitOps recovery proposal</h3>
    <p>The self-healing controller owns this object. Prepare a draft for repository and GitOps owner review.</p>
    <button type="button" className="button" disabled={busy} onClick={load}>Draft Git revert PR</button>
    {open && <Modal title="Draft Git revert PR" onDismiss={() => setOpen(false)} busy={busy}>
      <p className="recovery-notice warning">Dry run — not opened</p>
      {busy && <p role="status">Building the fixture-based draft…</p>}
      {error && <p className="recovery-notice warning" role="alert">{error}</p>}
      {!busy && !error && draft && <>
        <p>Repository: <code>{draft.repository}</code> · Target branch: <code>{draft.target_branch}</code></p>
        <p>File: <code>{draft.path}</code></p>
        <h3>PR title</h3><p><code>{draft.title}</code></p>
        <h3>PR body</h3><pre className="source-record">{draft.body}</pre>
        <h3>Unified diff</h3><pre className="source-record revert-pr-diff">{draft.diff}</pre>
        <p className="ai-footnote">{draft.diff_scope}</p>
      </>}
    </Modal>}
  </section>
}
