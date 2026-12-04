import React from 'react';

interface Props {
  incident: any;
}

export const MeshTopologyMap: React.FC<Props> = ({ incident }) => {
  const attr = incident?.attribution;
  const br = incident?.blast_radius;
  const mode = attr?.failure_mode || '';
  const isAmbient = Boolean(br?.shared_waypoint);
  const isCanary = Boolean(attr?.canary_attributed);
  const isPodCrash = Boolean(attr?.crashed_pod_only);
  const isRateLimit = mode === 'mesh_local_rate_limit';
  const isDbPool = Boolean(attr?.mesh_exonerated);
  const isLedgerCause =
    (attr?.object_name || '').toLowerCase().includes('ledger') ||
    mode.includes('pool') ||
    mode.includes('outlier') ||
    mode.includes('http2') ||
    mode === 'metastable_retry_storm';

  const nodeStyle = (state: 'healthy' | 'victim' | 'cause' | 'offedge') => {
    if (state === 'cause') return { fill: '#fff1f0', stroke: '#ff4d4f', text: '#a8071a', sub: '#cf1322', badge: 'ROOT CAUSE' };
    if (state === 'victim') return { fill: '#fffbe6', stroke: '#faad14', text: '#ad6800', sub: '#d48806', badge: 'SYMPTOM / VICTIM' };
    if (state === 'offedge') return { fill: '#fafafa', stroke: '#d9d9d9', text: '#595959', sub: '#8c8c8c', badge: 'OFF-EDGE' };
    return { fill: '#e6f4ff', stroke: '#1677ff', text: '#003eb3', sub: '#1677ff', badge: 'HEALTHY' };
  };

  const gw = nodeStyle(isRateLimit ? 'cause' : 'healthy');
  const pay = nodeStyle(isPodCrash ? 'cause' : isLedgerCause || isDbPool || isCanary ? 'victim' : 'healthy');
  const led = nodeStyle(isDbPool ? 'victim' : isLedgerCause && !isCanary ? 'cause' : 'healthy');
  const kyc = nodeStyle('healthy');
  const fx = nodeStyle('healthy');
  const off = nodeStyle('offedge');

  return (
    <div style={{ width: '100%', overflowX: 'auto' }}>
      <svg
        viewBox="0 0 880 232"
        style={{ width: '100%', minWidth: 560, height: 'auto', display: 'block' }}
        role="img"
        aria-label="Kolapata Pay Service Mesh Topology and Blast Radius"
      >
        <defs>
          <marker id="arrow-ok-l" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#94a3b8" />
          </marker>
          <marker id="arrow-err-l" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#ef4444" />
          </marker>
        </defs>

        <rect x="6" y="6" width="632" height="220" rx="10" fill="#f8fafc" stroke="#cbd5e1" strokeDasharray="5 4" />
        <text x="18" y="25" fill="#16a34a" fontSize="10.5" fontWeight="700">
          EDGE REQUEST PATH (User-Visible SLI measured at gateway-edge)
        </text>

        <rect x="650" y="6" width="224" height="220" rx="10" fill="#f1f5f9" stroke="#cbd5e1" strokeDasharray="4 4" />
        <text x="662" y="25" fill="#64748b" fontSize="10.5" fontWeight="700">
          OFF-EDGE (Excluded from SLI)
        </text>

        <line x1="162" y1="115" x2="218" y2="115" stroke={isRateLimit ? '#ef4444' : '#94a3b8'} strokeWidth="2" markerEnd={isRateLimit ? 'url(#arrow-err-l)' : 'url(#arrow-ok-l)'} />
        <line x1="380" y1="95" x2="448" y2="68" stroke={isLedgerCause || isDbPool ? '#ef4444' : '#94a3b8'} strokeWidth="2.2" markerEnd={isLedgerCause || isDbPool ? 'url(#arrow-err-l)' : 'url(#arrow-ok-l)'} />
        <line x1="380" y1="115" x2="448" y2="132" stroke="#94a3b8" strokeWidth="1.5" markerEnd="url(#arrow-ok-l)" />
        <line x1="380" y1="135" x2="448" y2="188" stroke="#94a3b8" strokeWidth="1.5" markerEnd="url(#arrow-ok-l)" />

        <g transform="translate(20, 82)">
          <rect width="140" height="66" rx="8" fill={gw.fill} stroke={gw.stroke} strokeWidth="1.8" />
          <text x="10" y="21" fill={gw.text} fontSize="12" fontWeight="700">gateway-edge</text>
          <text x="10" y="37" fill="#64748b" fontSize="10">TEAM-PLATFORM</text>
          <text x="10" y="54" fill={gw.sub} fontSize="9.5" fontWeight="700">{isRateLimit ? '429 RL SHEDDING' : 'SLI PROBE OK'}</text>
        </g>

        <g transform="translate(220, 76)">
          <rect width="160" height="78" rx="8" fill={pay.fill} stroke={pay.stroke} strokeWidth="1.8" />
          <text x="10" y="20" fill={pay.text} fontSize="12" fontWeight="700">payments-api</text>
          <text x="10" y="36" fill="#64748b" fontSize="10">TEAM-PAYMENTS · 6 pods</text>
          <text x="10" y="52" fill={pay.sub} fontSize="9.5" fontWeight="700">
            {isPodCrash ? '1/6 POD CRASHLOOP' : isAmbient ? 'CALLER (SHARED WP)' : pay.badge}
          </text>
          <text x="10" y="67" fill="#475569" fontSize="9.5">
            {mode.includes('pool') ? 'Envoy Sidecar: 503 UO' : mode.includes('outlier') ? 'Envoy Outlier: UH' : 'Edge Caller'}
          </text>
        </g>

        <g transform="translate(450, 38)">
          <rect width="176" height="64" rx="8" fill={led.fill} stroke={led.stroke} strokeWidth="1.8" />
          <text x="10" y="19" fill={led.text} fontSize="12" fontWeight="700">
            {isAmbient ? 'ledger-waypoint' : isCanary ? 'ledger (canary)' : 'ledger-service'}
          </text>
          <text x="10" y="35" fill="#64748b" fontSize="10">
            {isDbPool ? 'PostgreSQL Pool 100/100' : isAmbient ? 'Shared: payments+fx-warmer' : 'TEAM-LEDGER · 8 pods'}
          </text>
          <text x="10" y="52" fill={isDbPool ? '#dc2626' : led.sub} fontSize="9.5" fontWeight="700">
            {isDbPool ? 'DB SATURATED (MESH OK)' : isCanary ? 'CANARY 100% ERR (EXCL)' : led.badge}
          </text>
        </g>

        <g transform="translate(450, 110)">
          <rect width="176" height="46" rx="8" fill={kyc.fill} stroke={kyc.stroke} strokeWidth="1.3" />
          <text x="10" y="20" fill={kyc.text} fontSize="11.5" fontWeight="700">kyc-service</text>
          <text x="10" y="36" fill="#64748b" fontSize="9.5">TEAM-RISK · 200 OK</text>
        </g>

        <g transform="translate(450, 165)">
          <rect width="176" height="48" rx="8" fill={fx.fill} stroke={fx.stroke} strokeWidth="1.3" />
          <text x="10" y="20" fill={fx.text} fontSize="11.5" fontWeight="700">fx-rates-service</text>
          <text x="10" y="36" fill="#64748b" fontSize="9.5">Edge path (≠ fx-rates-cache)</text>
        </g>

        {[
          { y: 42, name: 'fx-rates-cache', sub: 'Near-duplicate trap (ignored)' },
          { y: 102, name: 'settlement-service', sub: 'TEAM-SETTLEMENT · Batch' },
          { y: 162, name: 'notification-service', sub: 'TEAM-PLATFORM · Best-effort' },
        ].map((item) => (
          <g key={item.name} transform={`translate(664, ${item.y})`}>
            <rect width="196" height="48" rx="8" fill={off.fill} stroke={off.stroke} strokeWidth="1.2" />
            <text x="10" y="20" fill={off.text} fontSize="11.5" fontWeight="700">{item.name}</text>
            <text x="10" y="36" fill="#64748b" fontSize="9.5">{item.sub}</text>
          </g>
        ))}
      </svg>
    </div>
  );
};
