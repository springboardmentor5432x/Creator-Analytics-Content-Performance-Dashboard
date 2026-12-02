import { useEffect, useMemo, useState } from "react";
import api from "../api/axios";
import { useNavigate } from "react-router-dom";
import "../styles/RoleDashboards.css";

const dateLabel = (value) => value ? new Date(value).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—";
const toneFor = (value) => ["lavender", "blue", "peach", "mint"][Math.abs(Number(value) || 0) % 4];

export default function AdminDashboard() {
  const navigate = useNavigate();
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("All");
  const [statusFilter, setStatusFilter] = useState("All");
  const [contentRows, setContentRows] = useState([]);
  const [integrationRows, setIntegrationRows] = useState([]);
  const [report, setReport] = useState(null);
  const [supportError, setSupportError] = useState("");

  const loadDashboard = async () => {
    try {
      setError("");
      const response = await api.get("/api/admin/dashboard");
      setDashboard(response.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to load administrator data. Please retry.");
    } finally {
      setLoading(false);
    }
  };
  const loadAdminSections = async () => {
    try {
      const [contentRes, integrationRes, reportRes] = await Promise.all([
        api.get("/api/admin/content"), api.get("/api/admin/integrations"), api.get("/api/admin/reports")
      ]);
      setContentRows(contentRes.data || []);
      setIntegrationRows(integrationRes.data || []);
      setReport(reportRes.data || null);
      setSupportError("");
    } catch (err) {
      setSupportError(err.response?.data?.detail || "Some administrator sections could not be loaded.");
    }
  };
  useEffect(() => { loadDashboard(); loadAdminSections(); }, []);

  const toggleUserStatus = async (target) => {
    const nextStatus = !target.is_active;
    const action = nextStatus ? "activate" : "deactivate";
    if (!window.confirm(`Are you sure you want to ${action} ${target.name}?`)) return;
    try {
      await api.patch(`/api/admin/users/${target.id}/status`, { is_active: nextStatus });
      await loadDashboard();
    } catch (err) {
      setError(err.response?.data?.detail || `Could not ${action} this account.`);
    }
  };

  const stats = dashboard?.stats || {};
  const recentUsers = (dashboard?.recent_users || []).filter(u =>
    `${u.name || ""} ${u.email || ""} ${u.role || ""}`.toLowerCase().includes(search.toLowerCase())
    && (roleFilter === "All" || u.role === roleFilter)
    && (statusFilter === "All" || (statusFilter === "Active" ? u.is_active : !u.is_active))
  );
  const roleRows = Object.entries(dashboard?.role_counts || {}).sort((a,b)=>b[1]-a[1]);
  const roleTotal = roleRows.reduce((sum,row)=>sum+row[1],0);
  const usageRows = dashboard?.platform_usage || [];
  const growthRows = dashboard?.user_growth || [];
  const activities = dashboard?.recent_activity || [];
  const maxGrowth = Math.max(1, ...growthRows.map(r => r.total || 0));

  const user = useMemo(() => {
    try { return JSON.parse(localStorage.getItem("creatoriq_user") || sessionStorage.getItem("creatoriq_user") || "{}"); }
    catch { return {}; }
  }, []);
  const name = user.name || user.full_name || (user.email ? user.email.split("@")[0] : "Administrator");

function logout() {
  localStorage.removeItem("creatoriq_token");
  localStorage.removeItem("creatoriq_user");

  sessionStorage.removeItem("creatoriq_token");
  sessionStorage.removeItem("creatoriq_user");

  navigate("/login", { replace: true });
}

  return <main className="rd-shell admin-theme">
    <aside className="rd-sidebar">
      <a className="rd-brand" href="/admin-dashboard"><span className="rd-brand-mark admin-mark">✦</span> Creator<span>IQ</span></a>
      <div className="rd-workspace"><div className="rd-avatar admin-avatar">{name.charAt(0).toUpperCase()}</div><div><strong>{name}</strong><small>System administration</small></div><span className="rd-chevron">⌄</span></div>
      <div className="rd-nav-label">CONTROL CENTER</div>
      <nav className="rd-nav">
        <a className="active" href="#admin-overview"><span>▦</span> Overview</a>
        <a href="#admin-users"><span>♙</span> User management <b>{stats.total_users ?? 0}</b></a>
        <a href="#admin-content"><span>▤</span> Content monitoring</a>
        <a href="#admin-integrations"><span>⌘</span> Platform integrations</a>
        <a href="#admin-analytics"><span>⌁</span> Analytics overview</a>
        <a href="#admin-reports"><span>▧</span> Reports</a>
        <a href="#admin-settings"><span>⚙</span> System settings</a>
        <a href="#admin-activity"><span>◷</span> Activity logs</a>
      </nav>
      <div className="rd-nav-label rd-pref">ACCOUNT</div>
      <nav className="rd-nav"><a href="#admin-profile"><span>♙</span> My account</a><button onClick={logout}><span>↪</span> Sign out</button></nav>
      <div className="rd-side-promo admin-promo"><div className="rd-security-illustration"><span>⬡</span><i>✓</i></div><strong>Everything in balance.</strong><p>Monitor platform health and keep CreatorIQ running smoothly.</p><button onClick={() => document.getElementById("admin-activity")?.scrollIntoView({behavior:"smooth"})}>View system activity ↗</button></div>
    </aside>
    <section className="rd-main" id="admin-overview">
      <header className="rd-header"><div><div className="rd-eyebrow">SYSTEM CONTROL <span>/</span> OVERVIEW</div><h1>Welcome back, {name.split(" ")[0]} <span className="rd-title-spark">✦</span></h1><p>A clear view of platform activity, user health, and system performance.</p></div><div className="rd-header-tools"><label className="rd-search"><span>⌕</span><input placeholder="Search users, content..." value={search} onChange={(e) => setSearch(e.target.value)} /></label><button className="rd-date">◷ &nbsp; Last 30 days⌄</button><button className="rd-notice" aria-label="Notifications">♧<i /></button><span className="rd-header-user">{name.charAt(0).toUpperCase()}</span></div></header>
      <section className="rd-admin-hero"><div><span className="rd-kicker">YOUR PLATFORM, AT A GLANCE</span><h2>Secure, steady, <em>scaling.</em></h2><p>Keep an eye on your community, platform usage, and the small details that keep everything working.</p><div className="rd-health"><i/> All systems operational <span>·</span> Updated just now</div></div><div className="rd-admin-art"><img src="/admin-security-art.svg" alt="Security and platform operations illustration"/><div className="rd-admin-art-badge"><span>✓</span><div><strong>{stats.total_users ? `${Math.round((stats.active_users/stats.total_users)*100)}%` : "—"}</strong><small>active accounts</small></div></div></div></section>
      <div className="rd-section-head"><div><h2>Platform overview</h2><p>Key numbers across the CreatorIQ ecosystem.</p></div><button className="rd-text-button" onClick={() => document.getElementById("admin-analytics")?.scrollIntoView({behavior:"smooth"})}>System report ↗</button></div>
      {error && <div className="rd-panel" role="alert">{error} <button className="rd-text-button" onClick={loadDashboard}>Retry</button></div>}
      {loading && <div className="rd-panel">Loading live administrator data…</div>}
      <div className="rd-stat-grid rd-admin-stats">
        <article className="rd-stat"><div className="rd-stat-top"><span>Total users</span><i className="stat-blue">♙</i></div><strong>{stats.total_users ?? "—"}</strong><small className="rd-neutral">{stats.inactive_users ?? 0} inactive</small><div className="rd-stat-progress"><i style={{width:`${stats.total_users ? stats.active_users/stats.total_users*100 : 0}%`}}/></div></article>
        <article className="rd-stat"><div className="rd-stat-top"><span>Creators</span><i className="stat-purple">✦</i></div><strong>{stats.creators ?? 0}</strong><small className="rd-neutral">Registered creator accounts</small><div className="rd-mini-bars purple-bars">{[22,35,30,47,55,61,72,88].map((v,i)=><i key={i} style={{height:v+"%"}}/>)}</div></article>
        <article className="rd-stat"><div className="rd-stat-top"><span>Agencies</span><i className="stat-pink">♧</i></div><strong>{stats.agencies ?? 0}</strong><small className="rd-neutral">Registered agency accounts</small><div className="rd-stat-progress pink-progress"><i style={{width:`${stats.total_users ? stats.agencies/stats.total_users*100 : 0}%`}}/></div></article>
        <article className="rd-stat"><div className="rd-stat-top"><span>Marketing teams</span><i className="stat-orange">◈</i></div><strong>{stats.marketing_team ?? 0}</strong><small className="rd-neutral">Registered marketing accounts</small><div className="rd-stat-progress orange-progress"><i style={{width:`${stats.total_users ? stats.marketing_team/stats.total_users*100 : 0}%`}}/></div></article>
        <article className="rd-stat"><div className="rd-stat-top"><span>Active users</span><i className="stat-green">✓</i></div><strong>{stats.active_users ?? 0}</strong><small className="rd-neutral">{stats.inactive_users ?? 0} inactive accounts</small><div className="rd-mini-bars green-bars">{[40,46,43,58,64,69,81,94].map((v,i)=><i key={i} style={{height:v+"%"}}/>)}</div></article>
      </div>
      <div className="rd-chart-grid rd-admin-chart-grid" id="admin-analytics">
        <section className="rd-panel rd-performance"><div className="rd-panel-head"><div><h3>User growth</h3><p>New accounts grouped by registration week.</p></div><button className="rd-chip" onClick={loadDashboard}>Refresh ↻</button></div><div className="rd-legend"><span><i className="legend-red"/> Creators</span><span><i className="legend-purple"/> Agencies</span><span><i className="legend-blue"/> Marketing teams</span></div><div className="rd-line-chart"><div className="rd-y-labels"><span>{maxGrowth}</span><span>{Math.round(maxGrowth*.66)}</span><span>{Math.round(maxGrowth*.33)}</span><span>0</span></div><svg viewBox="0 0 620 190" preserveAspectRatio="none" role="img" aria-label="Database user registration growth"><line x1="0" y1="18" x2="620" y2="18" stroke="#eeeaf7" strokeDasharray="4 5"/><line x1="0" y1="68" x2="620" y2="68" stroke="#eeeaf7" strokeDasharray="4 5"/><line x1="0" y1="118" x2="620" y2="118" stroke="#eeeaf7" strokeDasharray="4 5"/><line x1="0" y1="168" x2="620" y2="168" stroke="#eeeaf7" strokeDasharray="4 5"/>{["creator","agency","marketing_team"].map((role,index)=>{const color=["#ef6475","#a45be8","#3b82f6"][index];const pts=growthRows.map((r,i)=>`${growthRows.length<=1?310:i*620/(growthRows.length-1)},${175-(Number(r[role]||0)/maxGrowth)*145}`).join(" ");return <polyline key={role} points={pts} fill="none" stroke={color} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>;})}</svg></div><div className="rd-x-labels">{growthRows.map((r,i)=><span key={i}>{r.label}</span>)}</div></section>
        <section className="rd-panel rd-usage-panel"><div className="rd-panel-head"><div><h3>Platform usage</h3><p>Campaign records grouped by platform.</p></div><button className="rd-more" aria-label="Refresh platform usage" onClick={loadDashboard}>↻</button></div><div className="rd-usage-bars">{usageRows.slice(0,5).map((p,i)=><div key={p.platform}><span className={"rd-usage-bar "+["usage-violet","usage-blue","usage-cyan","usage-orange","usage-pink"][i]} style={{height:`${Math.max(8,(p.count/Math.max(1,...usageRows.map(x=>x.count)))*100)}%`}}/><small>{p.platform}</small></div>)}{usageRows.length===0 && <p>No campaign platform data.</p>}</div></section>
      </div>
      <div className="rd-bottom-grid rd-admin-bottom" id="admin-users">
        <section className="rd-panel rd-users-panel"><div className="rd-panel-head"><div><h3>User management</h3><p>Registered accounts. Role changes are not enabled by the current API.</p></div><div><select aria-label="Filter user role" value={roleFilter} onChange={e=>setRoleFilter(e.target.value)}><option>All</option><option value="creator">creator</option><option value="agency">agency</option><option value="marketing_team">marketing_team</option><option value="administrator">administrator</option></select> <select aria-label="Filter user status" value={statusFilter} onChange={e=>setStatusFilter(e.target.value)}><option>All</option><option>Active</option><option>Inactive</option></select> <button className="rd-text-button" onClick={()=>{loadDashboard();loadAdminSections();}}>Refresh users ↻</button></div></div><div className="rd-table-wrap"><table><thead><tr><th>USER</th><th>ROLE</th><th>JOINED</th><th>STATUS</th><th>ACTION</th></tr></thead><tbody>{recentUsers.map(u=><tr key={u.id}><td><div className="rd-person"><span className={"rd-person-avatar "+toneFor(u.id)}>{(u.name || "?").charAt(0)}</span><span><strong>{u.name}</strong><small>{u.email}</small></span></div></td><td><span className={"rd-role-tag role-"+String(u.role).toLowerCase().replace(" ","-").replace("_","-")}>{String(u.role).replace("_"," ")}</span></td><td>{dateLabel(u.created_at)}</td><td><span className={"rd-status "+(u.is_active?"status-active":"status-paused")}>{u.is_active ? "Active" : "Inactive"}</span></td><td><button className="rd-text-button" onClick={()=>toggleUserStatus(u)}>{u.is_active ? "Deactivate" : "Activate"}</button></td></tr>)}{!loading && recentUsers.length===0 && <tr><td colSpan="5">No user records found.</td></tr>}</tbody></table></div></section>
        <section className="rd-panel rd-activity-panel" id="admin-activity"><div className="rd-panel-head"><div><h3>Recent database events</h3><p>Account, campaign and content creation records; not a complete administrator audit trail.</p></div><span className="rd-live-tag"><i/> DATABASE RECORDS</span></div><div className="rd-activity-list">{activities.map(a=><div className="rd-activity" key={a.id}><span className={"rd-activity-icon "+a.tone}>{a.icon}</span><span><strong>{a.title}</strong><small>{dateLabel(a.created_at)}</small></span><span className="rd-activity-dot">↗</span></div>)}{activities.length===0 && <p>No recent records available.</p>}</div></section>
      </div>
      <section className="rd-panel" id="admin-content" style={{marginTop:18}}><div className="rd-panel-head"><div><h3>Content monitoring</h3><p>Saved content-post records. The current schema does not contain review/moderation status or moderation actions.</p></div><button className="rd-text-button" onClick={loadAdminSections}>Refresh content ↻</button></div><div className="rd-table-wrap"><table><thead><tr><th>CONTENT</th><th>TYPE</th><th>PLATFORM</th><th>CAMPAIGN</th><th>CREATOR USER ID</th><th>CREATED</th></tr></thead><tbody>{contentRows.filter(row=>`${row.title} ${row.platform} ${row.content_type}`.toLowerCase().includes(search.toLowerCase())).map(row=><tr key={row.id}><td>{row.title}</td><td>{row.content_type}</td><td>{row.platform}</td><td>{row.campaign_id ?? "—"}</td><td>{row.created_by}</td><td>{dateLabel(row.created_at)}</td></tr>)}{!contentRows.length && <tr><td colSpan="6">No content-post records found.</td></tr>}</tbody></table></div></section>
      <section className="rd-panel" id="admin-integrations" style={{marginTop:18}}><div className="rd-panel-head"><div><h3>Platform integrations</h3><p>Configuration status only. Credentials are never returned to the browser.</p></div><button className="rd-text-button" onClick={loadAdminSections}>Refresh status ↻</button></div><div className="rd-stat-grid">{integrationRows.map(item=><article className="rd-stat" key={item.platform}><div className="rd-stat-top"><span>{item.platform}</span><i className={item.configured?"stat-green":"stat-orange"}>{item.configured?"✓":"!"}</i></div><strong>{item.configured?"Configured":"Not configured"}</strong><small className="rd-neutral">{item.mode}</small></article>)}</div></section>
      <section className="rd-panel" id="admin-reports" style={{marginTop:18}}><div className="rd-panel-head"><div><h3>System report</h3><p>Current totals calculated from the application database.</p></div><button className="rd-text-button" onClick={loadAdminSections}>Refresh report ↻</button></div>{report && <div className="rd-stat-grid">{[["Users",report.total_users],["Active users",report.active_users],["Inactive users",report.inactive_users],["Campaigns",report.total_campaigns],["Content posts",report.total_content_posts],["Audience records",report.total_audience_records]].map(([label,value])=><article className="rd-stat" key={label}><span>{label}</span><strong>{value}</strong></article>)}</div>}<p className="rd-neutral">Source: {report?.source || "Waiting for report"}.</p></section>
      <section className="rd-panel" id="admin-settings" style={{marginTop:18}}><div className="rd-panel-head"><div><h3>System settings</h3><p>Protected configuration is intentionally read-only in this dashboard.</p></div></div><p>Database and authentication secrets remain in backend environment configuration. This interface does not expose or edit secrets.</p><p>Integration configuration can be reviewed in Platform integrations.</p></section>
      <section className="rd-panel" id="admin-profile" style={{marginTop:18}}><div className="rd-panel-head"><div><h3>Administrator account</h3><p>Signed-in administrator identity.</p></div></div><p>{name}</p></section>
      {supportError && <div className="rd-panel" role="alert" style={{marginTop:18}}>{supportError}</div>}
      <footer className="rd-footer">CreatorIQ <span>·</span> Thoughtful oversight. Better creator experiences.</footer>
    </section>
  </main>;
}
