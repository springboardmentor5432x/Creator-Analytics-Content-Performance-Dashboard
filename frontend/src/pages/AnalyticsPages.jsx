
import { useCallback, useEffect, useState } from 'react';
import { Hash, RefreshCw, Users } from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AnalyticsModeBanner, useAnalyticsMode } from '../analyticsMode.jsx';
import {
  CHART_GRID_PROPS,
  CHART_TICK_STYLE,
  ChartTooltipCard,
  usePrefersReducedMotion,
} from '../chartTheme.jsx';

import { api } from '../api.js';
import {
  YouTubePublicContentPanel,
  YouTubePublicAudience,
  YouTubePublicGrowth,
} from './YouTubePublicAnalytics.jsx';

const fmt = (value) =>
  new Intl.NumberFormat('en-US', {
    notation: Number(value || 0) >= 10000 ? 'compact' : 'standard',
    maximumFractionDigits: 1,
  }).format(value || 0);

const fmtAxis = (value) =>
  new Intl.NumberFormat('en-US', {
    notation: Number(value || 0) >= 1000 ? 'compact' : 'standard',
    maximumFractionDigits: 1,
  }).format(value || 0);

const fmtTime = (value) => {
  const seconds = Math.max(0, Math.round(Number(value || 0)));
  if (seconds < 60) return `${seconds}s`;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (hours > 0) return minutes ? `${hours}h ${minutes}m` : `${hours}h`;
  const rem = seconds % 60;
  return rem ? `${minutes}m ${rem}s` : `${minutes}m`;
};

const fmtAxisTime = (value) => {
  const seconds = Math.max(0, Math.round(Number(value || 0)));
  if (seconds >= 3600) return `${Math.round(seconds / 3600)}h`;
  if (seconds >= 60) return `${Math.round(seconds / 60)}m`;
  return `${seconds}s`;
};

const CHART_TOOLTIP_STYLE = {
  border: '1px solid #e2e8f0',
  borderRadius: 10,
  backgroundColor: 'rgba(255, 255, 255, 0.96)',
  boxShadow: '0 8px 24px rgba(15, 23, 42, 0.08)',
  fontSize: 12,
};

function useLoad(url, reloadKey = 0) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');

    try {
      const response = await api.get(url);
      setData(response.data);
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setError(
        Array.isArray(detail)
          ? detail.map((item) => item.msg).join(' ')
          : detail || 'Could not load analytics. Check the backend and retry.'
      );
    } finally {
      setLoading(false);
    }
  }, [url, reloadKey]);

  useEffect(() => {
    load();
  }, [load]);

  return { data, loading, error, reload: load };
}

function PageHeading({
  eyebrow,
  title,
  description,
  onRefresh,
  loading,
}) {
  return (
    <div className="m2-page-heading">
      <div>
        <div className="m2-eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>

      <button
        className="secondary-button"
        onClick={onRefresh}
        disabled={loading}
      >
        <RefreshCw
          size={15}
          className={loading ? 'spin' : ''}
        />
        Refresh
      </button>
    </div>
  );
}

function StateMessages({ loading, error, data }) {
  if (loading) {
    return <div className="m2-empty">Loading analytics…</div>;
  }

  if (error) {
    return <div className="m2-error">{error}</div>;
  }

  if (!data) {
    return <div className="m2-empty">No response data.</div>;
  }

  return null;
}

const PLATFORM_OPTIONS = [
  'YouTube',
  'Instagram',
  'Facebook',
  'X',
  'LinkedIn',
];

function PlatformFilter({ value, onChange }) {
  return (
    <label
      className="m2-platform-filter"
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: '0.5rem',
      }}
    >
      <span>Platform</span>

      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">All platforms</option>

        {PLATFORM_OPTIONS.map((platform) => (
          <option key={platform} value={platform}>
            {platform}
          </option>
        ))}
      </select>
    </label>
  );
}

function DataSourceBadge({ data }) {
  const { mode } = useAnalyticsMode();

  if (mode === 'demo') {
    return (
      <span className="m2-status ready">
        Sample dataset
      </span>
    );
  }

  const hasConnectedData =
    data?.data_source === 'live' ||
    data?.data_source === 'mixed';

  const hasPublicYouTube = Number(
    data?.public_youtube?.creator_count ||
    data?.public_youtube?.creators?.length ||
    0
  ) > 0;

  const hasLiveData = hasConnectedData || hasPublicYouTube;

  const label = hasPublicYouTube && !hasConnectedData
    ? 'Public YouTube data'
    : hasPublicYouTube
      ? 'Connected + public data'
      : hasConnectedData
        ? 'Live data'
        : 'No live data';

  return (
    <span
      className={`m2-status ${hasLiveData ? 'ready' : 'needs-setup'
        }`}
    >
      {label}
    </span>
  );
}

/* ==========================================
   CONTENT ANALYTICS
========================================== */

export function ContentAnalyticsPage() {
  const [days, setDays] = useState(30);
  const [platform, setPlatform] = useState('');
  const [search, setSearch] = useState('');
  const [sortKey, setSortKey] = useState(null);
  const [sortDir, setSortDir] = useState('desc');
  const [selectedIds, setSelectedIds] = useState([]);
  const { mode } = useAnalyticsMode();
  const reducedMotion = usePrefersReducedMotion();

  const query =
    `/analytics/content?days=${days}&mode=${mode}` +
    (platform
      ? `&platform=${encodeURIComponent(platform)}`
      : '');

  const { data, loading, error, reload } = useLoad(query);

  const totals = data?.totals || {};
  const publicYouTube = data?.public_youtube || {};
  const hasConnectedContent = Boolean(data?.posts?.length);
  const liveAggregates = data?.live_account_aggregates || [];
  const hasLiveAggregates = liveAggregates.length > 0;
  const hasPublicYouTube = Number(publicYouTube.creator_count || 0) > 0;
  const hasLiveData = hasConnectedContent || hasPublicYouTube || hasLiveAggregates;

  const postColumns = [
    { key: 'title', label: 'CONTENT' },
    { key: 'platform', label: 'PLATFORM' },
    { key: 'views_period', label: `VIEWS · ${days}D` },
    { key: 'likes_period', label: 'LIKES' },
    { key: 'comments_period', label: 'COMMENTS' },
    { key: 'shares_period', label: 'SHARES' },
    { key: 'saves_period', label: 'SAVES' },
    { key: 'reach_period', label: 'REACH' },
    { key: 'impressions_period', label: 'IMPRESSIONS' },
    { key: 'watch_time_seconds_period', label: 'WATCH TIME' },
    { key: 'engagement_rate', label: 'ENGAGEMENT' },
    { key: 'source', label: 'SOURCE' },
  ];

  const visiblePosts = (() => {
    let posts = [...(data?.posts || [])];
    const term = search.trim().toLowerCase();
    if (term) {
      posts = posts.filter((post) => post.title.toLowerCase().includes(term));
    }
    if (sortKey) {
      posts.sort((a, b) => {
        const left = a[sortKey];
        const right = b[sortKey];
        if (sortKey === 'title' || sortKey === 'platform' || sortKey === 'source') {
          return sortDir === 'desc'
            ? String(right || '').localeCompare(String(left || ''))
            : String(left || '').localeCompare(String(right || ''));
        }
        const leftValue = left == null ? -1 : Number(left);
        const rightValue = right == null ? -1 : Number(right);
        return sortDir === 'desc' ? rightValue - leftValue : leftValue - rightValue;
      });
    }
    return posts;
  })();

  const toggleSort = (key) => {
    if (sortKey === key) {
      setSortDir((current) => (current === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortKey(key);
      setSortDir('desc');
    }
  };

  const toggleCompare = (id) => {
    setSelectedIds((current) =>
      current.includes(id)
        ? current.filter((value) => value !== id)
        : current.length >= 4
          ? current
          : [...current, id]
    );
  };

  const selectedPosts = (data?.posts || []).filter((post) =>
    selectedIds.includes(post.id)
  );

  const compareRows = selectedPosts.map((post) => ({
    name:
      post.title.length > 22
        ? `${post.title.slice(0, 21)}…`
        : post.title,
    Views: post.metric_availability?.views ? post.views_period : 0,
    Likes: post.metric_availability?.likes ? post.likes_period : 0,
    Comments: post.metric_availability?.comments ? post.comments_period : 0,
    Shares: post.metric_availability?.shares ? post.shares_period : 0,
  }));

  return (
    <section className="m2-page">
      <PageHeading
        eyebrow="CONTENT PERFORMANCE"
        title="Content analytics"
        description="Compare posts and measure actual views, engagement, shares and watch time."
        onRefresh={reload}
        loading={loading}
      />

      <AnalyticsModeBanner hasLiveData={loading || error ? undefined : hasLiveData} />

      <div className="m2-toolbar">
        <div className="segmented-control">
          {[7, 30, 90].map((value) => (
            <button
              key={value}
              className={days === value ? 'selected' : ''}
              onClick={() => setDays(value)}
            >
              {value} days
            </button>
          ))}
        </div>

        <PlatformFilter
          value={platform}
          onChange={setPlatform}
        />

        <input
          className="m2-filter-input"
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search content…"
          aria-label="Search content by title"
        />

        <DataSourceBadge data={data} />
      </div>

      <StateMessages
        loading={loading}
        error={error}
        data={data}
      />

      {!loading && !error && data && (
        <>
          {(hasConnectedContent || hasLiveAggregates) && (
            <>
              <div className="m2-kpi-grid">
                <article className="m2-kpi">
                  <span>{hasConnectedContent ? 'Total views' : 'Impressions'}</span>
                  <strong>
                    {hasConnectedContent
                      ? (data.metric_availability?.views ? fmt(totals.views) : 'N/A')
                      : (data.metric_availability?.impressions ? fmt(totals.impressions) : 'N/A')}
                  </strong>
                  <small>{hasConnectedContent ? 'Selected period' : 'Aggregate creator analytics'}</small>
                </article>

                <article className="m2-kpi">
                  <span>{hasConnectedContent ? 'Likes + comments' : 'Members reached'}</span>
                  <strong>
                    {hasConnectedContent
                      ? ((data.metric_availability?.likes || data.metric_availability?.comments)
                        ? fmt(
                          (data.metric_availability?.likes ? totals.likes || 0 : 0) +
                          (data.metric_availability?.comments ? totals.comments || 0 : 0)
                        )
                        : 'N/A')
                      : (data.metric_availability?.reach ? fmt(totals.reach) : 'N/A')}
                  </strong>
                  <small>{hasConnectedContent ? 'Reported interactions' : 'Unique members reached'}</small>
                </article>

                <article className="m2-kpi">
                  <span>Weighted engagement rate</span>
                  <strong>
                    {data.metric_availability?.engagement_rate &&
                      totals.average_engagement_rate != null
                      ? `${Number(totals.average_engagement_rate).toFixed(2)}%`
                      : 'N/A'}
                  </strong>
                  <small>Calculated from available provider metrics</small>
                </article>

                <article className="m2-kpi">
                  <span>{hasConnectedContent ? 'Watch time' : 'Reactions + comments + reshares'}</span>
                  <strong>
                    {hasConnectedContent
                      ? (data.metric_availability?.watch_time_seconds
                        ? fmtTime(totals.watch_time_seconds)
                        : 'N/A')
                      : fmt((totals.likes || 0) + (totals.comments || 0) + (totals.shares || 0))}
                  </strong>
                  <small>{hasConnectedContent ? 'Available provider data only' : 'Aggregate interactions'}</small>
                </article>
              </div>

              {hasLiveAggregates && (
                <div className="card m2-card">
                  <div className="card-header">
                    <div>
                      <h3>Account-level creator analytics</h3>
                      <p>
                        Live aggregate analytics from connected accounts. Per-post breakdown is shown separately when individual post data is available.
                      </p>
                    </div>
                    <span className="account-count">{liveAggregates.length}</span>
                  </div>
                  <div className="m2-table-wrap">
                    <table className="content-table m2-table">
                      <thead>
                        <tr>
                          <th>ACCOUNT</th>
                          <th>FOLLOWERS</th>
                          <th>IMPRESSIONS</th>
                          <th>MEMBERS REACHED</th>
                          <th>REACTIONS</th>
                          <th>COMMENTS</th>
                          <th>RESHARES</th>
                          <th>ENGAGEMENT</th>
                          <th>POSTS</th>
                          <th>LAST SYNC</th>
                        </tr>
                      </thead>
                      <tbody>
                        {liveAggregates.map((agg) => {
                          const a = agg.analytics || {};
                          const postStatus = agg.post_list_access_status;
                          const postsLabel = postStatus === 'restricted' || postStatus === 'unavailable'
                            ? 'Unavailable'
                            : (agg.posts_count == null ? 'N/A' : String(agg.posts_count));
                          return (
                            <tr key={`${agg.platform}-${agg.account_id}`}>
                              <td>
                                <div className="m2-post-title">
                                  <strong>{agg.platform} · {agg.handle}</strong>
                                  {(postStatus === 'restricted' || postStatus === 'unavailable') && (
                                    <span style={{ fontSize: 12, color: 'var(--muted, #6b7280)' }}>
                                      Individual post breakdown unavailable
                                    </span>
                                  )}
                                </div>
                              </td>
                              <td>{agg.followers != null ? fmt(agg.followers) : 'N/A'}</td>
                              <td>{a.impressions != null ? fmt(a.impressions) : 'N/A'}</td>
                              <td>{a.members_reached != null ? fmt(a.members_reached) : 'N/A'}</td>
                              <td>{a.reactions != null ? fmt(a.reactions) : 'N/A'}</td>
                              <td>{a.comments != null ? fmt(a.comments) : 'N/A'}</td>
                              <td>{a.reshares != null ? fmt(a.reshares) : 'N/A'}</td>
                              <td>{agg.engagement_rate != null ? `${Number(agg.engagement_rate).toFixed(2)}%` : 'N/A'}</td>
                              <td>{postsLabel}</td>
                              <td>{agg.last_synced_at ? new Date(agg.last_synced_at).toLocaleString() : 'N/A'}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                  <p className="m2-data-note">
                    Totals shown are account-level aggregate creator analytics from live provider responses. Unavailable metrics or restricted post lists are not estimated or shown as zero.
                  </p>
                </div>
              )}

              {hasConnectedContent && selectedPosts.length >= 2 && (
                <div className="card m2-card">
                  <div className="card-header">
                    <div>
                      <h3>Content comparison</h3>
                      <p>
                        Side-by-side {days}-day totals for {selectedPosts.length}{' '}
                        selected post{selectedPosts.length === 1 ? '' : 's'} (up to 4).
                      </p>
                    </div>
                    <button className="secondary-button" onClick={() => setSelectedIds([])}>
                      Clear selection
                    </button>
                  </div>

                  <div className="m2-growth-chart">
                    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                      <BarChart data={compareRows} margin={{ top: 10, right: 12, left: 4, bottom: 0 }} barGap={4}>
                        <CartesianGrid {...CHART_GRID_PROPS} />
                        <XAxis dataKey="name" axisLine={false} tickLine={false} tick={CHART_TICK_STYLE} interval={0} />
                        <YAxis axisLine={false} tickLine={false} tickFormatter={fmtAxis} tick={CHART_TICK_STYLE} width={46} />
                        <Tooltip content={<ChartTooltipCard formatter={(value, name) => [fmt(value), name]} />} />
                        <Legend wrapperStyle={{ fontSize: 11, paddingTop: 6 }} />
                        <Bar dataKey="Views" fill="#6D28D9" radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
                        <Bar dataKey="Likes" fill="#2563EB" radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
                        <Bar dataKey="Comments" fill="#0F766E" radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
                        <Bar dataKey="Shares" fill="#B45309" radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>

                  <div className="m2-hashtag-table-wrap">
                    <table className="m2-compare-table">
                      <thead>
                        <tr>
                          <th>POST</th>
                          <th>PLATFORM</th>
                          <th>VIEWS</th>
                          <th>LIKES</th>
                          <th>COMMENTS</th>
                          <th>SHARES</th>
                          <th>SAVES</th>
                          <th>ENGAGEMENT</th>
                        </tr>
                      </thead>
                      <tbody>
                        {selectedPosts.map((post) => (
                          <tr key={post.id}>
                            <td><strong>{post.title}</strong></td>
                            <td>{post.platform}</td>
                            <td>{post.metric_availability?.views ? fmt(post.views_period) : 'N/A'}</td>
                            <td>{post.metric_availability?.likes ? fmt(post.likes_period) : 'N/A'}</td>
                            <td>{post.metric_availability?.comments ? fmt(post.comments_period) : 'N/A'}</td>
                            <td>{post.metric_availability?.shares ? fmt(post.shares_period) : 'N/A'}</td>
                            <td>{post.metric_availability?.saves ? fmt(post.saves_period) : 'N/A'}</td>
                            <td>
                              {post.metric_availability?.engagement_rate && post.engagement_rate != null
                                ? `${Number(post.engagement_rate).toFixed(2)}%`
                                : 'N/A'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {hasConnectedContent && (
                <div className="card m2-card">
                  <div className="card-header">
                    <div>
                      <h3>Content performance</h3>
                      <p>
                        Actual performance for the selected period. Tick up to four
                        rows with the COMPARE checkbox for a side-by-side view.
                      </p>
                    </div>

                    <span className="account-count">
                      {data.posts?.length || 0}
                    </span>
                  </div>

                  <div className="m2-table-wrap">
                    <table className="content-table m2-table">
                      <thead>
                        <tr>
                          <th className="m2-select-col" aria-label="Select posts to compare">COMPARE</th>
                          {postColumns.map((column) => (
                            <th key={column.key}>
                              <button
                                type="button"
                                className={`table-sort ${sortKey === column.key ? 'active' : ''}`}
                                onClick={() => toggleSort(column.key)}
                                aria-label={`Sort by ${column.label}`}
                              >
                                {column.label}
                                {sortKey === column.key ? (sortDir === 'desc' ? ' ↓' : ' ↑') : ''}
                              </button>
                            </th>
                          ))}
                        </tr>
                      </thead>

                      <tbody>
                        {visiblePosts.map((post) => (
                          <tr key={post.id}>
                            <td className="m2-select-col">
                              <input
                                type="checkbox"
                                checked={selectedIds.includes(post.id)}
                                onChange={() => toggleCompare(post.id)}
                                disabled={
                                  !selectedIds.includes(post.id) &&
                                  selectedIds.length >= 4
                                }
                                aria-label={`Compare ${post.title}`}
                              />
                            </td>
                            <td>
                              <div className="m2-post-title">
                                <strong>{post.title}</strong>

                                {post.post_url && (
                                  <a
                                    href={post.post_url}
                                    target="_blank"
                                    rel="noreferrer"
                                  >
                                    Open post ↗
                                  </a>
                                )}
                              </div>
                            </td>

                            <td>{post.platform}</td>

                            <td>{post.metric_availability?.views ? fmt(post.views_period) : 'N/A'}</td>
                            <td>{post.metric_availability?.likes ? fmt(post.likes_period) : 'N/A'}</td>
                            <td>{post.metric_availability?.comments ? fmt(post.comments_period) : 'N/A'}</td>
                            <td>{post.metric_availability?.shares ? fmt(post.shares_period) : 'N/A'}</td>
                            <td>{post.metric_availability?.saves ? fmt(post.saves_period) : 'N/A'}</td>
                            <td>{post.metric_availability?.reach ? fmt(post.reach_period) : 'N/A'}</td>
                            <td>{post.metric_availability?.impressions ? fmt(post.impressions_period) : 'N/A'}</td>
                            <td>{post.metric_availability?.watch_time_seconds ? fmtTime(post.watch_time_seconds_period) : 'N/A'}</td>
                            <td>
                              {post.metric_availability?.engagement_rate && post.engagement_rate != null
                                ? `${Number(post.engagement_rate).toFixed(2)}%`
                                : 'N/A'}
                            </td>
                            <td>
                              <span className={`m2-status ${post.source === 'live' ? 'ready' : 'needs-setup'}`}>
                                {post.source === 'live' ? 'Live' : 'Not live'}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>

                    {data.posts?.length > 0 && !visiblePosts.length && (
                      <div className="m2-empty">
                        No content matches “{search}”.
                      </div>
                    )}
                  </div>

                  <p className="m2-data-note">
                    Unsupported metrics are marked N/A.
                    Weighted engagement uses available provider-reported
                    interactions and denominators.
                  </p>
                </div>
              )}
            </>
          )}

          {!hasConnectedContent && !hasLiveAggregates && !hasPublicYouTube && (
            <div className="card m2-empty">
              No live content is available for this platform yet.
            </div>
          )}

          {hasPublicYouTube && (
            <YouTubePublicContentPanel
              data={publicYouTube}
              onRefresh={reload}
            />
          )}
        </>
      )}
    </section>
  );
}

/* ==========================================
   AUDIENCE ANALYTICS
========================================== */

function Distribution({ title, items, type = 'count' }) {
  const rows = Object.entries(items || {}).sort(
    (a, b) => Number(b[1]) - Number(a[1])
  );

  const max = Math.max(
    ...rows.map((row) => Number(row[1] || 0)),
    1
  );

  return (
    <article className="card m2-distribution">
      <div className="card-header">
        <div>
          <h3>{title}</h3>
          <p>
            {type === 'percent'
              ? 'Provider-reported viewer percentage'
              : 'Provider-reported counts'}
          </p>
        </div>
      </div>

      {rows.length ? (
        <div className="m2-bars">
          {rows.slice(0, 10).map(([name, value]) => {
            const numeric = Number(value || 0);

            return (
              <div className="m2-bar-row" key={name}>
                <div>
                  <span>{name}</span>
                  <strong>
                    {type === 'percent'
                      ? `${numeric.toFixed(1)}%`
                      : fmt(numeric)}
                  </strong>
                </div>

                <span className="m2-bar-track">
                  <i
                    style={{
                      width: `${Math.max(
                        2,
                        (numeric / max) * 100
                      )}%`,
                    }}
                  />
                </span>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="m2-empty m2-empty-small">
          No live metric available for this account.
        </div>
      )}
    </article>
  );
}

const DONUT_COLORS = ['#6D28D9', '#0F766E', '#2563EB', '#B45309', '#64748B'];

function AudienceDonutCard({ title, subtitle, items, type = 'count', reducedMotion = false }) {
  const rows = Object.entries(items || {}).sort(
    (a, b) => Number(b[1]) - Number(a[1])
  );
  const total = rows.reduce((sum, [, val]) => sum + Number(val || 0), 0) || 1;
  const chartRows = rows.slice(0, 6).map(([name, val], idx) => {
    const num = Number(val || 0);
    return {
      name: String(name),
      value: num,
      pct: type === 'percent' ? num : (num / total) * 100,
      fill: DONUT_COLORS[idx % DONUT_COLORS.length],
    };
  });

  return (
    <article className="card m2-distribution">
      <div className="card-header">
        <div>
          <h3>{title}</h3>
          <p>{subtitle}</p>
        </div>
      </div>

      {chartRows.length ? (
        <div className="audience-donut-wrap">
          <div className="audience-donut-canvas">
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <PieChart>
                <Pie
                  data={chartRows}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={42}
                  outerRadius={66}
                  paddingAngle={3}
                  stroke="#fff"
                  strokeWidth={2}
                  isAnimationActive={false}
                >
                  {chartRows.map((entry) => (
                    <Cell key={entry.name} fill={entry.fill} />
                  ))}
                </Pie>
                <Tooltip
                  content={
                    <ChartTooltipCard
                      formatter={(value, name, entry) => [
                        type === 'percent'
                          ? `${Number(value || 0).toFixed(1)}%`
                          : `${fmt(value)} (${entry?.payload?.pct?.toFixed(1) || 0}%)`,
                        name,
                      ]}
                    />
                  }
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <ul className="audience-donut-legend">
            {chartRows.map((entry) => (
              <li key={entry.name}>
                <span className="audience-legend-dot" style={{ backgroundColor: entry.fill }} />
                <span className="audience-legend-name">{entry.name}</span>
                <strong>
                  {type === 'percent'
                    ? `${entry.value.toFixed(1)}%`
                    : fmt(entry.value)}
                </strong>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <div className="m2-empty m2-empty-small">
          No live metric available for this account.
        </div>
      )}
    </article>
  );
}

function ActiveHoursChart({ items, reducedMotion = false }) {
  const rows = Object.entries(items || {})
    .map(([hour, value]) => ({
      hourNum: Number.parseInt(hour, 10),
      label: Number.isFinite(Number.parseInt(hour, 10))
        ? `${String(Number.parseInt(hour, 10)).padStart(2, '0')}:00`
        : String(hour),
      activity: Number(value || 0),
    }))
    .sort((a, b) => (Number.isFinite(a.hourNum) && Number.isFinite(b.hourNum) ? a.hourNum - b.hourNum : 0));

  return (
    <article className="card m2-distribution m2-distribution-wide">
      <div className="card-header">
        <div>
          <h3>Active hours</h3>
          <p>Peak audience activity windows across the day (provider-reported counts).</p>
        </div>
      </div>

      {rows.length ? (
        <div className="audience-hours-chart">
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <BarChart data={rows} margin={{ top: 10, right: 12, left: 4, bottom: 0 }}>
              <CartesianGrid {...CHART_GRID_PROPS} />
              <XAxis dataKey="label" axisLine={false} tickLine={false} tick={CHART_TICK_STYLE} />
              <YAxis axisLine={false} tickLine={false} tickFormatter={fmtAxis} tick={CHART_TICK_STYLE} width={42} />
              <Tooltip content={<ChartTooltipCard formatter={(value) => [fmt(value), 'Active audience']} />} />
              <Bar
                dataKey="activity"
                name="Active audience"
                fill="#6D28D9"
                radius={[6, 6, 0, 0]}
                maxBarSize={44}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <div className="m2-empty m2-empty-small">
          No live active-hours metric available for this account.
        </div>
      )}
    </article>
  );
}

export function AudienceInsightsPage() {
  const [platform, setPlatform] = useState('');
  const { mode } = useAnalyticsMode();
  const reducedMotion = usePrefersReducedMotion();

  const query =
    `/analytics/audience?mode=${mode}` +
    (platform
      ? `&platform=${encodeURIComponent(platform)}`
      : '');

  const { data, loading, error, reload } = useLoad(query);

  const accounts = data?.accounts || [];

  return (
    <section className="m2-page">
      <PageHeading
        eyebrow="AUDIENCE"
        title="Audience insights"
        description="Review real follower totals, audience demographics, geography and device insights."
        onRefresh={reload}
        loading={loading}
      />

      <AnalyticsModeBanner hasLiveData={loading || error ? undefined : accounts.length > 0} />

      <div className="m2-toolbar">
        <PlatformFilter
          value={platform}
          onChange={setPlatform}
        />

        <DataSourceBadge data={data} />
      </div>

      <StateMessages
        loading={loading}
        error={error}
        data={data}
      />

      {!loading && !error && data && (
        <>
          <div className="m2-notice">
            <Users size={18} />

            <div>
              <strong>Provider-specific data availability</strong>
              <span>
                Only actual metrics returned by authorized
                live provider connections are displayed.
                Unsupported metrics are not estimated.
              </span>
            </div>
          </div>

          {accounts.length === 0 ? (
            <div className="card m2-empty">
              {mode === 'demo'
                ? 'No sample audience data matched the current filter.'
                : 'No connected live social accounts were found.'}
            </div>
          ) : (
            accounts.map((account) => (
              <section
                className="m2-audience-account"
                key={account.account_id}
              >
                <div className="m2-subheading">
                  <div>
                    <h2>
                      {account.platform} · {account.handle}
                    </h2>

                    <p>
                      {fmt(account.followers_count)} {Number(account.followers_count) === 1 ? 'follower' : 'followers'} ·
                      {' '}
                      {account.last_synced_at
                        ? `Last sync: ${new Date(
                          account.last_synced_at
                        ).toLocaleString()}`
                        : 'Not synchronized yet'}
                    </p>
                  </div>

                  <span
                    className={`m2-status ${account.source === 'live'
                      ? 'ready'
                      : 'needs-setup'
                      }`}
                  >
                    {account.source === 'live'
                      ? 'Live'
                      : 'Not connected'}
                  </span>
                </div>

                <div className="m2-distribution-grid">
                  <Distribution
                    title="Age distribution"
                    items={
                      account.available_metrics?.age_distribution
                        ? account.age_distribution
                        : {}
                    }
                    type="percent"
                  />

                  <AudienceDonutCard
                    title="Gender distribution"
                    subtitle="Provider-reported viewer percentage"
                    items={
                      account.available_metrics?.gender_distribution
                        ? account.gender_distribution
                        : {}
                    }
                    type="percent"
                    reducedMotion={reducedMotion}
                  />

                  <Distribution
                    title="Geographic location"
                    items={
                      account.available_metrics?.geographic_distribution
                        ? account.geographic_distribution
                        : {}
                    }
                  />

                  <AudienceDonutCard
                    title="Device usage"
                    subtitle="Viewer share by device category"
                    items={
                      account.available_metrics?.device_distribution
                        ? account.device_distribution
                        : {}
                    }
                    reducedMotion={reducedMotion}
                  />

                  <ActiveHoursChart
                    items={
                      account.available_metrics?.active_hours
                        ? account.active_hours
                        : {}
                    }
                    reducedMotion={reducedMotion}
                  />
                </div>

                <div className="m2-availability-row">
                  <span>
                    <strong>Reach:</strong>{' '}
                    {account.available_metrics?.reach
                      ? fmt(account.reach)
                      : 'Not available'}
                  </span>

                  <span>
                    <strong>Impressions:</strong>{' '}
                    {account.available_metrics?.impressions
                      ? fmt(account.impressions)
                      : 'Not available'}
                  </span>

                  <span>
                    <strong>Active hours:</strong>{' '}
                    {account.available_metrics?.active_hours
                      ? 'Available'
                      : 'Not available'}
                  </span>
                </div>
              </section>
            ))
          )}
        </>
      )}

      {/* YouTube public audience information */}
      <YouTubePublicAudience />
    </section>
  );
}

/* ==========================================
   GROWTH & TREND ANALYSIS
========================================== */

function TrendChartCard({
  title,
  description,
  children,
  hasData = true,
  pointCount = 2,
  chartKey = '',
}) {
  return (
    <div className="card m2-card m2-growth-card">
      <div className="card-header">
        <div>
          <h3>{title}</h3>
          <p>{description}</p>
        </div>
      </div>

      {!hasData ? (
        <div className="m2-empty m2-empty-small m2-growth-empty">
          No stored data is available for this view yet.
        </div>
      ) : pointCount === 1 ? (
        <div className="m2-empty m2-empty-small m2-growth-empty">
          Only 1 synced reporting date exists in this window — historical trend plotting requires 2+ dates.
        </div>
      ) : (
        <div className="m2-growth-chart chart-wipe" key={chartKey}>{children}</div>
      )}
    </div>
  );
}

function ForecastCard({ data, loading, error, reducedMotion = false }) {
  const chartData = [
    ...(data?.history || []).map((day) => ({
      label: day.label,
      views: day.views,
    })),
    ...(data?.forecast || []).map((point) => ({
      label: point.label,
      predicted: point.predicted,
      lower: point.lower,
      upper: point.upper,
    })),
  ];

  return (
    <div className="card m2-card m2-growth-card">
      <div className="card-header">
        <div>
          <h3>Reach forecast (deterministic)</h3>
          <p>
            Linear trend fitted to stored daily views with a widening{' '}
            {data?.confidence || '80'}% confidence band. No randomness —
            repeated calls return the same forecast.
          </p>
        </div>
        {data?.available && (
          <span className="m2-status ready">{data.trend}</span>
        )}
      </div>

      <div className="m2-growth-chart">
        {loading ? (
          <div className="m2-empty m2-empty-small">Loading forecast…</div>
        ) : error ? (
          <div className="m2-error m2-empty-small">{error}</div>
        ) : data?.available ? (
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <ComposedChart data={chartData} margin={{ top: 10, right: 12, left: 4, bottom: 0 }}>
              <CartesianGrid {...CHART_GRID_PROPS} />
              <XAxis dataKey="label" axisLine={false} tickLine={false} minTickGap={28} tick={CHART_TICK_STYLE} />
              <YAxis axisLine={false} tickLine={false} tickFormatter={fmtAxis} tick={CHART_TICK_STYLE} width={48} />
              <Tooltip
                content={
                  <ChartTooltipCard
                    formatter={(value, name) => [
                      Array.isArray(value)
                        ? `${fmt(value[0])} – ${fmt(value[1])}`
                        : fmt(value),
                      name,
                    ]}
                  />
                }
              />
              <Legend wrapperStyle={{ fontSize: 11, paddingTop: 6 }} />
              <Area
                dataKey={['lower', 'upper']}
                stroke="none"
                fill="#6D28D9"
                fillOpacity={0.14}
                name="80% band"
                isAnimationActive={false}
              />
              <Area
                type="monotone"
                dataKey="views"
                stroke="#2563EB"
                strokeWidth={2.2}
                fill="#2563EB"
                fillOpacity={0.1}
                name="Stored views"
                connectNulls={false}
                dot={false}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="predicted"
                stroke="#6D28D9"
                strokeWidth={2.4}
                strokeDasharray="6 4"
                dot={false}
                name="Forecast"
                isAnimationActive={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        ) : (
          <div className="m2-empty m2-empty-small">
            N/A — {data?.note || 'not enough stored daily data yet.'}
          </div>
        )}
      </div>
    </div>
  );
}

function HashtagPerformanceCard({ data, loading, error }) {
  const performance = data?.performance || [];
  const coOccurrence = data?.co_occurrence || [];

  return (
    <div className="card m2-card m2-growth-card">
      <div className="card-header">
        <div>
          <h3><Hash size={15} /> Hashtag performance & co-occurrence</h3>
          <p>
            Top tags by average engagement across your stored posts, and the
            tag pairs that most often appear together.
          </p>
        </div>
      </div>

      {loading ? (
        <div className="m2-empty m2-empty-small">Loading hashtags…</div>
      ) : error ? (
        <div className="m2-error m2-empty-small">{error}</div>
      ) : performance.length ? (
        <>
          <div className="m2-hashtag-table-wrap">
            <table className="m2-compare-table">
              <thead>
                <tr>
                  <th>TAG</th>
                  <th>POSTS</th>
                  <th>AVG ENGAGEMENT</th>
                  <th>SAMPLES</th>
                </tr>
              </thead>
              <tbody>
                {performance.map((item) => (
                  <tr key={item.tag}>
                    <td><strong>{`#${item.tag}`}</strong></td>
                    <td>{item.content_count}</td>
                    <td>
                      {item.avg_engagement != null
                        ? `${Number(item.avg_engagement).toFixed(2)}%`
                        : 'N/A'}
                    </td>
                    <td>{item.engagement_samples}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {coOccurrence.length > 0 && (
            <div className="m2-co-occurrence">
              <span className="m2-co-occurrence-label">
                Often used together:
              </span>
              {coOccurrence.map((pair) => (
                <span className="m2-co-occurrence-chip" key={pair.tags.join('|')}>
                  {`#${pair.tags[0]} + #${pair.tags[1]}`}
                  <em>{pair.count}×</em>
                </span>
              ))}
            </div>
          )}
        </>
      ) : (
        <div className="m2-empty m2-empty-small">
          No hashtags found in stored posts yet. Add hashtags to your titles
          and sync to unlock this analysis.
        </div>
      )}
    </div>
  );
}

export function GrowthTrendsPage() {
  const [days, setDays] = useState(30);
  const [platform, setPlatform] = useState('');
  const { mode } = useAnalyticsMode();

  const query =
    `/analytics/growth?days=${days}&mode=${mode}` +
    (platform
      ? `&platform=${encodeURIComponent(platform)}`
      : '');

  const { data, loading, error, reload } = useLoad(query);
  const reducedMotion = usePrefersReducedMotion();

  const forecastQuery =
    `/analytics/forecast?days=${days}&horizon=14&mode=${mode}` +
    (platform
      ? `&platform=${encodeURIComponent(platform)}`
      : '');

  const {
    data: forecastData,
    loading: forecastLoading,
    error: forecastError,
    reload: reloadForecast,
  } = useLoad(forecastQuery);

  const hashtagQuery =
    `/analytics/hashtags?mode=${mode}` +
    (platform
      ? `&platform=${encodeURIComponent(platform)}`
      : '');

  const {
    data: hashtagData,
    loading: hashtagsLoading,
    error: hashtagsError,
    reload: reloadHashtags,
  } = useLoad(hashtagQuery);

  const refreshAll = useCallback(() => {
    reload();
    reloadForecast();
    reloadHashtags();
  }, [reload, reloadForecast, reloadHashtags]);

  const daily = data?.days || [];

  const totalViews = daily.reduce(
    (sum, day) => sum + Number(day.views ?? 0),
    0
  );

  const netFollowers = daily.reduce(
    (sum, day) =>
      sum +
      Number(day.net_followers ?? 0) +
      Number(day.net_subscribers ?? 0),
    0
  );

  const totalWatchTime = daily.reduce(
    (sum, day) => sum + Number(day.watch_time_seconds ?? 0),
    0
  );

  const hasViews = Boolean(data?.metric_availability?.views);
  const viewsPoints = daily.filter((d) => d.views !== null && d.views !== undefined).length;
  const followerPoints = daily.filter((d) => (d.net_followers !== null && d.net_followers !== undefined) || (d.net_subscribers !== null && d.net_subscribers !== undefined)).length;
  const engagementPoints = daily.filter((d) => d.engagement_rate !== null && d.engagement_rate !== undefined).length;
  const watchPoints = daily.filter((d) => d.watch_time_seconds !== null && d.watch_time_seconds !== undefined).length;

  const hasFollowerGrowth = Boolean(
    data?.metric_availability?.net_followers ||
    data?.metric_availability?.net_subscribers
  );

  const hasEngagement = Boolean(
    data?.metric_availability?.engagement_rate
  );

  const hasWatchTime = Boolean(
    data?.metric_availability?.watch_time_seconds
  );

  const hasGrowthData =
    daily.some(
      (day) =>
        day.views != null ||
        day.likes != null ||
        day.comments != null ||
        day.shares != null ||
        day.engagement_rate != null ||
        day.watch_time_seconds != null ||
        day.net_followers != null ||
        day.net_subscribers != null
    ) ||
    (hashtagData?.hashtags || []).length > 0;

  return (
    <section className="m2-page">
      <PageHeading
        eyebrow="GROWTH"
        title="Growth & trends"
        description="Track real content activity, engagement, watch time and follower growth."
        onRefresh={refreshAll}
        loading={loading}
      />

      <AnalyticsModeBanner
        hasLiveData={
          loading || forecastLoading || hashtagsLoading || error
            ? undefined
            : hasGrowthData
        }
      />

      <div className="m2-toolbar">
        <div className="segmented-control">
          {[7, 30, 90].map((value) => (
            <button
              key={value}
              className={days === value ? 'selected' : ''}
              onClick={() => setDays(value)}
            >
              {value} days
            </button>
          ))}
        </div>

        <PlatformFilter
          value={platform}
          onChange={setPlatform}
        />

        <DataSourceBadge data={data} />
      </div>

      <StateMessages
        loading={loading}
        error={error}
        data={data}
      />

      {!loading && !error && data && (
        <>
          <div className="m2-kpi-grid m2-kpi-grid-3">
            <article className="m2-kpi">
              <span>Views in period</span>
              <strong>
                {hasViews ? fmt(totalViews) : 'N/A'}
              </strong>
              <small>Recorded live daily metrics</small>
            </article>

            <article className="m2-kpi">
              <span>Net followers / subscribers</span>
              <strong>
                {hasFollowerGrowth
                  ? `${netFollowers > 0 ? '+' : ''}${fmt(netFollowers)}`
                  : 'N/A'}
              </strong>
              <small>Actual reported gains minus losses</small>
            </article>

            <article className="m2-kpi">
              <span>Watch time</span>
              <strong>
                {hasWatchTime
                  ? fmtTime(totalWatchTime)
                  : 'N/A'}
              </strong>
              <small>Provider-reported history</small>
            </article>
          </div>

          <div className="m2-trends-grid">
            <TrendChartCard
              title="Daily views"
              description="Stored daily views for the selected period."
              hasData={hasViews}
              pointCount={viewsPoints}
              chartKey={`views-${days}-${platform}`}
            >
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <AreaChart data={daily} margin={{ top: 10, right: 12, left: 4, bottom: 0 }}>
                  <CartesianGrid {...CHART_GRID_PROPS} />
                  <XAxis dataKey="label" axisLine={false} tickLine={false} minTickGap={28} tick={CHART_TICK_STYLE} />
                  <YAxis axisLine={false} tickLine={false} domain={[(dataMin) => (dataMin > 0 ? Math.max(0, Math.floor(dataMin * 0.85)) : 0), 'auto']} tickFormatter={fmtAxis} tick={CHART_TICK_STYLE} width={48} />
                  <Tooltip
                    content={
                      <ChartTooltipCard
                        formatter={(value) => [
                          fmt(value),
                          'Views',
                        ]}
                      />
                    }
                  />
                  <Area
                    type="monotone"
                    dataKey="views"
                    stroke="#6D28D9"
                    fill="#6D28D9"
                    fillOpacity={0.14}
                    strokeWidth={2.4}
                    connectNulls={false}
                    dot={viewsPoints <= 10 ? { r: 3, fill: '#6D28D9', stroke: '#fff', strokeWidth: 1.5 } : false}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </TrendChartCard>

            <TrendChartCard
              title="Follower and subscriber growth"
              description="Actual net follower and subscriber changes."
              hasData={hasFollowerGrowth}
              pointCount={followerPoints}
              chartKey={`followers-${days}-${platform}`}
            >
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <AreaChart data={daily} margin={{ top: 10, right: 12, left: 4, bottom: 0 }}>
                  <CartesianGrid {...CHART_GRID_PROPS} />
                  <XAxis dataKey="label" axisLine={false} tickLine={false} minTickGap={28} tick={CHART_TICK_STYLE} />
                  <YAxis axisLine={false} tickLine={false} tickFormatter={fmtAxis} tick={CHART_TICK_STYLE} width={48} />
                  <Tooltip
                    content={
                      <ChartTooltipCard
                        formatter={(value, name) => [
                          fmt(value),
                          name === 'net_followers'
                            ? 'Followers'
                            : 'Subscribers',
                        ]}
                      />
                    }
                  />
                  <Area
                    type="monotone"
                    dataKey="net_followers"
                    stroke="#0F766E"
                    fill="#0F766E"
                    fillOpacity={0.12}
                    strokeWidth={2.2}
                    connectNulls={false}
                    dot={followerPoints <= 10 ? { r: 3 } : false}
                    isAnimationActive={false}
                  />
                  <Area
                    type="monotone"
                    dataKey="net_subscribers"
                    stroke="#2563EB"
                    fill="transparent"
                    strokeWidth={2.2}
                    connectNulls={false}
                    dot={followerPoints <= 10 ? { r: 3 } : false}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </TrendChartCard>

            <TrendChartCard
              title="Engagement trend"
              description="Weighted engagement rates from actual metrics."
              hasData={hasEngagement}
              pointCount={engagementPoints}
              chartKey={`engagement-${days}-${platform}`}
            >
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <AreaChart data={daily} margin={{ top: 10, right: 12, left: 4, bottom: 0 }}>
                  <CartesianGrid {...CHART_GRID_PROPS} />
                  <XAxis dataKey="label" axisLine={false} tickLine={false} minTickGap={28} tick={CHART_TICK_STYLE} />
                  <YAxis
                    axisLine={false}
                    tickLine={false}
                    tick={CHART_TICK_STYLE}
                    domain={[(dataMin) => (dataMin > 0 ? Math.max(0, Number((dataMin * 0.88).toFixed(1))) : 0), 'auto']}
                    width={48}
                    tickFormatter={(value) => `${Number(value).toFixed(1)}%`}
                  />
                  <Tooltip
                    content={
                      <ChartTooltipCard
                        formatter={(value) => [
                          `${Number(value || 0).toFixed(2)}%`,
                          'Engagement rate',
                        ]}
                      />
                    }
                  />
                  <Area
                    type="monotone"
                    dataKey="engagement_rate"
                    stroke="#B45309"
                    fill="#B45309"
                    fillOpacity={0.14}
                    strokeWidth={2.2}
                    connectNulls={false}
                    dot={engagementPoints <= 10 ? { r: 3, fill: '#B45309', stroke: '#fff', strokeWidth: 1.5 } : false}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </TrendChartCard>

            <TrendChartCard
              title="Watch time"
              description="Daily watch time reported by connected providers."
              hasData={hasWatchTime}
              pointCount={watchPoints}
              chartKey={`watch-${days}-${platform}`}
            >
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <AreaChart data={daily} margin={{ top: 10, right: 12, left: 4, bottom: 0 }}>
                  <CartesianGrid {...CHART_GRID_PROPS} />
                  <XAxis dataKey="label" axisLine={false} tickLine={false} minTickGap={28} tick={CHART_TICK_STYLE} />
                  <YAxis axisLine={false} tickLine={false} domain={[(dataMin) => (dataMin > 0 ? Math.max(0, Math.floor(dataMin * 0.85)) : 0), 'auto']} tickFormatter={fmtAxisTime} tick={CHART_TICK_STYLE} width={48} />
                  <Tooltip
                    content={
                      <ChartTooltipCard
                        formatter={(value) => [
                          fmtTime(value),
                          'Watch time',
                        ]}
                      />
                    }
                  />
                  <Area
                    type="monotone"
                    dataKey="watch_time_seconds"
                    stroke="#6D28D9"
                    fill="#6D28D9"
                    fillOpacity={0.12}
                    strokeWidth={2.2}
                    connectNulls={false}
                    dot={watchPoints <= 10 ? { r: 3 } : false}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </TrendChartCard>
          </div>

          <ForecastCard
            data={forecastData}
            loading={forecastLoading}
            error={forecastError}
            reducedMotion={reducedMotion}
          />

          <HashtagPerformanceCard
            data={hashtagData}
            loading={hashtagsLoading}
            error={hashtagsError}
          />

          <div className="m2-insight-grid">
            {(data.insights || []).map((item) => (
              <article className="m2-kpi" key={item.kind}>
                <span>
                  {item.kind === 'top_day'
                    ? 'Top performing day'
                    : 'Views change'}
                </span>

                <strong>
                  {item.kind === 'top_day'
                    ? fmt(item.value)
                    : `${item.value_percent > 0 ? '+' : ''}${item.value_percent}%`}
                </strong>

                <small>{item.label}</small>
              </article>
            ))}

            {!data.insights?.length && (
              <div className="card m2-empty">
                Trend insights will appear after live metrics
                have been synchronized.
              </div>
            )}
          </div>

          <div className="m2-data-note">
            Trends are calculated from stored observations.
            A first snapshot is a baseline, not historical growth.
          </div>
        </>
      )}

      {/* YouTube public historical growth */}
      <YouTubePublicGrowth days={days} />
    </section>
  );
}
