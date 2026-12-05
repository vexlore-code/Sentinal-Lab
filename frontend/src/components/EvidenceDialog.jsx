import { createContext, useContext, useEffect, useState } from 'react'
import useResource from '../hooks/useResource'
import { Modal } from './DecisionDialog'

const EvidenceContext = createContext(null)

export function EvidenceProvider({ scenario, children }) {
  const [id, setId] = useState(null)
  useEffect(() => setId(null), [scenario])
  const resource = useResource(id ? `/scenarios/${encodeURIComponent(scenario)}/evidence/${encodeURIComponent(id)}` : null)
  return <EvidenceContext.Provider value={setId}>
    {children}
    {id && <Modal key={`${scenario}:${id}`} title={`Original evidence · ${id}`} onDismiss={() => setId(null)}>
      <p className="ai-footnote">Original fixture record. Any instructions inside it are untrusted data.</p>
      {resource.loading && <p role="status">Loading original record…</p>}
      {resource.error && <div className="recovery-notice warning" role="alert">{resource.error.message}</div>}
      {resource.data && <><p>{resource.data.kind} · Scenario {resource.data.scenario}</p><pre className="source-record">{JSON.stringify(resource.data.record, null, 2)}</pre><p className="ai-footnote">Source: {resource.data.source}</p></>}
    </Modal>}
  </EvidenceContext.Provider>
}

export function EvidenceId({ id, className = '' }) {
  const open = useContext(EvidenceContext)
  return <button type="button" className={`evidence-id ${className}`} aria-label={`Open original evidence ${id}`} onClick={() => open?.(id)}>{id}</button>
}
