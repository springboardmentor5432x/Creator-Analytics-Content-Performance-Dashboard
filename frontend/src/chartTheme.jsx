import { useEffect, useState } from 'react';

export function usePrefersReducedMotion() {
  const [reduced, setReduced] = useState(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false;
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  });

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return undefined;
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const onChange = (event) => setReduced(Boolean(event.matches));
    if (typeof mq.addEventListener === 'function') {
      mq.addEventListener('change', onChange);
      return () => mq.removeEventListener('change', onChange);
    }
    mq.addListener(onChange);
    return () => mq.removeListener(onChange);
  }, []);

  return reduced;
}

export const CHART_GRID_PROPS = {
  stroke: '#edf0f5',
  vertical: false,
  strokeDasharray: '3 5',
};

export const CHART_TICK_STYLE = {
  fill: '#64748b',
  fontSize: 11,
};

export function ChartTooltipCard({ active, payload, label, formatter }) {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="chart-tooltip-card">
      {label !== undefined && label !== null && label !== '' && (
        <div className="chart-tooltip-label">{label}</div>
      )}
      <div className="chart-tooltip-rows">
        {payload.map((entry, idx) => {
          const [formattedVal, formattedName] = formatter
            ? formatter(entry.value, entry.name, entry)
            : [entry.value, entry.name];
          return (
            <div className="chart-tooltip-row" key={`${entry.dataKey || entry.name || idx}`}>
              <span
                className="chart-tooltip-dot"
                style={{ backgroundColor: entry.color || entry.payload?.fill || '#6D28D9' }}
              />
              <span className="chart-tooltip-name">{formattedName}</span>
              <strong className="chart-tooltip-value">{formattedVal}</strong>
            </div>
          );
        })}
      </div>
    </div>
  );
}


export function AnimatedNumber({ value, formatter }) {
  const reducedMotion = usePrefersReducedMotion();
  const isNumeric = typeof value === 'number' && Number.isFinite(value);
  const [display, setDisplay] = useState(() => (isNumeric ? value : 0));
  const prevRef = useState(() => ({ current: 0 }))[0];

  useEffect(() => {
    if (!isNumeric) return undefined;
    if (reducedMotion) {
      prevRef.current = value;
      setDisplay(value);
      return undefined;
    }
    const startVal = prevRef.current === value ? 0 : prevRef.current;
    const endVal = value;
    if (startVal === endVal) {
      setDisplay(endVal);
      return undefined;
    }
    const duration = 520;
    const startTime = performance.now();
    let rafId = 0;

    const tick = (now) => {
      const elapsed = now - startTime;
      const progress = Math.min(1, elapsed / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      const next = startVal + (endVal - startVal) * eased;
      setDisplay(Number.isInteger(endVal) ? Math.round(next) : next);
      if (progress < 1) {
        rafId = window.requestAnimationFrame(tick);
      } else {
        prevRef.current = endVal;
        setDisplay(endVal);
      }
    };

    rafId = window.requestAnimationFrame(tick);
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [value, isNumeric, reducedMotion, prevRef]);

  if (!isNumeric) return value;
  return formatter ? formatter(display) : display;
}
