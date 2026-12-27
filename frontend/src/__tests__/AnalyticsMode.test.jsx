import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import {
  AnalyticsModeBanner,
  AnalyticsModeChip,
  AnalyticsModeProvider,
  useAnalyticsMode,
} from '../analyticsMode.jsx';

function ModeProbe({ onMode }) {
  const { mode } = useAnalyticsMode();
  onMode(mode);
  return null;
}

beforeEach(() => {
  localStorage.removeItem('creatoriq_analytics_mode');
});

afterEach(() => {
  localStorage.removeItem('creatoriq_analytics_mode');
});

describe('AnalyticsModeChip', () => {
  it('is hidden while live mode is active', () => {
    render(
      <AnalyticsModeProvider>
        <AnalyticsModeChip />
      </AnalyticsModeProvider>
    );

    expect(screen.queryByText(/sample dataset/i)).not.toBeInTheDocument();
  });

  it('appears in demo mode and returns to live when dismissed', async () => {
    localStorage.setItem('creatoriq_analytics_mode', 'demo');
    const modes = [];

    render(
      <AnalyticsModeProvider>
        <AnalyticsModeChip />
        <ModeProbe onMode={(mode) => modes.push(mode)} />
      </AnalyticsModeProvider>
    );

    expect(screen.getByText(/sample dataset/i)).toBeInTheDocument();

    await userEvent.click(
      screen.getByRole('button', { name: /return to live data/i })
    );

    expect(screen.queryByText(/sample dataset/i)).not.toBeInTheDocument();
    expect(modes.at(-1)).toBe('live');
    expect(localStorage.getItem('creatoriq_analytics_mode')).toBe('live');
  });
});

describe('AnalyticsModeBanner', () => {
  it('offers the sample dataset when live metrics are empty', async () => {
    const modes = [];
    render(
      <AnalyticsModeProvider>
        <AnalyticsModeBanner hasLiveData={false} />
        <ModeProbe onMode={(mode) => modes.push(mode)} />
      </AnalyticsModeProvider>
    );

    expect(screen.getByText(/live metrics are empty/i)).toBeInTheDocument();

    await userEvent.click(
      screen.getByRole('button', { name: /load sample dataset/i })
    );

    // Switching to demo mode removes the banner; the topbar chip is the
    // persistent demo indicator.
    expect(screen.queryByText(/live metrics are empty/i)).not.toBeInTheDocument();
    expect(modes.at(-1)).toBe('demo');
    expect(localStorage.getItem('creatoriq_analytics_mode')).toBe('demo');
  });

  it('stays hidden when live data is available', () => {
    render(
      <AnalyticsModeProvider>
        <AnalyticsModeBanner hasLiveData />
      </AnalyticsModeProvider>
    );

    expect(screen.queryByText(/live metrics are empty/i)).not.toBeInTheDocument();
  });

  it('renders no banner in demo mode', () => {
    localStorage.setItem('creatoriq_analytics_mode', 'demo');

    render(
      <AnalyticsModeProvider>
        <AnalyticsModeBanner hasLiveData={false} />
      </AnalyticsModeProvider>
    );

    expect(screen.queryByText(/live metrics are empty/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/sample dataset active/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });
});
