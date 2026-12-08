import React, { useMemo, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { apiRequest } from "../api";
import {
  UNAVAILABLE, formatDate, formatDateTime, formatNumber, formatPercent, useYouTube,
} from "./useYouTube";
import "./youtube.css";

const PURPLE = "#773bff";
const BLUE = "#1397ec";
const PINK = "#fb3f7e";

/* ------------------------------------------------------------------ */
/* Small shared pieces                                                 */
/* ------------------------------------------------------------------ */

function Spinner({ label = "Loading…" }) {
  return (
    <div className="yt-loading" role="status" aria-live="polite">
      <span className="yt-spinner" aria-hidden="true" /> {label}
    </div>
  );
}

function ErrorBox({ message, onRetry, onDismiss }) {
  if (!message) return null;
  return (
    <div className="yt-error" role="alert">
      <span>{message}</span>
      <span className="yt-error-actions">
        {onRetry && <button type="button" onClick={onRetry}>Retry</button>}
        {onDismiss && <button type="button" onClick={onDismiss} aria-label="Dismiss">✕</button>}
      </span>
    </div>
  );
}

function EmptyNote({ children }) {
  return <div className="yt-empty-note">{children}</div>;
}

function Panel({ title, subtitle, right, children, className = "" }) {
  return (
    <article className={`ci-panel yt-panel ${className}`}>
      <div className="ci-panel-heading">
        <div>
          <h3>{title}</h3>
          {subtitle && <p>{subtitle}</p>}
        </div>
        {right}
      </div>
      {children}
    </article>
  );
}

function StatCard({ icon, color, title, value, note }) {
  const unavailable = value === UNAVAILABLE;
  return (
    <article className="ci-metric yt-metric">
      <div className={`ci-metric-icon ${color}`}>{icon}</div>
      <div className="ci-metric-info">
        <p>{title}</p>
        <h2 className={unavailable ? "yt-unavailable" : ""}>{value}</h2>
        {note && <small className="yt-metric-note">{note}</small>}
      </div>
    </article>
  );
}

/* ------------------------------------------------------------------ */
/* Connect form (name / @handle / URL / channel ID)                    */
/* ------------------------------------------------------------------ */

const INPUT_MODES = [
  { key: "name", label: "Channel name", placeholder: "e.g. MrBeast", hint: "If several channels match you can pick the right one." },
  { key: "handle", label: "@Handle", placeholder: "@MrBeast", hint: "Your channel's @handle." },
  { key: "url", label: "Channel URL", placeholder: "https://www.youtube.com/@MrBeast", hint: "Supports /@handle, /channel/ID and /user/NAME links." },
  { key: "id", label: "Channel ID", placeholder: "UCX6OQ3DkcsbYNE6H8uQQuVA", hint: "A 24-character ID starting with UC." },
];

function ConnectForm({ connect, busy, actionError, setActionError }) {
  const [mode, setMode] = useState("handle");
  const [value, setValue] = useState("");
  const [candidates, setCandidates] = useState(null);
  const current = INPUT_MODES.find((m) => m.key === mode);
  const connecting = busy === "connect";

  async function submit(event) {
    event.preventDefault();
    let query = value.trim();
    if (!query) return;
    if (mode === "handle" && !query.startsWith("@")) query = `@${query}`;
    setCandidates(null);
    const result = await connect({ query });
    if (result.candidates) setCandidates(result.candidates);
  }

  async function choose(channelId) {
    const result = await connect({ channel_id: channelId });
    if (result.connected) setCandidates(null);
  }

  return (
    <Panel
      title="Connect your YouTube channel"
      subtitle="Use your public channel. No YouTube password or sign-in is needed for public statistics."
      className="yt-connect"
    >
      <div className="yt-mode-tabs" role="tablist" aria-label="How to find your channel">
        {INPUT_MODES.map((m) => (
          <button
            key={m.key} type="button" role="tab" aria-selected={mode === m.key}
            className={mode === m.key ? "active" : ""}
            onClick={() => { setMode(m.key); setValue(""); setCandidates(null); setActionError(""); }}
          >
            {m.label}
          </button>
        ))}
      </div>

      <form onSubmit={submit} className="yt-connect-form">
        <input
          value={value} onChange={(e) => setValue(e.target.value)}
          placeholder={current.placeholder} aria-label={current.label}
          disabled={connecting} autoComplete="off" spellCheck="false"
        />
        <button type="submit" className="yt-btn primary" disabled={connecting || !value.trim()}>
          {connecting ? "Connecting…" : "Connect channel"}
        </button>
      </form>
      <small className="yt-hint">{current.hint}</small>

      <ErrorBox message={actionError} onDismiss={() => setActionError("")} />

      {connecting && <Spinner label="Looking up your channel on YouTube…" />}

      {candidates && (
        <div className="yt-candidates">
          <strong>Several channels match. Pick yours:</strong>
          {candidates.map((c) => (
            <button key={c.channel_id} type="button" className="yt-candidate" onClick={() => choose(c.channel_id)} disabled={connecting}>
              {c.thumbnail_url ? <img src={c.thumbnail_url} alt="" /> : <span className="yt-avatar-fallback">▶</span>}
              <span>
                <b>{c.title}</b>
                <small>
                  {c.custom_url || c.channel_id} · {c.subscribers_hidden ? "Subscribers hidden" : `${formatNumber(c.subscriber_count)} subscribers`}
                </small>
              </span>
            </button>
          ))}
        </div>
      )}
    </Panel>
  );
}

/* ------------------------------------------------------------------ */
/* Connected channel header (refresh + confirmed disconnect)           */
/* ------------------------------------------------------------------ */

function ChannelHeader({ channel, busy, refresh, disconnect }) {
  const [confirming, setConfirming] = useState(false);
  return (
    <section className="ci-panel yt-channel-header">
      {channel.thumbnail_url
        ? <img className="yt-channel-thumb" src={channel.thumbnail_url} alt="" />
        : <span className="yt-channel-thumb yt-avatar-fallback">▶</span>}
      <div className="yt-channel-meta">
        <h3>{channel.title}</h3>
        <small>
          {channel.custom_url && <>{channel.custom_url} · </>}
          <span title="YouTube channel ID">{channel.channel_id}</span>
        </small>
        <small>
          Last refreshed: {channel.last_refreshed_at ? formatDateTime(channel.last_refreshed_at) : "never"}
        </small>
      </div>
      <div className="yt-channel-actions">
        <button type="button" className="yt-btn" onClick={refresh} disabled={!!busy}>
          {busy === "refresh" ? "Refreshing…" : "↻ Refresh analytics"}
        </button>
        {!confirming ? (
          <button type="button" className="yt-btn danger-outline" onClick={() => setConfirming(true)} disabled={!!busy}>
            Disconnect
          </button>
        ) : (
          <span className="yt-confirm" role="alertdialog" aria-label="Confirm disconnect">
            <span>Remove this channel and its stored analytics?</span>
            <button type="button" className="yt-btn danger" disabled={!!busy}
              onClick={async () => { await disconnect(); setConfirming(false); }}>
              {busy === "disconnect" ? "Removing…" : "Yes, disconnect"}
            </button>
            <button type="button" className="yt-btn" onClick={() => setConfirming(false)} disabled={!!busy}>Cancel</button>
          </span>
        )}
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Metric cards                                                        */
/* ------------------------------------------------------------------ */

function MetricCards({ channel, analytics }) {
  const totals = analytics?.video_totals;
  const n = totals?.videos_counted ?? 0;
  const likesNote = totals?.likes === null || totals?.likes === undefined
    ? "No like counts available in retrieved videos"
    : `Sum over latest ${n} videos (${totals.likes_videos_with_data} with likes shown)`;
  const commentsNote = totals?.comments === null || totals?.comments === undefined
    ? "No comment counts available in retrieved videos"
    : `Sum over latest ${n} videos (${totals.comments_videos_with_data} with comments on)`;
  return (
    <section className="yt-metrics-grid">
      <StatCard icon="▶" color="purple" title="Published videos" value={formatNumber(channel.video_count, { compact: false })} note="Channel total (public)" />
      <StatCard icon="◉" color="blue" title="Total channel views" value={formatNumber(channel.view_count)} note="All-time, from YouTube" />
      <StatCard icon="♙" color="pink" title="Subscribers"
        value={channel.subscribers_hidden ? UNAVAILABLE : formatNumber(channel.subscriber_count)}
        note={channel.subscribers_hidden ? "Hidden by the channel owner" : "Public count (rounded by YouTube)"} />
      <StatCard icon="♡" color="green" title="Likes (latest videos)" value={formatNumber(totals?.likes)} note={likesNote} />
      <StatCard icon="✎" color="blue" title="Comments (latest videos)" value={formatNumber(totals?.comments)} note={commentsNote} />
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Charts                                                              */
/* ------------------------------------------------------------------ */

function shortTitle(t, n = 28) {
  return t.length > n ? `${t.slice(0, n - 1)}…` : t;
}

function ChartTooltip({ active, payload, valueLabel, format }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  return (
    <div className="yt-tooltip">
      <b>{row.title}</b>
      <span>{formatDate(row.published_at)}</span>
      <span>{valueLabel}: {format(payload[0].value)}</span>
    </div>
  );
}

function ViewsChart({ videos }) {
  const data = useMemo(
    () => [...videos].filter((v) => v.view_count !== null)
      .sort((a, b) => new Date(a.published_at) - new Date(b.published_at)),
    [videos],
  );
  if (!data.length) return <EmptyNote>No videos with view counts were retrieved.</EmptyNote>;
  return (
    <div className="yt-chart">
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e8eefc" />
          <XAxis dataKey="published_at" tickFormatter={(d) => formatDate(d, { month: "short", day: "numeric" })} tick={{ fontSize: 11 }} minTickGap={24} />
          <YAxis tickFormatter={(v) => formatNumber(v)} tick={{ fontSize: 11 }} width={48} />
          <Tooltip content={<ChartTooltip valueLabel="Views" format={(v) => formatNumber(v, { compact: false })} />} cursor={{ fill: "#f0eaff" }} />
          <Bar dataKey="view_count" fill={PURPLE} radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function EngagementChart({ videos }) {
  const data = useMemo(
    () => videos.filter((v) => v.engagement_rate !== null)
      .sort((a, b) => new Date(a.published_at) - new Date(b.published_at)),
    [videos],
  );
  if (!data.length) {
    return <EmptyNote>Engagement can't be calculated yet: it needs views, likes and comments to all be available for a video.</EmptyNote>;
  }
  return (
    <div className="yt-chart">
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e8eefc" />
          <XAxis dataKey="published_at" tickFormatter={(d) => formatDate(d, { month: "short", day: "numeric" })} tick={{ fontSize: 11 }} minTickGap={24} />
          <YAxis tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11 }} width={44} />
          <Tooltip content={<ChartTooltip valueLabel="Engagement" format={formatPercent} />} />
          <Line type="monotone" dataKey="engagement_rate" stroke={PINK} strokeWidth={2.5} dot={{ r: 3 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function GrowthChart({ analytics }) {
  const growth = analytics?.growth;
  const snaps = (analytics?.snapshots || []).filter((s) => s.subscriber_count !== null);
  const hasAuthorized = snaps.some((s) => s.subscribers_gained !== null || s.subscribers_lost !== null);
  if (!snaps.length) {
    return (
      <EmptyNote>
        <b>No historical subscriber data yet.</b> CreatorIQ begins collecting daily snapshots
        automatically from today — no manual snapshots needed. Growth charts appear after at least
        two days of collected data.
      </EmptyNote>
    );
  }
  if (!growth?.sufficient_data) {
    return (
      <EmptyNote>
        <b>Tracking started {growth?.tracking_started ? formatDate(growth.tracking_started) : "today"}.</b>{" "}
        CreatorIQ is collecting daily snapshots automatically. Growth appears after at least two
        days of data.
      </EmptyNote>
    );
  }
  if (snaps.length < 2) {
    return <EmptyNote>Subscriber counts are hidden or were unavailable in the stored snapshots, so no subscriber trend can be drawn.</EmptyNote>;
  }
  return (
    <div className="yt-chart">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "6px", fontSize: "11px", color: "#7185b5" }}>
        <span>Subscriber growth over time</span>
        <span className="yt-badge" style={{ background: hasAuthorized ? "#e6faf5" : "#f0eaff", color: hasAuthorized ? "#0d9472" : "#6d2ff5", padding: "2px 8px", borderRadius: "10px", fontWeight: 600 }}>
          {hasAuthorized ? "● Authorized analytics (exact)" : "● Public data (rounded by YouTube)"}
        </span>
      </div>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={snaps} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e8eefc" />
          <XAxis dataKey="date" tickFormatter={(d) => formatDate(d, { month: "short", day: "numeric" })} tick={{ fontSize: 11 }} />
          <YAxis domain={["auto", "auto"]} tickFormatter={(v) => formatNumber(v)} tick={{ fontSize: 11 }} width={52} />
          <Tooltip
            content={({ active, payload, label }) => {
              if (!active || !payload?.length) return null;
              const row = payload[0].payload;
              return (
                <div className="yt-tooltip">
                  <b>{formatDate(row.date)}</b>
                  <span>Subscribers: {formatNumber(row.subscriber_count, { compact: false })}</span>
                  {row.subscribers_gained !== null && row.subscribers_gained !== undefined && (
                    <span>Gained: <b style={{ color: "#0d9472" }}>{row.subscribers_gained > 0 ? "+" : ""}{formatNumber(row.subscribers_gained, { compact: false })}</b></span>
                  )}
                  {row.subscribers_lost !== null && row.subscribers_lost !== undefined && (
                    <span>Lost: <b style={{ color: "#fb3f7e" }}>{formatNumber(row.subscribers_lost, { compact: false })}</b></span>
                  )}
                  {!hasAuthorized && <span style={{ fontSize: "10px", color: "#7185b5" }}>Public count (rounded by YouTube)</span>}
                </div>
              );
            }}
          />
          <Line type="monotone" dataKey="subscriber_count" stroke={BLUE} strokeWidth={2.5} dot={{ r: 3 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Top-performing lists                                                */
/* ------------------------------------------------------------------ */

function VideoThumb({ video, size = 44 }) {
  return video.thumbnail_url
    ? <img className="yt-thumb" src={video.thumbnail_url} alt="" width={size * 1.78} height={size} loading="lazy" />
    : <span className="yt-thumb yt-thumb-empty" style={{ width: size * 1.78, height: size }}>▶</span>;
}

function TopList({ title, subtitle, videos, valueOf, empty }) {
  return (
    <Panel title={title} subtitle={subtitle}>
      {videos.length === 0 ? <EmptyNote>{empty}</EmptyNote> : (
        <ol className="yt-top-list">
          {videos.map((v, i) => (
            <li key={v.video_id}>
              <span className="yt-rank">{i + 1}</span>
              <VideoThumb video={v} />
              <span className="yt-top-title">
                <a href={v.url} target="_blank" rel="noreferrer">{v.title}</a>
                <small>{formatDate(v.published_at)}</small>
              </span>
              <strong>{valueOf(v)}</strong>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}

function TopPerformers({ videos }) {
  const byViews = useMemo(
    () => videos.filter((v) => v.view_count !== null).sort((a, b) => b.view_count - a.view_count).slice(0, 5),
    [videos],
  );
  const byEngagement = useMemo(
    () => videos.filter((v) => v.engagement_rate !== null).sort((a, b) => b.engagement_rate - a.engagement_rate).slice(0, 5),
    [videos],
  );
  return (
    <section className="yt-two-col">
      <TopList title="Top videos by views" subtitle="Among the retrieved latest videos" videos={byViews}
        valueOf={(v) => formatNumber(v.view_count)} empty="No videos retrieved yet." />
      <TopList title="Top videos by engagement" subtitle="(likes + comments) ÷ views, where all are available" videos={byEngagement}
        valueOf={(v) => formatPercent(v.engagement_rate)} empty="No video has views, likes and comments all available, so engagement can't be ranked." />
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Videos table (search, sort, pagination, selection) + comparison     */
/* ------------------------------------------------------------------ */

const COLUMNS = [
  { key: "published_at", label: "Published", numeric: false },
  { key: "view_count", label: "Views", numeric: true },
  { key: "like_count", label: "Likes", numeric: true },
  { key: "comment_count", label: "Comments", numeric: true },
  { key: "engagement_rate", label: "Engagement", numeric: true },
];
const PAGE_SIZE = 10;
const MAX_COMPARE = 4;

function VideosTable({ videos, selected, toggle }) {
  const [query, setQuery] = useState("");
  const [sortKey, setSortKey] = useState("published_at");
  const [dir, setDir] = useState("desc");
  const [page, setPage] = useState(1);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = q ? videos.filter((v) => v.title.toLowerCase().includes(q)) : videos;
    const present = filtered.filter((v) => v[sortKey] !== null && v[sortKey] !== undefined);
    const missing = filtered.filter((v) => v[sortKey] === null || v[sortKey] === undefined);
    const val = (v) => (sortKey === "published_at" ? new Date(v[sortKey]).getTime() : v[sortKey]);
    present.sort((a, b) => (dir === "asc" ? val(a) - val(b) : val(b) - val(a)));
    return [...present, ...missing]; // unavailable values always sort last
  }, [videos, query, sortKey, dir]);

  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const visible = rows.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);

  function sortBy(key) {
    if (key === sortKey) setDir((d) => (d === "asc" ? "desc" : "asc"));
    else { setSortKey(key); setDir("desc"); }
    setPage(1);
  }
  const arrow = (key) => (key === sortKey ? (dir === "asc" ? " ▲" : " ▼") : "");

  return (
    <Panel
      title="Video performance"
      subtitle={`${videos.length} retrieved video${videos.length === 1 ? "" : "s"} · tick up to ${MAX_COMPARE} to compare`}
      right={
        <input className="yt-search" type="search" placeholder="Search titles…" value={query}
          onChange={(e) => { setQuery(e.target.value); setPage(1); }} aria-label="Search videos" />
      }
    >
      {videos.length === 0 ? (
        <EmptyNote>No public videos were retrieved for this channel yet.</EmptyNote>
      ) : (
        <>
          <div className="yt-table-wrap">
            <table className="yt-table">
              <thead>
                <tr>
                  <th aria-label="Select to compare" />
                  <th>Video</th>
                  {COLUMNS.map((c) => (
                    <th key={c.key} className={c.numeric ? "num" : ""}>
                      <button type="button" onClick={() => sortBy(c.key)}>{c.label}{arrow(c.key)}</button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {visible.map((v) => {
                  const isSel = selected.includes(v.video_id);
                  return (
                    <tr key={v.video_id} className={isSel ? "selected" : ""}>
                      <td>
                        <input type="checkbox" checked={isSel}
                          disabled={!isSel && selected.length >= MAX_COMPARE}
                          onChange={() => toggle(v.video_id)} aria-label={`Compare ${v.title}`} />
                      </td>
                      <td>
                        <div className="yt-video-cell">
                          <VideoThumb video={v} size={38} />
                          <a href={v.url} target="_blank" rel="noreferrer">{v.title}</a>
                        </div>
                      </td>
                      <td>{formatDate(v.published_at)}</td>
                      <td className="num">{formatNumber(v.view_count, { compact: false })}</td>
                      <td className="num">{formatNumber(v.like_count, { compact: false })}</td>
                      <td className="num">{formatNumber(v.comment_count, { compact: false })}</td>
                      <td className="num">{formatPercent(v.engagement_rate)}</td>
                    </tr>
                  );
                })}
                {visible.length === 0 && (
                  <tr><td colSpan={7}><EmptyNote>No videos match “{query}”.</EmptyNote></td></tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="yt-pager">
            <small>Page {current} of {pages}</small>
            <span>
              <button type="button" className="yt-btn" disabled={current <= 1} onClick={() => setPage(current - 1)}>← Prev</button>
              <button type="button" className="yt-btn" disabled={current >= pages} onClick={() => setPage(current + 1)}>Next →</button>
            </span>
          </div>
          <small className="yt-footnote">
            Engagement rate = (likes + comments) ÷ views × 100. Shown only when views, likes and comments are
            all available. “Unavailable” means YouTube did not return the value (hidden likes or disabled comments).
          </small>
        </>
      )}
    </Panel>
  );
}

function Comparison({ videos, selected, clear }) {
  const chosen = selected.map((id) => videos.find((v) => v.video_id === id)).filter(Boolean);
  if (chosen.length < 2) {
    return (
      <Panel title="Video comparison" subtitle="Select at least two videos in the table to compare them">
        <EmptyNote>Tick two to {MAX_COMPARE} videos in the table above.</EmptyNote>
      </Panel>
    );
  }
  const metrics = [
    ["Views", "view_count", (v) => formatNumber(v, { compact: false })],
    ["Likes", "like_count", (v) => formatNumber(v, { compact: false })],
    ["Comments", "comment_count", (v) => formatNumber(v, { compact: false })],
    ["Engagement", "engagement_rate", formatPercent],
  ];
  return (
    <Panel title="Video comparison" subtitle="Bars are relative to the highest value in each row"
      right={<button type="button" className="yt-btn" onClick={clear}>Clear selection</button>}>
      <div className="yt-table-wrap">
        <table className="yt-table yt-compare">
          <thead>
            <tr>
              <th />
              {chosen.map((v) => (
                <th key={v.video_id}>
                  <div className="yt-compare-head"><VideoThumb video={v} size={36} /><span>{shortTitle(v.title, 40)}</span></div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {metrics.map(([label, key, fmt]) => {
              const max = Math.max(0, ...chosen.map((v) => v[key] ?? 0));
              return (
                <tr key={key}>
                  <th scope="row">{label}</th>
                  {chosen.map((v) => (
                    <td key={v.video_id}>
                      <div className="yt-compare-cell">
                        <b className={v[key] === null ? "yt-unavailable" : ""}>{fmt(v[key])}</b>
                        {v[key] !== null && max > 0 && (
                          <i style={{ width: `${(v[key] / max) * 100}%` }} />
                        )}
                      </div>
                    </td>
                  ))}
                </tr>
              );
            })}
            <tr>
              <th scope="row">Published</th>
              {chosen.map((v) => <td key={v.video_id}>{formatDate(v.published_at)}</td>)}
            </tr>
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

/* ------------------------------------------------------------------ */
/* Audience                                                            */
/* ------------------------------------------------------------------ */

function DemographicsSection({ demographics, onRefresh }) {
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState("");
  const [showConfigModal, setShowConfigModal] = useState(false);
  const [manualToken, setManualToken] = useState("");
  const [savingToken, setSavingToken] = useState(false);

  const handleStartOAuth = async () => {
    setAuthBusy(true);
    setAuthError("");
    try {
      const res = await apiRequest("/social/youtube/oauth/url");
      if (res?.url) {
        window.location.href = res.url;
      }
    } catch (err) {
      setAuthError(err.message || "Failed to initiate OAuth authorization.");
      setShowConfigModal(true);
    } finally {
      setAuthBusy(false);
    }
  };

  const handleRevokeOAuth = async () => {
    if (!window.confirm("Disconnect YouTube Analytics authorization?")) return;
    try {
      await apiRequest("/social/youtube/oauth/revoke", { method: "POST" });
      if (onRefresh) onRefresh();
    } catch (err) {
      alert("Failed to disconnect: " + err.message);
    }
  };

  const handleSaveManualToken = async (e) => {
    e.preventDefault();
    if (!manualToken.trim()) return;
    setSavingToken(true);
    try {
      await apiRequest("/social/youtube/oauth/authorize-token", {
        method: "POST",
        body: JSON.stringify({ access_token: manualToken.trim() }),
      });
      setShowConfigModal(false);
      setManualToken("");
      if (onRefresh) onRefresh();
    } catch (err) {
      alert("Failed to save token: " + err.message);
    } finally {
      setSavingToken(false);
    }
  };

  const publicInsights = demographics?.public_audience_insights;
  const isAuthorized = demographics?.status === "available";

  if (!publicInsights && !isAuthorized) {
    if (demographics?.status === "not_channel_owner") {
      return (
        <div className="yt-error" style={{ margin: "14px 0" }}>
          <span><b>Channel Owner Required:</b> {demographics.message}</span>
          <div className="yt-error-actions">
            <button type="button" onClick={handleStartOAuth}>Try Again</button>
          </div>
        </div>
      );
    }
    return (
      <EmptyNote>
        No audience insights available yet. Connect a public YouTube channel or refresh channel data.
      </EmptyNote>
    );
  }

  const ageData = demographics?.age_groups || [];
  const genderData = demographics?.genders || [];
  const countryData = demographics?.countries || [];
  const GENDER_COLORS = ["#1397ec", "#fb3f7e", "#773bff"];

  const channelCountry = publicInsights?.channel_country;
  const contentLang = publicInsights?.content_language;
  const categories = publicInsights?.category_distribution || [];
  const topTopics = publicInsights?.popular_topics || [];
  const interestTags = publicInsights?.audience_interest_tags || [];
  const engagement = publicInsights?.engagement_indicators;
  const topCat = categories[0];

  return (
    <div className="yt-demographics-container">
      {/* Header status bar */}
      <div className="yt-demographics-header">
        {isAuthorized ? (
          <span className="yt-badge-success">● Authorized via YouTube Analytics</span>
        ) : (
          <span className="yt-badge-info">● Verified Public Channel Intelligence</span>
        )}

        {isAuthorized && demographics?.time_range && (
          <small style={{ color: "#7185b5" }}>
            Last 90 days ({formatDate(demographics.time_range.from)} – {formatDate(demographics.time_range.to)})
          </small>
        )}

        {!isAuthorized && engagement?.total_videos_analyzed && (
          <small style={{ color: "#7185b5" }}>
            Analyzed across {engagement.total_videos_analyzed} recent video uploads
          </small>
        )}

        <div style={{ marginLeft: "auto", display: "flex", gap: "8px", alignItems: "center" }}>
          {isAuthorized ? (
            <button
              type="button"
              className="yt-btn danger-outline"
              style={{ padding: "4px 10px", fontSize: "12px" }}
              onClick={handleRevokeOAuth}
            >
              Disconnect Analytics
            </button>
          ) : (
            <button
              type="button"
              className="yt-btn"
              style={{ padding: "4px 10px", fontSize: "12px" }}
              onClick={() => setShowConfigModal(true)}
              title="Channel owner? Connect OAuth for private demographics"
            >
              ⚙ Channel Owner OAuth
            </button>
          )}
        </div>
      </div>

      {/* 4 Summary Insight Cards */}
      {publicInsights && (
        <div className="yt-insights-grid">
          <div className="yt-insight-card">
            <span className="label">Channel Origin / Market</span>
            <div className="val">
              {channelCountry?.name || channelCountry?.code || "Not Publicly Listed"}
            </div>
            <span className="sub">
              {channelCountry?.code ? `ISO Country: ${channelCountry.code} (Verified)` : "No country tag set on channel"}
            </span>
          </div>

          <div className="yt-insight-card">
            <span className="label">Primary Content Language</span>
            <div className="val">
              {contentLang?.primary_language || "Untagged by Creator"}
            </div>
            <span className="sub">
              {contentLang?.coverage_percent ? `${contentLang.coverage_percent}% upload coverage` : "From video metadata"}
            </span>
          </div>

          <div className="yt-insight-card">
            <span className="label">Audience Interaction Level</span>
            <div className="val" style={{ color: "#773bff" }}>
              {engagement?.interaction_level || "Standard Interaction"}
            </div>
            <span className="sub">
              {engagement?.likes_per_1k_views != null
                ? `${engagement.likes_per_1k_views} likes / 1K views`
                : "Likes / comments enabled"}
            </span>
          </div>

          <div className="yt-insight-card">
            <span className="label">Dominant Content Category</span>
            <div className="val">
              {topCat ? topCat.category_name : "General Content"}
            </div>
            <span className="sub">
              {topCat ? `${topCat.percentage}% of recent uploads` : "Based on video category IDs"}
            </span>
          </div>
        </div>
      )}

      {/* Two Column: Category Breakdown & Topics / Audience Interests */}
      {publicInsights && (
        <div className="yt-two-col" style={{ marginTop: "14px" }}>
          {/* Left Column: Category Breakdown */}
          <div className="yt-card-subpanel">
            <h4 style={{ margin: "0 0 4px" }}>Content Category Distribution</h4>
            <small style={{ color: "#7185b5", display: "block", marginBottom: "14px" }}>
              Categorization of published content across recent uploads
            </small>

            {categories.length > 0 ? (
              <div>
                {categories.map((cat) => (
                  <div key={cat.category_id} className="yt-cat-bar">
                    <span style={{ minWidth: "140px", fontWeight: 600, color: "#10194f" }}>
                      {cat.category_name}
                    </span>
                    <div className="yt-cat-progress">
                      <div className="yt-cat-fill" style={{ width: `${Math.min(100, Math.max(8, cat.percentage))}%` }} />
                    </div>
                    <span style={{ minWidth: "80px", textAlign: "right", fontSize: "12px", color: "#667eb3" }}>
                      <b>{cat.percentage}%</b> ({cat.count} vid{cat.count === 1 ? "" : "s"})
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <EmptyNote>No category data returned by YouTube Data API.</EmptyNote>
            )}
          </div>

          {/* Right Column: Topics & Audience Interest Indicators */}
          <div className="yt-card-subpanel">
            <h4 style={{ margin: "0 0 4px" }}>Popular Content Topics & Interests</h4>
            <small style={{ color: "#7185b5", display: "block", marginBottom: "12px" }}>
              Audience interest indicators and topics extracted from verified metadata
            </small>

            {topTopics.length > 0 ? (
              <div style={{ marginBottom: "14px" }}>
                <span style={{ fontSize: "11px", fontWeight: 700, color: "#7185b5", textTransform: "uppercase" }}>
                  Top Themes
                </span>
                <div className="yt-tag-cloud">
                  {topTopics.map((t) => (
                    <span key={t.topic} className="yt-tag-pill">
                      <strong>{t.topic}</strong>
                      <small>{t.percentage}%</small>
                    </span>
                  ))}
                </div>
              </div>
            ) : null}

            {interestTags.length > 0 ? (
              <div>
                <span style={{ fontSize: "11px", fontWeight: 700, color: "#7185b5", textTransform: "uppercase" }}>
                  Creator & Audience Keyword Tags
                </span>
                <div className="yt-tag-cloud">
                  {interestTags.map((tag) => (
                    <span key={tag.tag} className="yt-tag-pill" style={{ background: "#fff", borderColor: "#cfd9f5" }}>
                      {tag.tag} <small>({tag.count})</small>
                    </span>
                  ))}
                </div>
              </div>
            ) : (
              !topTopics.length && <EmptyNote>No topic or keyword metadata returned.</EmptyNote>
            )}
          </div>
        </div>
      )}

      {/* Engagement & Audience Interaction Indicators Subpanel */}
      {engagement && (
        <div className="yt-card-subpanel" style={{ marginTop: "14px" }}>
          <h4 style={{ margin: "0 0 4px" }}>Audience Engagement Indicators</h4>
          <small style={{ color: "#7185b5", display: "block", marginBottom: "12px" }}>
            Interaction density and viewership response across analyzed uploads
          </small>

          <div className="yt-stat-pill-row">
            <div className="yt-stat-pill">
              <span className="num">{engagement.likes_per_1k_views != null ? engagement.likes_per_1k_views : "—"}</span>
              <span className="desc">Likes per 1,000 Views</span>
            </div>
            <div className="yt-stat-pill">
              <span className="num">{engagement.comments_per_1k_views != null ? engagement.comments_per_1k_views : "—"}</span>
              <span className="desc">Comments per 1,000 Views</span>
            </div>
            <div className="yt-stat-pill">
              <span className="num">{formatPercent(engagement.overall_engagement_rate)}</span>
              <span className="desc">Overall Video Engagement Rate</span>
            </div>
          </div>
        </div>
      )}

      {/* Age & Gender Demographics Section */}
      {isAuthorized ? (
        <div style={{ marginTop: "16px" }}>
          <div className="yt-two-col">
            {/* Age Distribution */}
            <div className="yt-card-subpanel">
              <h4 style={{ margin: "0 0 4px" }}>Viewer Age Distribution</h4>
              <small style={{ color: "#7185b5", display: "block", marginBottom: "12px" }}>
                Share of total views by age bracket (from YouTube Analytics API)
              </small>
              {ageData.length > 0 ? (
                <div className="yt-chart">
                  <ResponsiveContainer width="100%" height={220}>
                    <BarChart data={ageData} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e8eefc" />
                      <XAxis dataKey="age_group" tick={{ fontSize: 11 }} />
                      <YAxis tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v) => [`${v}%`, "Viewers"]} />
                      <Bar dataKey="percentage" fill="#773bff" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyNote>No age breakdown available for this timeframe.</EmptyNote>
              )}
            </div>

            {/* Gender Distribution */}
            <div className="yt-card-subpanel">
              <h4 style={{ margin: "0 0 4px" }}>Viewer Gender Distribution</h4>
              <small style={{ color: "#7185b5", display: "block", marginBottom: "12px" }}>
                Audience gender identification (from YouTube Analytics API)
              </small>
              {genderData.length > 0 ? (
                <div className="yt-chart" style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
                  <ResponsiveContainer width="100%" height={160}>
                    <PieChart>
                      <Pie
                        data={genderData}
                        dataKey="percentage"
                        nameKey="gender"
                        cx="50%"
                        cy="50%"
                        outerRadius={60}
                        label={({ gender, percentage }) => `${gender} ${percentage}%`}
                      >
                        {genderData.map((entry, idx) => (
                          <Cell key={entry.gender} fill={GENDER_COLORS[idx % GENDER_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip formatter={(v) => [`${v}%`, "Share"]} />
                    </PieChart>
                  </ResponsiveContainer>
                  <div style={{ display: "flex", gap: "16px", marginTop: "8px", fontSize: "12px" }}>
                    {genderData.map((g, idx) => (
                      <span key={g.gender} style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                        <span
                          style={{
                            width: "10px",
                            height: "10px",
                            borderRadius: "50%",
                            background: GENDER_COLORS[idx % GENDER_COLORS.length],
                          }}
                        />
                        <strong>{g.gender}:</strong> {g.percentage}%
                      </span>
                    ))}
                  </div>
                </div>
              ) : (
                <EmptyNote>No gender breakdown available for this timeframe.</EmptyNote>
              )}
            </div>
          </div>

          {/* Geographic / Country Distribution */}
          <div className="yt-card-subpanel" style={{ marginTop: "15px" }}>
            <h4 style={{ margin: "0 0 4px" }}>Top Geographic Locations</h4>
            <small style={{ color: "#7185b5", display: "block", marginBottom: "12px" }}>Countries with highest verified viewership</small>
            {countryData.length > 0 ? (
              <div className="yt-table-wrap">
                <table className="yt-table">
                  <thead>
                    <tr>
                      <th>Country</th>
                      <th>Country Code</th>
                      <th className="num">Verified Views</th>
                      <th className="num">Viewer Share</th>
                    </tr>
                  </thead>
                  <tbody>
                    {countryData.map((c) => (
                      <tr key={c.country}>
                        <td><strong>{c.country_name}</strong></td>
                        <td><span className="yt-chip">{c.country}</span></td>
                        <td className="num">{formatNumber(c.views, { compact: false })}</td>
                        <td className="num"><b style={{ color: "#773bff" }}>{c.percentage}%</b></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyNote>No geographic location records available.</EmptyNote>
            )}
          </div>
        </div>
      ) : (
        /* Professional Information Banner for Age & Gender on Public Channels */
        <div className="yt-private-banner">
          <div className="icon">🔒</div>
          <div className="body">
            <h5>Audience Age & Gender Distributions</h5>
            <p>
              Direct viewer age brackets and gender identification are private Google Analytics metrics protected
              under Google privacy policies (GDPR & COPPA). YouTube provides these reports exclusively to the
              verified channel owner via the YouTube Analytics API. CreatorIQ strictly displays genuine analytics
              and does not use fabricated or estimated demographics.
            </p>
          </div>
          <button
            type="button"
            className="yt-btn"
            style={{ fontSize: "12px", whiteSpace: "nowrap" }}
            onClick={() => setShowConfigModal(true)}
          >
            Connect Channel Owner OAuth →
          </button>
        </div>
      )}

      {/* OAuth Setup & Credentials Modal */}
      {showConfigModal && (
        <div className="yt-modal-backdrop" onClick={() => setShowConfigModal(false)}>
          <div className="yt-modal" onClick={(e) => e.stopPropagation()}>
            <div className="yt-modal-header">
              <h3>Google Cloud & OAuth Configuration</h3>
              <button type="button" className="yt-modal-close" onClick={() => setShowConfigModal(false)}>✕</button>
            </div>
            <div className="yt-modal-body">
              <p style={{ fontSize: "13px", color: "#4f556b", lineHeight: 1.6 }}>
                If you are the owner of this YouTube channel, you can authorize CreatorIQ via Google OAuth to retrieve
                private viewer age, gender, and geographic analytics reports.
              </p>

              {authError && (
                <div className="yt-error" style={{ margin: "10px 0" }}>
                  <span>{authError}</span>
                </div>
              )}

              <ol style={{ fontSize: "13px", color: "#4f556b", lineHeight: 1.7, paddingLeft: "20px" }}>
                <li>Open <b>Google Cloud Console</b> (<a href="https://console.cloud.google.com" target="_blank" rel="noreferrer">console.cloud.google.com</a>).</li>
                <li>Enable the <b>YouTube Analytics API</b> and <b>YouTube Data API v3</b>.</li>
                <li>Go to <b>Credentials</b> → <b>Create Credentials</b> → <b>OAuth client ID</b> (Web application).</li>
                <li>Set <b>Authorized redirect URIs</b> to:
                  <code style={{ display: "block", background: "#f0f3fd", padding: "4px 8px", borderRadius: "5px", margin: "4px 0" }}>
                    http://localhost:8000/api/social/youtube/oauth/callback
                  </code>
                </li>
                <li>Copy your <b>Client ID</b> and <b>Client Secret</b> into <code>backend/.env</code>:
                  <pre style={{ background: "#17172e", color: "#fff", padding: "8px", borderRadius: "6px", fontSize: "11px", overflowX: "auto" }}>
GOOGLE_CLIENT_ID=your-google-client-id.apps.googleusercontent.com{"\n"}
GOOGLE_CLIENT_SECRET=your-google-client-secret
                  </pre>
                </li>
              </ol>

              <div style={{ textAlign: "center", margin: "14px 0" }}>
                <button
                  type="button"
                  className="yt-btn primary"
                  onClick={handleStartOAuth}
                  disabled={authBusy}
                >
                  {authBusy ? "Connecting…" : "Launch Google OAuth Sign-In →"}
                </button>
              </div>

              <hr style={{ border: 0, borderTop: "1px solid #e8eefc", margin: "16px 0" }} />

              <h4 style={{ margin: "0 0 6px", fontSize: "14px" }}>Or Enter OAuth Access Token Directly</h4>
              <p style={{ fontSize: "12px", color: "#7185b5", margin: "0 0 10px" }}>
                If you already have a temporary access token with yt-analytics.readonly scope from Google OAuth Playground or CLI:
              </p>
              <form onSubmit={handleSaveManualToken}>
                <input
                  type="text"
                  className="yt-search"
                  style={{ width: "100%", marginBottom: "10px" }}
                  placeholder="ya29.a0AfH6SM..."
                  value={manualToken}
                  onChange={(e) => setManualToken(e.target.value)}
                  required
                />
                <button type="submit" className="yt-btn primary" disabled={savingToken}>
                  {savingToken ? "Saving…" : "Save Access Token"}
                </button>
              </form>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function AudiencePanel({ channel, analytics, onRefresh }) {
  const growth = analytics?.growth;
  const demographics = analytics?.demographics;
  const change = growth?.subscriber_change;
  return (
    <>
      <section className="yt-metrics-grid yt-metrics-3">
        <StatCard icon="♙" color="pink" title="Total subscribers"
          value={channel.subscribers_hidden ? UNAVAILABLE : formatNumber(channel.subscriber_count, { compact: false })}
          note={channel.subscribers_hidden ? "Hidden by the channel owner" : "Public count (YouTube rounds large numbers)"} />
        <StatCard icon="↗" color="green" title="Subscriber change (tracked)"
          value={growth?.sufficient_data && change !== null && change !== undefined ? `${change > 0 ? "+" : ""}${formatNumber(change, { compact: false })}` : UNAVAILABLE}
          note={growth?.sufficient_data ? `${formatDate(growth.from)} → ${formatDate(growth.to)}` : "Needs at least two daily snapshots"} />
        <StatCard icon="▦" color="blue" title="Tracking started"
          value={growth?.tracking_started ? formatDate(growth.tracking_started) : UNAVAILABLE}
          note={`${growth?.snapshot_count ?? 0} snapshot${growth?.snapshot_count === 1 ? "" : "s"} stored`} />
      </section>

      <Panel title="Subscriber growth over time" subtitle="Built from dated snapshots CreatorIQ stores after you connect">
        <GrowthChart analytics={analytics} />
      </Panel>

      <Panel title="Audience demographics" subtitle="Audience intelligence, content insights & demographics from verified YouTube data">
        <DemographicsSection demographics={demographics} onRefresh={onRefresh} />
      </Panel>
    </>
  );
}

/* ------------------------------------------------------------------ */
/* Workspace                                                           */
/* ------------------------------------------------------------------ */

export default function YouTubeWorkspace({ menu = "Dashboard" }) {
  const yt = useYouTube();
  const [selected, setSelected] = useState([]);
  const toggle = (id) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  // Keep selections valid after a refresh/disconnect.
  const validSelected = selected.filter((id) => yt.videos.some((v) => v.video_id === id));

  if (yt.status === "loading") return <Spinner label="Loading your YouTube analytics…" />;

  if (yt.status === "error") {
    return (
      <section className="ci-panel yt-state">
        <h3>Couldn't load your YouTube data</h3>
        <ErrorBox message={yt.loadError} onRetry={yt.load} />
      </section>
    );
  }

  if (yt.status === "disconnected") {
    return (
      <>
        <section className="ci-panel yt-state yt-welcome">
          <span className="yt-welcome-icon" aria-hidden="true">▶</span>
          <h3>No YouTube channel connected yet</h3>
          <p>Connect your public channel to see real subscribers, views and video performance.
            Nothing is shown until real data is available.</p>
        </section>
        <ConnectForm connect={yt.connect} busy={yt.busy} actionError={yt.actionError} setActionError={yt.setActionError} />
      </>
    );
  }

  const { channel, analytics, videos } = yt;
  const showOverview = !["Content", "Audience", "Analytics"].includes(menu);

  return (
    <>
      <ChannelHeader channel={channel} busy={yt.busy} refresh={yt.refresh} disconnect={yt.disconnect} />
      <ErrorBox message={yt.actionError} onRetry={yt.refresh} onDismiss={() => yt.setActionError("")} />
      {channel.last_refresh_error && !yt.actionError && (
        <ErrorBox message={`Last refresh problem: ${channel.last_refresh_error} Showing the most recently stored data.`} onRetry={yt.refresh} />
      )}

      {menu === "Audience" ? (
        <AudiencePanel channel={channel} analytics={analytics} onRefresh={yt.load} />
      ) : (
        <>
          <MetricCards channel={channel} analytics={analytics} />

          {(showOverview || menu === "Analytics") && (
            <section className="yt-two-col">
              <Panel title="Views per video" subtitle={`Latest ${videos.length} retrieved videos, oldest to newest`}>
                <ViewsChart videos={videos} />
              </Panel>
              <Panel title="Engagement per video"
                subtitle={`Average ${formatPercent(analytics?.engagement?.average_rate)} across ${analytics?.engagement?.videos_included ?? 0} of ${analytics?.engagement?.videos_total ?? 0} videos`}>
                <EngagementChart videos={videos} />
              </Panel>
            </section>
          )}

          {(showOverview || menu === "Analytics") && (
            <Panel title="Subscriber growth" subtitle="From dated snapshots stored by CreatorIQ">
              <GrowthChart analytics={analytics} />
            </Panel>
          )}

          {menu === "Analytics" && (
            <Panel title="Audience demographics" subtitle="Audience intelligence & content insights from verified YouTube data">
              <DemographicsSection demographics={analytics?.demographics} onRefresh={yt.load} />
            </Panel>
          )}

          {(showOverview || menu === "Content") && <TopPerformers videos={videos} />}

          {(showOverview || menu === "Content") && (
            <>
              <VideosTable videos={videos} selected={validSelected} toggle={toggle} />
              <Comparison videos={videos} selected={validSelected} clear={() => setSelected([])} />
            </>
          )}

          <small className="yt-footnote">
            {analytics?.video_totals?.scope}. View verified audience intelligence under the Audience tab. Reach, impressions and private age/gender demographics require channel-owner authorization.
          </small>
        </>
      )}
    </>
  );
}
