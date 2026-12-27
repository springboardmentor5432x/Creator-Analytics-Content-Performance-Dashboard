import { useCallback, useEffect, useState } from 'react';
import { CalendarClock, ExternalLink, RefreshCw } from 'lucide-react';

import { api } from '../api.js';

const STATUS_LABELS = {
  published: 'Published',
  scheduled: 'Scheduled',
  no_timestamp: 'No timestamp',
};

const STATUS_OPTIONS = [
  { value: '', label: 'All' },
  { value: 'published', label: 'Published' },
  { value: 'scheduled', label: 'Scheduled' },
  { value: 'no_timestamp', label: 'No timestamp' },
];

const PLATFORMS = ['YouTube', 'Instagram', 'Facebook', 'X', 'LinkedIn'];

const fmt = (value) =>
  new Intl.NumberFormat('en-IN', {
    notation: Number(value || 0) >= 100000 ? 'compact' : 'standard',
    maximumFractionDigits: 1,
  }).format(value || 0);

function ContentManagerPage() {
  const [status, setStatus] = useState('');
  const [platform, setPlatform] = useState('');
  const [search, setSearch] = useState('');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');

    const params = new URLSearchParams();
    if (status) params.set('status', status);
    if (platform) params.set('platform', platform);
    if (search.trim()) params.set('search', search.trim());

    try {
      const response = await api.get(
        `/content-manager${params.toString() ? `?${params}` : ''}`
      );
      setData(response.data);
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setError(
        Array.isArray(detail)
          ? detail.map((item) => item.msg).join(' ')
          : detail || 'Could not load the content manager. Check the backend and retry.'
      );
    } finally {
      setLoading(false);
    }
  }, [status, platform, search]);

  useEffect(() => {
    load();
  }, [load]);

  const counts = data?.counts || {};

  return (
    <section className="m2-page">
      <div className="m2-page-heading">
        <div>
          <div className="m2-eyebrow">CONTENT MANAGER</div>
          <h1>Content manager</h1>
          <p>
            Publish status and stored performance for every post CreatorIQ has
            imported. Status is derived from each post's stored publish
            timestamp — scheduling stays a native platform action.
          </p>
        </div>

        <button className="secondary-button" onClick={load} disabled={loading}>
          <RefreshCw size={15} className={loading ? 'spin' : ''} />
          Refresh
        </button>
      </div>

      <div className="m2-toolbar">
        <div className="segmented-control">
          {STATUS_OPTIONS.map((option) => (
            <button
              key={option.value}
              className={status === option.value ? 'selected' : ''}
              onClick={() => setStatus(option.value)}
            >
              {option.label}
            </button>
          ))}
        </div>

        <label className="m2-platform-filter">
          <span>Platform</span>
          <select value={platform} onChange={(event) => setPlatform(event.target.value)}>
            <option value="">All platforms</option>
            {PLATFORMS.map((name) => (
              <option key={name} value={name}>{name}</option>
            ))}
          </select>
        </label>

        <input
          className="m2-filter-input"
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search content…"
          aria-label="Search content by title"
        />

        {data && (
          <span className="m2-status ready">
            <CalendarClock size={13} /> {counts.published || 0} published ·{' '}
            {counts.scheduled || 0} scheduled · {counts.no_timestamp || 0}{' '}
            undated
          </span>
        )}
      </div>

      {loading && <div className="card m2-empty" role="status">Loading content…</div>}
      {!loading && error && <div className="card m2-empty" role="alert">{error}</div>}

      {!loading && !error && data && (
        data.posts.length ? (
          <div className="card m2-card">
            <div className="m2-table-wrap">
              <table className="content-table m2-table">
                <thead>
                  <tr>
                    <th>CONTENT</th>
                    <th>PLATFORM</th>
                    <th>STATUS</th>
                    <th>PUBLISHED</th>
                    <th>VIEWS (ALL TIME)</th>
                    <th>ENGAGEMENT</th>
                  </tr>
                </thead>
                <tbody>
                  {data.posts.map((post) => (
                    <tr key={post.id}>
                      <td>
                        <div className="m2-post-title">
                          <strong>{post.title}</strong>
                          {post.post_url && (
                            <a href={post.post_url} target="_blank" rel="noreferrer">
                              Open post <ExternalLink size={11} />
                            </a>
                          )}
                        </div>
                      </td>
                      <td>{post.platform}</td>
                      <td>
                        <span className={`m2-status ${post.status === 'scheduled' ? 'needs-setup' : post.status === 'published' ? 'ready' : ''}`}>
                          {STATUS_LABELS[post.status]}
                        </span>
                      </td>
                      <td>
                        {post.published_at
                          ? new Date(post.published_at).toLocaleDateString()
                          : '—'}
                      </td>
                      <td>
                        {post.views_total != null ? fmt(post.views_total) : 'N/A'}
                      </td>
                      <td>
                        {post.engagement_rate != null
                          ? `${Number(post.engagement_rate).toFixed(2)}%`
                          : 'N/A'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <div className="card m2-empty">
            No content matches the current filters.
          </div>
        )
      )}

      {data?.note && <div className="m2-data-note">{data.note}</div>}
    </section>
  );
}

export default ContentManagerPage;
