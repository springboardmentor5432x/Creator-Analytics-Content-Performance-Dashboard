  import { useEffect, useMemo, useState } from "react";
  import { useNavigate } from "react-router-dom";
  import "../styles/CreatorDashboard.css";
import api from "../api/axios";

  const formatNumber = (value) => value == null ? "—" : new Intl.NumberFormat("en-US", { notation: value >= 1000000 ? "compact" : "standard", maximumFractionDigits: 1 }).format(value);

  export default function Dashboard() {
    const navigate = useNavigate();
    const [platform, setPlatform] = useState("All Platforms");
    const [period, setPeriod] = useState("Last 30 Days");
    const [youtubeData, setYoutubeData] = useState(null);
    const [channelId, setChannelId] = useState("");
    const [analyticsLoading, setAnalyticsLoading] = useState(true);
    const [connectLoading, setConnectLoading] = useState(false);
    const [analyticsError, setAnalyticsError] = useState("");
    const [analyticsMessage, setAnalyticsMessage] = useState("");
const [socialPlatforms, setSocialPlatforms] = useState([]);
const [socialLoading, setSocialLoading] = useState(false);
const [socialError, setSocialError] = useState("");
const [showPlatformConnections, setShowPlatformConnections] = useState(false);
    const loadYoutubeAnalytics = async () => {
      setAnalyticsLoading(true);
      setAnalyticsError("");
      try {
        const response = await api.get("/api/creator/analytics/youtube");
        setYoutubeData(response.data);
        if (response.data?.channel?.id) setChannelId(response.data.channel.id);
      } catch (error) {
        setAnalyticsError(error.response?.data?.detail || "Could not load YouTube analytics. Check that the backend is running and you are signed in as a creator.");
      } finally {
        setAnalyticsLoading(false);
      }
    };
const loadSocialPlatforms = async () => {
  setSocialLoading(true);
  setSocialError("");

  try {
    const response = await api.get("/api/social-accounts/platforms");
    setSocialPlatforms(response.data.platforms || []);
  } catch (error) {
    setSocialError(
      error.response?.data?.detail ||
      "Could not load social platform statuses."
    );
  } finally {
    setSocialLoading(false);
  }
};
useEffect(() => {
  const timer = setTimeout(() => {
    loadYoutubeAnalytics();
    loadSocialPlatforms();
  }, 0);

  return () => clearTimeout(timer);
}, []);

    const connectYoutube = async (event) => {
      event.preventDefault();
      setConnectLoading(true);
      setAnalyticsError("");
      setAnalyticsMessage("");
      try {
        const response = await api.post("/api/creator/analytics/youtube/connect", { channel_id: channelId.trim() });
        setAnalyticsMessage(`Connected to ${response.data.channel_title || "YouTube channel"}.`);
        await loadYoutubeAnalytics();
      } catch (error) {
        setAnalyticsError(error.response?.data?.detail || "Could not connect this YouTube channel.");
      } finally {
        setConnectLoading(false);
      }
    };

    const disconnectYoutube = async () => {
      setConnectLoading(true);
      setAnalyticsError("");
      setAnalyticsMessage("");
      try {
        await api.delete("/api/creator/analytics/youtube/connect");
        setYoutubeData({ connected: false, message: "Connect your YouTube channel to load live public statistics." });
        setChannelId("");
        setAnalyticsMessage("YouTube channel disconnected.");
      } catch (error) {
        setAnalyticsError(error.response?.data?.detail || "Could not disconnect the YouTube channel.");
      } finally {
        setConnectLoading(false);
      }
    };

    const liveSummary = youtubeData?.summary;
    const metricData = [
      { label: "YouTube Subscribers", value: liveSummary?.total_followers == null ? "—" : formatNumber(liveSummary.total_followers), delta: "Live", note: "Public channel statistic", icon: "♧", color: "purple" },
      { label: "Channel Views", value: liveSummary ? formatNumber(liveSummary.total_channel_views) : "—", delta: "Live", note: "Lifetime channel views", icon: "◉", color: "blue" },
      { label: "Recent Video Views", value: liveSummary ? formatNumber(liveSummary.recent_video_views) : "—", delta: "Latest 10", note: "Views on recent videos", icon: "◉", color: "pink" },
      { label: "Recent Video Likes", value: liveSummary ? formatNumber(liveSummary.recent_video_likes) : "—", delta: "Latest 10", note: "Likes where publicly available", icon: "♡", color: "cyan" },
      { label: "Recent Comments", value: liveSummary ? formatNumber(liveSummary.recent_video_comments) : "—", delta: "Latest 10", note: "Comments where publicly available", icon: "▤", color: "violet" },
      { label: "Videos Published", value: youtubeData?.channel ? formatNumber(youtubeData.channel.video_count) : "—", delta: "Channel total", note: "Public video count", icon: "▶", color: "gold" },
    ];
    const posts = (youtubeData?.videos || []).map((video) => ({
      title: video.title, type: "YouTube video", platform: "▶", views: formatNumber(video.views),
      likes: formatNumber(video.likes), comments: formatNumber(video.comments),
      engagement: `${video.engagement_rate}%`, date: video.published_at ? new Date(video.published_at).toLocaleDateString() : "—",
      color: "thumb-purple", video_url: video.video_url, thumbnail_url: video.thumbnail_url,
    }));
    const user = useMemo(() => {
      try { return JSON.parse(localStorage.getItem("creatoriq_user") || sessionStorage.getItem("creatoriq_user") || "{}"); }
      catch { return {}; }
    }, []);
    const name = user.name || user.full_name || (user.email ? user.email.split("@")[0] : "Creator");
    const firstName = name.split(" ")[0];


function logout() {
  localStorage.removeItem("creatoriq_token");
  localStorage.removeItem("creatoriq_user");

  sessionStorage.removeItem("creatoriq_token");
  sessionStorage.removeItem("creatoriq_user");

  navigate("/login", { replace: true });
}


    const nav = [
      { icon: "▦", label: "Dashboard", href: "#overview", active: true },
      { icon: "♙", label: "My Profile", href: "#profile" },
      { icon: "◎", label: "Social Accounts", href: "#accounts" },
      { icon: "▤", label: "Content", href: "#posts" },
      { icon: "⌁", label: "Analytics", href: "#analytics", expandable: true },
      { icon: "♧", label: "Audience", href: "#demographics", expandable: true },
      { icon: "₹", label: "Revenue", href: "#revenue" },
      { icon: "▧", label: "Reports", href: "#reports" },
      { icon: "♧", label: "Notifications", href: "#notifications" },
      { icon: "⚙", label: "Settings", href: "#settings" },
    ];

    return (
      <main className="ciq-dashboard ciq-reference-dashboard" id="overview">
        <aside className="ciq-sidebar">
          <a className="ciq-dash-brand" href="#overview"><span className="ciq-brand-mark">✦</span><span>Creator<span>IQ</span></span></a>
          <div className="ciq-workspace">
            <img className="ciq-avatar ciq-avatar-photo" src="/creator-profile.png" alt="Creator profile" />
            <div><strong>{name}</strong><small>Creator workspace</small></div>
            <span className="ciq-workspace-more">⌄</span>
          </div>
          <p className="ciq-nav-label">WORKSPACE</p>
          <nav className="ciq-side-nav">
            {nav.slice(0, 8).map(item => <a key={item.label} className={item.active ? "active" : ""} href={item.href}><span>{item.icon}</span>{item.label}{item.expandable && <b className="ciq-nav-chevron">⌄</b>}</a>)}
          </nav>
          <p className="ciq-nav-label ciq-nav-label-bottom">PREFERENCES</p>
          <nav className="ciq-side-nav">
            {nav.slice(8).map(item => item.label === "Settings" ? <a key={item.label} href={item.href}><span>{item.icon}</span>{item.label}</a> : <a key={item.label} href={item.href}><span>{item.icon}</span>{item.label}<i className="ciq-notification-count">3</i></a>)}
            <button onClick={logout}><span>↪</span>Sign out</button>
          </nav>
          <div className="ciq-sidebar-profile"><img className="ciq-profile-avatar ciq-avatar-photo" src="/creator-profile.png" alt="Creator profile" /><span><strong>{name}</strong><small>Creator account</small></span><span className="ciq-profile-menu">···</span></div>
        </aside>

        <section className="ciq-dash-main">
          <header className="ciq-dash-header">
            <div><span className="ciq-breadcrumb">CREATOR STUDIO <span>/</span> DASHBOARD</span><h1>Good evening, {firstName}! <span>✦</span></h1><p>Here's your content performance across all connected platforms.</p></div>
            <div className="ciq-header-actions">
              <label className="ciq-search"><span>⌕</span><input placeholder="Search content, analytics..." aria-label="Search content and analytics" /></label>
              <select className="ciq-date-button" aria-label="Date range" value={period} onChange={e => setPeriod(e.target.value)}><option>Last 30 Days</option><option>Last 7 Days</option><option>Last 90 Days</option></select>
              <button className="ciq-icon-button" aria-label="Notifications">♧<i /></button><img className="ciq-header-avatar ciq-avatar-photo" src="/creator-profile.png" alt="Creator profile" />
            </div>
          </header>

          <div className="ciq-creator-visual-strip" aria-label="Creator inspiration banner"><img src="/creatoriq-hero.png" alt="Creator studio inspiration" /><div><span>CREATE · SHARE · GROW</span><strong>Your next big idea starts here.</strong><small>One space for your content, community, and growth.</small></div><div className="ciq-visual-growth"><b>+18.7%</b><span>creator growth</span></div></div>

          <div className="ciq-platform-filter" aria-label="Filter by platform">
            <span className="ciq-filter-label">PLATFORM</span>
            {["All Platforms", "YouTube", "Instagram", "TikTok", "LinkedIn"].map(p => <button key={p} className={platform === p ? "selected" : ""} onClick={() => setPlatform(p)}>{p === "All Platforms" ? p : <><img className="ciq-platform-logo-img" src={`/platform-icons/${p.toLowerCase()}.svg`} alt="" />{p}</>}</button>)}
            <button
  className="ciq-add-platform"
  onClick={() => {
    setShowPlatformConnections(true);
    document.getElementById("social-connections")?.scrollIntoView({
      behavior: "smooth"
    });
  }}
>
  ＋ Add Platform
</button>
          </div>

<section className="ciq-panel" id="social-connections" style={{ marginBottom: 16 }}>
  <div className="ciq-panel-heading">
    <div>
      <h3>Social Media Connections</h3>
      <p>Manage your connected platforms in one place.</p>
    </div>
    <button
      className="ciq-small-more"
      onClick={loadSocialPlatforms}
      disabled={socialLoading}
    >
      {socialLoading ? "Loading…" : "↻ Refresh"}
    </button>
  </div>

  {socialError && (
    <p role="alert" style={{ color: "#b42318" }}>
      {socialError}
    </p>
  )}

  <div style={{
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))",
    gap: 12
  }}>
    {socialPlatforms.map((item) => {
      const connected =
        item.name === "youtube" && Boolean(youtubeData?.connected);

      const label = {
        youtube: "YouTube",
        instagram: "Instagram",
        tiktok: "TikTok",
        facebook: "Facebook",
        x: "X",
        linkedin: "LinkedIn",
      }[item.name] || item.name;

      return (
        <article
          key={item.name}
          style={{
            border: "1px solid #e8e2f1",
            borderRadius: 12,
            padding: 16,
            background: "#fff"
          }}
        >
          <h4 style={{ margin: "0 0 8px" }}>{label}</h4>

          <p style={{ fontSize: 12, color: "#777", margin: "0 0 12px" }}>
            {connected
              ? "Connected"
              : item.name === "youtube"
                ? "Connect a channel below"
                : item.status === "oauth_configured"
                  ? "OAuth credentials configured; authorization required"
                  : "Official API setup required"}
          </p>

          {item.name === "youtube" ? (
            <button
              className="ciq-add-platform"
              onClick={() =>
                document.getElementById("accounts")?.scrollIntoView({
                  behavior: "smooth"
                })
              }
            >
              {connected ? "Manage YouTube" : "Connect YouTube"}
            </button>
          ) : (
            <button
              className="ciq-add-platform"
              onClick={() => {
                setShowPlatformConnections(true);
                setSocialError(
                  `${label}: official API authorization is not implemented yet. ` +
                  "We need to configure the platform's developer app before connecting an account."
                );
              }}
            >
              {item.status === "oauth_configured"
                ? "Continue setup"
                : "Setup required"}
            </button>
          )}
        </article>
      );
    })}
  </div>

  {showPlatformConnections && (
    <div
      role="status"
      style={{
        marginTop: 12,
        padding: 12,
        borderRadius: 8,
        background: "#f7f3ff",
        color: "#51416f",
        fontSize: 13
      }}
    >
      Choose a platform to configure its official developer app and
      authorization flow. A platform will show as connected only after
      successful authorization.
    </div>
  )}
</section>

          <section className="ciq-panel" id="accounts" style={{ marginBottom: 16 }}>
            <div className="ciq-panel-heading"><div><h3>YouTube connection</h3><p>Connect a channel ID to load public channel and recent-video statistics.</p></div>
              {youtubeData?.connected && <button className="ciq-small-more" onClick={disconnectYoutube} disabled={connectLoading}>Disconnect</button>}
            </div>
            <form onSubmit={connectYoutube} style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
              <input aria-label="YouTube channel ID" value={channelId} onChange={(e) => setChannelId(e.target.value)} placeholder="YouTube channel ID (UC...)" required minLength={3} maxLength={100} style={{ flex: "1 1 260px", padding: "11px 12px", border: "1px solid #e4dfef", borderRadius: 9 }} />
              <button className="ciq-add-platform" type="submit" disabled={connectLoading}>{connectLoading ? "Connecting…" : youtubeData?.connected ? "Update channel" : "Connect YouTube"}</button>
              <button className="ciq-add-platform" type="button" onClick={loadYoutubeAnalytics} disabled={analyticsLoading}>{analyticsLoading ? "Loading…" : "Refresh data"}</button>
            </form>
            {analyticsLoading && <p role="status" style={{ marginTop: 10 }}>Loading YouTube analytics…</p>}
            {analyticsError && <p role="alert" style={{ color: "#b42318", marginTop: 10 }}>{analyticsError}</p>}
            {analyticsMessage && <p role="status" style={{ color: "#087443", marginTop: 10 }}>{analyticsMessage}</p>}
            {youtubeData?.connected && <p style={{ marginTop: 10, color: "#55516b" }}>Connected channel: <strong>{youtubeData.channel?.title}</strong> · {youtubeData.channel?.subscriber_count_hidden ? "Subscriber count hidden" : `${formatNumber(youtubeData.channel?.subscribers)} subscribers`}</p>}
            {!analyticsLoading && !youtubeData?.connected && !analyticsError && <p style={{ marginTop: 10, color: "#777" }}>No channel connected yet. Enter your YouTube channel ID above. Public channel statistics do not prove channel ownership; private analytics require YouTube OAuth.</p>}
          </section>

          <div className="ciq-metric-grid">
            {metricData.map(m => <article className="ciq-metric-card" key={m.label}><div className="ciq-metric-top"><span className={`ciq-metric-icon ${m.color}`}>{m.icon}</span><span className="ciq-metric-label">{m.label}</span></div><div className="ciq-metric-value">{m.value}</div><div className="ciq-metric-change"><b>↗ {m.delta}</b><span>{m.note}</span></div></article>)}
          </div>

          <div className="ciq-analytics-grid" id="analytics">
            <section className="ciq-panel ciq-growth-panel">
              <div className="ciq-panel-heading"><div><h3>Follower Growth <span className="ciq-info">i</span></h3><p>Historical follower growth requires authorized YouTube Analytics data.</p></div><button className="ciq-small-more" aria-label="More follower growth options">···</button></div>
              {(() => {
                const history = (youtubeData?.follower_growth_history || []).slice(-14);
                const known = history.filter(point => point.subscribers != null);
                const maxSubscribers = Math.max(...known.map(point => point.subscribers), 1);
                if (!youtubeData?.connected) {
                  return <div style={{ minHeight: 170, display: "grid", placeItems: "center", textAlign: "center", color: "#777", padding: 20 }}><p>Connect a YouTube channel to begin saving daily subscriber snapshots.</p></div>;
                }
                if (known.length === 0) {
                  return <div style={{ minHeight: 170, display: "grid", placeItems: "center", textAlign: "center", color: "#777", padding: 20 }}><p>Tracking started today. Your first subscriber snapshot has been saved. Return on another day to see growth over time.</p></div>;
                }
                return <div style={{ padding: "12px 16px 18px", minHeight: 170 }}>
                  <div style={{ display: "flex", alignItems: "end", gap: 8, height: 135, borderBottom: "1px solid #eee7fb" }}>
                    {known.map(point => <div key={point.date} title={`${point.date}: ${formatNumber(point.subscribers)} subscribers`} style={{ flex: 1, minWidth: 0, height: "100%", display: "flex", flexDirection: "column", justifyContent: "end", alignItems: "center", gap: 5 }}>
                      <span style={{ fontSize: 9, color: "#6b5b89", whiteSpace: "nowrap" }}>{formatNumber(point.subscribers)}</span>
                      <div style={{ width: "70%", minWidth: 5, height: `${Math.max((point.subscribers / maxSubscribers) * 78, 4)}px`, borderRadius: "5px 5px 0 0", background: "linear-gradient(180deg, #a78bfa, #7c3aed)" }} />
                      <span style={{ fontSize: 8, color: "#777", whiteSpace: "nowrap" }}>{point.date.slice(5)}</span>
                    </div>)}
                  </div>
                  <p style={{ fontSize: 10, color: "#777", marginTop: 10 }}>Daily public subscriber snapshots from the date tracking began. Older history is not available; hidden subscriber counts are omitted.</p>
                </div>;
              })()}
            </section>
            <section className="ciq-panel ciq-performance-panel">
              <div className="ciq-panel-heading"><div><h3>Content Performance <span className="ciq-info">i</span></h3><p>{youtubeData?.connected ? `Comparing ${posts.length} recent videos using live public statistics.` : "Connect YouTube to compare video performance."}</p></div><button className="ciq-small-more" aria-label="Refresh content performance" onClick={loadYoutubeAnalytics} disabled={analyticsLoading}>↻</button></div>
              {analyticsLoading ? (
                <div style={{ minHeight: 170, display: "grid", placeItems: "center", color: "#777", padding: 20 }}><p role="status">Loading video performance…</p></div>
              ) : analyticsError ? (
                <div style={{ minHeight: 170, display: "grid", placeItems: "center", textAlign: "center", color: "#b42318", padding: 20 }}><p role="alert">{analyticsError}</p></div>
              ) : posts.length === 0 ? (
                <div style={{ minHeight: 170, display: "grid", placeItems: "center", textAlign: "center", color: "#777", padding: 20 }}><p>{youtubeData?.connected ? "No public videos were returned for this channel." : "Connect a YouTube channel to compare real views, likes, comments, and engagement. Share counts are not available through the public YouTube Data API."}</p></div>
              ) : (
                <div style={{ padding: "4px 2px 12px" }}>
                  {posts.slice(0, 5).map((post, index) => {
                    const rawVideo = (youtubeData?.videos || []).find(video => video.title === post.title);
                    const views = Number(rawVideo?.views || 0);
                    const maxViews = Math.max(...posts.slice(0, 5).map(item => Number((youtubeData?.videos || []).find(video => video.title === item.title)?.views || 0)), 1);
                    return <div key={post.title} style={{ margin: "13px 0" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 10, alignItems: "center", marginBottom: 6, fontSize: 11 }}>
                        <span title={post.title} style={{ overflow: "hidden", whiteSpace: "nowrap", textOverflow: "ellipsis", maxWidth: "76%", color: "#37304f" }}>{index + 1}. {post.title}</span>
                        <strong style={{ flexShrink: 0 }}>{formatNumber(views)} views</strong>
                      </div>
                      <div style={{ height: 7, background: "#f0ebfb", borderRadius: 99, overflow: "hidden" }}><div style={{ width: `${Math.max(views / maxViews * 100, views ? 2 : 0)}%`, height: "100%", borderRadius: 99, background: "linear-gradient(90deg, #8b5cf6, #c4b5fd)" }} /></div>
                      <div style={{ display: "flex", gap: 12, marginTop: 5, color: "#777", fontSize: 10 }}><span>♥ {formatNumber(rawVideo?.likes ?? null)} likes</span><span>▤ {formatNumber(rawVideo?.comments ?? null)} comments</span><span>{rawVideo?.engagement_rate ?? 0}% engagement</span></div>
                    </div>;
                  })}
                  <p style={{ marginTop: 12, color: "#777", fontSize: 10 }}>Based on the latest public video statistics. Shares and private audience analytics are not available from the public YouTube Data API.</p>
                </div>
              )}
            </section>
          </div>

          <div className="ciq-bottom-grid">
            <section className="ciq-panel ciq-posts-panel" id="posts">
              <div className="ciq-panel-heading"><div><h3>Top Performing Posts <span className="ciq-info">i</span></h3><p>Your content that's getting the most attention.</p></div><a className="ciq-view-all" href="#content">View All <span>↗</span></a></div>
              <div className="ciq-post-table">
                <div className="ciq-post-table-head"><span>CONTENT</span><span>PLATFORM</span><span>VIEWS</span><span>LIKES</span><span>COMMENTS</span><span>ENGAGEMENT</span></div>
                {posts.map(post=><div className="ciq-post-row" key={post.title}><span className="ciq-post-info"><i className={`ciq-post-thumb ${post.color}`}>{post.thumbnail_url ? <img src={post.thumbnail_url} alt="" style={{ width: "100%", height: "100%", objectFit: "cover", borderRadius: 6 }} /> : "▶"}</i><span><strong>{post.video_url ? <a href={post.video_url} target="_blank" rel="noreferrer">{post.title}</a> : post.title}</strong><small>{post.type} · {post.date}</small></span></span><span className="ciq-post-platform yt">▶</span><strong>{post.views}</strong><strong>{post.likes}</strong><span>{post.comments}</span><span className="ciq-post-engagement">{post.engagement}</span></div>)}
                {!analyticsLoading && posts.length === 0 && <p style={{ padding: 18, color: "#777" }}>{youtubeData?.connected ? "No public videos were found for this channel." : "Connect a YouTube channel to see real video performance here."}</p>}
              </div>
              <p className="ciq-demo-note">✦ YouTube video statistics are live public data. Likes/comments can be hidden by the channel owner; shares and private audience analytics are not available from this public API.</p>
            </section>
            <div className="ciq-right-stack">
              <section className="ciq-panel ciq-demographics-panel" id="demographics">
                <div className="ciq-panel-heading"><div><h3>Audience Demographics <span className="ciq-info">i</span></h3><p>Demographics require authorized platform analytics; not available from public channel data.</p></div><a className="ciq-view-all" href="#audience">View All <span>↗</span></a></div>
                <div className="ciq-demographic-tabs"><button className="active">Age</button><button>Gender</button><button>Location</button><button>Device</button></div>
                <div className="ciq-demographic-content"><p style={{ color: "#777", fontSize: 12 }}>No verified demographic data available. Connect with channel-owner OAuth in a future integration step.</p></div>
              </section>
              <section className="ciq-panel ciq-revenue-panel" id="revenue">
                <div className="ciq-panel-heading"><div><h3>Revenue Overview <span className="ciq-info">i</span></h3><p>Total estimated revenue</p></div><a className="ciq-view-all" href="#revenue">View All <span>↗</span></a></div>
                <div className="ciq-revenue-total"><strong>₹48,250</strong><span>↗ 20.6%</span></div><small className="ciq-revenue-caption">+₹8,240 from last month</small>
                <div className="ciq-revenue-bars">{[28,38,31,50,44,58,67,78,72,93].map((h,i)=><i key={i} style={{height:`${h}%`}}/>)}</div>
              </section>
            </div>
          </div>
          <footer className="ciq-dash-footer">CreatorIQ <span>·</span> Make every insight count.</footer>
        </section>
      </main>
    );
  }
