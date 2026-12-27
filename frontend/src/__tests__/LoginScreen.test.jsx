import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

vi.mock('../api.js', () => ({
  api: {
    get: vi.fn(),
    post: vi.fn(),
  },
  setAuthToken: vi.fn(),
}));

import { LoginScreen } from '../App.jsx';
import { api } from '../api.js';

beforeEach(() => {
  vi.clearAllMocks();
});

describe('LoginScreen one-click demo sign-in', () => {
  const DEMO_BUTTON_NAMES = [
    'Creatordemo@creatoriq.dev',
    'Agencyagency@creatoriq.dev',
    'Marketingmarketing@creatoriq.dev',
    'Adminadmin@creatoriq.dev',
  ];

  it('offers the four seeded demo roles', () => {
    render(<LoginScreen onAuthenticated={() => {}} />);

    for (const name of DEMO_BUTTON_NAMES) {
      expect(screen.getByRole('button', { name })).toBeInTheDocument();
    }

    expect(screen.getByText(/one-click demo sign-in/i)).toBeInTheDocument();
  });

  it('signs in with the seeded demo credentials when clicked', async () => {
    api.post.mockResolvedValue({
      data: { access_token: 'token', user: { role: 'creator' } },
    });
    const onAuthenticated = vi.fn();

    render(<LoginScreen onAuthenticated={onAuthenticated} />);

    await userEvent.click(
      screen.getByRole('button', { name: DEMO_BUTTON_NAMES[0] })
    );

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('/auth/login', {
        email: 'demo@creatoriq.dev',
        password: 'CreatorIQ@123',
      });
    });
    expect(onAuthenticated).toHaveBeenCalledTimes(1);
  });

  it('surfaces a friendly error when the backend rejects the demo login', async () => {
    api.post.mockRejectedValue({
      response: { data: { detail: 'Invalid credentials' } },
    });

    render(<LoginScreen onAuthenticated={() => {}} />);

    await userEvent.click(
      screen.getByRole('button', { name: DEMO_BUTTON_NAMES[3] })
    );

    expect(
      await screen.findByText('Invalid credentials')
    ).toBeInTheDocument();
  });
});
