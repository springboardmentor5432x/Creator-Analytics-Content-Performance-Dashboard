
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "../api/axios";
import "../styles/MarketingDashboard.css";


const formatCompact = (value = 0) =>
  new Intl.NumberFormat("en", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(Number(value) || 0);

const formatCurrency = (value = 0) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(Number(value) || 0);

export default function MarketingDashboard() {
  const navigate = useNavigate();

  const [period, setPeriod] = useState("Last 30 Days");
  const [filter, setFilter] = useState("All campaigns");
  
const [showCampaignForm, setShowCampaignForm] = useState(false);
const [savingCampaign, setSavingCampaign] = useState(false);
const [campaignFormError, setCampaignFormError] = useState("");
const [campaignForm, setCampaignForm] = useState({
  name: "",
  platform: "YouTube",
  status: "Planning",
  reach: 0,
  engagement: 0,
  spend: 0,
  conversions: 0,
  revenue: 0,
  description: "",
});

const [stats, setStats] = useState(null);
const [campaigns, setCampaigns] = useState([]);
const [contentMix, setContentMix] = useState({
  total_posts: 0,
  breakdown: [],
});

const [contentMixError, setContentMixError] = useState("");
const [dashboardLoading, setDashboardLoading] = useState(true);
const [dashboardError, setDashboardError] = useState("");
const [notice, setNotice] = useState(
  "Connecting to the campaign database..."
);
const [audienceData, setAudienceData] = useState({
  total_audience: 0,
  locations: [],
});

const [audienceError, setAudienceError] = useState("");
  const [channelId, setChannelId] = useState("");
  const [youtubeChannel, setYoutubeChannel] = useState(null);
  const [youtubeLoading, setYoutubeLoading] = useState(false);
  const [youtubeError, setYoutubeError] = useState("");
const [youtubeVideos, setYoutubeVideos] = useState([]);
const [videosLoading, setVideosLoading] = useState(false);
const [videosError, setVideosError] = useState("");
  const user = useMemo(() => {
    try {
      return JSON.parse(
        localStorage.getItem("creatoriq_user") ||
          sessionStorage.getItem("creatoriq_user") ||
          "{}"
      );
    } catch {
      return {};
    }
  }, []);

  const name =
    user.name ||
    user.full_name ||
    (user.email ? user.email.split("@")[0] : "Marketing Team");

  
useEffect(() => {
  let live = true;

  async function loadDashboard() {
    setDashboardLoading(true);
    setDashboardError("");

    try {
      const response = await api.get("/api/marketing/dashboard");

      if (!live) return;

      setStats(response.data.stats);
      setCampaigns(response.data.campaigns ?? []);
      setNotice("Connected to live campaign data from PostgreSQL.");
    } catch (error) {
      if (!live) return;

      setDashboardError(
        error?.response?.status === 401
          ? "Your session expired. Please sign in again."
          : error?.response?.status === 403
          ? "Sign in with a Marketing Team account."
          : "Could not load campaigns. Check that the backend and database are running."
      );

      setNotice("Campaign data could not be loaded.");
    } finally {
      if (live) setDashboardLoading(false);
    }
  }

  loadDashboard();

  return () => {
    live = false;
  };
}, []);

useEffect(() => {
  let live = true;

  async function loadContentMix() {
    setContentMixError("");

    try {
      const response = await api.get("/api/marketing/content-mix");

      if (live) {
        setContentMix(response.data);
      }
    } catch (error) {
      if (live) {
        setContentMixError(
          error?.response?.status === 401
            ? "Your session expired. Please sign in again."
            : error?.response?.status === 403
            ? "Marketing Team access required."
            : "Unable to load content mix data."
        );
      }
    }
  }

  loadContentMix();

  return () => {
    live = false;
  };
}, []);

useEffect(() => {
  let live = true;

  async function loadAudienceData() {
    setAudienceError("");

    try {
      const response = await api.get(
        "/api/marketing/audience-by-location"
      );

      if (live) {
        setAudienceData(response.data);
      }
    } catch (error) {
      if (live) {
        setAudienceError(
          error?.response?.status === 401
            ? "Your session expired. Please sign in again."
            : error?.response?.status === 403
            ? "Marketing Team access required."
            : "Unable to load audience data."
        );
      }
    }
  }

  loadAudienceData();

  return () => {
    live = false;
  };
}, []);


    async function fetchYoutubeChannel(event) {
    event.preventDefault();

    const id = channelId.trim();

    if (!id) {
      setYoutubeError("Please enter a YouTube channel ID.");
      return;
    }

    setYoutubeLoading(true);
    setYoutubeError("");
    setYoutubeChannel(null);
    setYoutubeVideos([]);
    setVideosError("");

    try {
      const response = await api.get("/api/marketing/youtube/channel", {
        params: { channel_id: id },
      });

      setYoutubeChannel(response.data.channel);

      // Automatically fetch recent videos for the same channel.
      setVideosLoading(true);

      try {
        const videoResponse = await api.get(
          "/api/marketing/youtube/videos",
          {
            params: {
              channel_id: id,
              max_results: 5,
            },
          }
        );

        const data = videoResponse.data;
        const videos = Array.isArray(data)
          ? data
          : data.videos ?? data.results ?? data.items ?? [];

        setYoutubeVideos(videos);
      } catch {
        setVideosError(
          "Channel statistics loaded, but recent videos could not be loaded."
        );
      } finally {
        setVideosLoading(false);
      }
    } catch (error) {
      const status = error?.response?.status;

      if (status === 401) {
        setYoutubeError("Your session expired. Please sign in again.");
      } else if (status === 403) {
        setYoutubeError("Please sign in with a Marketing Team account.");
      } else if (status === 404) {
        setYoutubeError("Channel not found. Check the channel ID.");
      } else if (status === 502) {
        setYoutubeError("YouTube request failed. Check the API key and quota.");
      } else {
        setYoutubeError("Could not load YouTube statistics. Please try again.");
      }
    } finally {
      setYoutubeLoading(false);
    }
  }
async function fetchYoutubeVideos() {
  if (!channelId.trim()) {
    setVideosError("Enter a YouTube channel ID first.");
    return;
  }

  setVideosLoading(true);
  setVideosError("");
  setYoutubeVideos([]);

  try {
    const response = await api.get("/api/marketing/youtube/videos", {
      params: {
        channel_id: channelId.trim(),
        max_results: 5,
      },
    });

    // Supports either a direct array or an object containing videos.
    const data = response.data;
    const videos = Array.isArray(data)
      ? data
      : data.videos ?? data.results ?? data.items ?? [];

    setYoutubeVideos(videos);
  } catch (error) {
    const status = error?.response?.status;

    if (status === 401) {
      setVideosError("Your session expired. Please sign in again.");
    } else if (status === 403) {
      setVideosError("Please sign in with a Marketing Team account.");
    } else {
      setVideosError("Could not load videos. Please try again.");
    }
  } finally {
    setVideosLoading(false);
  }
}


async function handleCreateCampaign(event) {
  event.preventDefault();
  setCampaignFormError("");

  if (!campaignForm.name.trim()) {
    setCampaignFormError("Please enter a campaign name.");
    return;
  }

  setSavingCampaign(true);

  try {
    await api.post("/api/marketing/campaigns", {
      ...campaignForm,
      name: campaignForm.name.trim(),
      reach: Number(campaignForm.reach),
      engagement: Number(campaignForm.engagement),
      spend: Number(campaignForm.spend),
      conversions: Number(campaignForm.conversions),
      revenue: Number(campaignForm.revenue),
    });

    const response = await api.get("/api/marketing/dashboard");
    setStats(response.data.stats);
    setCampaigns(response.data.campaigns ?? []);
    setCampaignForm({
      name: "",
      platform: "YouTube",
      status: "Planning",
      reach: 0,
      engagement: 0,
      spend: 0,
      conversions: 0,
      revenue: 0,
      description: "",
    });
    setShowCampaignForm(false);
    setNotice("Campaign saved successfully to PostgreSQL.");
  } catch (error) {
    setCampaignFormError(
      error?.response?.data?.detail ||
        "Unable to save campaign. Please check your login and backend."
    );
  } finally {
    setSavingCampaign(false);
  }
}

  function logout() {
    ["creatoriq_token", "creatoriq_user"].forEach((key) => {
      localStorage.removeItem(key);
      sessionStorage.removeItem(key);
    });

    navigate("/login", { replace: true });
  }

const visible =
  filter === "All campaigns"
    ? campaigns
    : campaigns.filter(
        (campaign) => campaign.status === filter
      );
const topCampaigns = [...campaigns]
  .sort((a, b) => (b.reach || 0) - (a.reach || 0))
  .slice(0, 5);

const maxReach = Math.max(
  1,
  ...topCampaigns.map((campaign) => campaign.reach || 0)
);
const chartCampaigns = [...campaigns]
  .sort((a, b) => (b.reach || 0) - (a.reach || 0))
  .slice(0, 6);

const maxChartReach = Math.max(
  1,
  ...chartCampaigns.map((campaign) => campaign.reach || 0)
);

const maxChartEngagement = Math.max(
  1,
  ...chartCampaigns.map((campaign) => campaign.engagement || 0)
);

const maxChartConversions = Math.max(
  1,
  ...chartCampaigns.map((campaign) => campaign.conversions || 0)
);

const contentTypeStyles = {
  Video: "content-video",
  Image: "content-image",
  "Reels/Shorts": "content-reel",
  Carousel: "content-carousel",
};

const contentTypes = [
  "Video",
  "Image",
  "Reels/Shorts",
  "Carousel",
];

const contentBreakdown = contentTypes.map((type) => {
  const saved = contentMix.breakdown.find(
    (item) => item.content_type === type
  );

  return {
    content_type: type,
    count: saved?.count ?? 0,
    percentage: saved?.percentage ?? 0,
  };
});

const contentGradient = (() => {
  const colors = {
    Video: "#ed795d",
    Image: "#8c6adf",
    "Reels/Shorts": "#29a995",
    Carousel: "#e7b54a",
  };

  let start = 0;

  const stops = contentBreakdown.map((item) => {
    const end = start + item.percentage;
    const stop = `${colors[item.content_type]} ${start}% ${end}%`;
    start = end;
    return stop;
  });

  return `conic-gradient(${stops.join(", ")})`;
})();

const chartX = (index) =>
  chartCampaigns.length <= 1
    ? 300
    : (index * 600) / (chartCampaigns.length - 1);

const chartY = (value, maximum) =>
  180 - ((Number(value) || 0) / maximum) * 160;
  return (
    <main className="mkt-shell" id="marketing-overview">
      <aside className="mkt-sidebar">
        <a className="mkt-brand" href="#marketing-overview">
          <span className="mkt-brand-symbol">◈</span>
          <span>
            Creator<span>IQ</span>
          </span>
        </a>

        <div className="mkt-user-card">
          <span className="mkt-user-avatar">{name.charAt(0).toUpperCase()}</span>
          <span>
            <strong>{name}</strong>
            <small>Marketing workspace</small>
          </span>
          <span>⌄</span>
        </div>

        <p className="mkt-nav-caption">CAMPAIGN STUDIO</p>

        <nav className="mkt-nav">
          <a className="active" href="#marketing-overview"><span>▦</span>Dashboard</a>
          <a href="#mkt-campaigns">
  <span>◈</span>Campaigns <b>{stats?.total_campaigns ?? 0}</b>
</a>
          <a href="#mkt-creators"><span>♙</span>Influencers</a>
          <a href="#mkt-content"><span>▤</span>Content</a>
          <a href="#mkt-performance"><span>⌁</span>Analytics</a>
          <a href="#mkt-reports"><span>▧</span>Reports</a>
          <a href="#mkt-brand-deals"><span>◇</span>Brand deals</a>
        </nav>

        <p className="mkt-nav-caption mkt-preferences">PREFERENCES</p>

        <nav className="mkt-nav">
          <a href="#mkt-settings"><span>⚙</span>Settings</a>
          <button onClick={logout}><span>↪</span>Sign out</button>
        </nav>

        <div className="mkt-sidebar-note">
          <span>✳</span>
          <strong>Make the next move count.</strong>
          <p>Turn creator partnerships into meaningful brand growth.</p>
          <a href="#mkt-campaigns">Explore campaigns ↗</a>
        </div>
      </aside>

      <section className="mkt-main">
        <header className="mkt-header">
          <div>
            <div className="mkt-eyebrow">
              MARKETING WORKSPACE <span>/</span> OVERVIEW
            </div>
            <h1>
              Good to see you, {name.split(" ")[0]} <span>✳</span>
            </h1>
            <p>Plan better campaigns, understand your reach, and grow brand impact.</p>
          </div>

          <div className="mkt-header-tools">
            <label className="mkt-search">
              <span>⌕</span>
              <input
                placeholder="Search campaigns, influencers..."
                aria-label="Search campaigns and influencers"
              />
            </label>

            <select
              value={period}
              onChange={(event) => setPeriod(event.target.value)}
              aria-label="Dashboard period"
            >
              <option>Last 30 Days</option>
              <option>Last 7 Days</option>
              <option>Last 90 Days</option>
            </select>

            <button className="mkt-notification" aria-label="Notifications">
              ♧<i />
            </button>
            <span className="mkt-header-avatar">{name.charAt(0).toUpperCase()}</span>
          </div>
        </header>

        {dashboardLoading && (
          <p role="status">Loading campaign data...</p>
        )}

        {dashboardError && (
          <p role="alert" style={{ color: "#c0392b" }}>
            {dashboardError}
          </p>
        )}

        <section className="mkt-hero">
          <img
            src="/marketing-campaign-hero.png"
            alt="Marketing team reviewing creator campaigns and analytics"
          />
          <div className="mkt-hero-shade" />
          <div className="mkt-hero-copy">
            <span className="mkt-hero-kicker">IDEAS INTO IMPACT</span>
            <h2>Better stories.<br /><em>Bigger reach.</em></h2>
            <p>Bring creators, campaigns, and brand goals into one thoughtful workspace.</p>
            <button
              onClick={() =>
                document.getElementById("mkt-campaigns")?.scrollIntoView({
                  behavior: "smooth",
                })
              }
            >
              View campaigns <span>→</span>
            </button>
          </div>
<div className="mkt-hero-chip">
  <span>↗</span>
  <strong>{formatCompact(stats?.total_reach)}</strong>
  <small>total campaign reach</small>
</div>
        </section>

        <div className="mkt-section-heading" id="mkt-performance">
          <div>
            <h2>Campaign pulse</h2>
            <p>Key results across your marketing workspace.</p>
          </div>
          <span className="mkt-period-pill">◷ &nbsp; {period}</span>
        </div>

       
        <div className="mkt-stat-grid">
          {[
            [
              "Total campaigns",
              stats?.total_campaigns ?? 0,
              `${stats?.active_campaigns ?? 0} active`,
              "coral",
            ],
            [
              "Total reach",
              formatCompact(stats?.total_reach),
              "Across saved campaigns",
              "teal",
            ],
            [
              "Total engagement",
              formatCompact(stats?.total_engagement),
              "Across saved campaigns",
              "violet",
            ],
            [
              "Total spend",
              formatCurrency(stats?.total_spend),
              "Recorded campaign spend",
              "gold",
            ],
            [
              "Revenue / spend",
              stats?.roi == null ? "—" : `${stats.roi}x`,
              "Calculated from recorded revenue",
              "blue",
            ],
          ].map(([label, value, note, tone], index) => (
            <article className="mkt-stat-card" key={label}>
              <div>
                <span>{label}</span>
                <i className={`mkt-icon-${tone}`}>
                  {["◈", "◎", "♡", "₹", "↗"][index]}
                </i>
              </div>
              <strong>{value}</strong>
              <small className="mkt-muted">{note}</small>
            </article>
          ))}
        </div>

        <div className="mkt-analytics-grid">
          <section className="mkt-panel">
            <div className="mkt-panel-heading">
              <div>
              <h3>Campaign performance</h3>
<p>Compare reach, engagement, and conversions across saved campaigns.</p>
              </div>
              <button className="mkt-more" aria-label="More performance options">···</button>
            </div>

<div className="mkt-chart-legend">
  <span><i className="legend-reach" />Reach</span>
  <span><i className="legend-engagement" />Engagement</span>
  <span><i className="legend-conversion" />Conversions</span>
</div>

            <div className="mkt-line-chart">
              <div className="mkt-chart-y">
                <span>10</span><span>8</span><span>6</span>
                <span>4</span><span>2</span><span>0</span>
              </div>

              <div className="mkt-chart-plot">
                {[0, 1, 2, 3, 4, 5].map((number) => (
                  <i
                    className="mkt-grid-line"
                    key={number}
                    style={{ top: `${number * 20}%` }}
                  />
                ))}

                <svg
                  viewBox="0 0 600 190"
                  preserveAspectRatio="none"
                  role="img"
                  aria-label="Illustrative campaign performance trend"
                >
                  
                  {chartCampaigns.length > 0 && (
                    <>
                      <polyline
                        points={chartCampaigns
                          .map(
                            (campaign, index) =>
                              `${chartX(index)},${chartY(
                                campaign.reach,
                                maxChartReach
                              )}`
                          )
                          .join(" ")}
                        fill="none"
                        stroke="#ed795d"
                        strokeWidth="3.5"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />

                      <polyline
                        points={chartCampaigns
                          .map(
                            (campaign, index) =>
                              `${chartX(index)},${chartY(
                                campaign.engagement,
                                maxChartEngagement
                              )}`
                          )
                          .join(" ")}
                        fill="none"
                        stroke="#8c6adf"
                        strokeWidth="3"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />

                      <polyline
                        points={chartCampaigns
                          .map(
                            (campaign, index) =>
                              `${chartX(index)},${chartY(
                                campaign.conversions,
                                maxChartConversions
                              )}`
                          )
                          .join(" ")}
                        fill="none"
                        stroke="#29a995"
                        strokeWidth="3"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />

                      {chartCampaigns.map((campaign, index) => (
                        <circle
                          key={campaign.id}
                          cx={chartX(index)}
                          cy={chartY(campaign.reach, maxChartReach)}
                          r="4"
                          fill="#ed795d"
                        />
                      ))}
                    </>
                  )}

                </svg>

<div className="mkt-chart-x">
  {chartCampaigns.map((campaign) => (
    <span key={campaign.id} title={campaign.name}>
      {campaign.name.length > 12
        ? `${campaign.name.slice(0, 12)}…`
        : campaign.name}
    </span>
  ))}
</div>
              </div>
            </div>
          </section>

          <section className="mkt-panel mkt-top-campaigns">
            <div className="mkt-panel-heading">
              <div>
                <h3>Top performing campaigns</h3>
                <p>Ranked by estimated reach.</p>
              </div>
            </div>


            {topCampaigns.length === 0 ? (
              <p>No campaigns saved yet.</p>
            ) : (
              topCampaigns.map((campaign, index) => (
                <div className="mkt-rank-row" key={campaign.id}>
                  <span>{campaign.name}</span>
                  <div>
                    <i
                      className={
                        [
                          "bar-coral",
                          "bar-violet",
                          "bar-teal",
                          "bar-gold",
                          "bar-blue",
                        ][index]
                      }
                      style={{
                        width: `${((campaign.reach || 0) / maxReach) * 100}%`,
                      }}
                    />
                  </div>
                  <b>{formatCompact(campaign.reach)}</b>
                </div>
              ))
            )}
          </section>
        </div>

        <div className="mkt-bottom-grid">
          <section className="mkt-panel mkt-campaign-table" id="mkt-campaigns">
 
<div className="mkt-panel-heading">
  <div>
    <h3>Recent campaigns</h3>
    <p>Keep every collaboration moving.</p>
  </div>

  <button
    type="button"
    className="mkt-view-all"
    onClick={() => setShowCampaignForm((current) => !current)}
  >
    {showCampaignForm ? "Cancel" : "+ Add campaign"}
  </button>
</div>

{showCampaignForm && (
  <form
    onSubmit={handleCreateCampaign}
    style={{
      display: "grid",
      gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
      gap: 12,
      padding: 16,
      marginBottom: 20,
      border: "1px solid #eee",
      borderRadius: 12,
    }}
  >
    <input
      required
      maxLength={200}
      placeholder="Campaign name"
      value={campaignForm.name}
      onChange={(e) =>
        setCampaignForm({ ...campaignForm, name: e.target.value })
      }
    />

    <select
      value={campaignForm.platform}
      onChange={(e) =>
        setCampaignForm({ ...campaignForm, platform: e.target.value })
      }
    >
      <option>YouTube</option>
      <option>Instagram</option>
      <option>Facebook</option>
      <option>TikTok</option>
      <option>Other</option>
    </select>

    <select
      value={campaignForm.status}
      onChange={(e) =>
        setCampaignForm({ ...campaignForm, status: e.target.value })
      }
    >
      <option>Planning</option>
      <option>Active</option>
      <option>Completed</option>
    </select>

    {[
      ["reach", "Reach"],
      ["engagement", "Engagement"],
      ["spend", "Spend (₹)"],
      ["conversions", "Conversions"],
      ["revenue", "Revenue (₹)"],
    ].map(([field, label]) => (
      <label key={field} style={{ display: "grid", gap: 6 }}>
        <span>{label}</span>
        <input
          type="number"
          min="0"
          step={field === "spend" || field === "revenue" ? "0.01" : "1"}
          value={campaignForm[field]}
          onChange={(e) =>
            setCampaignForm({
              ...campaignForm,
              [field]: e.target.value,
            })
          }
        />
      </label>
    ))}

    <textarea
      placeholder="Description (optional)"
      value={campaignForm.description}
      onChange={(e) =>
        setCampaignForm({ ...campaignForm, description: e.target.value })
      }
      style={{ gridColumn: "1 / -1", minHeight: 70 }}
    />

    {campaignFormError && (
      <p role="alert" style={{ color: "#c0392b", gridColumn: "1 / -1" }}>
        {campaignFormError}
      </p>
    )}

    <button type="submit" disabled={savingCampaign}>
      {savingCampaign ? "Saving..." : "Save campaign"}
    </button>
  </form>
)}


            <div className="mkt-table-toolbar">
              <span>CAMPAIGN PORTFOLIO</span>
              <select value={filter} onChange={(event) => setFilter(event.target.value)} aria-label="Filter campaigns">
                <option>All campaigns</option>
                <option>Active</option>
                <option>Completed</option>
                <option>Planning</option>
              </select>
            </div>

            <div className="mkt-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>CAMPAIGN</th><th>PLATFORM</th><th>REACH</th>
                    <th>ENGAGEMENT</th><th>SPEND</th><th>STATUS</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((campaign) => (
                    <tr key={campaign.id}>
                      <td>
                        <span className={`mkt-campaign-avatar ${campaign.tone}`}>
                          {campaign.name.charAt(0)}
                        </span>
                        <span className="mkt-campaign-name">
                          <strong>{campaign.name}</strong>
                          <small>Campaign #{campaign.id}</small>
                        </span>
                      </td>
                      <td>{campaign.platform}</td>
                      <td>{formatCompact(campaign.reach)}</td>
<td>{formatCompact(campaign.engagement)}</td>
<td>{formatCurrency(campaign.spend)}</td>
                      <td>
                        <span className={`mkt-status status-${campaign.status.toLowerCase()}`}>
                          {campaign.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

<p className="mkt-demo-note">
  Campaign figures are loaded from the backend database.
</p>
          </section>

          <div className="mkt-side-panels">
            <section className="mkt-panel" id="mkt-content">
              <div className="mkt-panel-heading">
                <div>
                  <h3>Content mix</h3>
                  <p>Format distribution across campaigns.</p>
                </div>
              </div>


              <div className="mkt-donut-layout">
                <div
                  className="mkt-donut"
                  style={{
                    background:
                      contentMix.total_posts > 0
                        ? contentGradient
                        : "#e9e6f0",
                  }}
                >
                  <div>
                    <strong>{contentMix.total_posts}</strong>
                    <small>total posts</small>
                  </div>
                </div>

                <div className="mkt-content-legend">
                  {contentBreakdown.map((item) => (
                    <span key={item.content_type}>
                      <i
                        className={
                          contentTypeStyles[item.content_type]
                        }
                      />
                      {item.content_type}
                      <b>{item.percentage}%</b>
                    </span>
                  ))}
                </div>
              </div>

              {contentMixError && (
                <p role="alert" style={{ color: "#c0392b" }}>
                  {contentMixError}
                </p>
              )}

            </section>

            <section className="mkt-panel" id="mkt-creators">
              <div className="mkt-panel-heading">
                <div>
                  <h3>Audience by location</h3>
                  <p>
  Audience distribution by country ·{" "}
  {audienceData.total_audience.toLocaleString()} total
</p>
                </div>
              </div>


<div className="mkt-audience-list">
  {audienceData.locations.length === 0 ? (
    <p>
      {audienceError || "No audience records available yet."}
    </p>
  ) : (
    audienceData.locations.map((location) => (
      <div
        className="mkt-audience-row"
        key={location.country}
      >
        <span>{location.country}</span>

        <div className="mkt-audience-track">
          <i
            style={{
              width: `${Math.min(
                100,
                Math.max(0, location.percentage)
              )}%`,
            }}
          />
        </div>

        <b>{location.percentage}%</b>
      </div>
    ))
  )}
</div>
            </section>
          </div>
        </div>

        {/* YouTube Channel Analytics */}
        <section className="mkt-panel" id="mkt-youtube" style={{ marginTop: 24 }}>
          <div className="mkt-panel-heading">
            <div>
              <h3>YouTube Channel Analytics</h3>
              <p>Retrieve live public statistics for a YouTube channel.</p>
            </div>
            <span className="mkt-period-pill">Live public data</span>
          </div>

          <form
            onSubmit={fetchYoutubeChannel}
            style={{
              display: "flex",
              gap: 12,
              flexWrap: "wrap",
              margin: "20px 0",
            }}
          >
            <input
              type="text"
              value={channelId}
              onChange={(event) => setChannelId(event.target.value)}
              placeholder="Enter YouTube channel ID (starts with UC)"
              aria-label="YouTube channel ID"
              style={{
                flex: "1 1 280px",
                minWidth: 0,
                padding: 12,
                border: "1px solid #ddd",
                borderRadius: 8,
              }}
            />

            <button type="submit" disabled={youtubeLoading}>
              {youtubeLoading ? "Loading..." : "Fetch statistics"}
            </button>
          </form>

          {youtubeError && <p role="alert" style={{ color: "#c0392b" }}>{youtubeError}</p>}

          {youtubeChannel && (
            <div style={{ marginTop: 20 }}>
              <h3>{youtubeChannel.title}</h3>
              <p>{youtubeChannel.description}</p>

              <div className="mkt-stat-grid">
                {[
                  ["Channel views", youtubeChannel.views ?? "Unavailable"],
                  ["Subscribers", youtubeChannel.subscribers ?? "Hidden"],
                  ["Videos", youtubeChannel.video_count ?? "Unavailable"],
                ].map(([label, value]) => (
                  <article className="mkt-stat-card" key={label}>
                    <div><span>{label}</span></div>
                    <strong>
                      {Number.isFinite(Number(value)) && value !== ""
                        ? Number(value).toLocaleString()
                        : value}
                    </strong>
                    <small className="mkt-positive">YouTube public statistics</small>
                  </article>
                ))}
              </div>
            </div>
          )}
          
        </section>
        {/* Recent YouTube Videos */}
        <section className="mkt-panel" id="mkt-youtube-videos" style={{ marginTop: 24 }}>
          <div className="mkt-panel-heading">
            <div>
              <h3>Recent YouTube Videos</h3>
              <p>Explore the latest public videos from this channel.</p>
            </div>

            <button
              type="button"
              onClick={fetchYoutubeVideos}
              disabled={videosLoading || !channelId.trim()}
            >
              {videosLoading ? "Loading..." : "Load recent videos"}
            </button>
          </div>

          {videosError && (
            <p role="alert" style={{ color: "#c0392b" }}>
              {videosError}
            </p>
          )}

          {!videosLoading && youtubeVideos.length === 0 && !videosError && (
            <p style={{ marginTop: 16 }}>
              Enter a channel ID above, then click "Load recent videos".
            </p>
          )}

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
              gap: 18,
              marginTop: 20,
            }}
          >
            {youtubeVideos.map((video, index) => {
              const videoId =
                video.video_id ?? video.id?.videoId ?? video.id;

              const title = video.title ?? "Untitled video";
              const thumbnail =
                video.thumbnail ??
                video.thumbnail_url ??
                video.thumbnails?.medium?.url ??
                video.thumbnails?.default?.url;

              const views = video.views ?? video.view_count;
              const likes = video.likes ?? video.like_count;
              const comments = video.comments ?? video.comment_count;
              const published = video.published_at ?? video.publishedAt;

              return (
                <article
                  key={videoId ?? index}
                  style={{
                    border: "1px solid #eee",
                    borderRadius: 12,
                    overflow: "hidden",
                    paddingBottom: 14,
                  }}
                >
                  {thumbnail && (
                    <img
                      src={thumbnail}
                      alt=""
                      loading="lazy"
                      style={{
                        width: "100%",
                        aspectRatio: "16 / 9",
                        objectFit: "cover",
                        display: "block",
                      }}
                    />
                  )}

                  <div style={{ padding: "12px 14px" }}>
                    <h4 style={{ margin: "0 0 10px" }}>{title}</h4>

                    {views != null && (
                      <p>Views: {Number(views).toLocaleString()}</p>
                    )}

                    {likes != null && (
                      <p>Likes: {Number(likes).toLocaleString()}</p>
                    )}

                    {comments != null && (
                      <p>Comments: {Number(comments).toLocaleString()}</p>
                    )}

                    {published && (
                      <p>
                        Published:{" "}
                        {new Date(published).toLocaleDateString()}
                      </p>
                    )}

                    {videoId && (
                      <a
                        href={`https://www.youtube.com/watch?v=${encodeURIComponent(
                          videoId
                        )}`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Watch on YouTube ↗
                      </a>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        </section>


        <footer className="mkt-footer">
          CreatorIQ <span>·</span> Better partnerships. Clearer impact.
        </footer>

        <p className="mkt-api-notice" role="status">{notice}</p>
      </section>
    </main>
  );
}
