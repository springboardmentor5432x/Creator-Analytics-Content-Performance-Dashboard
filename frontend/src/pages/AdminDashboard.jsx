import { useCallback, useEffect, useState } from 'react';
import {
  Activity, AlertCircle, Bell, CheckCircle2, Database, KeyRound,
  RefreshCw, Settings2, Shield, ShieldCheck, Trash2, Users,
} from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api.js';
import { CHART_GRID_PROPS, CHART_TICK_STYLE, ChartTooltipCard, usePrefersReducedMotion } from '../chartTheme.jsx';

export default function AdminDashboard({ section, onToast, onNavigate }) {
  const reducedMotion = usePrefersReducedMotion();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [overview, setOverview] = useState(null);
  const [users, setUsers] = useState([]);
  const [userQuery, setUserQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [roles, setRoles] = useState([]);
  const [socialAccounts, setSocialAccounts] = useState([]);
  const [syncJobs, setSyncJobs] = useState([]);
  const [health, setHealth] = useState(null);
  const [errors, setErrors] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [security, setSecurity] = useState(null);
  const [config, setConfig] = useState(null);
  const [createForm, setCreateForm] = useState({
    full_name: '', email: '', password: '', role: 'creator', profile_name: '', focus_area: 'General',
  });

  const loadSection = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      if (section === 'Overview' || section === 'Admin overview') {
        const { data } = await api.get('/admin/overview');
        setOverview(data);
      } else if (section === 'User management') {
        const params = new URLSearchParams();
        if (userQuery.trim()) params.set('q', userQuery.trim());
        if (roleFilter) params.set('role', roleFilter);
        if (statusFilter) params.set('status', statusFilter);
        const { data } = await api.get(`/admin/users?${params.toString()}`);
        setUsers(data || []);
      } else if (section === 'Roles & permissions') {
        const { data } = await api.get('/admin/roles');
        setRoles(data.roles || []);
      } else if (section === 'Social accounts') {
        const { data } = await api.get('/admin/social-accounts');
        setSocialAccounts(data.accounts || []);
      } else if (section === 'Integration management' || section === 'System health') {
        const { data } = await api.get('/admin/system-health');
        setHealth(data);
      } else if (section === 'Sync monitoring') {
        const { data } = await api.get('/admin/sync-jobs');
        setSyncJobs(data.jobs || []);
      } else if (section === 'Error logs') {
        const { data } = await api.get('/admin/errors');
        setErrors(data.errors || []);
      } else if (section === 'Audit logs') {
        const { data } = await api.get('/admin/audit-logs');
        setAuditLogs(data.logs || []);
      } else if (section === 'Admin notifications') {
        const { data } = await api.get('/admin/notifications');
        setNotifications(data.notifications || []);
      } else if (section === 'Security settings') {
        const { data } = await api.get('/admin/security');
        setSecurity(data);
      } else if (section === 'Platform configuration') {
        const { data } = await api.get('/admin/config');
        setConfig(data);
      }
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not load admin section.');
    } finally {
      setLoading(false);
    }
  }, [section, userQuery, roleFilter, statusFilter]);

  useEffect(() => {
    loadSection();
  }, [loadSection]);

  const handleCreateUser = async (e) => {
    e.preventDefault();
    try {
      const { data } = await api.post('/admin/users', createForm);
      onToast?.(`Created ${data.role} account for ${data.email}.`);
      setCreateForm({ full_name: '', email: '', password: '', role: 'creator', profile_name: '', focus_area: 'General' });
      loadSection();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not create user.');
    }
  };

  const userAction = async (userId, actionPath, label) => {
    try {
      await api.post(`/admin/users/${userId}/${actionPath}`);
      onToast?.(`${label} completed.`);
      loadSection();
    } catch (err) {
      setError(err?.response?.data?.detail || `Failed to ${label.toLowerCase()}.`);
    }
  };

  const handleSoftDelete = async (u) => {
    if (!window.confirm(`Soft-delete ${u.email}? Audit records will be preserved.`)) return;
    await userAction(u.id, 'soft-delete', 'Soft-delete');
  };

  const handleResetPassword = async (u) => {
    try {
      const { data } = await api.post(`/admin/users/${u.id}/reset-password`, {});
      onToast?.(`Temporary password for ${u.email}: ${data.temporary_password}`);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Password reset failed.');
    }
  };

  const handleToggleSocial = async (acct) => {
    try {
      await api.post(`/admin/social-accounts/${acct.id}/toggle`);
      onToast?.(`Updated ${acct.platform} integration status.`);
      loadSection();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not toggle social account.');
    }
  };

  const handleJobAction = async (jobId, action) => {
    try {
      await api.post(`/admin/sync-jobs/${jobId}/${action}`);
      onToast?.(`Sync job #${jobId} ${action}ed.`);
      loadSection();
    } catch (err) {
      setError(err?.response?.data?.detail || `Could not ${action} job.`);
    }
  };

  const handleErrorResolve = async (errId, status) => {
    try {
      await api.patch(`/admin/errors/${errId}`, { resolution_status: status });
      onToast?.(`Error #${errId} marked ${status}.`);
      loadSection();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not update error status.');
    }
  };

  const handleSaveConfig = async (e) => {
    e.preventDefault();
    try {
      const { data } = await api.put('/admin/config', config);
      setConfig(data);
      onToast?.('Platform configuration saved.');
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not save configuration.');
    }
  };

  return (
    <section className="m2-page">
      {(section === 'Overview' || section === 'Admin overview') ? (
        <div className="welcome-row role-welcome">
          <div>
            <div className="welcome-eyebrow"><span className="welcome-dot" /> ENTERPRISE ADMIN</div>
            <h1>System Control Center<span className="wave">✦</span></h1>
            <p>Platform governance, user management, sync monitoring, and security controls across CreatorIQ.</p>
          </div>
          <div className="welcome-actions">
            <button className="secondary-button" onClick={loadSection} disabled={loading}>
              <RefreshCw size={15} className={loading ? 'spin' : ''} /> Refresh
            </button>
            <button className="primary-button" onClick={() => onNavigate?.('User management')}>
              <Users size={15} /> Manage users
            </button>
          </div>
        </div>
      ) : (
        <div className="m2-page-heading">
          <div>
            <div className="m2-eyebrow">ENTERPRISE ADMIN</div>
            <h1>{section}</h1>
            <p>Platform governance, user management, sync monitoring, and security controls.</p>
          </div>
          <button className="secondary-button" onClick={loadSection} disabled={loading}>
            <RefreshCw size={15} className={loading ? 'spin' : ''} /> Refresh
          </button>
        </div>
      )}

      {error && <div className="m2-error" role="alert"><AlertCircle size={16} /><span>{error}</span></div>}
      {loading && (
        <div className="loading-grid" aria-busy="true" aria-label="Loading admin section">
          <div className="skeleton kpi-skeleton" />
          <div className="skeleton kpi-skeleton" />
          <div className="skeleton kpi-skeleton" />
          <div className="skeleton kpi-skeleton" />
        </div>
      )}

      {(section === 'Overview' || section === 'Admin overview') && overview && (
        <>
          <div className="kpi-grid">
            <article className="kpi-card"><div className="kpi-top"><span>Total users</span><span className="kpi-icon violet"><Users size={18} /></span></div><div className="kpi-value">{overview.totals?.users ?? 0}</div><div className="kpi-bottom"><span className="kpi-caption">{overview.totals?.active_users ?? 0} active · {overview.totals?.suspended_users ?? 0} suspended</span></div></article>
            <article className="kpi-card"><div className="kpi-top"><span>Connected accounts</span><span className="kpi-icon blue"><Activity size={18} /></span></div><div className="kpi-value">{overview.totals?.connected_social_accounts ?? 0}</div><div className="kpi-bottom"><span className="kpi-caption">of {overview.totals?.total_social_accounts ?? 0} total</span></div></article>
            <article className="kpi-card"><div className="kpi-top"><span>Sync jobs</span><span className="kpi-icon teal"><RefreshCw size={18} /></span></div><div className="kpi-value">{overview.totals?.total_sync_jobs ?? 0}</div><div className="kpi-bottom"><span className="kpi-caption">{overview.totals?.completed_sync_jobs ?? 0} completed · {overview.totals?.failed_sync_jobs ?? 0} failed</span></div></article>
            <article className="kpi-card"><div className="kpi-top"><span>Open errors</span><span className="kpi-icon amber"><Shield size={18} /></span></div><div className="kpi-value">{overview.totals?.open_errors ?? 0}</div><div className="kpi-bottom"><span className="kpi-caption">{overview.totals?.unread_notifications ?? 0} unread alerts</span></div></article>
          </div>
          <div className="admin-charts-grid">
            <section className="card m2-card">
              <div className="card-header"><div><h3>Connected platform distribution</h3><p>Live connected accounts by platform.</p></div></div>
              {(overview.platform_distribution || []).some((d) => d.count > 0) ? (
                <div className="m2-growth-chart" style={{ height: 220 }}>
                  <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                    <BarChart data={overview.platform_distribution || []} margin={{ top: 10, right: 12, left: 4, bottom: 0 }}>
                      <CartesianGrid {...CHART_GRID_PROPS} />
                      <XAxis dataKey="platform" axisLine={false} tickLine={false} tick={CHART_TICK_STYLE} />
                      <YAxis axisLine={false} tickLine={false} allowDecimals={false} tick={CHART_TICK_STYLE} width={36} />
                      <Tooltip content={<ChartTooltipCard />} />
                      <Bar dataKey="count" name="Accounts" fill="#334155" radius={[6, 6, 0, 0]} maxBarSize={42} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="analytics-empty" style={{ minHeight: 130 }}>No connected social accounts recorded yet.</div>
              )}
            </section>
            <section className="card m2-card">
              <div className="card-header"><div><h3>Sync job summary</h3><p>Database-backed synchronization status.</p></div></div>
              {(overview.sync_summary || []).some((d) => d.count > 0) ? (
                <div className="m2-growth-chart" style={{ height: 220 }}>
                  <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                    <BarChart data={overview.sync_summary || []} margin={{ top: 10, right: 12, left: 4, bottom: 0 }}>
                      <CartesianGrid {...CHART_GRID_PROPS} />
                      <XAxis dataKey="status" axisLine={false} tickLine={false} tick={CHART_TICK_STYLE} />
                      <YAxis axisLine={false} tickLine={false} allowDecimals={false} tick={CHART_TICK_STYLE} width={36} />
                      <Tooltip content={<ChartTooltipCard />} />
                      <Bar dataKey="count" name="Jobs" fill="#0F766E" radius={[6, 6, 0, 0]} maxBarSize={42} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="analytics-empty" style={{ minHeight: 130 }}>No synchronization jobs recorded yet.</div>
              )}
            </section>
          </div>
        </>
      )}

      {section === 'User management' && (
        <>
          <section className="card m2-card">
            <div className="card-header"><div><h3>Create user</h3><p>Provision a new Creator, Agency, Marketing Team, or Administrator account.</p></div></div>
            <form onSubmit={handleCreateUser} className="admin-form" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 10 }}>
              <input placeholder="Full name" value={createForm.full_name} onChange={(e) => setCreateForm({ ...createForm, full_name: e.target.value })} required minLength={2} />
              <input type="email" placeholder="Email" value={createForm.email} onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })} required />
              <input type="password" placeholder="Password (min 8 chars)" value={createForm.password} onChange={(e) => setCreateForm({ ...createForm, password: e.target.value })} required minLength={8} />
              <select value={createForm.role} onChange={(e) => setCreateForm({ ...createForm, role: e.target.value })}>
                <option value="creator">Creator</option>
                <option value="agency">Agency</option>
                <option value="marketing_team">Marketing Team</option>
                <option value="administrator">Administrator</option>
              </select>
              <button className="primary-button" type="submit">Create account</button>
            </form>
          </section>
          <section className="card m2-card">
            <div className="card-header">
              <div><h3>Users ({users.length})</h3><p>Search, filter, and manage user accounts.</p></div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <input placeholder="Search name/email…" value={userQuery} onChange={(e) => setUserQuery(e.target.value)} />
                <select value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
                  <option value="">All roles</option>
                  <option value="creator">Creator</option>
                  <option value="agency">Agency</option>
                  <option value="marketing_team">Marketing Team</option>
                  <option value="administrator">Administrator</option>
                </select>
                <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                  <option value="">All statuses</option>
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                </select>
              </div>
            </div>
            <div className="m2-table-wrap">
              <table className="content-table m2-table">
                <thead><tr><th>ID</th><th>NAME</th><th>EMAIL</th><th>ROLE</th><th>STATUS</th><th>ACTIONS</th></tr></thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td>{u.id}</td>
                      <td><strong>{u.full_name}</strong></td>
                      <td>{u.email}</td>
                      <td>{u.role}</td>
                      <td><span className={`m2-status ${u.is_active ? 'ready' : 'needs-setup'}`}>{u.is_active ? 'Active' : 'Inactive'}</span></td>
                      <td style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        {u.is_active
                          ? <button className="secondary-button m2-small-button" onClick={() => userAction(u.id, 'suspend', 'Suspend')}>Suspend</button>
                          : <button className="secondary-button m2-small-button" onClick={() => userAction(u.id, 'unsuspend', 'Unsuspend')}>Activate</button>}
                        <button className="secondary-button m2-small-button" onClick={() => handleResetPassword(u)}><KeyRound size={13} /> Reset PW</button>
                        <button className="secondary-button m2-small-button" onClick={() => userAction(u.id, 'revoke-sessions', 'Revoke sessions')}>Revoke</button>
                        <button className="icon-button" title="Soft delete" onClick={() => handleSoftDelete(u)}><Trash2 size={14} /></button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {section === 'Roles & permissions' && (
        <section className="card m2-card">
          <div className="card-header"><div><h3>RBAC Roles &amp; Permissions</h3><p>Backend-enforced role capabilities.</p></div></div>
          <div style={{ display: 'grid', gap: 12 }}>
            {roles.map((r) => (
              <div key={r.role} style={{ padding: 12, border: '1px solid var(--border-color, #e5e7eb)', borderRadius: 8 }}>
                <strong>{r.role}</strong>
                <div style={{ marginTop: 6, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                  {r.permissions.map((p) => <span key={p} className="subtle-pill">{p}</span>)}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {section === 'Social accounts' && (
        <section className="card m2-card">
          <div className="card-header"><div><h3>Connected Social Accounts</h3><p>Monitor all creator social connections without exposing credentials.</p></div></div>
          <div className="m2-table-wrap">
            <table className="content-table m2-table">
              <thead><tr><th>OWNER</th><th>PLATFORM</th><th>HANDLE</th><th>STATUS</th><th>LAST SYNC</th><th>ACTION</th></tr></thead>
              <tbody>
                {socialAccounts.map((a) => (
                  <tr key={a.id}>
                    <td>{a.owner_email}</td>
                    <td>{a.platform}</td>
                    <td>{a.handle}</td>
                    <td><span className={`m2-status ${a.is_connected ? 'ready' : 'needs-setup'}`}>{a.is_connected ? 'Connected' : 'Disconnected'}</span></td>
                    <td>{a.last_synced_at ? new Date(a.last_synced_at).toLocaleString() : 'Never'}</td>
                    <td><button className="secondary-button m2-small-button" onClick={() => handleToggleSocial(a)}>{a.is_connected ? 'Disable' : 'Enable'}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {(section === 'Integration management' || section === 'System health') && health && (
        <section className="card m2-card">
          <div className="card-header"><div><h3>System &amp; Integration Health</h3><p>Live API, database, and provider configuration status.</p></div></div>
          <div className="kpi-grid">
            <article className="kpi-card"><div className="kpi-top"><span>API Status</span><Activity size={18} /></div><div className="kpi-value" style={{ textTransform: 'capitalize' }}>{health.api_status}</div></article>
            <article className="kpi-card"><div className="kpi-top"><span>Database</span><Database size={18} /></div><div className="kpi-value" style={{ textTransform: 'capitalize' }}>{health.database_status}</div></article>
            <article className="kpi-card"><div className="kpi-top"><span>Failed Sync Jobs</span><RefreshCw size={18} /></div><div className="kpi-value">{health.failed_sync_jobs}</div></article>
            <article className="kpi-card"><div className="kpi-top"><span>Open Errors</span><Shield size={18} /></div><div className="kpi-value">{health.open_errors}</div></article>
          </div>
          <div style={{ marginTop: 14, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 10 }}>
            {(health.providers || []).map((p) => (
              <div key={p.id} style={{ padding: 12, border: '1px solid var(--border-color, #e5e7eb)', borderRadius: 8 }}>
                <strong>{p.name}</strong>
                <div><span className={`m2-status ${p.configured ? 'ready' : 'needs-setup'}`}>{p.configured ? 'Configured' : 'Setup required'}</span></div>
              </div>
            ))}
          </div>
        </section>
      )}

      {section === 'Sync monitoring' && (
        <section className="card m2-card">
          <div className="card-header"><div><h3>Sync Monitoring Center</h3><p>Track, retry, or cancel synchronization jobs.</p></div></div>
          <div className="m2-table-wrap">
            <table className="content-table m2-table">
              <thead><tr><th>JOB</th><th>PLATFORM</th><th>STATUS</th><th>PROCESSED</th><th>ERROR</th><th>ACTIONS</th></tr></thead>
              <tbody>
                {syncJobs.length === 0 ? <tr><td colSpan={6}>No sync jobs recorded yet.</td></tr> : syncJobs.map((j) => (
                  <tr key={j.id}>
                    <td>#{j.id}</td>
                    <td>{j.platform}</td>
                    <td><span className={`m2-status ${j.status === 'completed' ? 'ready' : 'needs-setup'}`}>{j.status}</span></td>
                    <td>{j.records_processed}</td>
                    <td>{j.error_category || '—'}</td>
                    <td style={{ display: 'flex', gap: 6 }}>
                      {j.status === 'failed' && <button className="secondary-button m2-small-button" onClick={() => handleJobAction(j.id, 'retry')}>Retry</button>}
                      {(j.status === 'pending' || j.status === 'running') && <button className="secondary-button m2-small-button" onClick={() => handleJobAction(j.id, 'cancel')}>Cancel</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {section === 'Error logs' && (
        <section className="card m2-card">
          <div className="card-header"><div><h3>Centralized Error Logs</h3><p>Sanitized application and provider errors.</p></div></div>
          <div className="m2-table-wrap">
            <table className="content-table m2-table">
              <thead><tr><th>ID</th><th>SEVERITY</th><th>COMPONENT</th><th>MESSAGE</th><th>STATUS</th><th>ACTION</th></tr></thead>
              <tbody>
                {errors.length === 0 ? <tr><td colSpan={6}>No errors logged.</td></tr> : errors.map((e) => (
                  <tr key={e.id}>
                    <td>#{e.id}</td>
                    <td>{e.severity}</td>
                    <td>{e.component}</td>
                    <td>{e.message}</td>
                    <td><span className={`m2-status ${e.resolution_status === 'resolved' ? 'ready' : 'needs-setup'}`}>{e.resolution_status}</span></td>
                    <td style={{ display: 'flex', gap: 6 }}>
                      {e.resolution_status === 'open' && <button className="secondary-button m2-small-button" onClick={() => handleErrorResolve(e.id, 'acknowledged')}>Acknowledge</button>}
                      {e.resolution_status !== 'resolved' && <button className="secondary-button m2-small-button" onClick={() => handleErrorResolve(e.id, 'resolved')}><CheckCircle2 size={13} /> Resolve</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {section === 'Audit logs' && (
        <section className="card m2-card">
          <div className="card-header"><div><h3>Immutable Audit Logs</h3><p>Administrative and security actions.</p></div></div>
          <div className="m2-table-wrap">
            <table className="content-table m2-table">
              <thead><tr><th>ACTION</th><th>ACTOR</th><th>TARGET</th><th>WHEN</th></tr></thead>
              <tbody>
                {auditLogs.map((l) => (
                  <tr key={l.id}>
                    <td><strong>{l.action}</strong></td>
                    <td>{l.actor_email || 'system'}</td>
                    <td>{l.target_type ? `${l.target_type}#${l.target_id}` : '—'}</td>
                    <td>{new Date(l.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {section === 'Admin notifications' && (
        <section className="card m2-card">
          <div className="card-header"><div><h3><Bell size={16} /> Admin Notifications</h3><p>System alerts and repeated failure warnings.</p></div></div>
          {notifications.length === 0 ? <div className="m2-empty">No admin notifications.</div> : (
            <div style={{ display: 'grid', gap: 8 }}>
              {notifications.map((n) => (
                <div key={n.id} style={{ padding: 12, border: '1px solid var(--border-color, #e5e7eb)', borderRadius: 8, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div><strong>{n.title}</strong><div style={{ fontSize: 13 }}>{n.message}</div></div>
                  {!n.is_read && <button className="secondary-button m2-small-button" onClick={async () => { await api.post(`/admin/notifications/${n.id}/read`); loadSection(); }}>Mark read</button>}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {section === 'Security settings' && security && (
        <section className="card m2-card">
          <div className="card-header"><div><h3><ShieldCheck size={16} /> Security &amp; Sessions</h3><p>Active sessions and recent security audit events.</p></div></div>
          <h4>Security events ({security.security_events?.length || 0})</h4>
          <div className="m2-table-wrap">
            <table className="content-table m2-table">
              <thead><tr><th>EVENT</th><th>ACTOR</th><th>WHEN</th></tr></thead>
              <tbody>
                {(security.security_events || []).map((ev) => (
                  <tr key={ev.id}><td>{ev.action}</td><td>{ev.actor_email || '—'}</td><td>{new Date(ev.created_at).toLocaleString()}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {section === 'Platform configuration' && config && (
        <section className="card m2-card">
          <div className="card-header"><div><h3><Settings2 size={16} /> Platform Configuration</h3><p>Operational settings (secrets remain server-side in environment variables).</p></div></div>
          <form onSubmit={handleSaveConfig} className="admin-form" style={{ maxWidth: 420 }}>
            <label>Sync interval (minutes)<input type="number" min={5} max={1440} value={config.sync_interval_minutes} onChange={(e) => setConfig({ ...config, sync_interval_minutes: Number(e.target.value) })} /></label>
            <label>Max sync retries<input type="number" min={0} max={10} value={config.max_sync_retries} onChange={(e) => setConfig({ ...config, max_sync_retries: Number(e.target.value) })} /></label>
            <label>Job timeout (seconds)<input type="number" min={5} max={300} value={config.job_timeout_seconds} onChange={(e) => setConfig({ ...config, job_timeout_seconds: Number(e.target.value) })} /></label>
            <label>Log retention (days)<input type="number" min={7} max={3650} value={config.log_retention_days} onChange={(e) => setConfig({ ...config, log_retention_days: Number(e.target.value) })} /></label>
            <label className="checkbox-row"><input type="checkbox" checked={Boolean(config.maintenance_mode)} onChange={(e) => setConfig({ ...config, maintenance_mode: e.target.checked })} /><span>Maintenance mode</span></label>
            <button className="primary-button" type="submit">Save configuration</button>
          </form>
        </section>
      )}
    </section>
  );
}
