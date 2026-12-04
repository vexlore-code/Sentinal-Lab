import { useEffect, useState } from 'react'
import { getJson, postJson } from '../api'
import useResource from '../hooks/useResource'
import ResourceState from '../components/ResourceState'
import { dateTime } from '../lib/format'

export default function AgentActivityPage({ scenario, incidentResource, analysisResource, settingsResource, identity, onIdentity, onSettingsChange, onAnalysisChange }) {
  const settings = settingsResource.data
  const [adapter, setAdapter] = useState('rules')
  const [model, setModel] = useState('')
  const [level, setLevel] = useState('L3')
  const [actor, setActor] = useState(identity.actor || '')
  const [role, setRole] = useState(identity.role || 'operator')
  const [note, setNote] = useState('Reviewing the advisory adapter and execution controls.')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const incidentId = incidentResource.data?.incident_id
  const trajectory = useResource(incidentId ? `/incidents/${encodeURIComponent(incidentId)}/trajectory` : null, analysisResource.data?.analysis_id)
  useEffect(() => { if (settings) { setAdapter(settings.adapter); setModel(settings.model); setLevel(settings.autonomy_level) } }, [settings])
  async function save(updates, emergency = false) {
    if (!actor.trim() && !emergency) { setError('Enter your name before changing execution or adapter settings.'); return }
    setBusy(true); setError('')
    try {
      const person = actor.trim() ? { actor: actor.trim(), role: role.trim() } : {}
      const value = await postJson('/agent/settings', { ...updates, ...person, note })
      if (actor.trim()) onIdentity(person)
      onSettingsChange(value); trajectory.reload()
    } catch (failure) { setError(failure.message) } finally { setBusy(false) }
  }
  async function run() {
    setBusy(true); setError('')
    try { const value = await getJson(`/scenarios/${encodeURIComponent(scenario)}/analysis?refresh=true`); onAnalysisChange(value); trajectory.reload() }
    catch (failure) { setError(failure.message) } finally { setBusy(false) }
  }
  return <ResourceState title="Agent activity" resource={settingsResource}>
    {settings && <div className="recovery-page agent-activity-page">
      <section className="card agent-settings-panel">
        <div className="panel-heading"><div><h2>Agent activity</h2><p>Advisory reasoning and global execution controls. No autonomous write loop is running.</p></div><span className="recovery-badge warning">Effective {settings.effective_autonomy_level}</span></div>
        <form onSubmit={e => { e.preventDefault(); save({ adapter, ...(model ? { model } : {}), autonomy_level: level }) }}>
          <div className="agent-settings-grid">
            <label>Your name<input name="actor" value={actor} onChange={e => setActor(e.target.value)} required maxLength={200} /></label>
            <label>Role<input name="role" value={role} onChange={e => setRole(e.target.value)} required maxLength={100} /></label>
            <label>Reasoning adapter<select aria-label="Reasoning adapter" value={adapter} onChange={e => { setAdapter(e.target.value); setModel('') }}><option value="rules">Rules</option><option value="claude">Claude</option><option value="local">Local LLM</option><option value="fault">Fault replay</option></select></label>
            <label>Model<input aria-label="Reasoning model" value={model} placeholder="Default from environment" onChange={e => setModel(e.target.value)} disabled={['rules', 'fault'].includes(adapter)} maxLength={120} /></label>
            <label>Autonomy level<select aria-label="Autonomy level" value={level} onChange={e => setLevel(e.target.value)}><option value="L0">L0 · Observe</option><option value="L1">L1 · Suggest</option><option value="L2">L2 · Act with approval</option><option value="L3">L3 · Act within guardrails</option></select></label>
            <label>Short reason<input name="note" value={note} onChange={e => setNote(e.target.value)} required maxLength={4000} /></label>
          </div>
          <div className="ai-review-buttons"><button type="submit" className="button button-dark" disabled={busy}>Apply settings</button><button type="button" className="button" onClick={run} disabled={busy || !scenario}>Run analysis</button></div>
        </form>
        <div className="agent-kill-control"><div><h3>Kill switch</h3><p>On immediately forces L0 for every incident. Execute requests are refused and audited.</p></div><button className={`button ${settings.kill_switch ? 'button-dark' : 'button-danger'}`} role="switch" aria-checked={settings.kill_switch} aria-label="Kill switch" disabled={busy} onClick={() => save({ kill_switch: !settings.kill_switch }, !settings.kill_switch)}>{settings.kill_switch ? 'Turn kill switch off' : 'Turn kill switch on'}</button></div>
        {error && <div className="recovery-notice warning" role="alert">{error}</div>}
        <p className="ai-footnote">L2 requires named approval for every action. L3 still respects all safety guards. These controls use caller-labelled demo identities, not authenticated accounts.</p>
      </section>
      <ResourceState title="Reasoning trajectory" resource={trajectory}>
        <section className="card trajectory-panel"><h2>Reasoning trajectory</h2><p>Scenario {scenario} · Input digests, validation results, duration and tokens.</p>
          {trajectory.data?.steps.length ? <ol className="trajectory-list">{[...trajectory.data.steps].reverse().map(step => <li key={step.analysis_id}><div><strong>{step.task === 'pir' ? 'Post-incident review' : 'Evidence analysis'}</strong><span className="recovery-badge warning">{step.status_label}</span></div><p>{step.adapter} · {step.model} · {step.duration_ms} ms · {step.tokens_used} tokens · {dateTime(step.at)}</p><code>Input {step.input_digest}</code>{step.validation.reason && <p>{step.validation.layer}: {step.validation.reason}</p>}<details><summary>Recorded explanation</summary><p>{step.output.narrative || step.output.review}</p></details></li>)}</ol> : <p>No reasoning steps recorded yet.</p>}
        </section>
      </ResourceState>
    </div>}
  </ResourceState>
}
