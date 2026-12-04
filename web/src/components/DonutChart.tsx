import React from 'react';

export interface DonutSlice {
  label: string;
  value: number;
  color: string;
}

interface Props {
  title: string;
  slices: DonutSlice[];
}

export const DonutChart: React.FC<Props> = ({ title, slices }) => {
  const total = slices.reduce((acc, s) => acc + Math.max(0, s.value), 0) || 1;
  const r = 40;
  const cx = 130;
  const cy = 72;
  const circumference = 2 * Math.PI * r;
  let offset = 0;

  // Compute callout positions for non-zero slices (like picture-1.jpg!)
  let accAngle = -Math.PI / 2;
  const callouts = slices
    .map((s) => {
      const frac = Math.max(0, s.value) / total;
      const sweep = frac * 2 * Math.PI;
      const mid = accAngle + sweep / 2;
      accAngle += sweep;
      return { ...s, frac, mid };
    })
    .filter((s) => s.frac >= 0.04);

  return (
    <div className="stat-tile">
      <div>
        <div className="stat-tile-label">{title}</div>
        <div className="stat-accent-line" />
      </div>

      <svg viewBox="0 0 260 144" style={{ width: '100%', maxWidth: 240, height: 'auto' }} role="img" aria-label={title}>
        {slices.map((s) => {
          const frac = Math.max(0, s.value) / total;
          const dash = frac * circumference;
          const dashOffset = -offset;
          offset += dash;
          if (dash <= 0.01) return null;
          return (
            <circle
              key={s.label}
              cx={cx}
              cy={cy}
              r={r}
              fill="none"
              stroke={s.color}
              strokeWidth="24"
              strokeDasharray={`${dash} ${circumference - dash}`}
              strokeDashoffset={dashOffset}
              transform={`rotate(-90 ${cx} ${cy})`}
            >
              <title>{s.label}: {s.value.toLocaleString()} ({(frac * 100).toFixed(1)}%)</title>
            </circle>
          );
        })}
        <circle cx={cx} cy={cy} r="20" fill="#ffffff" />

        {callouts.map((c) => {
          const cos = Math.cos(c.mid);
          const sin = Math.sin(c.mid);
          const x1 = cx + cos * 53;
          const y1 = cy + sin * 53;
          const x2 = cx + cos * 65;
          const y2 = cy + sin * 65;
          const right = cos >= 0;
          const x3 = right ? x2 + 16 : x2 - 16;
          return (
            <g key={`lbl-${c.label}`}>
              <polyline
                points={`${x1.toFixed(1)},${y1.toFixed(1)} ${x2.toFixed(1)},${y2.toFixed(1)} ${x3.toFixed(1)},${y2.toFixed(1)}`}
                fill="none"
                stroke={c.color}
                strokeWidth="1.2"
              />
              <text
                x={right ? x3 + 4 : x3 - 4}
                y={y2 + 3.5}
                textAnchor={right ? 'start' : 'end'}
                fill={c.color}
                fontSize="10.5"
                fontWeight="600"
              >
                {c.label}
              </text>
            </g>
          );
        })}
      </svg>

      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: 10, fontSize: 11.5, color: '#475569' }}>
        {slices.map((s) => {
          const pct = ((Math.max(0, s.value) / total) * 100).toFixed(0);
          return (
            <span key={s.label} style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <span style={{ width: 9, height: 9, borderRadius: '50%', background: s.color, display: 'inline-block' }} />
              {s.label} <strong>{pct}%</strong>
            </span>
          );
        })}
      </div>
    </div>
  );
};
