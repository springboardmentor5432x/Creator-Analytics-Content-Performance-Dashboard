import { useCallback, useEffect, useState } from 'react';
import {
  Activity, AlertCircle, ExternalLink, Facebook, Instagram,
  Linkedin, RefreshCw, ShieldCheck, Unplug, Users, Youtube, AtSign,
} from 'lucide-react';
import { api } from '../api.js';

const icons = { YouTube: Youtube, Instagram, Facebook, LinkedIn: Linkedin, X: AtSign };
const syncPath = { YouTube: 'youtube', Instagram: 'instagram', Facebook: 'facebook', X: 'x', LinkedIn: 'linkedin' };
const fmt = (value) => {
  if (value === null || value === undefined || value === '') return 'Unavailable';
  return new Intl.NumberFormat('en-IN', {
    notation: Number(value || 0) >= 100000 ? 'compact' : 'standard',
    maximumFractionDigits: 1,
  }).format(value || 0);
};
const fmtCount = (value) => {
  if (value === null || value === undefined) return 'Unavailable';
  return fmt(value);
};

const providerDetails = {
  youtube: {
    description: 'Sign in with Google to import channel, video, and eligible YouTube Analytics reports.',
    requirements: ['Google OAuth credentials and the YouTube Data API / Analytics API enabled.', 'A Google account added as a test user while the consent screen is in Testing.', 'A YouTube channel that the selected Google account can access.'],
  },
  instagram: {
    description: 'Use Instagram API with Unified Login to import available media and Insights metrics. A Facebook Page is not required.',
    requirements: ['A Meta app owned by a business portfolio, with the Instagram product and an “API setup with Unified login” configuration.', 'A configuration labelled “Instagram Login Compatible”, stored in INSTAGRAM_CONFIG_ID together with INSTAGRAM_CLIENT_ID and INSTAGRAM_CLIENT_SECRET.', 'An Instagram professional (Creator/Business) account in the same business portfolio that is logging in.', 'The exact Instagram callback URL configured on the backend, saved in the Meta app configuration.'],
  },
  facebook: {
    description: 'Connect a managed Facebook Page to import available Page-post and Insights metrics.',
    requirements: ['A Meta app with Facebook Login enabled. FACEBOOK_OAUTH_CONFIG_ID is optional; if omitted, CreatorIQ requests pages_show_list and pages_read_engagement directly.', 'A Page that the authorising Facebook user manages, using an app Admin/Developer/Tester account during development.', 'The exact Facebook callback URL configured on the backend, registered in the Meta app settings.'],
  },
  x: {
    description: 'Connect with OAuth 2.0 PKCE to import post metrics provided by your X API plan.',
    requirements: ['An X Developer app with OAuth 2.0 and PKCE enabled.', 'Approved users.read, tweet.read, and offline.access scopes.', 'An API plan that permits the requested endpoints and usage.'],
  },
  linkedin: {
    description: 'Connect LinkedIn to import approved member-post and follower analytics.',
    requirements: ['A LinkedIn app with the needed member analytics products approved.', 'The scopes required by the app’s approved products.', 'The exact callback URL registered in LinkedIn Developer settings.'],
  },
};

function postsLabel(account) {
  if (account.platform === 'LinkedIn' && account.post_list_access_status === 'restricted') {
    return 'Posts unavailable (permission required)';
  }
  if (account.post_count === null || account.post_count === undefined) return 'Posts unavailable';
  return `${fmt(account.post_count)} posts`;
}

function LinkedInCommunityCard({ account, busy, onSync, onDisconnect }) {
  const details = account.linkedin_community || {};
  const profile = details.profile || {};
  const analytics = details.analytics || {};
  const posts = details.posts || [];
  const restricted = account.post_list_access_status === 'restricted';
  const isSyncing = busy === `sync-${account.id}`;

  return (
    <article className="m2-account-row" style={{ display: 'block' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <span className="m2-platform-logo linkedin-logo" aria-hidden="true"><Linkedin size={20} /></span>
          <div className="m2-account-meta">
            <strong>LinkedIn <span className="m2-account-handle">{profile.full_name || account.handle}</span></strong>
            <small>
              {account.is_connected
                ? `Last sync: ${account.last_synced_at ? new Date(account.last_synced_at).toLocaleString() : 'Not synced yet'}`
                : 'Connection unavailable — reconnect this profile to sync again.'}
            </small>
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span className={`m2-status ${account.is_connected ? 'ready' : 'needs-setup'}`}>{account.is_connected ? 'Connected' : 'Unavailable'}</span>
          {account.is_connected && (
            <button className="secondary-button m2-small-button" onClick={() => onSync(account)} disabled={Boolean(busy)}>
              {isSyncing ? <><RefreshCw size={14} className="spin" /> Syncing…</> : <><RefreshCw size={14} /> Sync</>}
            </button>
          )}
          {account.is_connected && (
            <button className="icon-button m2-disconnect" onClick={() => onDisconnect(account)} disabled={Boolean(busy)} title="Disconnect account" aria-label="Disconnect LinkedIn">
              <Unplug size={16} />
            </button>
          )}
        </div>
      </div>

      <div style={{ marginTop: 16 }}>
        <h4 style={{ margin: '0 0 8px' }}>LinkedIn Profile</h4>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          {profile.profile_picture_url ? (
            <img src={profile.profile_picture_url} alt="" width={48} height={48} style={{ borderRadius: '50%', objectFit: 'cover' }} />
          ) : null}
          <div>
            <div><strong>{profile.full_name || account.handle}</strong></div>
            {profile.headline ? <div style={{ color: 'var(--text-secondary, #666)' }}>{profile.headline}</div> : null}
            <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', marginTop: 4 }}>
              <span>Connections: <strong>{fmtCount(details.connections_count)}</strong></span>
              <span>Followers: <strong>{fmtCount(account.followers_count ?? details.followers)}</strong></span>
            </div>
          </div>
        </div>
      </div>

      <div style={{ marginTop: 16 }}>
        <h4 style={{ margin: '0 0 8px' }}>Post Analytics</h4>
        <p style={{ margin: '0 0 8px', fontSize: 13, color: 'var(--text-secondary, #666)' }}>Live aggregate creator analytics (fetched independently of individual post listing).</p>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 8 }}>
          {[
            ['Total impressions', analytics.impressions],
            ['Members reached', analytics.members_reached],
            ['Reactions', analytics.reactions],
            ['Comments', analytics.comments],
            ['Reshares', analytics.reshares],
          ].map(([label, value]) => (
            <div key={label} style={{ padding: '10px 12px', border: '1px solid var(--border-color, #e5e7eb)', borderRadius: 8 }}>
              <div style={{ fontSize: 12, color: 'var(--text-secondary, #666)' }}>{label}</div>
              <div style={{ fontWeight: 600 }}>{value === null || value === undefined ? 'Unavailable' : fmt(value)}</div>
            </div>
          ))}
        </div>
      </div>

      <div style={{ marginTop: 16 }}>
        <h4 style={{ margin: '0 0 8px' }}>Individual Posts</h4>
        {restricted ? (
          <div className="m2-notice" style={{ marginTop: 4 }}>
            <AlertCircle size={16} />
            <div>
              <strong>Permission required</strong>
              <span>Individual personal post retrieval requires additional LinkedIn API permission. Your aggregate creator analytics are still available.</span>
            </div>
          </div>
        ) : posts.length > 0 ? (
          <div style={{ display: 'grid', gap: 8 }}>
            {posts.map((post) => (
              <div key={post.id || Math.random()} style={{ padding: 12, border: '1px solid var(--border-color, #e5e7eb)', borderRadius: 8 }}>
                <div style={{ fontWeight: 600, marginBottom: 4 }}>{post.text ? post.text.slice(0, 140) : 'LinkedIn post'}</div>
                <div style={{ fontSize: 12, color: 'var(--text-secondary, #666)' }}>
                  {post.lifecycle_state || 'Post'} {post.created_at ? `• ${new Date(Number(post.created_at) || post.created_at).toLocaleString()}` : ''}
                </div>
                {post.analytics && (
                  <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginTop: 6, fontSize: 12 }}>
                    <span>Impressions: <strong>{fmtCount(post.analytics.impressions)}</strong></span>
                    <span>Reach: <strong>{fmtCount(post.analytics.members_reached)}</strong></span>
                    <span>Reactions: <strong>{fmtCount(post.analytics.reactions)}</strong></span>
                    <span>Comments: <strong>{fmtCount(post.analytics.comments)}</strong></span>
                    <span>Reshares: <strong>{fmtCount(post.analytics.reshares)}</strong></span>
                  </div>
                )}
              </div>
            ))}
          </div>
        ) : account.post_list_access_status === 'authorized' && (details.posts_count ?? account.post_count) === 0 ? (
          <div className="m2-empty" style={{ marginTop: 4 }}>No individual posts were returned by LinkedIn for this account.</div>
        ) : (
          <div className="m2-empty" style={{ marginTop: 4 }}>Individual post data is unavailable for this account.</div>
        )}
      </div>

      {details.warnings?.length ? (
        <div style={{ marginTop: 12, fontSize: 13, color: 'var(--text-secondary, #666)' }}>
          <strong>Notes:</strong> {details.warnings.join(' · ')}
        </div>
      ) : null}
    </article>
  );
}

function extractRedirectUri(data) {
  if (data?.redirect_uri) return data.redirect_uri;
  if (!data?.authorization_url) return '';
  try {
    return new URL(data.authorization_url).searchParams.get('redirect_uri') || '';
  } catch {
    return '';
  }
}

function isNgrokHost(hostname) {
  const host = String(hostname || '').toLowerCase();
  return (
    host.endsWith('.ngrok-free.dev')
    || host.endsWith('.ngrok-free.app')
    || host.endsWith('.ngrok.io')
    || host.endsWith('.ngrok.app')
  );
}

async function verifyOAuthCallbackTunnel(redirectUri, provider) {
  if (!redirectUri) return;
  let parsed;
  try {
    parsed = new URL(redirectUri);
  } catch {
    return;
  }
  if (!isNgrokHost(parsed.hostname)) return;

  const tunnelOrigin = parsed.origin;
  const healthUrl = `${tunnelOrigin}/health`;
  const envHint = provider.id === 'facebook'
    ? `set FACEBOOK_OAUTH_REDIRECT_URI=http://localhost:8001/api/integrations/facebook/callback in backend/.env (and add it to Valid OAuth Redirect URIs in Meta Developer Portal), then restart the backend`
    : `verify ngrok is forwarding to port 8001`;

  let tunnelOnline = false;
  try {
    const res = await fetch(healthUrl, {
      method: 'GET',
      credentials: 'omit',
      headers: { 'ngrok-skip-browser-warning': 'true' },
    });
    if (res.ok) {
      const json = await res.json().catch(() => null);
      tunnelOnline = json?.status === 'ok';
    }
  } catch {
    tunnelOnline = false;
  }

  if (!tunnelOnline) {
    throw new Error(
      `Cannot connect ${provider.name}: the configured ngrok callback URL (${tunnelOrigin}) is offline or returned 404. `
      + `Start "ngrok http 8001" first${provider.id === 'facebook' ? `, or ${envHint}` : ''}.`
    );
  }
}

export default function IntegrationsPage({ onToast }) {
  const [accounts, setAccounts] = useState([]);
  const [providers, setProviders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const { data } = await api.get('/integrations/accounts');
      setAccounts((data.accounts || []).filter(
        (account) => account.is_connected && account.platform.toLowerCase() !== 'tiktok'
      ));
      setProviders((data.providers || []).filter(
        (provider) => provider.id !== 'tiktok'
      ));
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not load social accounts. Check that you are signed in.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const connect = async (provider) => {
    setBusy(`connect-${provider.id}`);
    setError('');
    try {
      const path = provider.id === 'linkedin'
        ? '/integrations/linkedin/community/connect'
        : `/integrations/${provider.id}/connect`;
      const { data } = await api.get(path);
      if (!data.authorization_url) throw new Error('Provider did not return an authorization URL.');
      await verifyOAuthCallbackTunnel(extractRedirectUri(data), provider);
      window.location.assign(data.authorization_url);
    } catch (err) {
      const message = err?.response?.data?.detail || err?.message || `${provider.name} connection could not start.`;
      setError(message);
      onToast?.(message);
      setBusy('');
    }
  };

  const sync = async (account) => {
    const providerId = syncPath[account.platform];
    if (!providerId) return;
    if (busy) return;
    setBusy(`sync-${account.id}`);
    setError('');
    try {
      const path = providerId === 'linkedin'
        ? '/integrations/linkedin/community/sync'
        : `/integrations/${providerId}/sync/${account.id}`;
      const { data } = await api.post(path);
      let title;
      if (providerId === 'linkedin') {
        const postInfo = data.post_list_access_status === 'restricted'
          ? 'individual posts restricted'
          : `${data.posts_count ?? 0} posts`;
        title = `LinkedIn sync complete: aggregates refreshed, ${postInfo}.`;
      } else if (providerId === 'x') {
        const postsFailed = data.posts_status === 'failed' || data.warnings?.some(
          (item) => item.startsWith('Recent X posts could not be fetched:')
        );
        if (postsFailed) {
          const detail = data.posts_error_detail
            || data.warnings?.find((item) => item.startsWith('Recent X posts could not be fetched:'))?.replace('Recent X posts could not be fetched: ', '')
            || 'API access or billing restriction.';
          title = `X profile synced; posts import failed: ${detail}`;
        } else if (data.posts_status === 'empty' || data.posts_synced === 0) {
          title = 'X profile synced: No recent posts available on this account.';
        } else {
          title = `X sync complete: ${data.posts_synced} posts imported successfully.`;
        }
      } else {
        title = `${account.platform} sync complete: ${data.posts_synced ?? data.videos_synced ?? 0} posts processed.`;
      }
      const warning = data.warnings?.length && !title.includes(data.warnings[0])
        ? ` Note: ${data.warnings[0]}`
        : '';
      onToast?.(`${title}${warning}`);
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || `${account.platform} sync failed. Reconnect the account or retry later.`);
    } finally {
      setBusy('');
    }
  };

  const disconnect = async (account) => {
    if (!window.confirm(`Disconnect ${account.platform} account ${account.handle}? Historical metrics will be kept.`)) return;
    setBusy(`disconnect-${account.id}`);
    setError('');
    try {
      await api.delete(`/integrations/accounts/${account.id}`);
      onToast?.('Account disconnected. Historical analytics have been retained.');
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not disconnect this account.');
    } finally {
      setBusy('');
    }
  };

  const connectedAccounts = accounts.filter((account) => account.is_connected);
  const readyProviderCount = providers.filter(
    (provider) => provider.configured && provider.implementation === 'available'
  ).length;
  const totalFollowers = connectedAccounts.reduce(
    (total, account) => total + Number(account.followers_count || 0),
    0
  );

  return <section className="m2-page">
    <div className="m2-page-heading m2-integrations-heading">
      <div><div className="m2-eyebrow">SOCIAL DATA</div><h1>Connected accounts</h1><p>Manage your connected profiles and the analytics they share with this workspace.</p></div>
      <button className="secondary-button" onClick={load} disabled={loading || Boolean(busy)} aria-label="Refresh connected accounts">
        <RefreshCw size={15} className={loading ? 'spin' : ''} />{loading ? 'Refreshing…' : 'Refresh'}
      </button>
    </div>

    {error && <div className="m2-error" role="alert"><AlertCircle size={16} /><span>{error}</span></div>}

    <div className="m2-integration-stats" aria-label="Connected account summary">
      <article className="m2-integration-stat">
        <span className="m2-stat-icon connected"><Activity size={17} /></span>
        <div><span>Connected profiles</span><strong>{loading ? '—' : connectedAccounts.length}</strong></div>
      </article>
      <article className="m2-integration-stat">
        <span className="m2-stat-icon available"><ExternalLink size={17} /></span>
        <div><span>Ready to connect</span><strong>{loading ? '—' : readyProviderCount}</strong></div>
      </article>
      <article className="m2-integration-stat">
        <span className="m2-stat-icon audience"><Users size={17} /></span>
        <div><span>Followers across connected profiles</span><strong>{loading ? '—' : fmt(totalFollowers)}</strong></div>
      </article>
    </div>

    <div className="m2-notice"><ShieldCheck size={18} /><div><strong>Your accounts stay in your control</strong><span>OAuth credentials are encrypted and stored by the backend. Disconnecting an account does not remove its historical analytics.</span></div></div>

    <section className="card m2-card m2-connected-card">
      <div className="card-header">
        <div><h3>Your social profiles</h3><p>Connection health and the latest available sync for each profile.</p></div>
        <span className="account-count">{loading ? '—' : accounts.length}</span>
      </div>
      {loading ? <div className="m2-empty" role="status" aria-live="polite"><RefreshCw size={16} className="spin" />Loading social accounts…</div>
        : accounts.length === 0
          ? <div className="m2-empty m2-empty-action"><div><strong>No connected social profiles</strong><span>Connect a platform below to start importing its available analytics.</span></div><a className="secondary-button" href="#integration-providers">Browse platforms <ExternalLink size={14} /></a></div>
          : <div className="m2-accounts-list">{accounts.map((account) => {
            if (account.platform === 'LinkedIn' && account.linkedin_community) {
              return <LinkedInCommunityCard key={account.id} account={account} busy={busy} onSync={sync} onDisconnect={disconnect} />;
            }
            const Icon = icons[account.platform] || Activity;
            const canSync = Boolean(syncPath[account.platform]) && account.is_connected;
            return <div className="m2-account-row" key={account.id}>
              <span className={`m2-platform-logo ${account.platform.toLowerCase()}-logo`} aria-hidden="true"><Icon size={20} /></span>
              <div className="m2-account-meta">
                <strong>{account.platform}<span className="m2-account-handle">{account.handle}</span></strong>
                <span>{fmtCount(account.followers_count)} followers <i /> {postsLabel(account)}</span>
                <small>{account.is_connected
                  ? `Last sync: ${account.last_synced_at ? new Date(account.last_synced_at).toLocaleString() : 'Not synced yet'}`
                  : 'Connection unavailable — reconnect this profile to sync again.'}</small>
              </div>
              <span className={`m2-status ${account.is_connected ? 'ready' : 'needs-setup'}`}>{account.is_connected ? 'Connected' : 'Unavailable'}</span>
              <div className="m2-account-actions">
                {canSync && <button className="secondary-button m2-small-button" onClick={() => sync(account)} disabled={Boolean(busy)}>{busy === `sync-${account.id}` ? <><RefreshCw size={14} className="spin" /> Syncing…</> : <><RefreshCw size={14} /> Sync</>}</button>}
                {account.is_connected && <button className="icon-button m2-disconnect" onClick={() => disconnect(account)} disabled={Boolean(busy)} title="Disconnect account" aria-label={`Disconnect ${account.platform}`}><Unplug size={16} /></button>}
              </div>
            </div>;
          })}</div>}
    </section>

    <section className="m2-provider-section" id="integration-providers">
      <div className="m2-subheading m2-provider-heading">
        <div><h2>Connect a platform</h2><p>Choose an account to bring its available insights into your workspace.</p></div>
        <span className="m2-provider-count">{loading ? 'Loading' : `${providers.length} platforms`}</span>
      </div>
      <div className="m2-provider-grid">
        {loading ? <div className="m2-provider-empty" role="status"><RefreshCw size={15} className="spin" />Loading platforms…</div>
          : providers.length === 0 ? <div className="m2-provider-empty">No platforms are available right now.</div>
            : providers.map((provider) => {
              const Icon = icons[provider.name] || Activity;
              const implemented = provider.implementation === 'available';
              const details = providerDetails[provider.id] || { description: provider.message, requirements: [] };
              return <article className={`m2-provider-card ${provider.id === 'youtube' ? 'm2-provider-primary' : ''}`} key={provider.id}>
                <div className="m2-provider-top">
                  <span className={`m2-platform-logo ${provider.id}-logo`} aria-hidden="true"><Icon size={22} /></span>
                  <span className={`m2-status ${provider.configured && implemented ? 'ready' : 'needs-setup'}`}>{provider.configured && implemented ? 'Ready to connect' : implemented ? 'Setup required' : 'Not enabled'}</span>
                </div>
                <h2>{provider.name}</h2>
                <p>{details.description}</p>
                {!provider.configured && implemented && <div className="m2-setup-note">{provider.message || 'Provider setup is needed before accounts can be connected.'}</div>}
                {details.requirements.length > 0 && <details className="m2-provider-requirements">
                  <summary>View setup requirements</summary>
                  <ul>{details.requirements.map((requirement) => <li key={requirement}>{requirement}</li>)}</ul>
                </details>}
                {details.methodology && <p className="m2-methodology-note"><strong>Methodology:</strong> {details.methodology}</p>}
                <div className="m2-provider-action">
                  {implemented
                    ? <button className="primary-button" onClick={() => connect(provider)} disabled={!provider.configured || Boolean(busy)}>{busy === `connect-${provider.id}` ? 'Opening provider…' : `Connect ${provider.name}`} <ExternalLink size={15} /></button>
                    : <button className="secondary-button" disabled title="This provider needs a separate connector and approved API access">Not available in this build</button>}
                </div>
              </article>;
            })}
      </div>
    </section>

    <div className="m2-footnote"><strong>Metric availability:</strong> Connectors store provider-returned values only. Live LinkedIn data, unavailable metrics, and sample chart data are shown separately and never mixed.</div>
  </section>;
}
