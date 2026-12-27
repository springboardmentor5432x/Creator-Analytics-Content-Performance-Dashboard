import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

vi.mock('../api.js', () => ({
  api: {
    get: vi.fn(),
    post: vi.fn(),
    delete: vi.fn(),
  },
}));

import IntegrationsPage from '../pages/IntegrationsPage.jsx';
import { api } from '../api.js';

const FACEBOOK_PROVIDER = {
  id: 'facebook',
  name: 'Facebook',
  configured: true,
  implementation: 'available',
  message: 'Ready to connect.',
};

describe('IntegrationsPage Facebook connect preflight', () => {
  const originalLocation = window.location;
  const assignSpy = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: { ...originalLocation, assign: assignSpy },
    });
    api.get.mockImplementation(async (url) => {
      if (url === '/integrations/accounts') {
        return { data: { accounts: [], providers: [FACEBOOK_PROVIDER] } };
      }
      return { data: {} };
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: originalLocation,
    });
  });

  it('redirects directly when Facebook uses a localhost callback URL', async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal('fetch', fetchSpy);
    api.get.mockImplementation(async (url) => {
      if (url === '/integrations/accounts') {
        return { data: { accounts: [], providers: [FACEBOOK_PROVIDER] } };
      }
      if (url === '/integrations/facebook/connect') {
        return {
          data: {
            authorization_url: 'https://www.facebook.com/v26.0/dialog/oauth?state=abc',
            redirect_uri: 'http://localhost:8001/api/integrations/facebook/callback',
          },
        };
      }
      return { data: {} };
    });

    render(<IntegrationsPage onToast={() => { }} />);
    await userEvent.click(await screen.findByRole('button', { name: /connect facebook/i }));

    await waitFor(() => {
      expect(assignSpy).toHaveBeenCalledWith(
        'https://www.facebook.com/v26.0/dialog/oauth?state=abc'
      );
    });
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('shows an actionable error when the configured ngrok tunnel is offline', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    api.get.mockImplementation(async (url) => {
      if (url === '/integrations/accounts') {
        return { data: { accounts: [], providers: [FACEBOOK_PROVIDER] } };
      }
      if (url === '/integrations/facebook/connect') {
        return {
          data: {
            authorization_url: 'https://www.facebook.com/v26.0/dialog/oauth?state=abc',
            redirect_uri: 'https://example-tunnel.ngrok-free.dev/api/integrations/facebook/callback',
          },
        };
      }
      return { data: {} };
    });

    render(<IntegrationsPage onToast={() => { }} />);
    await userEvent.click(await screen.findByRole('button', { name: /connect facebook/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/ngrok callback url.*offline/i);
    expect(assignSpy).not.toHaveBeenCalled();
  });

  it('proceeds to Facebook OAuth when ngrok tunnel is online even if third-party cookies block unheadered fetch', async () => {
    const fetchSpy = vi.fn().mockResolvedValueOnce({
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({ status: 'ok' }),
    });
    vi.stubGlobal('fetch', fetchSpy);
    api.get.mockImplementation(async (url) => {
      if (url === '/integrations/accounts') {
        return { data: { accounts: [], providers: [FACEBOOK_PROVIDER] } };
      }
      if (url === '/integrations/facebook/connect') {
        return {
          data: {
            authorization_url: 'https://www.facebook.com/v26.0/dialog/oauth?state=abc',
            redirect_uri: 'https://example-tunnel.ngrok-free.dev/api/integrations/facebook/callback',
          },
        };
      }
      return { data: {} };
    });

    render(<IntegrationsPage onToast={() => { }} />);
    await userEvent.click(await screen.findByRole('button', { name: /connect facebook/i }));

    await waitFor(() => {
      expect(assignSpy).toHaveBeenCalledWith(
        'https://www.facebook.com/v26.0/dialog/oauth?state=abc'
      );
    });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });
});
