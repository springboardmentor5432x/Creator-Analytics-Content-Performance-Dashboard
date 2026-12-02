import { useEffect, useMemo, useState } from "react";
import api from "../api/axios";
import { useNavigate } from "react-router-dom";
import "../styles/RoleDashboards.css";

const money = (value) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(Number(value || 0));
const compact = (value) => new Intl.NumberFormat("en-IN", { notation: "compact", maximumFractionDigits: 1 }).format(Number(value || 0));
const dateLabel = (value) => value ? new Date(value).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—";
const toneFor = (value) => ["lavender", "peach", "blue", "mint"][Math.abs(Number(value) || 0) % 4];

export default function AgencyDashboard() {
  const navigate = useNavigate();
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [campaignForm, setCampaignForm] = useState(null);
  const [editingCampaign, setEditingCampaign] = useState(null);
  const [savingCampaign, setSavingCampaign] = useState(false);
  const [campaignError, setCampaignError] = useState("");
  const [creatorStatus, setCreatorStatus] = useState("All");
  const [campaignStatus, setCampaignStatus] = useState("All");
  const [contentRows, setContentRows] = useState([]);
  const [report, setReport] = useState(null);
  const [supportError, setSupportError] = useState("");

  const loadDashboard = async () => {
    try {
      setError("");
      const response = await api.get("/api/agency/dashboard");
      setDashboard(response.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to load agency data. Please retry.");
    } finally {
      setLoading(false);
    }
  };
  const loadSupportingData = async () => {
    try {
      const [contentResponse, reportResponse] = await Promise.all([
        api.get("/api/agency/content"), api.get("/api/agency/reports")
      ]);
      setContentRows(contentResponse.data || []);
      setReport(reportResponse.data || null);
      setSupportError("");
    } catch (err) {
      setSupportError(err.response?.data?.detail || "Some agency supporting data could not be loaded.");
    }
  };
  useEffect(() => { loadDashboard(); loadSupportingData(); }, []);

  const startNewCampaign = () => {
    setEditingCampaign(null);
    setCampaignError("");
    setCampaignForm({
      name: "", platform: "YouTube", status: "Planning",
      reach: 0, engagement: 0, spend: 0, conversions: 0, revenue: 0,
      description: ""
    });
  };

  const startEditCampaign = (campaign) => {
    setEditingCampaign(campaign.id);
    setCampaignError("");
    setCampaignForm({
      name: campaign.name || "", platform: campaign.platform || "YouTube",
      status: campaign.status || "Planning", reach: campaign.reach || 0,
      engagement: campaign.engagement || 0, spend: campaign.spend || 0,
      conversions: campaign.conversions || 0, revenue: campaign.revenue || 0,
      description: campaign.description || ""
    });
  };

  const saveCampaign = async (event) => {
    event.preventDefault();
    if (!campaignForm?.name.trim()) {
      setCampaignError("Campaign name is required.");
      return;
    }
    try {
      setSavingCampaign(true);
      setCampaignError("");
      const payload = {
        ...campaignForm,
        name: campaignForm.name.trim(),
        reach: Number(campaignForm.reach || 0),
        engagement: Number(campaignForm.engagement || 0),
        spend: Number(campaignForm.spend || 0),
        conversions: Number(campaignForm.conversions || 0),
        revenue: Number(campaignForm.revenue || 0)
      };
      if (editingCampaign) {
        await api.put(`/api/agency/campaigns/${editingCampaign}`, payload);
      } else {
        await api.post("/api/agency/campaigns", payload);
      }
      setCampaignForm(null);
      setEditingCampaign(null);
      await loadDashboard();
      await loadSupportingData();
    } catch (err) {
      setCampaignError(err.response?.data?.detail || "Could not save this campaign.");
    } finally {
      setSavingCampaign(false);
    }
  };

  const deleteCampaign = async (campaign) => {
    if (!window.confirm(`Delete campaign "${campaign.name}"? This cannot be undone.`)) return;
    try {
      await api.delete(`/api/agency/campaigns/${campaign.id}`);
      await loadDashboard();
      await loadSupportingData();
    } catch (err) {
      setCampaignError(err.response?.data?.detail || "Could not delete this campaign.");
    }
  };

  const creators = dashboard?.creators || [];
  const campaigns = dashboard?.campaigns || [];
  const stats = dashboard?.stats || {};
  const filteredCreators = creators.filter((c) =>
    `${c.name || ""} ${c.email || ""} ${c.niche || ""} ${c.location || ""}`.toLowerCase().includes(search.toLowerCase())
    && (creatorStatus === "All" || c.status === creatorStatus)
  );
  const filteredCampaigns = campaigns.filter((c) =>
    `${c.name || ""} ${c.platform || ""} ${c.status || ""}`.toLowerCase().includes(search.toLowerCase())
    && (campaignStatus === "All" || c.status === campaignStatus)
  );
  const platformRows = Object.entries(campaigns.reduce((acc, c) => {
    const key = c.platform || "Other"; acc[key] = (acc[key] || 0) + 1; return acc;
  }, {})).sort((a,b) => b[1]-a[1]);
  const platformTotal = platformRows.reduce((sum, row) => sum + row[1], 0);
  const platformColors = ["#8958f1", "#ef4d59", "#3179e6", "#29365f", "#77bde9"];
  const platformGradient = platformTotal ? `conic-gradient(${platformRows.map((row,i) => {
    const before = platformRows.slice(0,i).reduce((s,r)=>s+r[1],0) / platformTotal * 100;
    const after = before + row[1] / platformTotal * 100;
    return `${platformColors[i % platformColors.length]} ${before}% ${after}%`;
  }).join(",")})` : "#eeeaf5";
  const performanceRows = [...campaigns].sort((a,b) => new Date(a.created_at || 0)-new Date(b.created_at || 0)).slice(-8);
  const chartPoints = (key) => performanceRows.map((row,i) => {
    const max = Math.max(1, ...performanceRows.map(r => Number(r[key] || 0)));
    const x = performanceRows.length <= 1 ? 310 : i * (620/(performanceRows.length-1));
    const y = 175 - (Number(row[key] || 0)/max)*145;
    return `${x},${y}`;
  }).join(" ");

  const user = useMemo(() => {
    try { return JSON.parse(localStorage.getItem("creatoriq_user") || sessionStorage.getItem("creatoriq_user") || "{}"); }
    catch { return {}; }
  }, []);
  const name = dashboard?.agency?.name || user.name || user.full_name || (user.email ? user.email.split("@")[0] : "Growth Agency");

function logout() {
  localStorage.removeItem("creatoriq_token");
  localStorage.removeItem("creatoriq_user");

  sessionStorage.removeItem("creatoriq_token");
  sessionStorage.removeItem("creatoriq_user");

  navigate("/login", { replace: true });
}

  return <main className="rd-shell agency-theme">
    <aside className="rd-sidebar">
      <a className="rd-brand" href="/agency-dashboard"><span className="rd-brand-mark">✦</span> Creator<span>IQ</span></a>
      <div className="rd-workspace"><div className="rd-avatar agency-avatar">{name.charAt(0).toUpperCase()}</div><div><strong>{name}</strong><small>Agency workspace</small></div><span className="rd-chevron">⌄</span></div>
      <div className="rd-nav-label">WORKSPACE</div>
      <nav className="rd-nav">
        <a className="active" href="#agency-overview"><span>▦</span> Overview</a>
        <a href="#agency-creators"><span>♙</span> Creators <b>{creators.length}</b></a>
        <a href="#agency-campaigns"><span>◈</span> Campaigns</a>
        <a href="#agency-performance"><span>⌁</span> Analytics</a>
        <a href="#agency-library"><span>▤</span> Content library</a>
        <a href="#agency-reports"><span>▧</span> Reports</a>
        <a href="#agency-team"><span>♧</span> Team members</a>
      </nav>
      <div className="rd-nav-label rd-pref">PREFERENCES</div>
      <nav className="rd-nav"><a href="#agency-settings"><span>⚙</span> Settings</a><button onClick={logout}><span>↪</span> Sign out</button></nav>
      <div className="rd-side-promo agency-promo"><img src="/agency-team-art.svg" alt="" /><strong>Better work, together.</strong><p>Bring your next creator campaign to life.</p><button onClick={() => document.getElementById("agency-campaigns")?.scrollIntoView({behavior:"smooth"})}>Explore campaigns ↗</button></div>
    </aside>
    <section className="rd-main" id="agency-overview">
      <header className="rd-header"><div><div className="rd-eyebrow">AGENCY WORKSPACE <span>/</span> OVERVIEW</div><h1>Good morning, {name.split(" ")[0]} <span className="rd-title-spark">✦</span></h1><p>Your creators, campaigns, and performance — all in one place.</p></div><div className="rd-header-tools"><label className="rd-search"><span>⌕</span><input placeholder="Search creators, campaigns..." value={search} onChange={(e) => setSearch(e.target.value)} /></label><button className="rd-date">◷ &nbsp; Last 30 days⌄</button><button className="rd-notice" aria-label="Notifications">♧<i /></button><span className="rd-header-user">{name.charAt(0).toUpperCase()}</span></div></header>
      <section className="rd-agency-hero"><div className="rd-hero-copy"><span className="rd-kicker">MAKE EVERY PARTNERSHIP COUNT</span><h2>Great creators.<br/><em>Stronger campaigns.</em></h2><p>One clear view of the people and partnerships moving your brand forward.</p><button onClick={() => document.getElementById("agency-creators")?.scrollIntoView({behavior:"smooth"})}>Explore your creators <span>→</span></button></div><div className="rd-agency-art"><img src="/agency-team-art.svg" alt="Illustration of a team planning a creator campaign" /><div className="rd-art-note"><span>↗</span><strong>{stats.total_spend > 0 ? `${Math.round(((Number(stats.total_revenue || 0)-Number(stats.total_spend || 0))/Number(stats.total_spend))*100)}%` : "—"}</strong><small>campaign ROI</small></div></div><div className="rd-hero-orb rd-orb-a"/><div className="rd-hero-orb rd-orb-b"/></section>
      <div className="rd-section-head"><div><h2>Agency at a glance</h2><p>A quick pulse check on your portfolio.</p></div><button className="rd-text-button" onClick={() => document.getElementById("agency-performance")?.scrollIntoView({behavior:"smooth"})}>Full report ↗</button></div>
      {error && <div className="rd-panel" role="alert">{error} <button className="rd-text-button" onClick={loadDashboard}>Retry</button></div>}
      {loading && <div className="rd-panel">Loading live agency data…</div>}
      <div className="rd-stat-grid">
        <article className="rd-stat"><div className="rd-stat-top"><span>Total creators</span><i className="stat-purple">♙</i></div><strong>{stats.total_creators ?? "—"}</strong><small className="rd-neutral">{stats.active_creators ?? 0} active creators</small><div className="rd-stat-progress"><i style={{width:`${stats.total_creators ? (stats.active_creators/stats.total_creators)*100 : 0}%`}}/></div></article>
        <article className="rd-stat"><div className="rd-stat-top"><span>Total followers</span><i className="stat-blue">◎</i></div><strong>{stats.total_followers == null ? "—" : compact(stats.total_followers)}</strong><small className="rd-neutral">{stats.youtube_snapshot_creators || 0} creators with YouTube snapshots</small><div className="rd-stat-progress"><i style={{width: `${stats.total_creators ? Math.min(100, (stats.youtube_snapshot_creators || 0) / stats.total_creators * 100) : 0}%`}}/></div></article>
        <article className="rd-stat"><div className="rd-stat-top"><span>Total views</span><i className="stat-pink">◉</i></div><strong>{stats.total_views == null ? "—" : compact(stats.total_views)}</strong><small className="rd-neutral">Latest available YouTube channel snapshots</small><div className="rd-stat-progress"><i style={{width: `${stats.total_views ? 100 : 0}%`}}/></div></article>
        <article className="rd-stat"><div className="rd-stat-top"><span>Active campaigns</span><i className="stat-orange">◈</i></div><strong>{stats.active_campaigns ?? 0}</strong><small className="rd-neutral">{stats.total_campaigns ?? 0} total campaigns</small><div className="rd-stat-progress"><i style={{width:`${stats.total_campaigns ? (stats.active_campaigns/stats.total_campaigns)*100 : 0}%`}}/></div></article>
        <article className="rd-stat"><div className="rd-stat-top"><span>Total revenue</span><i className="stat-green">₹</i></div><strong>{money(stats.total_revenue)}</strong><small className="rd-neutral">Revenue entered in campaign records; not verified payments</small><div className="rd-stat-progress"><i style={{width:`${stats.total_revenue ? Math.min(100, Number(stats.total_revenue)/(Math.max(1,Number(stats.total_revenue)+Number(stats.total_spend||0)))*100) : 0}%`}}/></div></article>
      </div>
      <div className="rd-chart-grid" id="agency-performance">
        <section className="rd-panel rd-performance"><div className="rd-panel-head"><div><h3>Campaign records</h3><p>Saved campaign totals, ordered by creation date. This is not a historical time-series or live platform analytics.</p></div><span className="rd-chip">Recorded campaigns</span></div><div className="rd-legend"><span><i className="legend-purple"/> Reach</span><span><i className="legend-pink"/> Engagement</span><span><i className="legend-blue"/> Revenue</span></div><div className="rd-line-chart"><div className="rd-y-labels"><span>100%</span><span>75%</span><span>50%</span><span>0%</span></div><svg viewBox="0 0 620 190" preserveAspectRatio="none" role="img" aria-label="Campaign performance from database"><line x1="0" y1="18" x2="620" y2="18" stroke="#eeeaf7" strokeDasharray="4 5"/><line x1="0" y1="68" x2="620" y2="68" stroke="#eeeaf7" strokeDasharray="4 5"/><line x1="0" y1="118" x2="620" y2="118" stroke="#eeeaf7" strokeDasharray="4 5"/><line x1="0" y1="168" x2="620" y2="168" stroke="#eeeaf7" strokeDasharray="4 5"/>{performanceRows.length > 0 && <><polyline points={chartPoints("reach")} fill="none" stroke="#8b5cf6" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/><polyline points={chartPoints("engagement")} fill="none" stroke="#e653b7" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/><polyline points={chartPoints("revenue")} fill="none" stroke="#3b82f6" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/></>}</svg></div><div className="rd-x-labels">{performanceRows.map((c)=><span key={c.id} title={c.name}>{c.name.length > 10 ? `${c.name.slice(0,10)}…` : c.name}</span>)}</div></section>
        <section className="rd-panel rd-distribution"><div className="rd-panel-head"><div><h3>Campaign distribution</h3><p>Share of saved campaign records by selected platform (not connected social accounts).</p></div><button className="rd-more" aria-label="Refresh data" onClick={loadDashboard}>↻</button></div><div className="rd-donut-layout"><div className="rd-donut" style={{background:platformGradient}}><div><strong>{platformTotal}</strong><small>campaigns</small></div></div><div className="rd-platform-legend">{platformRows.length ? platformRows.map(([platform,count],i)=><span key={platform}><i style={{background:platformColors[i%platformColors.length]}}/>{platform}<b>{platformTotal ? Math.round(count/platformTotal*100) : 0}%</b></span>) : <span>No campaign records</span>}</div></div></section>
      </div>
      <section className="rd-panel rd-table-panel" id="agency-creators"><div className="rd-panel-head"><div><h3>Creators overview</h3><p>Registered creator accounts from the database.</p></div><div><select aria-label="Filter creator status" value={creatorStatus} onChange={e=>setCreatorStatus(e.target.value)}><option>All</option><option>Active</option><option>Inactive</option></select> <button className="rd-text-button" onClick={loadDashboard}>Refresh creators ↻</button></div></div><div className="rd-table-wrap"><table><thead><tr><th>CREATOR</th><th>EMAIL</th><th>NICHE</th><th>LOCATION</th><th>JOINED</th><th>STATUS</th></tr></thead><tbody>{filteredCreators.map(c=><tr key={c.id}><td><div className="rd-person"><span className={"rd-person-avatar "+toneFor(c.id)}>{(c.name || "?").charAt(0).toUpperCase()}</span><span><strong>{c.name}</strong><small>Creator account</small></span></div></td><td>{c.email}</td><td>{c.niche || "—"}</td><td>{c.location || "—"}</td><td>{dateLabel(c.created_at)}</td><td><span className={"rd-status "+(c.status==="Active"?"status-active":"status-paused")}>{c.status}</span></td></tr>)}{!loading && filteredCreators.length===0 && <tr><td colSpan="6">No creator records found.</td></tr>}</tbody></table></div></section>
      <div className="rd-bottom-grid" id="agency-campaigns"><section className="rd-panel"><div className="rd-panel-head"><div><h3>Campaign tracker</h3><p>Saved campaigns from the shared database.</p></div><div><select aria-label="Filter campaign status" value={campaignStatus} onChange={e=>setCampaignStatus(e.target.value)}><option>All</option><option>Planning</option><option>Active</option><option>Completed</option><option>Paused</option><option>Cancelled</option></select> <button className="rd-text-button" onClick={()=>{loadDashboard();loadSupportingData();}}>Refresh ↻</button> <button className="rd-text-button" onClick={startNewCampaign}>+ New campaign</button></div></div>
        {campaignError && <p role="alert" className="rd-neutral">{campaignError}</p>}
        {campaignForm && <form onSubmit={saveCampaign} style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(150px,1fr))",gap:10,padding:"14px",marginBottom:16,border:"1px solid #e8e2f4",borderRadius:12}}>
          <label>Campaign name<input required value={campaignForm.name} onChange={e=>setCampaignForm({...campaignForm,name:e.target.value})}/></label>
          <label>Platform<select value={campaignForm.platform} onChange={e=>setCampaignForm({...campaignForm,platform:e.target.value})}><option>YouTube</option><option>Instagram</option><option>Facebook</option><option>TikTok</option><option>X</option><option>LinkedIn</option><option>Other</option></select></label>
          <label>Status<select value={campaignForm.status} onChange={e=>setCampaignForm({...campaignForm,status:e.target.value})}><option>Planning</option><option>Active</option><option>Completed</option><option>Paused</option><option>Cancelled</option></select></label>
          {["reach","engagement","spend","conversions","revenue"].map(field=><label key={field}>{field[0].toUpperCase()+field.slice(1)}<input type="number" min="0" step="any" value={campaignForm[field]} onChange={e=>setCampaignForm({...campaignForm,[field]:e.target.value})}/></label>)}
          <label style={{gridColumn:"1/-1"}}>Description<input value={campaignForm.description} onChange={e=>setCampaignForm({...campaignForm,description:e.target.value})}/></label>
          <div style={{gridColumn:"1/-1",display:"flex",gap:8}}><button type="submit" disabled={savingCampaign}>{savingCampaign ? "Saving…" : editingCampaign ? "Save changes" : "Create campaign"}</button><button type="button" onClick={()=>{setCampaignForm(null);setEditingCampaign(null);setCampaignError("");}}>Cancel</button></div>
        </form>}
        <div className="rd-campaign-list">{filteredCampaigns.map(c=><article className="rd-campaign" key={c.id}><div className="rd-campaign-icon">✦</div><div className="rd-campaign-info"><strong>{c.name}</strong><small>{c.platform} · {dateLabel(c.created_at)}</small><div className="rd-progress"><i style={{width:`${stats.total_campaigns ? Math.min(100, (Number(c.reach || 0)/Math.max(1,Number(stats.total_reach || 0)))*100) : 0}%`}}/></div></div><div className="rd-campaign-side"><b>{compact(c.reach)}</b><small>reach</small><span className={"rd-status "+(["active","live"].includes(String(c.status).toLowerCase())?"status-active":"status-review")}>{c.status}</span><div style={{display:"flex",gap:6,marginTop:6}}><button type="button" className="rd-text-button" onClick={()=>startEditCampaign(c)}>Edit</button><button type="button" className="rd-text-button" onClick={()=>deleteCampaign(c)}>Delete</button></div></div></article>)}{!loading && filteredCampaigns.length===0 && <p>No campaign records found.</p>}</div></section><section className="rd-panel rd-insight-panel"><img src="/agency-insights-art.svg" alt="Campaign insights illustration"/><span className="rd-kicker">A LITTLE MORE CLARITY</span><h3>Find the next big win.</h3><p>Compare creator performance, spot rising channels, and plan your next partnership with confidence.</p><button onClick={() => document.getElementById("agency-performance")?.scrollIntoView({behavior:"smooth"})}>Explore insights ↗</button></section></div>
      <section className="rd-panel rd-table-panel" id="agency-library" style={{marginTop:18}}>
        <div className="rd-panel-head"><div><h3>Content library</h3><p>Saved content-post records from the database. Moderation status is not stored in the current schema.</p></div><button className="rd-text-button" onClick={loadSupportingData}>Refresh content ↻</button></div>
        {supportError && <p role="alert">{supportError}</p>}
        <div className="rd-table-wrap"><table><thead><tr><th>TITLE</th><th>TYPE</th><th>PLATFORM</th><th>CAMPAIGN ID</th><th>CREATED</th></tr></thead><tbody>{contentRows.map(row=><tr key={row.id}><td>{row.title}</td><td>{row.content_type}</td><td>{row.platform}</td><td>{row.campaign_id ?? "—"}</td><td>{dateLabel(row.created_at)}</td></tr>)}{!contentRows.length && <tr><td colSpan="5">No saved content posts found.</td></tr>}</tbody></table></div>
      </section>
      <section className="rd-panel" id="agency-reports" style={{marginTop:18}}>
        <div className="rd-panel-head"><div><h3>Campaign report</h3><p>Calculated from saved campaign records; revenue is user-entered campaign data.</p></div><button className="rd-text-button" onClick={loadSupportingData}>Refresh report ↻</button></div>
        {report && <div className="rd-stat-grid"><article className="rd-stat"><span>Campaigns</span><strong>{report.campaign_count}</strong></article><article className="rd-stat"><span>Total reach</span><strong>{compact(report.reach)}</strong></article><article className="rd-stat"><span>Engagement</span><strong>{compact(report.engagement)}</strong></article><article className="rd-stat"><span>Spend</span><strong>{money(report.spend)}</strong></article><article className="rd-stat"><span>Recorded revenue</span><strong>{money(report.recorded_revenue)}</strong></article></div>}
        <p className="rd-neutral">Source: {report?.source || "Waiting for database report"}. These totals do not represent verified transactions or live third-party platform metrics.</p>
      </section>
      <section className="rd-panel" id="agency-team" style={{marginTop:18}}><div className="rd-panel-head"><div><h3>Team members</h3><p>Agency membership management is not available in the current database model.</p></div></div><p>There is no agency-team membership table or agency-to-user assignment field in this project. This section is intentionally not populated with unrelated users.</p></section>
      <section className="rd-panel" id="agency-settings" style={{marginTop:18}}><div className="rd-panel-head"><div><h3>Agency settings</h3><p>Current saved agency profile.</p></div></div><p><strong>{dashboard?.agency?.name || name}</strong></p><p>{dashboard?.agency?.description || "No agency description saved."}</p><p>{dashboard?.agency?.location || "No agency location saved."}</p><p>{dashboard?.agency?.website_url || "No agency website saved."}</p></section>
      <footer className="rd-footer">CreatorIQ <span>·</span> Strong partnerships start with clear insights.</footer>
    </section>
  </main>;
}
