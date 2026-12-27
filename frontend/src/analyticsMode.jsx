import { createContext, useContext, useEffect, useState } from 'react';
import { Database, FlaskConical, X } from 'lucide-react';

/**
 * Live API / Demo data analytics mode.
 *
 * The backend analytics endpoints accept `mode=live|demo`. "live" reports only
 * what authorized provider connections actually returned; "demo" reads the
 * seeded sample creator dataset. The mode is global so every analytics page
 * switches together, and it persists across reloads.
 */

const STORAGE_KEY = 'creatoriq_analytics_mode';
const AnalyticsModeContext = createContext(null);

export function AnalyticsModeProvider({ children }) {
  const [mode, setMode] = useState(() =>
    localStorage.getItem(STORAGE_KEY) === 'demo' ? 'demo' : 'live'
  );

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, mode);
  }, [mode]);

  return (
    <AnalyticsModeContext.Provider value={{ mode, setMode }}>
      {children}
    </AnalyticsModeContext.Provider>
  );
}

export function useAnalyticsMode() {
  const context = useContext(AnalyticsModeContext);
  if (!context) {
    throw new Error('useAnalyticsMode must be used inside AnalyticsModeProvider');
  }
  return context;
}

/**
 * Small topbar chip shown only while demo mode is active. It replaces the
 * full Live API / Demo data switch: sample data is reached through the
 * empty-state banner when a view has no live metrics, and this chip is the
 * single, removable indicator to return to live data.
 */
export function AnalyticsModeChip() {
  const { mode, setMode } = useAnalyticsMode();

  if (mode !== 'demo') {
    return null;
  }

  return (
    <span className="m2-mode-chip" title="Analytics pages currently read the seeded sample dataset.">
      <FlaskConical size={13} /> Sample dataset
      <button
        type="button"
        className="m2-mode-chip-close"
        onClick={() => setMode('live')}
        aria-label="Return to live data"
      >
        <X size={12} />
      </button>
    </span>
  );
}

/**
 * Empty-state fallback banner for analytics pages.
 *
 * Shown only in live mode when the response contains no usable metrics: it
 * explains the emptiness and offers the sample dataset instead of leaving a
 * dead page. In demo mode nothing is rendered here — the topbar toggle's
 * "Sample dataset" chip is the persistent indicator.
 * Pass `undefined` while loading or when availability is unknown.
 */
export function AnalyticsModeBanner({ hasLiveData }) {
  const { mode, setMode } = useAnalyticsMode();

  if (mode === 'demo' || hasLiveData !== false) {
    return null;
  }

  return (
    <div className="m2-mode-banner empty" role="status">
      <span className="m2-mode-banner-icon"><Database size={17} /></span>
      <div>
        <strong>Live metrics are empty for this view</strong>
        <span>
          No connected platform has returned analytics yet. Load the sample
          creator dataset to preview every chart without waiting for a sync —
          live data is never mixed in and nothing is fabricated.
        </span>
      </div>
      <button
        type="button"
        className="m2-mode-banner-action"
        onClick={() => setMode('demo')}
      >
        <FlaskConical size={13} /> Load sample dataset
      </button>
    </div>
  );
}
