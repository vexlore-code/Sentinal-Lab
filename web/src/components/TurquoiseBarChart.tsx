import React from 'react';

export interface BarItem {
  label: string;
  value: number;
  detail: string;
}

interface Props {
  subtitle: string;
  headline: string;
  items: BarItem[];
}

export const TurquoiseBarChart: React.FC<Props> = ({ subtitle, headline, items }) => {
  const maxVal = Math.max(1, ...items.map((it) => it.value));

  return (
    <div className="bar-card-inner">
      <div>
        <div className="bar-subtitle">{subtitle}</div>
        <div className="bar-headline">{headline}</div>
      </div>

      <div className="turquoise-bars" role="img" aria-label={`${subtitle} bar chart`}>
        {items.map((it) => {
          const pct = Math.max(12, Math.round((it.value / maxVal) * 100));
          return (
            <div key={it.label} className="turquoise-bar-col" title={`${it.label}: ${it.detail}`}>
              <div className="turquoise-bar-track">
                <div className="turquoise-bar-fill" style={{ height: `${pct}%` }} />
              </div>
              <span className="turquoise-bar-label">{it.label}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
