import React, { useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiRequest } from "../api";
import "./instagram.css";

function formatNumber(num) {
  if (num === null || num === undefined) return "Not available";
  return Number(num).toLocaleString("en-US");
}

function formatDate(isoStr) {
  if (!isoStr) return "";
  try {
    const d = new Date(isoStr);
    return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
  } catch {
    return isoStr;
  }
}

export default function InstagramWorkspace() {
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [analytics, setAnalytics] = useState(null);
  const [showSetupModal, setShowSetupModal] = useState(false);
  const [lastSearched, setLastSearched] = useState("");

  const handleSearch = async (usernameToSearch) => {
    const target = (usernameToSearch || query || "").trim();
    if (!target) return;

    // Clean username for deduplication check
    let clean = target.replace(/^@/, "").trim();
    if (clean.includes("instagram.com/")) {
      const parts = clean.split("instagram.com/")[1].split("/").filter(Boolean);
      if (parts.length > 0) clean = parts[0];
    }
    clean = clean.split("?")[0].trim().toLowerCase();

    // Prevent duplicate requests for the same username
    if (busy && clean === lastSearched) {
      return;
    }

    setError("");
    setBusy(true);
    setLastSearched(clean);

    try {
      const data = await apiRequest(`/social/instagram/public/analytics/${encodeURIComponent(clean)}`);
      setAnalytics(data);
    } catch (err) {
      setError(err.message || "Failed to retrieve Instagram creator analytics.");
      if (err.message && err.message.includes("INSTAGRAM_PROVIDER_API_KEY")) {
        setShowSetupModal(true);
      }
    } finally {
      setBusy(false);
    }
  };

  const profile = analytics?.profile;
  const performance = analytics?.performance;
  const growth = analytics?.growth;
  const snapshots = analytics?.snapshots || [];
  const recentMedia = analytics?.recent_media || [];
  const topPosts = analytics?.top_performing_posts || [];

  return (
    <div className="ig-container">
      {/* Search Bar Section */}
      <section className="ig-search-card">
        <div className="ig-search-header">
          <h3>
            <span>📷</span> Public Instagram Creator Analytics
          </h3>
          <p>
            Analyze any public Instagram creator account without requiring account owner logins, passwords, or personal credentials.
          </p>
        </div>

        <form
          className="ig-search-form"
          onSubmit={(e) => {
            e.preventDefault();
            handleSearch(query);
          }}
        >
          <div className="ig-search-input-wrap">
            <span className="ig-search-icon">🔍</span>
            <input
              type="text"
              className="ig-search-input"
              placeholder="Enter Instagram username (e.g. cristiano) or profile URL..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              disabled={busy}
            />
          </div>
          <button type="submit" className="ig-search-btn" disabled={busy || !query.trim()}>
            {busy ? "Searching…" : "Analyze Creator →"}
          </button>
        </form>

        <div className="ig-quick-suggestions">
          <small>Popular examples:</small>
          {["cristiano", "leomessi", "selenagomez", "therock", "mrbeast"].map((name) => (
            <button
              key={name}
              type="button"
              className="ig-pill-btn"
              onClick={() => {
                setQuery(name);
                handleSearch(name);
              }}
              disabled={busy}
            >
              @{name}
            </button>
          ))}
          <button
            type="button"
            className="ig-pill-btn"
            style={{ marginLeft: "auto", color: "#6253df", borderColor: "#cbbaff" }}
            onClick={() => setShowSetupModal(true)}
          >
            ⚙ Provider Setup
          </button>
        </div>
      </section>

      {/* Error Banner */}
      {error && (
        <div className="ig-error-banner" role="alert">
          <span>{error}</span>
          <button
            type="button"
            style={{ background: "none", border: 0, color: "#b3123f", cursor: "pointer", fontWeight: 700 }}
            onClick={() => setError("")}
          >
            ✕
          </button>
        </div>
      )}

      {/* Provider Unconfigured Notice */}
      {analytics && !analytics.configured && (
        <div className="ig-setup-banner">
          <div className="ig-setup-icon">⚙️</div>
          <div className="ig-setup-body">
            <h4>Live Instagram Provider Key Not Configured</h4>
            <p>
              Displaying cached records. To search live public Instagram creators, configure <code>INSTAGRAM_PROVIDER_API_KEY</code> in <code>backend/.env</code> using an approved public Instagram data provider (e.g., ScrapeCreators API).
            </p>
            <button type="button" className="ig-pill-btn" onClick={() => setShowSetupModal(true)}>
              View Provider Setup Instructions →
            </button>
          </div>
        </div>
      )}

      {/* Profile Details & KPIs when Creator is Loaded */}
      {profile && (
        <>
          {/* Creator Profile Header */}
          <section className="ig-profile-card">
            <div className="ig-profile-top">
              <div className="ig-avatar-wrap">
                {profile.profile_pic_url ? (
                  <img
                    src={profile.profile_pic_url}
                    alt={profile.username}
                    className="ig-avatar"
                    onError={(e) => {
                      e.target.style.display = "none";
                      if (e.target.nextSibling) e.target.nextSibling.style.display = "grid";
                    }}
                  />
                ) : null}
                <div
                  className="ig-avatar-fallback"
                  style={{ display: profile.profile_pic_url ? "none" : "grid" }}
                >
                  {(profile.full_name || profile.username || "I").charAt(0).toUpperCase()}
                </div>
              </div>

              <div className="ig-profile-info">
                <div className="ig-profile-name-row">
                  <h2>{profile.full_name || profile.username}</h2>
                  {profile.is_verified && <span className="ig-badge-verified">✓ Verified</span>}
                  {profile.is_private && <span className="ig-badge-private">🔒 Private Profile</span>}
                </div>
                <div className="ig-handle">@{profile.username}</div>
                {profile.biography && <p className="ig-bio">{profile.biography}</p>}
                {profile.external_url && (
                  <a
                    href={profile.external_url}
                    target="_blank"
                    rel="noreferrer"
                    className="ig-link"
                  >
                    🔗 {profile.external_url}
                  </a>
                )}
              </div>

              <div className="ig-profile-actions">
                <a
                  href={profile.public_url || `https://www.instagram.com/${profile.username}/`}
                  target="_blank"
                  rel="noreferrer"
                  className="ig-search-btn"
                  style={{ textDecoration: "none", height: "38px", padding: "0 16px", fontSize: "13px" }}
                >
                  View on Instagram ↗
                </a>
              </div>
            </div>
          </section>

          {/* 4 Stat Cards */}
          <section className="ig-stats-grid">
            <article className="ig-stat-card">
              <span className="label">Total Followers</span>
              <div className="val">{formatNumber(profile.followers_count)}</div>
              <span className="sub">Public follower reach</span>
            </article>

            <article className="ig-stat-card">
              <span className="label">Following</span>
              <div className="val">{formatNumber(profile.following_count)}</div>
              <span className="sub">Accounts followed</span>
            </article>

            <article className="ig-stat-card">
              <span className="label">Total Uploads</span>
              <div className="val">{formatNumber(profile.media_count)}</div>
              <span className="sub">Published posts & reels</span>
            </article>

            <article className="ig-stat-card">
              <span className="label">Average Engagement Rate</span>
              <div className="val" style={{ color: "#6253df" }}>
                {performance?.avg_engagement_rate != null
                  ? `${performance.avg_engagement_rate}%`
                  : "Not available"}
              </div>
              <span className="sub">(Avg likes + comments) ÷ followers × 100</span>
            </article>
          </section>

          {/* Engagement Overview & Top Content */}
          <section className="ig-two-col">
            {/* Left: Engagement Density */}
            <article className="ig-panel">
              <div className="ig-panel-head">
                <h4>Content Engagement Indicators</h4>
                <p>Calculated across {performance?.analyzed_posts_count || 0} retrieved public uploads</p>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "12px" }}>
                <div style={{ background: "#f8faff", padding: "14px", borderRadius: "10px", border: "1px solid #edf1fd" }}>
                  <span style={{ fontSize: "11px", color: "#7185b5", textTransform: "uppercase", fontWeight: 700 }}>
                    Average Likes
                  </span>
                  <div style={{ fontSize: "20px", fontWeight: 700, color: "#10194f", margin: "4px 0" }}>
                    {performance?.avg_likes != null ? formatNumber(performance.avg_likes) : "Not available"}
                  </div>
                  <small style={{ color: "#667eb3", fontSize: "11px" }}>
                    {performance?.posts_with_likes_data || 0} posts with public likes
                  </small>
                </div>

                <div style={{ background: "#f8faff", padding: "14px", borderRadius: "10px", border: "1px solid #edf1fd" }}>
                  <span style={{ fontSize: "11px", color: "#7185b5", textTransform: "uppercase", fontWeight: 700 }}>
                    Average Comments
                  </span>
                  <div style={{ fontSize: "20px", fontWeight: 700, color: "#10194f", margin: "4px 0" }}>
                    {performance?.avg_comments != null ? formatNumber(performance.avg_comments) : "Not available"}
                  </div>
                  <small style={{ color: "#667eb3", fontSize: "11px" }}>
                    {performance?.posts_with_comments_data || 0} posts with enabled comments
                  </small>
                </div>
              </div>

              <div style={{ marginTop: "14px", padding: "12px", background: "#faf8ff", borderRadius: "8px", border: "1px dashed #ded5fa", fontSize: "12px", color: "#5c6c97", lineHeight: 1.5 }}>
                <b>Measurement Note:</b> Metrics reflect verified data returned by the configured public Instagram provider. Metrics hidden by the creator (such as disabled comments) are strictly shown as "Not available".
              </div>
            </article>

            {/* Right: Top Performing Posts */}
            <article className="ig-panel">
              <div className="ig-panel-head">
                <h4>Top Performing Content</h4>
                <p>Ranked by verified public interactions</p>
              </div>

              {topPosts.length > 0 ? (
                <div className="ig-ranked-list">
                  {topPosts.slice(0, 4).map((post, index) => (
                    <div key={post.media_id} className="ig-ranked-item">
                      <span className="ig-rank-num">#{index + 1}</span>
                      {post.thumbnail_url ? (
                        <img src={post.thumbnail_url} alt="thumbnail" className="ig-ranked-thumb" />
                      ) : (
                        <div className="ig-ranked-thumb" style={{ display: "grid", placeItems: "center" }}>📷</div>
                      )}
                      <div className="ig-ranked-info">
                        <p>{post.caption || "Instagram upload"}</p>
                        <small>
                          ❤️ {formatNumber(post.like_count)} likes · 💬 {formatNumber(post.comment_count)} comments
                          {post.engagement_rate != null ? ` · ${post.engagement_rate}% ER` : ""}
                        </small>
                      </div>
                      {post.permalink && (
                        <a
                          href={post.permalink}
                          target="_blank"
                          rel="noreferrer"
                          style={{ fontSize: "11px", color: "#6253df", fontWeight: 600, textDecoration: "none", flexShrink: 0 }}
                        >
                          View ↗
                        </a>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="ig-empty-state" style={{ padding: "20px" }}>
                  <p>No public uploads available to rank for this creator.</p>
                </div>
              )}
            </article>
          </section>

          {/* Historical Follower Growth Curve */}
          <section className="ig-panel">
            <div className="ig-panel-head">
              <h4>Historical Follower Growth Curve</h4>
              <p>Tracked daily snapshots stored securely in PostgreSQL</p>
            </div>

            {growth?.sufficient_data && snapshots.length >= 2 ? (
              <>
                <div style={{ marginBottom: "12px", fontSize: "13px", color: "#6253df", fontWeight: 600 }}>
                  📈 {growth.follower_change != null && growth.follower_change >= 0 ? "+" : ""}
                  {formatNumber(growth.follower_change)} followers between {formatDate(growth.from)} and {formatDate(growth.to)} ({growth.snapshot_count} snapshots)
                </div>
                <ResponsiveContainer width="100%" height={260}>
                  <LineChart data={snapshots}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#edf1fd" vertical={false} />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis
                      domain={["auto", "auto"]}
                      tick={{ fontSize: 11 }}
                      tickFormatter={(v) => (v >= 1000000 ? `${(v / 1000000).toFixed(1)}M` : v >= 1000 ? `${(v / 1000).toFixed(0)}K` : v)}
                    />
                    <Tooltip
                      formatter={(v) => [formatNumber(v), "Followers"]}
                      labelFormatter={(l) => `Date: ${l}`}
                    />
                    <Legend />
                    <Line
                      type="monotone"
                      dataKey="followers_count"
                      name="Followers"
                      stroke="#6253df"
                      strokeWidth={3}
                      dot={{ r: 4, fill: "#6253df" }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </>
            ) : (
              <div className="ig-empty-state" style={{ padding: "24px 16px" }}>
                <div style={{ fontSize: "24px", marginBottom: "8px" }}>📈</div>
                <h4>Tracking Started</h4>
                <p style={{ maxWidth: "560px" }}>
                  {growth?.message ||
                    "Needs at least two daily snapshots to calculate historical follower growth. CreatorIQ records a snapshot automatically on each tracking visit without generating fake historical data."}
                </p>
              </div>
            )}
          </section>

          {/* Recent Public Media & Reels Grid */}
          <section className="ig-panel">
            <div className="ig-panel-head">
              <h4>Recent Public Posts & Reels ({recentMedia.length})</h4>
              <p>Public uploads retrieved from this creator's profile</p>
            </div>

            {recentMedia.length > 0 ? (
              <div className="ig-media-grid">
                {recentMedia.map((m) => (
                  <article key={m.media_id} className="ig-media-card">
                    <div className="ig-media-thumb-wrap">
                      {m.thumbnail_url ? (
                        <img src={m.thumbnail_url} alt={m.caption || "post"} className="ig-media-thumb" />
                      ) : (
                        <div style={{ width: "100%", height: "100%", display: "grid", placeItems: "center", color: "#8a97bd" }}>
                          📷
                        </div>
                      )}
                      <span className="ig-media-type-badge">{m.media_type || "POST"}</span>
                    </div>

                    <div className="ig-media-body">
                      <div className="ig-media-stats-row">
                        <span>❤️ {formatNumber(m.like_count)}</span>
                        <span>💬 {formatNumber(m.comment_count)}</span>
                      </div>

                      {m.engagement_rate != null && (
                        <div style={{ fontSize: "11px", color: "#6253df", fontWeight: 700, marginBottom: "6px" }}>
                          {m.engagement_rate}% Engagement
                        </div>
                      )}

                      {m.caption && <p className="ig-media-caption">{m.caption}</p>}
                      {m.published_at && <span className="ig-media-date">{formatDate(m.published_at)}</span>}

                      {m.permalink && (
                        <a
                          href={m.permalink}
                          target="_blank"
                          rel="noreferrer"
                          className="ig-media-link"
                        >
                          View on Instagram ↗
                        </a>
                      )}
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <div className="ig-empty-state">
                <p>No recent public uploads returned for this creator profile.</p>
              </div>
            )}
          </section>
        </>
      )}

      {/* Empty Initial Search State */}
      {!profile && !busy && !error && (
        <div className="ig-empty-state">
          <div className="ig-empty-icon">📷</div>
          <h4>Search Any Public Instagram Creator</h4>
          <p>
            Enter a creator's public Instagram username or profile link above to explore their follower counts, post performance, interaction averages, and historical growth curve.
          </p>
        </div>
      )}

      {/* Provider Configuration Modal */}
      {showSetupModal && (
        <div className="yt-modal-backdrop" onClick={() => setShowSetupModal(false)}>
          <div className="yt-modal" onClick={(e) => e.stopPropagation()}>
            <div className="yt-modal-header">
              <h3>Instagram Public Data Provider Setup</h3>
              <button
                type="button"
                className="yt-modal-close"
                onClick={() => setShowSetupModal(false)}
              >
                ✕
              </button>
            </div>
            <div className="yt-modal-body">
              <p style={{ fontSize: "13px", color: "#4f556b", lineHeight: 1.6 }}>
                To analyze arbitrary public Instagram creator accounts without requiring creators to log in or authorize OAuth permissions, CreatorIQ integrates with an approved third-party public data provider (ScrapeCreators API).
              </p>

              <div style={{ background: "#faf8ff", padding: "12px", borderRadius: "8px", border: "1px solid #ded5fa", margin: "14px 0", fontSize: "13px", color: "#433a78" }}>
                <b>Why Meta App ID alone is not sufficient:</b><br />
                Meta's official Instagram Graph API requires each creator to authenticate via Facebook login with an attached Facebook Page. For public creator searches, third-party providers allow querying public metrics without creator credentials.
              </div>

              <h4 style={{ margin: "14px 0 8px", fontSize: "14px" }}>Setup Instructions:</h4>
              <ol style={{ fontSize: "13px", color: "#4f556b", lineHeight: 1.7, paddingLeft: "20px" }}>
                <li>
                  Sign up for a free key on <b>ScrapeCreators</b> (<a href="https://scrapecreators.com" target="_blank" rel="noreferrer">scrapecreators.com</a>).
                </li>
                <li>
                  Get your API key from the ScrapeCreators dashboard.
                </li>
                <li>
                  Add your API key to <code>backend/.env</code>:
                  <pre style={{ background: "#17172e", color: "#fff", padding: "8px", borderRadius: "6px", fontSize: "11px", overflowX: "auto", margin: "6px 0" }}>
INSTAGRAM_PROVIDER_API_KEY=your_scrapecreators_key_here{"\n"}
INSTAGRAM_PROVIDER_BASE_URL=https://api.scrapecreators.com
                  </pre>
                </li>
                <li>
                  Restart the backend server.
                </li>
              </ol>

              <div style={{ textAlign: "right", marginTop: "16px" }}>
                <button
                  type="button"
                  className="ig-search-btn"
                  onClick={() => setShowSetupModal(false)}
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

