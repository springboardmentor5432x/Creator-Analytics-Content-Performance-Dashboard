import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import RecommendationsPage from '../pages/RecommendationsPage.jsx';

vi.mock('../api.js', () => ({
  api: {
    get: vi.fn(),
    post: vi.fn(),
  },
  setAuthToken: vi.fn(),
}));

import { api } from '../api.js';

const fullPayload = {
  generated_at: '2026-11-17T00:00:00+00:00',
  posting_times: {
    available: true,
    source: 'post_engagement',
    slots: [
      { hour: '18:00', score: 12.4, samples: 3 },
      { hour: '09:00', score: 6.1, samples: 2 },
    ],
    note: 'Ranked by the average engagement rate of your own posts.',
  },
  topics: {
    available: true,
    topics: [{ tag: '#python', avg_engagement: 9.8, samples: 2 }],
    note: 'Average engagement rate across your posts.',
  },
  strategies: [
    {
      title: 'Restore publishing consistency',
      why: 'You published 1 post in the last 30 days versus 4 in the previous 30.',
      action: 'Schedule at least one extra post per week.',
      priority: 'medium',
    },
  ],
  data_coverage: { connected_accounts: 2, posts: 6, audience_days: 2 },
};

beforeEach(() => {
  vi.clearAllMocks();
});

describe('RecommendationsPage', () => {
  it('renders available posting times, topics and strategy cards', async () => {
    api.get.mockResolvedValue({ data: fullPayload });

    render(<RecommendationsPage />);

    expect(await screen.findByText('Best posting times')).toBeInTheDocument();
    expect(screen.getByText('18:00')).toBeInTheDocument();
    expect(screen.getByText('12.4% avg engagement · 3 posts')).toBeInTheDocument();
    expect(screen.getByText('#python')).toBeInTheDocument();
    expect(screen.getByText('Restore publishing consistency')).toBeInTheDocument();
    expect(screen.getByText(/2 connected accounts/)).toBeInTheDocument();
  });

  it('shows N/A instead of inventing values when inputs are missing', async () => {
    api.get.mockResolvedValue({
      data: {
        generated_at: '2026-11-17T00:00:00+00:00',
        posting_times: {
          available: false,
          source: null,
          slots: [],
          note: 'No published-post engagement or audience active-hour data yet.',
        },
        topics: { available: false, topics: [], note: 'No hashtag-bearing posts yet.' },
        strategies: [
          {
            title: 'Connect your first platform',
            why: 'No connected accounts are sending data into this workspace yet.',
            action: 'Open Connected accounts and link a platform, then run Sync.',
            priority: 'high',
          },
        ],
        data_coverage: { connected_accounts: 0, posts: 0, audience_days: 0 },
      },
    });

    render(<RecommendationsPage />);

    expect(
      await screen.findByText(/N\/A — No published-post engagement/i)
    ).toBeInTheDocument();
    expect(screen.getByText('Connect your first platform')).toBeInTheDocument();
  });

  it('shows the backend error message when the request fails', async () => {
    api.get.mockRejectedValue({
      response: { data: { detail: 'Creator profile not found.' } },
    });

    render(<RecommendationsPage />);

    expect(
      await screen.findByText('Creator profile not found.')
    ).toBeInTheDocument();
  });
});
