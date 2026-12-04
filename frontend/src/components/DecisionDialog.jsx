import { useEffect, useRef, useState } from 'react'

export function Modal({ title, onDismiss, busy, children }) {
  const dialogRef = useRef(null)
  useEffect(() => {
    const node = dialogRef.current
    node.showModal()
    node.querySelector('input[name="actor"]')?.focus()
    return () => node.close()
  }, [])
  return (
    <dialog
      ref={dialogRef}
      className="recovery-dialog"
      aria-labelledby="recovery-dialog-title"
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) onDismiss()
      }}
    >
      <div className="dialog-heading">
        <h2 id="recovery-dialog-title">{title}</h2>
        <button
          type="button"
          className="icon-button"
          aria-label="Close dialog"
          disabled={busy}
          onClick={onDismiss}
        >
          ×
        </button>
      </div>
      {children}
    </dialog>
  )
}

export default function DecisionDialog({
  kind,
  action,
  identity,
  onDismiss,
  onSubmit,
}) {
  const [actor, setActor] = useState(identity.actor || '')
  const [role, setRole] = useState(identity.role || 'operator')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const title =
    kind === 'approve'
      ? 'Approve action'
      : kind === 'reject'
        ? 'Reject action'
        : 'Close incident'
  async function submit(event) {
    event.preventDefault()
    if (!actor.trim() || !role.trim() || !note.trim()) {
      setError('Enter a name, role and short reason.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await onSubmit({
        actor: actor.trim(),
        role: role.trim(),
        note: note.trim(),
      })
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={title} onDismiss={onDismiss} busy={busy}>
      <form onSubmit={submit}>
        {action && (
          <p className="dialog-context">
            {action.description}
            <span>{action.target}</span>
          </p>
        )}
        <label>
          Your name
          <input
            name="actor"
            autoFocus
            autoComplete="name"
            value={actor}
            onChange={(e) => setActor(e.target.value)}
            required
            maxLength={200}
          />
        </label>
        <label>
          Role
          <input
            name="role"
            value={role}
            onChange={(e) => setRole(e.target.value)}
            required
            maxLength={100}
          />
          <small>
            Use your authorized incident role, for example operator.
          </small>
        </label>
        <label>
          Short reason
          <textarea
            name="note"
            rows={3}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            required
            maxLength={4000}
          />
        </label>
        {error && (
          <div className="recovery-notice warning" role="alert">
            {error}
          </div>
        )}
        <div className="dialog-actions">
          <button
            type="button"
            className="button"
            onClick={onDismiss}
            disabled={busy}
          >
            Cancel
          </button>
          <button
            type="submit"
            className={`button ${kind === 'reject' ? 'button-danger' : 'button-dark'}`}
            disabled={busy}
          >
            {busy ? 'Submitting…' : title}
          </button>
        </div>
      </form>
    </Modal>
  )
}
