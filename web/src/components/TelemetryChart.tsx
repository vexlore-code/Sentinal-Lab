import React from 'react';

interface Props {
  chart: any;
  indicator: any;
}

function buildSmoothAreaPath(coords: Array<[number, number]>, baselineY: number): { line: string; area: string } {
  if (!coords.length) return { line: '', area: '' };
  let line = `M ${coords[0][0].toFixed(1)} ${coords[0][1].toFixed(1)}`;
  for (let i = 1; i < coords.length; i++) {
    const [x0, y0] = coords[i - 1];
    const [x1, y1] = coords[i];
    const cx = ((x0 + x1) / 2).toFixed(1);
    line += ` C ${cx} ${y0.toFixed(1)}, ${cx} ${y1.toFixed(1)}, ${x1.toFixed(1)} ${y1.toFixed(1)}`;
  }
  const last = coords[coords.length - 1];
  const first = coords[0];
  const area = `${line} L ${last[0].toFixed(1)} ${baselineY.toFixed(1)} L ${first[0].toFixed(1)} ${baselineY.toFixed(1)} Z`;
  return { line, area };
}

export const TelemetryChart: React.FC<Props> = ({ chart, indicator }) => {
  if (!chart || !chart.points || chart.points.length === 0) return null;

  const width = 920;
  const height = 220;
  const padL = 48;
  const padR = 20;
  const padT = 30;
  const padB = 30;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const baseY = padT + plotH;

  let labels: string[] = [];
  let greenVals: number[] = [];
  let blueVals: number[] = [];
  let greenLabel = '';
  let blueLabel = '';
  let unit = '';

  if (chart.kind === '5m') {
    const pts = chart.points as Array<{ label: string; total: number; errors: number; excluded: number }>;
    labels = pts.map((p) => p.label);
    const hasExcluded = pts.some((p) => p.excluded > 0);
    if (hasExcluded) {
      // Series 1 (Green): Raw Dashboard Errors (errors + excluded)
      // Series 2 (Blue): User-Visible Errors (after exclusions!)
      greenVals = pts.map((p) => p.errors + p.excluded);
      blueVals = pts.map((p) => p.errors);
      greenLabel = 'Raw Dashboard Errors (incl. excluded)';
      blueLabel = 'User-Visible Errors (SLI)';
    } else {
      // Series 1 (Green): Total Traffic Volume (÷10 scale)
      // Series 2 (Blue): User-Visible Errors (SLI)
      greenVals = pts.map((p) => Math.round(p.total / 10));
      blueVals = pts.map((p) => p.errors);
      greenLabel = 'Total Requests (÷10 scale)';
      blueLabel = 'User-Visible Errors (SLI)';
    }
    unit = '';
  } else {
    const pts = chart.points as Array<{ label: string; rpm: number; err_pct: number; slow_pct: number }>;
    labels = pts.map((p) => p.label);
    greenVals = pts.map((p) => p.slow_pct);
    blueVals = pts.map((p) => p.err_pct);
    greenLabel = 'Slow Requests >300ms (%)';
    blueLabel = '5xx Error Rate (%)';
    unit = '%';
  }

  const maxVal = Math.max(10, ...greenVals, ...blueVals) * 1.15;
  const toCoords = (vals: number[]): Array<[number, number]> =>
    vals.map((v, i) => [
      padL + (i / Math.max(1, vals.length - 1)) * plotW,
      padT + plotH - (v / maxVal) * plotH,
    ]);

  const gCoords = toCoords(greenVals);
  const bCoords = toCoords(blueVals);
  const gPath = buildSmoothAreaPath(gCoords, baseY);
  const bPath = buildSmoothAreaPath(bCoords, baseY);

  return (
    <div style={{ width: '100%', overflowX: 'auto' }}>
      {/* Centered clean legend matching picture-1.jpg */}
      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'center', alignItems: 'center', gap: 18, marginBottom: 4, fontSize: 12, color: '#475569' }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#22c55e', display: 'inline-block' }} />
          {greenLabel}
        </span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#0ea5e9', display: 'inline-block' }} />
          {blueLabel}
        </span>
        {indicator?.latency_sli?.queueing_before_503 && (
          <span className="badge badge-ok">Queueing led 503s by {indicator.latency_sli.queueing_lead_minutes}m</span>
        )}
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: '100%', minWidth: 520, height: 'auto', display: 'block' }}
        role="img"
        aria-label="Smooth dual-area telemetry comparison chart"
      >
        {/* Horizontal & vertical crisp light grid lines */}
        {[0, 0.25, 0.5, 0.75, 1].map((f) => {
          const y = padT + plotH * (1 - f);
          return (
            <g key={f}>
              <line x1={padL} y1={y} x2={width - padR} y2={y} stroke="#e2e8f0" strokeWidth="1" />
              <text x={padL - 8} y={y + 4} textAnchor="end" fill="#64748b" fontSize="10.5">
                {Math.round(maxVal * f)}{unit}
              </text>
            </g>
          );
        })}

        {labels.map((lbl, i) => {
          const step = labels.length > 15 ? 3 : 1;
          if (i % step !== 0 && i !== labels.length - 1) return null;
          const x = padL + (i / Math.max(1, labels.length - 1)) * plotW;
          return (
            <g key={`${lbl}-${i}`}>
              <line x1={x} y1={padT} x2={x} y2={baseY} stroke="#f1f5f9" strokeWidth="1" />
              <text x={x} y={height - 8} textAnchor="middle" fill="#64748b" fontSize="10.5">
                {lbl}
              </text>
            </g>
          );
        })}

        {/* Left Y axis line */}
        <line x1={padL} y1={padT} x2={padL} y2={baseY} stroke="#94a3b8" strokeWidth="1" />
        <line x1={padL} y1={baseY} x2={width - padR} y2={baseY} stroke="#cbd5e1" strokeWidth="1" />

        {/* Smooth overlapping translucent emerald + sky blue area curves */}
        <path d={gPath.area} fill="rgba(34, 197, 94, 0.36)" />
        <path d={gPath.line} fill="none" stroke="#22c55e" strokeWidth="2.2" />

        <path d={bPath.area} fill="rgba(14, 165, 233, 0.34)" />
        <path d={bPath.line} fill="none" stroke="#0ea5e9" strokeWidth="2.2" />

        {/* Subtle interactive dots */}
        {gCoords.map(([x, y], i) => (
          <circle key={`g-${i}`} cx={x} cy={y} r="3" fill="#22c55e" stroke="#ffffff" strokeWidth="1.2">
            <title>{labels[i]} · {greenLabel}: {greenVals[i]}{unit}</title>
          </circle>
        ))}
        {bCoords.map(([x, y], i) => (
          <circle key={`b-${i}`} cx={x} cy={y} r="3" fill="#0ea5e9" stroke="#ffffff" strokeWidth="1.2">
            <title>{labels[i]} · {blueLabel}: {blueVals[i]}{unit}</title>
          </circle>
        ))}
      </svg>
    </div>
  );
};
