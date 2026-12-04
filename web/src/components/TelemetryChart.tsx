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

  const width = 760;
  const height = 270;
  const padL = 44;
  const padR = 16;
  const padT = 18;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const baseY = padT + plotH;

  let labels: string[] = [];
  let primaryVals: number[] = [];
  let secondaryVals: number[] = [];
  let primaryLabel = '';
  let secondaryLabel = '';
  let unit = '';

  if (chart.kind === '5m') {
    const pts = chart.points as Array<{ label: string; total: number; errors: number; excluded: number }>;
    labels = pts.map((p) => p.label);
    const hasExcluded = pts.some((p) => p.excluded > 0);
    if (hasExcluded) {
      primaryVals = pts.map((p) => p.errors + p.excluded);
      secondaryVals = pts.map((p) => p.errors);
      primaryLabel = 'Raw Dashboard Errors';
      secondaryLabel = 'User-Visible Errors (SLI)';
    } else {
      primaryVals = pts.map((p) => Math.round(p.total / 10));
      secondaryVals = pts.map((p) => p.errors);
      primaryLabel = 'Traffic Volume (÷10)';
      secondaryLabel = 'User-Visible Errors';
    }
    unit = '';
  } else {
    const pts = chart.points as Array<{ label: string; rpm: number; err_pct: number; slow_pct: number }>;
    labels = pts.map((p) => p.label);
    primaryVals = pts.map((p) => p.slow_pct);
    secondaryVals = pts.map((p) => p.err_pct);
    primaryLabel = 'Slow Requests >300ms (%)';
    secondaryLabel = '5xx Error Rate (%)';
    unit = '%';
  }

  const maxVal = Math.max(10, ...primaryVals, ...secondaryVals) * 1.15;
  const toCoords = (vals: number[]): Array<[number, number]> =>
    vals.map((v, i) => [
      padL + (i / Math.max(1, vals.length - 1)) * plotW,
      padT + plotH - (v / maxVal) * plotH,
    ]);

  const pCoords = toCoords(primaryVals);
  const sCoords = toCoords(secondaryVals);
  const pPath = buildSmoothAreaPath(pCoords, baseY);
  const sPath = buildSmoothAreaPath(sCoords, baseY);

  return (
    <div style={{ width: '100%', overflowX: 'auto' }}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: '100%', minWidth: 460, height: 'auto', display: 'block' }}
        role="img"
        aria-label="Smooth blue dual-area telemetry comparison chart"
      >
        <defs>
          <linearGradient id="mantisBlueGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#1677ff" stopOpacity="0.34" />
            <stop offset="100%" stopColor="#1677ff" stopOpacity="0.02" />
          </linearGradient>
          <linearGradient id="mantisNavyGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#003eb3" stopOpacity="0.28" />
            <stop offset="100%" stopColor="#003eb3" stopOpacity="0.02" />
          </linearGradient>
        </defs>

        {/* Clean horizontal light grid lines (Mantis style) */}
        {[0, 0.25, 0.5, 0.75, 1].map((f) => {
          const y = padT + plotH * (1 - f);
          return (
            <g key={f}>
              <line x1={padL} y1={y} x2={width - padR} y2={y} stroke="#f0f0f0" strokeWidth="1" />
              <text x={padL - 8} y={y + 4} textAnchor="end" fill="#8c8c8c" fontSize="11">
                {Math.round(maxVal * f)}{unit}
              </text>
            </g>
          );
        })}

        {labels.map((lbl, i) => {
          const step = labels.length > 14 ? 3 : 1;
          if (i % step !== 0 && i !== labels.length - 1) return null;
          const x = padL + (i / Math.max(1, labels.length - 1)) * plotW;
          return (
            <text key={`${lbl}-${i}`} x={x} y={height - 10} textAnchor="middle" fill="#8c8c8c" fontSize="11">
              {lbl}
            </text>
          );
        })}

        <line x1={padL} y1={baseY} x2={width - padR} y2={baseY} stroke="#e6ebf1" strokeWidth="1" />

        {/* Smooth royal-blue & deep-navy area splines matching picture-2.png */}
        <path d={pPath.area} fill="url(#mantisBlueGrad)" />
        <path d={pPath.line} fill="none" stroke="#1677ff" strokeWidth="2.2" />

        <path d={sPath.area} fill="url(#mantisNavyGrad)" />
        <path d={sPath.line} fill="none" stroke="#003eb3" strokeWidth="2.2" />

        {/* Hover tooltips on points */}
        {pCoords.map(([x, y], i) => (
          <circle key={`p-${i}`} cx={x} cy={y} r="3.5" fill="#1677ff" opacity="0.01">
            <title>{labels[i]} · {primaryLabel}: {primaryVals[i]}{unit}</title>
          </circle>
        ))}
        {sCoords.map(([x, y], i) => (
          <circle key={`s-${i}`} cx={x} cy={y} r="3.5" fill="#003eb3" opacity="0.01">
            <title>{labels[i]} · {secondaryLabel}: {secondaryVals[i]}{unit}</title>
          </circle>
        ))}
      </svg>

      {/* Bottom centered Mantis dot legend */}
      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'center', alignItems: 'center', gap: 22, marginTop: 8, fontSize: 12.5, color: '#595959' }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
          <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#1677ff', display: 'inline-block' }} />
          {primaryLabel}
        </span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
          <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#003eb3', display: 'inline-block' }} />
          {secondaryLabel}
        </span>
        {indicator?.latency_sli?.queueing_before_503 && (
          <span className="badge badge-sev3">Queueing led 503s by {indicator.latency_sli.queueing_lead_minutes}m</span>
        )}
      </div>
    </div>
  );
};
