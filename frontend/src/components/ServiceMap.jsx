import { useEffect, useRef } from 'react'

const SERVICES = [
  {
    id: 'gateway-edge',
    label: 'gateway-edge',
    owner: 'TEAM-PLATFORM',
    x: 80,
    y: 200,
    edge: true,
  },
  {
    id: 'payments-api',
    label: 'payments-api',
    owner: 'TEAM-PAYMENTS',
    x: 260,
    y: 200,
    edge: true,
    primary: true,
  },
  {
    id: 'ledger-service',
    label: 'ledger-service',
    owner: 'TEAM-LEDGER',
    x: 460,
    y: 100,
    edge: true,
  },
  {
    id: 'kyc-service',
    label: 'kyc-service',
    owner: 'TEAM-RISK',
    x: 460,
    y: 200,
    edge: true,
  },
  {
    id: 'fx-rates-service',
    label: 'fx-rates-service',
    owner: 'TEAM-PLATFORM',
    x: 460,
    y: 300,
    edge: true,
  },
  {
    id: 'fx-rates-cache',
    label: 'fx-rates-cache',
    owner: 'TEAM-PLATFORM',
    x: 640,
    y: 300,
    edge: false,
  },
  {
    id: 'settlement-service',
    label: 'settlement-service',
    owner: 'TEAM-SETTLEMENT',
    x: 640,
    y: 160,
    edge: false,
  },
  {
    id: 'notification-service',
    label: 'notification-service',
    owner: 'TEAM-PLATFORM',
    x: 640,
    y: 400,
    edge: false,
  },
]

const EDGES = [
  { from: 'gateway-edge', to: 'payments-api', critical: true },
  { from: 'payments-api', to: 'ledger-service', critical: true },
  { from: 'payments-api', to: 'kyc-service', critical: false },
  { from: 'payments-api', to: 'fx-rates-service', critical: false },
  { from: 'fx-rates-service', to: 'fx-rates-cache', critical: false },
  { from: 'payments-api', to: 'settlement-service', critical: false },
  { from: 'payments-api', to: 'notification-service', critical: false },
]

function getNode(id) {
  return SERVICES.find((s) => s.id === id)
}

export default function ServiceMap({ attribution, slo }) {
  const causeService =
    attribution.cause?.object?.name ??
    attribution.non_config_cause?.object ??
    null
  const resourceName = causeService?.split('/').pop()
  const causeNode = SERVICES.find(
    (s) => resourceName === s.id || resourceName?.startsWith(`${s.id}-`),
  )?.id
  const mapRef = useRef(null)
  useEffect(() => {
    const map = mapRef.current
    const node = getNode(causeNode)
    if (map && node)
      map.scrollLeft = (node.x / 760) * map.scrollWidth - map.clientWidth / 2
  }, [causeNode])

  return (
    <section
      aria-label="Service dependency map"
      className="card service-map-panel overflow-hidden"
    >
      <div className="service-map-heading flex flex-wrap items-center justify-between gap-3 border-b border-[var(--color-line)] px-5 py-3">
        <h2 className="text-[15px] font-semibold">Service map</h2>
        <div className="flex flex-wrap items-center gap-3 text-[12px] text-[var(--color-muted)]">
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-1.5 w-4 rounded bg-[var(--color-bad)]" />
            Attributed dependency
          </span>
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-1.5 w-4 rounded bg-[var(--color-accent)]" />
            Critical path
          </span>
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-1.5 w-4 rounded bg-[var(--color-line)]" />
            Non-critical
          </span>
        </div>
      </div>
      <p className="map-scroll-hint">
        Scroll horizontally to explore the service map.
      </p>
      <div
        ref={mapRef}
        className="overflow-x-auto"
        role="region"
        aria-label="Service topology, scroll horizontally on small screens"
        tabIndex={0}
      >
        <svg
          viewBox="0 0 760 480"
          className="h-[360px] min-w-[720px] w-full"
          role="img"
          aria-label="Reference service topology with attributed dependency highlighted"
        >
          <defs>
            <marker
              id="arrow-fail"
              markerWidth="8"
              markerHeight="8"
              refX="6"
              refY="3"
              orient="auto"
            >
              <path d="M0,0 L0,6 L8,3 z" fill="var(--color-bad)" />
            </marker>
            <marker
              id="arrow-critical"
              markerWidth="8"
              markerHeight="8"
              refX="6"
              refY="3"
              orient="auto"
            >
              <path d="M0,0 L0,6 L8,3 z" fill="var(--color-accent)" />
            </marker>
            <marker
              id="arrow-normal"
              markerWidth="8"
              markerHeight="8"
              refX="6"
              refY="3"
              orient="auto"
            >
              <path d="M0,0 L0,6 L8,3 z" fill="var(--color-line)" />
            </marker>
          </defs>

          {EDGES.map((edge) => {
            const a = getNode(edge.from),
              b = getNode(edge.to)
            if (!a || !b) return null
            const failing = edge.to === causeNode
            const color = failing
              ? 'var(--color-bad)'
              : edge.critical
                ? 'var(--color-accent)'
                : 'var(--color-muted)'
            const marker = failing
              ? 'url(#arrow-fail)'
              : edge.critical
                ? 'url(#arrow-critical)'
                : 'url(#arrow-normal)'
            return (
              <line
                key={`${edge.from}-${edge.to}`}
                x1={a.x + 68}
                y1={a.y}
                x2={b.x - 68}
                y2={b.y}
                stroke={color}
                strokeWidth={failing ? 2.5 : 1.5}
                strokeDasharray={failing ? '5,3' : undefined}
                markerEnd={marker}
              />
            )
          })}

          {SERVICES.map((svc) => {
            const isCause = svc.id === causeNode
            const isAffected =
              svc.id === slo.indicator.service && slo.indicator.errors > 0
            const fill = isCause
              ? 'var(--color-bad-2)'
              : isAffected
                ? 'var(--color-warn-2)'
                : 'var(--color-surface)'
            const stroke = isCause
              ? 'var(--color-bad)'
              : isAffected
                ? 'var(--color-warn)'
                : 'var(--color-line)'
            const strokeW = isCause || isAffected ? 2 : 1

            return (
              <g key={svc.id} transform={`translate(${svc.x}, ${svc.y})`}>
                <rect
                  x={-68}
                  y={-18}
                  width={136}
                  height={36}
                  rx={6}
                  fill={fill}
                  stroke={stroke}
                  strokeWidth={strokeW}
                />
                <text
                  x={0}
                  y={0}
                  textAnchor="middle"
                  dominantBaseline="middle"
                  fontSize={11}
                  fontWeight={isCause || isAffected ? 600 : 400}
                  fill={
                    isCause
                      ? 'var(--color-bad)'
                      : isAffected
                        ? 'var(--color-warn)'
                        : 'var(--color-ink)'
                  }
                >
                  {svc.label}
                </text>
                <text
                  x={0}
                  y={26}
                  textAnchor="middle"
                  fontSize={9.5}
                  fill="var(--color-muted)"
                >
                  {svc.owner}
                </text>
              </g>
            )
          })}
        </svg>
      </div>
      {causeService && (
        <div className="border-t border-[var(--color-line)] bg-[var(--color-bad-2)] px-5 py-2.5 text-[13px] text-[var(--color-bad)]">
          Attributed object:{' '}
          <span className="font-mono font-semibold">{causeService}</span>.
          {causeNode
            ? ' The associated service is highlighted in the reference topology.'
            : ' This object is outside the reference topology.'}
        </div>
      )}
    </section>
  )
}
