import React, { useState, useEffect, useMemo, useCallback } from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import {
  LayoutDashboard,
  Users,
  User,
  Shield,
  BarChart3,
  Activity,
  Bell,
  FileText,
  Settings,
  LogOut,
  Clock,
  TrendingUp,
  TrendingDown,
  RefreshCw,
  Search,
  Filter,
  ChevronDown,
  Plus,
  Edit,
  Trash2,
  CheckCircle,
  X,
  AlertCircle,
  ShieldCheck,
  Link,
  X as CloseIcon,
  PieChart as PieIcon,
  BarChart as BarChartIcon,
  FileText as FileTextIcon,
  Info,
  UserPlus,
  UserMinus,
  Briefcase,
  Rocket,
} from "lucide-react";
import { apiRequest } from "./api";
import "./admin-dashboard.css";

const ROLE_LABELS = {
  creator: "Creator",
  agency: "Agency",
  marketing_team: "Marketing Team",
  administrator: "Administrator",
};

const ROLE_COLORS = {
  creator: "#4338ca",
  agency: "#92400e",
  marketing_team: "#0e7490",
  administrator: "#9d174d",
};

function formatRole(role) {
  const key = String(role || "").toLowerCase();
  return ROLE_LABELS[key] || String(role || "Unknown").replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function formatDate(dateStr) {
  if (!dateStr) return "—";
  try {
    return new Date(dateStr).toLocaleDateString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
    });
  } catch {
    return dateStr;
  }
}

function formatDateTime(dateStr) {
  if (!dateStr) return "—";
  try {
    return new Date(dateStr).toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return dateStr;
  }
}

function computeGrowth(points) {
  if (!points || points.length < 2) return null;
  const first = points[0].count;
  const last = points[points.length - 1].count;
  if (first === 0) return last > 0 ? 100 : 0;
  return ((last - first) / first) * 100;
}

const sections = [
  { key: "Overview", label: "Overview", Icon: LayoutDashboard },
  { key: "User Management", label: "User Management", Icon: Users },
  { key: "Creator Management", label: "Creator Management", Icon: UserPlus },
  { key: "Agency Management", label: "Agency Management", Icon: Briefcase },
  { key: "Marketing Team Management", label: "Marketing Team Management", Icon: Rocket },
  { key: "Content Monitoring", label: "Content Monitoring", Icon: FileText },
  { key: "Campaign Monitoring", label: "Campaign Monitoring", Icon: BarChartIcon },
  { key: "Analytics & Reports", label: "Analytics & Reports", Icon: BarChart3 },
  { key: "Notifications", label: "Notifications", Icon: Bell },
  { key: "Audit Logs", label: "Audit Logs", Icon: FileText },
  { key: "Profile", label: "Profile", Icon: User },
];

const ROLE_FILTERS = ["All", "Creator", "Agency", "Marketing Team", "Administrator"];
const STATUS_FILTERS = ["All", "Active", "Inactive"];

function StatCard({ icon: Icon, label, value, note, tone = "indigo", growth, sparkData }) {
  const growthPct = growth != null ? growth : null;
  const isUp = growthPct != null && growthPct >= 0;
  return (
    <article className={`admin-stat-card tone-${tone}`}>
      <div className="admin-stat-icon"><Icon size={19} /></div>
      <div className="admin-stat-title">{label}</div>
      <div className="admin-stat-value">{value != null ? value : "—"}</div>
      {growthPct != null ? (
        <div className={`admin-stat-trend ${isUp ? "up" : "down"}`}>
          {isUp ? <TrendingUp size={12} strokeWidth={2.5} /> : <TrendingDown size={12} strokeWidth={2.5} />}
          {Math.abs(growthPct).toFixed(1)}% vs previous period
        </div>
      ) : null}
      {sparkData && sparkData.length > 0 ? (
        <div className="admin-stat-sparkline">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={sparkData} margin={{ top: 4, right: 10, bottom: 4, left: 0 }}>
              <Line type="monotone" dataKey="value" stroke="#6366f1" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : null}
      <p className="admin-stat-footer">{note || "Live platform total"}</p>
    </article>
  );
}

function Toast({ id, type, message, onRemove }) {
  const icon = type === "success" ? <CheckCircle size={18} strokeWidth={2.5} /> : type === "error" ? <AlertCircle size={18} strokeWidth={2.5} /> : <Info size={18} strokeWidth={2.5} />;
  return (
    <div className={`admin-toast ${type}`} role="alert" aria-live="polite">
      {icon}
      <span>{message}</span>
      <button className="admin-toast-close" onClick={onRemove} aria-label="Dismiss">
        <CloseIcon size={16} strokeWidth={2.5} />
      </button>
    </div>
  );
}

function AdminDashboard({ user }) {
  const [activeSection, setActiveSection] = useState("Overview");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [tooltip, setTooltip] = useState({ visible: false, text: "", x: 0, y: 0 });

  const [loading, setLoading] = useState(false);
  const [toasts, setToasts] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const addToast = (type, message) => {
    const id = `t-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    setToasts((prev) => [...prev, { id, type, message }]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 5000);
  };

  const showError = (msg) => { setError(msg); addToast("error", msg); };
  const showNotice = (msg) => { setNotice(msg); addToast("success", msg); };

  const [stats, setStats] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [analyticsPeriod, setAnalyticsPeriod] = useState("30d");
  const [analyticsLoading, setAnalyticsLoading] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [notificationsUnread, setNotificationsUnread] = useState(0);

  const [users, setUsers] = useState([]);
  const [usersTotal, setUsersTotal] = useState(0);
  const [usersPage, setUsersPage] = useState(1);
  const [usersPageSize, setUsersPageSize] = useState(20);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("All");
  const [statusFilter, setStatusFilter] = useState("All");
  const [sortBy, setSortBy] = useState("created_at");
  const [sortDir, setSortDir] = useState("desc");
  const [usersLoading, setUsersLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(null);

  const [viewUser, setViewUser] = useState(null);
  const [editUser, setEditUser] = useState(null);
  const [deleteUserId, setDeleteUserId] = useState(null);
  const [deleteConfirmLoading, setDeleteConfirmLoading] = useState(false);
  const [profileDropdownOpen, setProfileDropdownOpen] = useState(false);

  const loadStats = useCallback(async () => {
    try {
      const data = await apiRequest("/admin/dashboard/stats");
      setStats(data);
    } catch (err) {
      setError(err.message || "Failed to load dashboard stats.");
    }
  }, []);

  const loadAnalytics = useCallback(async () => {
    setAnalyticsLoading(true);
    try {
      const data = await apiRequest(`/admin/analytics?period=${analyticsPeriod}`);
      setAnalytics(data);
    } catch (err) {
      showError(err.message || "Failed to load analytics.");
    } finally {
      setAnalyticsLoading(false);
    }
  }, [analyticsPeriod]);

  const loadUsers = useCallback(async () => {
    setUsersLoading(true);
    try {
      const params = new URLSearchParams({
        page: String(usersPage),
        page_size: String(usersPageSize),
        sort_by: sortBy,
        sort_dir: sortDir,
      });
      if (search) params.set("search", search);
      if (roleFilter !== "All") params.set("role", roleFilter.toLowerCase().replace(" ", "_"));
      if (statusFilter !== "All") params.set("status", statusFilter.toLowerCase());
      const data = await apiRequest(`/admin/users?${params.toString()}`);
      setUsers(data.users || []);
      setUsersTotal(data.total || 0);
    } catch (err) {
      showError(err.message || "Failed to load users.");
    } finally {
      setUsersLoading(false);
    }
  }, [usersPage, usersPageSize, search, roleFilter, statusFilter, sortBy, sortDir]);

  const loadActivityLogs = useCallback(async () => {
    try {
      const data = await apiRequest("/admin/activity-logs?page=1&page_size=25");
      return data.logs || [];
    } catch (err) {
      showError(err.message || "Failed to load activity logs.");
      return [];
    }
  }, []);

  const loadNotifications = useCallback(async () => {
    try {
      const data = await apiRequest("/admin/notifications");
      setNotifications(data.notifications || []);
      setNotificationsUnread(data.unread_count || 0);
    } catch (err) {
      showError(err.message || "Failed to load notifications.");
    }
  }, []);

  useEffect(() => {
    setLoading(true);
    Promise.all([loadStats(), loadAnalytics(), loadUsers(), loadNotifications()])
      .finally(() => setLoading(false));
  }, [loadStats, loadAnalytics, loadUsers, loadNotifications]);

  const rolePageRole = useMemo(() => {
    const map = {
      "Creator Management": "Creator",
      "Agency Management": "Agency",
      "Marketing Team Management": "Marketing Team",
    };
    return map[activeSection];
  }, [activeSection]);

  useEffect(() => {
    if (rolePageRole && roleFilter !== rolePageRole) {
      setRoleFilter(rolePageRole);
      setSearch("");
      setStatusFilter("All");
      setUsersPage(1);
    }
  }, [rolePageRole, roleFilter]);

  const handleToggleStatus = async (userId, isActive) => {
    setActionLoading(userId);
    try {
      const endpoint = isActive ? `/admin/users/${userId}/deactivate` : `/admin/users/${userId}/activate`;
      await apiRequest(endpoint, { method: "PATCH" });
      showNotice(isActive ? "User deactivated successfully." : "User activated successfully.");
      setActionLoading(null);
      loadUsers();
      loadStats();
      loadAnalytics();
    } catch (err) {
      setActionLoading(null);
      showError(err.message || "Failed to update user status.");
    }
  };

  const handleUpdateUser = async (userId, payload) => {
    setActionLoading(userId);
    try {
      await apiRequest(`/admin/users/${userId}`, { method: "PUT", body: JSON.stringify(payload) });
      showNotice("User updated successfully.");
      setEditUser(null);
      setActionLoading(null);
      loadUsers();
      loadStats();
      loadAnalytics();
    } catch (err) {
      setActionLoading(null);
      showError(err.message || "Failed to update user.");
    }
  };

  const handleDeleteUser = async () => {
    if (!deleteUserId) return;
    setDeleteConfirmLoading(true);
    try {
      await apiRequest(`/admin/users/${deleteUserId}`, { method: "DELETE" });
      showNotice("User deleted successfully.");
      setDeleteUserId(null);
      setDeleteConfirmLoading(false);
      loadUsers();
      loadStats();
      loadAnalytics();
    } catch (err) {
      setDeleteConfirmLoading(false);
      showError(err.message || "Failed to delete user.");
    }
  };

  const handleMarkNotificationRead = async (notificationId) => {
    try {
      await apiRequest(`/admin/notifications/${notificationId}/read`, { method: "PATCH" });
      setNotifications((prev) => prev.map((n) => (n.id === notificationId ? { ...n, is_read: true } : n)));
      setNotificationsUnread((prev) => Math.max(0, prev - 1));
    } catch (err) {
      showError(err.message || "Failed to mark notification as read.");
    }
  };

  const handleRefresh = () => {
    loadStats();
    loadAnalytics();
    loadUsers();
    loadNotifications();
    showNotice("Dashboard data refreshed.");
  };

  const handleGlobalSearch = (e) => {
    const val = e.target.value.trim();
    setSearch(val);
    if (val) setActiveSection("User Management");
  };

  const handleLogout = () => {
    sessionStorage.removeItem("access_token");
    sessionStorage.removeItem("user");
    window.location.href = "/login";
  };

  const totalUsers = stats?.total_users ?? users.length;
  const activeUsers = stats?.active_users ?? users.filter((u) => u.is_active).length;
  const inactiveUsers = stats?.inactive_users ?? users.filter((u) => !u.is_active).length;
  const creators = stats?.creators ?? users.filter((u) => u.role === "creator").length;
  const agencies = stats?.agencies ?? users.filter((u) => u.role === "agency").length;
  const marketingTeams = stats?.marketing_teams ?? users.filter((u) => u.role === "marketing_team").length;
  const administrators = stats?.administrators ?? users.filter((u) => u.role === "administrator").length;
  const socialAccounts = stats?.social_accounts_connected ?? 0;
  const totalPosts = stats?.total_posts ?? 0;

  const totalPages = Math.max(1, Math.ceil(usersTotal / usersPageSize));
  const sortedUsers = useMemo(() => {
    return [...users].sort((a, b) => {
      const av = a[sortBy] ?? "";
      const bv = b[sortBy] ?? "";
      let cmp = 0;
      if (typeof av === "string" && typeof bv === "string") cmp = av.localeCompare(bv);
      else cmp = av > bv ? 1 : av < bv ? -1 : 0;
      return sortDir === "desc" ? -cmp : cmp;
    });
  }, [users, sortBy, sortDir]);

  const growthUsers = computeGrowth(analytics?.registration_growth || []);
  const sparkUsers = analytics?.registration_growth?.slice(-12).map((p, i) => ({ value: p.count, x: i })) || [];

  const roleDistribution = useMemo(() => {
    if (!analytics?.role_distribution) return [];
    return analytics.role_distribution.map((r) => ({
      role: formatRole(r.role),
      count: r.count,
      color: ROLE_COLORS[r.role] ?? "#64748b",
    }));
  }, [analytics]);

  const currentUserName = user?.full_name || "Administrator";
  const firstName = currentUserName.split(" ")[0] || "Administrator";
  const now = new Date();
  const hour = now.getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  const dateStr = now.toLocaleDateString(undefined, { weekday: "long", year: "numeric", month: "long", day: "numeric" });

  return (
    <div className="admin-dashboard">
      {sidebarCollapsed && tooltip.visible && (
        <div className="admin-tooltip visible" style={{ left: tooltip.x, top: tooltip.y }}>
          {tooltip.text}
        </div>
      )}

      <aside className={`admin-sidebar ${sidebarCollapsed ? "collapsed" : ""}`}>
        <div className="admin-brand">
          <div className="admin-brand-mark">C</div>
          {!sidebarCollapsed && (
            <>
              <div className="admin-brand-text">Creator<span style={{ color: "#a855f7" }}>IQ</span></div>
              <div className="admin-workspace-label">Admin Workspace</div>
            </>
          )}
        </div>

        <nav className="admin-nav" aria-label="Admin navigation">
          {sections.map((section) => {
            const isActive = activeSection === section.key;
            const Icon = section.Icon;
            return (
              <button
                key={section.key}
                className={`admin-nav-item ${isActive ? "active" : ""}`}
                onClick={() => {
                  setActiveSection(section.key);
                  setSidebarCollapsed(false);
                }}
                onMouseEnter={() => setTooltip({ visible: sidebarCollapsed, text: section.label, x: 0, y: 0 })}
                onMouseLeave={() => setTooltip((t) => ({ ...t, visible: false }))}
              >
                <span className="admin-nav-icon"><Icon size={17} /></span>
                <span>{section.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="admin-sidebar-bottom">
          <div className="admin-mini-profile">
            <div className="admin-avatar">{currentUserName.charAt(0).toUpperCase()}</div>
            {!sidebarCollapsed && (
              <div className="admin-profile-info">
                <strong>{currentUserName}</strong>
                <span>Platform Administrator</span>
              </div>
            )}
          </div>
          <button
            className="admin-logout"
            onClick={() => { setActiveSection("Profile"); setSidebarCollapsed(false); }}
            onMouseEnter={() => setTooltip({ visible: sidebarCollapsed, text: "Profile", x: 0, y: 0 })}
            onMouseLeave={() => setTooltip((t) => ({ ...t, visible: false }))}
          >
            <span className="admin-nav-icon"><User size={16} /></span>
            {!sidebarCollapsed && <span>Profile</span>}
          </button>
          <button
            className="admin-logout"
            onClick={handleLogout}
            onMouseEnter={() => setTooltip({ visible: sidebarCollapsed, text: "Sign out", x: 0, y: 0 })}
            onMouseLeave={() => setTooltip((t) => ({ ...t, visible: false }))}
          >
            <span className="admin-nav-icon"><LogOut size={16} /></span>
            {!sidebarCollapsed && <span>Sign out</span>}
          </button>
        </div>
      </aside>

      <main className="admin-main">
        <header className="admin-header">
          <div className="admin-header-left">
            <div className="admin-eyebrow">CreatorIQ &nbsp;/&nbsp; Administration</div>
            <h1 className="admin-page-title">{activeSection}</h1>
            <p className="admin-page-subtitle">
              {activeSection === "Overview"
                ? `Welcome back, {firstName}. Here's your platform overview for {dateStr}.`
                : `Manage {activeSection.toLowerCase()} across the CreatorIQ platform.`}
            </p>
          </div>
          <div className="admin-header-right">
            <div className="admin-live">
              <span className="admin-live-dot"></span>
              <span>API connected</span>
            </div>
            <button className="admin-refresh-btn" onClick={handleRefresh} disabled={loading}>
              <RefreshCw size={14} /> <span>Refresh</span>
            </button>
            {notificationsUnread > 0 && (
              <button className="admin-notification-badge" onClick={() => setActiveSection("Notifications")} aria-label="Notifications">
                {notificationsUnread > 9 ? "9+" : notificationsUnread}
              </button>
            )}
            <button className="admin-avatar-header" onClick={() => setProfileDropdownOpen(!profileDropdownOpen)} aria-label="Administrator profile">
              {currentUserName.charAt(0).toUpperCase()}
            </button>
          </div>
        </header>

        {profileDropdownOpen && (
          <>
            <div className="admin-backdrop" onClick={() => setProfileDropdownOpen(false)}></div>
            <div className="admin-profile-dropdown">
              <div style={{ padding: "12px 16px", borderBottom: "1px solid #f1f5f9" }}>
                <div style={{ fontSize: "12.5px", fontWeight: 700, color: "#0f172a" }}>{currentUserName}</div>
                <div style={{ fontSize: "11.5px", color: "#64748b" }}>{user?.email || "Administrator"}</div>
                <div style={{ fontSize: "11px", fontWeight: 700, color: "#6366f1", textTransform: "uppercase", letterSpacing: "0.5px", marginTop: "4px" }}>
                  Platform Administrator
                </div>
              </div>
              <div className="admin-dropdown-divider"></div>
              <button onClick={() => { setProfileDropdownOpen(false); setActiveSection("Profile"); }} className="admin-profile-dropdown-row">
                <User size={18} /> Profile
              </button>
              <button onClick={() => { setProfileDropdownOpen(false); setActiveSection("Audit Logs"); }} className="admin-profile-dropdown-row">
                <FileText size={18} /> Audit logs
              </button>
              <div className="admin-dropdown-divider"></div>
              <button onClick={handleLogout} className="admin-profile-dropdown-row" style={{ color: "#b91c1c" }}>
                <LogOut size={18} /> Sign out
              </button>
            </div>
          </>
        )}

        {error && (
          <div className="admin-alert error" role="alert">
            <AlertCircle size={16} strokeWidth={2} />
            <span>Unable to complete request.</span> {error}
            <button onClick={() => setError("")} aria-label="Dismiss">×</button>
          </div>
        )}

        <div className="admin-toast-container">
          {toasts.map((t) => (
            <Toast key={t.id} id={t.id} type={t.type} message={t.message} onRemove={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))} />
          ))}
        </div>

        {loading && !stats && (
          <div className="admin-loading">
            <div className="admin-spinner"></div>
            <span>Loading dashboard data from your API…</span>
          </div>
        )}

        {!loading && stats ? (
          <>
            {/* ================= OVERVIEW ================= */}
            {activeSection === "Overview" && (
              <>
                <div className="admin-section-heading">
                  <div>
                    <h2 className="admin-panel-title">Platform overview</h2>
                    <p className="admin-panel-desc">Manage your platform from one place.</p>
                  </div>
                </div>

                <div className="admin-grid">
                  <StatCard
                    icon={Users}
                    label="Total Registered Users"
                    value={totalUsers}
                    note="Registered platform accounts"
                    tone="indigo"
                    growth={growthUsers}
                    sparkData={sparkUsers}
                  />
                  <StatCard
                    icon={CheckCircle}
                    label="Active Users"
                    value={activeUsers}
                    note="Accounts currently active"
                    tone="emerald"
                  />
                  <StatCard
                    icon={Clock}
                    label="Inactive Users"
                    value={inactiveUsers}
                    note="Inactive or suspended"
                    tone="rose"
                  />
                  <StatCard
                    icon={UserPlus}
                    label="Total Creators"
                    value={creators}
                    note="Creator accounts"
                    tone="purple"
                  />
                  <StatCard
                    icon={Briefcase}
                    label="Total Agencies"
                    value={agencies}
                    note="Agency accounts"
                    tone="orange"
                  />
                  <StatCard
                    icon={Rocket}
                    label="Total Marketing Teams"
                    value={marketingTeams}
                    note="Marketing accounts"
                    tone="blue"
                  />
                  <StatCard
                    icon={FileText}
                    label="Total Published Content"
                    value={totalPosts}
                    note="Campaign content items"
                    tone="slate"
                  />
                </div>

                <div className="admin-content-grid">
                  <section className="admin-panel">
                    <div className="admin-panel-header">
                      <div className="admin-panel-head">
                        <div className="admin-panel-symbol"><TrendingUp size={16} /></div>
                        <div>
                          <h2 className="admin-panel-title">User registration growth</h2>
                          <p className="admin-panel-desc">New accounts registered over time</p>
                        </div>
                      </div>
                    </div>
                    <div className="admin-panel-body">
                      <div className="admin-chart-wrapper">
                        {analyticsLoading ? (
                          <div className="admin-loading" style={{ padding: 20 }}>Loading chart data…</div>
                        ) : analytics?.registration_growth && analytics.registration_growth.length > 0 ? (
                          <ResponsiveContainer width="100%" height={280}>
                            <LineChart data={analytics.registration_growth}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                              <XAxis dataKey="date" tick={12} fontSize={11} tickLine={false} axisLine={false} />
                              <YAxis tickLine={false} axisLine={false} fontSize={11} domain={["dataMin", "dataMax"]} />
                              <Tooltip contentStyle={{ backgroundColor: "#fff", border: "1px solid #e2e8f0", borderRadius: "10px", boxShadow: "0 10px 25px -5px rgba(0,0,0,0.1)" }} />
                              <Line type="monotone" dataKey="count" name="Registrations" stroke="#6366f1" strokeWidth={3} dot={{ fill: "#fff", stroke: "#6366f1", strokeWidth: 2 }} />
                            </LineChart>
                          </ResponsiveContainer>
                        ) : (
                          <div className="admin-empty-state">No registration data available.</div>
                        )}
                      </div>
                    </div>
                  </section>

                  <section className="admin-panel">
                    <div className="admin-panel-header">
                      <div className="admin-panel-head">
                        <div className="admin-panel-symbol"><PieIcon size={16} /></div>
                        <div>
                          <h2 className="admin-panel-title">User role distribution</h2>
                          <p className="admin-panel-desc">Breakdown of registered accounts</p>
                        </div>
                      </div>
                    </div>
                    <div className="admin-panel-body">
                      <div className="admin-chart-wrapper">
                        {roleDistribution.length > 0 ? (
                          <ResponsiveContainer width="100%" height={280}>
                            <PieChart>
                              <Pie data={roleDistribution} dataKey="count" nameKey="role" cx="50%" cy="50%" outerRadius={90} labelLine={false} label={{ fill: "#64748b", fontSize: 12 }}>
                                {roleDistribution.map((item) => (
                                  <Cell key={item.role} fill={item.color} />
                                ))}
                              </Pie>
                              <Tooltip contentStyle={{ backgroundColor: "#fff", border: "1px solid #e2e8f0", borderRadius: "10px", boxShadow: "0 10px 25px -5px rgba(0,0,0,0.1)" }} />
                              <Legend verticalAlign="top" align="right" height={36} itemStyle={{ fontSize: 12, color: "#64748b" }} />
                            </PieChart>
                          </ResponsiveContainer>
                        ) : (
                          <div className="admin-empty-state">No role distribution data available.</div>
                        )}
                      </div>
                    </div>
                  </section>
                </div>

                <section className="admin-panel">
                  <div className="admin-panel-header">
                    <div>
                      <h2 className="admin-panel-title">Recent registrations</h2>
                      <p className="admin-panel-desc">Latest user accounts created on the platform</p>
                    </div>
                    <button className="admin-text-btn" onClick={() => setActiveSection("Audit Logs")}>
                      View all activity <Link size={14} />
                    </button>
                  </div>
                  <div className="admin-panel-body">
                    <RecentActivityBlock loadActivityLogs={loadActivityLogs} />
                  </div>
                </section>
              </>
            )}

            {/* ================= USER MANAGEMENT ================= */}
            {activeSection === "User Management" && (
              <section className="admin-panel">
                <div className="admin-panel-header">
                  <div>
                    <h2 className="admin-panel-title">User management</h2>
                    <p className="admin-panel-desc">Search, filter, activate, deactivate, edit, and delete registered accounts.</p>
                  </div>
                  <span className="admin-count-pill">{usersTotal} registered users</span>
                </div>
                <div className="admin-toolbar">
                  <div className="admin-search-wrap">
                    <Search size={15} />
                    <input className="admin-search" placeholder="Search by name or email…" value={search} onChange={handleGlobalSearch} />
                  </div>
                  <select className="admin-select" value={roleFilter} onChange={(e) => { setRoleFilter(e.target.value); setUsersPage(1); }}>
                    {ROLE_FILTERS.map((r) => <option key={r} value={r}>{r}</option>)}
                  </select>
                  <select className="admin-select" value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setUsersPage(1); }}>
                    {STATUS_FILTERS.map((s) => <option key={s} value={s}>{s}</option>)}
                  </select>
                </div>
                <UserTable
                  users={sortedUsers}
                  actionLoading={actionLoading}
                  usersLoading={usersLoading}
                  onToggleStatus={handleToggleStatus}
                  onUpdateUser={handleUpdateUser}
                  onDeleteUser={(id) => setDeleteUserId(id)}
                  onViewUser={setViewUser}
                  onEditUser={setEditUser}
                  emptyText="No users match the selected filters."
                />
                <div className="admin-pagination">
                  <button className="admin-page-btn" disabled={usersPage <= 1 || usersLoading} onClick={() => setUsersPage((p) => p - 1)}>
                    ← Prev
                  </button>
                  <span className="admin-page-info">
                    Page {usersPage} of {totalPages} &nbsp;·&nbsp; {usersTotal} users
                  </span>
                  <button className="admin-page-btn" disabled={usersPage >= totalPages || usersLoading} onClick={() => setUsersPage((p) => p + 1)}>
                    Next →
                  </button>
                </div>
              </section>
            )}

            {/* ================= ROLE-SPECIFIC MANAGEMENT ================= */}
            {(activeSection === "Creator Management" || activeSection === "Agency Management" || activeSection === "Marketing Team Management") && (
              <section className="admin-panel">
                <div className="admin-panel-header">
                  <div>
                    <h2 className="admin-panel-title">{activeSection}</h2>
                    <p className="admin-panel-desc">
                      Manage registered {activeSection.replace(" Management", "").toLowerCase()} accounts.
                    </p>
                  </div>
                  <span className="admin-count-pill">{usersTotal} accounts</span>
                </div>
                <div className="admin-toolbar">
                  <div className="admin-search-wrap">
                    <Search size={15} />
                    <input className="admin-search" placeholder="Search by name or email…" value={search} onChange={handleGlobalSearch} />
                  </div>
                  <select className="admin-select sm" value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setUsersPage(1); }}>
                    {STATUS_FILTERS.map((s) => <option key={s} value={s}>{s}</option>)}
                  </select>
                </div>
                <UserTable
                  users={sortedUsers}
                  actionLoading={actionLoading}
                  usersLoading={usersLoading}
                  onToggleStatus={handleToggleStatus}
                  onUpdateUser={handleUpdateUser}
                  onDeleteUser={(id) => setDeleteUserId(id)}
                  onViewUser={setViewUser}
                  onEditUser={setEditUser}
                  hideRoleColumn
                  emptyText={`No ${activeSection.replace(" Management", "").toLowerCase()} accounts match the selected filters.`}
                />
                <div className="admin-pagination">
                  <button className="admin-page-btn" disabled={usersPage <= 1 || usersLoading} onClick={() => setUsersPage((p) => p - 1)}>
                    ← Prev
                  </button>
                  <span className="admin-page-info">
                    Page {usersPage} of {totalPages} &nbsp;·&nbsp; {usersTotal} accounts
                  </span>
                  <button className="admin-page-btn" disabled={usersPage >= totalPages || usersLoading} onClick={() => setUsersPage((p) => p + 1)}>
                    Next →
                  </button>
                </div>
              </section>
            )}

            {/* ================= CONTENT MONITORING ================= */}
            {activeSection === "Content Monitoring" && (
              <section className="admin-panel">
                <div className="admin-panel-header">
                  <div>
                    <h2 className="admin-panel-title">Content monitoring</h2>
                    <p className="admin-panel-desc">Published content overview.</p>
                  </div>
                </div>
                <div className="admin-grid" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
                  <StatCard
                    icon={FileText}
                    label="Total Published Content"
                    value={totalPosts}
                    note="Campaign content items"
                    tone="rose"
                  />
                  <StatCard
                    icon={BarChart3}
                    label="Content Statuses"
                    value={analytics?.content_publishing?.length || 0}
                    note="Distinct publishing statuses"
                    tone="blue"
                  />
                </div>
                <div className="admin-content-grid">
                  <section className="admin-panel">
                    <div className="admin-panel-header">
                      <div>
                        <h2 className="admin-panel-title">Content publishing activity</h2>
                        <p className="admin-panel-desc">Content items grouped by publishing status.</p>
                      </div>
                    </div>
                    <div className="admin-panel-body">
                      <div className="admin-chart-wrapper">
                        {analytics?.content_publishing && analytics.content_publishing.length > 0 ? (
                          <ResponsiveContainer width="100%" height={300}>
                            <BarChart data={analytics.content_publishing}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                              <XAxis dataKey="label" fontSize={11} tickLine={false} axisLine={false} />
                              <YAxis tickLine={false} axisLine={false} fontSize={11} domain={["dataMin", "dataMax"]} />
                              <Tooltip contentStyle={{ backgroundColor: "#fff", border: "1px solid #e2e8f0", borderRadius: "10px", boxShadow: "0 10px 25px -5px rgba(0,0,0,0.1)" }} />
                              <Bar dataKey="value" fill="#a855f7" radius={[6, 6, 0, 0]} />
                            </BarChart>
                          </ResponsiveContainer>
                        ) : (
                          <div className="admin-empty-state">No content publishing data available.</div>
                        )}
                      </div>
                    </div>
                  </section>
                </div>
              </section>
            )}

            {/* ================= CAMPAIGN MONITORING ================= */}
            {activeSection === "Campaign Monitoring" && (
              <section className="admin-panel">
                <div className="admin-panel-header">
                  <div>
                    <h2 className="admin-panel-title">Campaign monitoring</h2>
                    <p className="admin-panel-desc">Campaign activity and publishing trends.</p>
                  </div>
                </div>
                <div className="admin-grid" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
                  <StatCard
                    icon={PieIcon}
                    label="Status Breakdowns"
                    value={analytics?.content_publishing?.length || 0}
                    note="Distinct campaign statuses"
                    tone="purple"
                  />
                  <StatCard
                    icon={Briefcase}
                    label="Total Agencies"
                    value={agencies}
                    note="Agency accounts on platform"
                    tone="orange"
                  />
                </div>
                <div className="admin-content-grid">
                  <section className="admin-panel">
                    <div className="admin-panel-header">
                      <div>
                        <h2 className="admin-panel-title">Content publishing trends</h2>
                        <p className="admin-panel-desc">Campaign content grouped by status.</p>
                      </div>
                    </div>
                    <div className="admin-panel-body">
                      <div className="admin-chart-wrapper">
                        {analytics?.content_publishing && analytics.content_publishing.length > 0 ? (
                          <ResponsiveContainer width="100%" height={300}>
                            <PieChart>
                              <Pie
                                data={analytics.content_publishing.map((c, i) => ({ name: c.label, value: c.value }))}
                                dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={90} labelLine={false} label={{ fill: "#64748b", fontSize: 12 }}
                              >
                                {analytics.content_publishing.map((c, i) => (
                                  <Cell key={i} fill={["#6366f1", "#a855f7", "#2563eb", "#10b981", "#f59e0b", "#ef4444"][i % 6]} />
                                ))}
                              </Pie>
                              <Tooltip contentStyle={{ backgroundColor: "#fff", border: "1px solid #e2e8f0", borderRadius: "10px", boxShadow: "0 10px 25px -5px rgba(0,0,0,0.1)" }} />
                              <Legend verticalAlign="top" align="right" height={40} itemStyle={{ fontSize: 12, color: "#64748b" }} />
                            </PieChart>
                          </ResponsiveContainer>
                        ) : (
                          <div className="admin-empty-state">No campaign monitoring data available.</div>
                        )}
                      </div>
                    </div>
                  </section>
                </div>
              </section>
            )}

            {/* ================= ANALYTICS & REPORTS ================= */}
            {activeSection === "Analytics & Reports" && (
              <>
                <div className="admin-section-heading">
                  <div>
                    <h2 className="admin-panel-title">Analytics &amp; reports</h2>
                    <p className="admin-panel-desc">Charts built from live PostgreSQL data.</p>
                  </div>
                  <select className="admin-select sm" value={analyticsPeriod} onChange={(e) => { setAnalyticsPeriod(e.target.value); loadAnalytics(); }}>
                    <option value="7d">Last 7 days</option>
                    <option value="30d">Last 30 days</option>
                    <option value="3m">Last 3 months</option>
                    <option value="12m">Last 12 months</option>
                  </select>
                </div>

                <div className="admin-content-grid triple">
                  <section className="admin-panel">
                    <div className="admin-panel-header">
                      <div>
                        <h2 className="admin-panel-title">User registration growth</h2>
                        <p className="admin-panel-desc">New accounts registered over time.</p>
                      </div>
                    </div>
                    <div className="admin-panel-body">
                      <div className="admin-chart-wrapper">
                        {analyticsLoading ? (
                          <div className="admin-loading" style={{ padding: 20 }}>Loading chart data…</div>
                        ) : analytics?.registration_growth && analytics.registration_growth.length > 0 ? (
                          <ResponsiveContainer width="100%" height={320}>
                            <LineChart data={analytics.registration_growth}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                              <XAxis dataKey="date" tick={12} fontSize={11} tickLine={false} axisLine={false} />
                              <YAxis tickLine={false} axisLine={false} fontSize={11} domain={["dataMin", "dataMax"]} />
                              <Tooltip contentStyle={{ backgroundColor: "#fff", border: "1px solid #e2e8f0", borderRadius: "10px", boxShadow: "0 10px 25px -5px rgba(0,0,0,0.1)" }} />
                              <Line type="monotone" dataKey="count" name="Registrations" stroke="#6366f1" strokeWidth={3} dot={{ fill: "#fff", stroke: "#6366f1", strokeWidth: 2 }} />
                            </LineChart>
                          </ResponsiveContainer>
                        ) : (
                          <div className="admin-empty-state">No registration data available for this period.</div>
                        )}
                      </div>
                    </div>
                  </section>

                  <section className="admin-panel">
                    <div className="admin-panel-header">
                      <div>
                        <h2 className="admin-panel-title">Role distribution</h2>
                        <p className="admin-panel-desc">Breakdown of registered accounts by role.</p>
                      </div>
                    </div>
                    <div className="admin-panel-body">
                      <div className="admin-chart-wrapper">
                        {roleDistribution.length > 0 ? (
                          <ResponsiveContainer width="100%" height={320}>
                            <PieChart>
                              <Pie data={roleDistribution} dataKey="count" nameKey="role" cx="50%" cy="50%" outerRadius={90} labelLine={false} label={{ fill: "#64748b", fontSize: 12 }}>
                                {roleDistribution.map((item) => (
                                  <Cell key={item.role} fill={item.color} />
                                ))}
                              </Pie>
                              <Tooltip contentStyle={{ backgroundColor: "#fff", border: "1px solid #e2e8f0", borderRadius: "10px", boxShadow: "0 10px 25px -5px rgba(0,0,0,0.1)" }} />
                              <Legend verticalAlign="top" align="right" height={40} itemStyle={{ fontSize: 12, color: "#64748b" }} />
                            </PieChart>
                          </ResponsiveContainer>
                        ) : (
                          <div className="admin-empty-state">No role distribution data available.</div>
                        )}
                      </div>
                    </div>
                  </section>

                  <section className="admin-panel">
                    <div className="admin-panel-header">
                      <div>
                        <h2 className="admin-panel-title">Active vs inactive users</h2>
                        <p className="admin-panel-desc">Account status distribution.</p>
                      </div>
                    </div>
                    <div className="admin-panel-body">
                      <div className="admin-chart-wrapper">
                        <ResponsiveContainer width="100%" height={320}>
                          <PieChart>
                            <Pie data={[
                              { name: "Active", value: analytics?.active_vs_inactive?.active ?? activeUsers, color: "#22c55e" },
                              { name: "Inactive", value: analytics?.active_vs_inactive?.inactive ?? inactiveUsers, color: "#ef4444" },
                            ]} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={90} labelLine={false} label={{ fill: "#64748b", fontSize: 12 }}>
                              <Cell fill="#22c55e" />
                              <Cell fill="#ef4444" />
                            </Pie>
                            <Tooltip contentStyle={{ backgroundColor: "#fff", border: "1px solid #e2e8f0", borderRadius: "10px", boxShadow: "0 10px 25px -5px rgba(0,0,0,0.1)" }} />
                            <Legend verticalAlign="top" align="right" height={40} itemStyle={{ fontSize: 12, color: "#64748b" }} />
                          </PieChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </section>

                  <section className="admin-panel">
                    <div className="admin-panel-header">
                      <div>
                        <h2 className="admin-panel-title">Content publishing</h2>
                        <p className="admin-panel-desc">Content items grouped by publishing status.</p>
                      </div>
                    </div>
                    <div className="admin-panel-body">
                      <div className="admin-chart-wrapper">
                        {analytics?.content_publishing && analytics.content_publishing.length > 0 ? (
                          <ResponsiveContainer width="100%" height={320}>
                            <BarChart data={analytics.content_publishing}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                              <XAxis dataKey="label" fontSize={11} tickLine={false} axisLine={false} />
                              <YAxis tickLine={false} axisLine={false} fontSize={11} domain={["dataMin", "dataMax"]} />
                              <Tooltip contentStyle={{ backgroundColor: "#fff", border: "1px solid #e2e8f0", borderRadius: "10px", boxShadow: "0 10px 25px -5px rgba(0,0,0,0.1)" }} />
                              <Bar dataKey="value" fill="#a855f7" radius={[6, 6, 0, 0]} />
                            </BarChart>
                          </ResponsiveContainer>
                        ) : (
                          <div className="admin-empty-state">No content publishing data available.</div>
                        )}
                      </div>
                    </div>
                  </section>
                </div>
              </>
            )}

            {/* ================= NOTIFICATIONS ================= */}
            {activeSection === "Notifications" && (
              <section className="admin-panel">
                <div className="admin-panel-header">
                  <div>
                    <h2 className="admin-panel-title">Notifications</h2>
                    <p className="admin-panel-desc">System notifications for administrators.</p>
                  </div>
                  <span className="admin-count-pill">{notificationsUnread} unread</span>
                </div>
                <div className="admin-table-wrap">
                  <table className="admin-table">
                    <thead>
                      <tr>
                        <th>Title</th>
                        <th>Message</th>
                        <th>Type</th>
                        <th>Status</th>
                        <th>Time</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {notifications.length === 0 ? (
                        <tr>
                          <td colSpan="6" className="admin-empty-cell">
                            <div className="admin-empty-state">No notifications found.</div>
                          </td>
                        </tr>
                      ) : (
                        notifications.map((notif) => (
                          <tr key={notif.id} className={notif.is_read ? "admin-notification-read" : ""}>
                            <td>
                              <strong style={{ fontSize: 13, color: "#0f172a" }}>{notif.title}</strong>
                            </td>
                            <td style={{ fontSize: 13, color: "#334155" }}>{notif.message}</td>
                            <td>
                              <span style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "3px 8px", borderRadius: "100vmax", fontSize: 11.5, fontWeight: 700, background: "#eef2ff", color: "#4338ca", border: "1px solid #c7d2fe" }}>
                                <span style={{ width: 6, height: 6, borderRadius: "50%", background: "#4338ca", display: "inline-block" }} />
                                {notif.type}
                              </span>
                            </td>
                            <td>
                              <span style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "3px 8px", borderRadius: "100vmax", fontSize: 11.5, fontWeight: 700, background: notif.is_read ? "#ecfdf5" : "#fef2f2", color: notif.is_read ? "#15803d" : "#b91c1c", border: notif.is_read ? "1px solid #86efac" : "1px solid #fecaca" }}>
                                <span style={{ width: 6, height: 6, borderRadius: "50%", background: notif.is_read ? "#22c55e" : "#ef4444", display: "inline-block" }} />
                                {notif.is_read ? "Read" : "Unread"}
                              </span>
                            </td>
                            <td>
                              <span style={{ fontSize: 12.5, color: "#64748b" }}>{formatDateTime(notif.created_at)}</span>
                            </td>
                            <td>
                              {!notif.is_read && (
                                <button className="admin-btn sm admin-text-btn" onClick={() => handleMarkNotificationRead(notif.id)}>Mark read</button>
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </section>
            )}

            {/* ================= AUDIT LOGS ================= */}
            {activeSection === "Audit Logs" && (
              <section className="admin-panel">
                <div className="admin-panel-header">
                  <div>
                    <h2 className="admin-panel-title">Audit logs</h2>
                    <p className="admin-panel-desc">Immutable log of administrator and system activity.</p>
                  </div>
                  <button className="admin-text-btn" onClick={loadActivityLogs}>Refresh</button>
                </div>
                <AuditLogBlock />
              </section>
            )}

            {/* ================= PROFILE ================= */}
            {activeSection === "Profile" && (
              <section className="admin-panel">
                <div className="admin-panel-header">
                  <div>
                    <h2 className="admin-panel-title">Profile</h2>
                    <p className="admin-panel-desc">Your administrator account details.</p>
                  </div>
                </div>
                <div className="admin-panel-body">
                  <div style={{ maxWidth: 480, display: "flex", flexDirection: "column", gap: 16 }}>
                    <div className="admin-detail-row">
                      <strong>Name</strong>
                      <span>{currentUserName}</span>
                    </div>
                    <div className="admin-detail-row">
                      <strong>Email</strong>
                      <span>{user?.email || "—"}</span>
                    </div>
                    <div className="admin-detail-row">
                      <strong>Role</strong>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "3px 8px", borderRadius: "100vmax", fontSize: 11.5, fontWeight: 700, background: "#eef2ff", color: "#4338ca", border: "1px solid #c7d2fe" }}>
                        <Shield size={12} /> Platform Administrator
                      </span>
                    </div>
                    <div className="admin-detail-row">
                      <strong>Member since</strong>
                      <span>{formatDate(user?.created_at || "")}</span>
                    </div>
                  </div>
                </div>
              </section>
            )}

            {!["Overview", "User Management", "Creator Management", "Agency Management", "Marketing Team Management", "Content Monitoring", "Campaign Monitoring", "Analytics & Reports", "Notifications", "Audit Logs", "Profile"].includes(activeSection) && (
              <section className="admin-panel admin-module-placeholder">
                <div className="admin-module-icon"><Rocket size={28} /></div>
                <h2>{activeSection}</h2>
                <p>This section is ready to be connected when its backend endpoint and workflow are defined.</p>
                <button className="admin-btn primary" onClick={handleRefresh}>Refresh backend data</button>
              </section>
            )}

            {/* View user detail modal */}
            {viewUser && (
              <div className="admin-modal-overlay" onClick={(e) => { if (e.target.className === "admin-modal-overlay") setViewUser(null); }}>
                <div className="admin-modal" onClick={(e) => e.stopPropagation()}>
                  <div className="admin-modal-header">
                    <h2>User details</h2>
                    <button className="admin-modal-close" onClick={() => setViewUser(null)}><CloseIcon size={16} strokeWidth={2} /></button>
                  </div>
                  <div className="admin-modal-body">
                    <div className="admin-detail-row">
                      <strong>Name</strong>
                      <span>{viewUser.full_name}</span>
                    </div>
                    <div className="admin-detail-row">
                      <strong>Email</strong>
                      <span>{viewUser.email}</span>
                    </div>
                    <div className="admin-detail-row">
                      <strong>Role</strong>
                      <span className="admin-table-role-badge" style={{ textTransform: "capitalize", background: "#eef2ff", color: "#4338ca", borderColor: "#c7d2fe" }}>
                        <User size={12} /> {formatRole(viewUser.role)}
                      </span>
                    </div>
                    <div className="admin-detail-row">
                      <strong>Status</strong>
                      <span className={`admin-table-status ${viewUser.is_active ? "active" : "inactive"}`}>
                        <span className="admin-status-dot"></span>
                        {viewUser.is_active ? "Active" : "Inactive"}
                      </span>
                    </div>
                    <div className="admin-detail-row">
                      <strong>Registered</strong>
                      <span>{formatDate(viewUser.created_at)}</span>
                    </div>
                  </div>
                  <div className="admin-modal-footer">
                    <button className="admin-btn" onClick={() => setViewUser(null)}>Close</button>
                    <button className="admin-btn primary" onClick={() => { setEditUser(viewUser); setViewUser(null); }}>Edit user</button>
                  </div>
                </div>
              </div>
            )}

            {/* Edit user modal */}
            {editUser && (
              <div className="admin-modal-overlay" onClick={(e) => { if (e.target.className === "admin-modal-overlay") setEditUser(null); }}>
                <div className="admin-modal" onClick={(e) => e.stopPropagation()}>
                  <div className="admin-modal-header">
                    <h2>Edit user</h2>
                    <button className="admin-modal-close" onClick={() => setEditUser(null)}><CloseIcon size={16} strokeWidth={2} /></button>
                  </div>
                  <div className="admin-modal-body">
                    <EditUserForm user={editUser} onSave={handleUpdateUser} onClose={() => setEditUser(null)} loading={actionLoading === editUser?.id} />
                  </div>
                </div>
              </div>
            )}

            {/* Delete confirmation dialog */}
            {deleteUserId && (
              <div className="admin-modal-overlay" onClick={() => setDeleteUserId(null)}>
                <div className="admin-modal admin-confirm-dialog" onClick={(e) => e.stopPropagation()}>
                  <div className="admin-confirm-body">
                    <div className="admin-confirm-icon"><AlertCircle size={26} strokeWidth={2} /></div>
                    <h3>Delete this user?</h3>
                    <p>This action cannot be undone. The account and its associated data will be permanently removed.</p>
                    <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 24 }}>
                      <button className="admin-btn sm" onClick={() => setDeleteUserId(null)}>Cancel</button>
                      <button className="admin-btn sm danger" onClick={handleDeleteUser} disabled={deleteConfirmLoading}>
                        {deleteConfirmLoading ? (
                          <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                            <div className="admin-spinner" style={{ width: 14, height: 14, borderWidth: 2 }} />
                            Deleting…
                          </span>
                        ) : (
                          "Delete user"
                        )}
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            )}

            <footer className="admin-footer">
              CreatorIQ Admin Console <span style={{ margin: "0 6px", color: "#c7d2fe" }}>•</span> Connected to your backend API
            </footer>
          </>
        ) : null}
      </main>
    </div>
  );
}

// ------------------------------------------------------------------
// Sub-components
// ------------------------------------------------------------------

function RecentActivityBlock({ loadActivityLogs }) {
  const [logs, setLogs] = useState([]);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    if (!loaded) {
      loadActivityLogs().then((data) => { setLogs(data); setLoaded(true); });
    }
  }, [loadActivityLogs, loaded]);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      {logs.length === 0 ? (
        <div style={{ fontSize: 12.5, color: "#94a3b8", padding: "16px 0", textAlign: "center" }}>No recent activity records.</div>
      ) : (
        logs.slice(0, 6).map((log) => (
          <div key={log.id} style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 0", fontSize: 12.5, color: "#334155", borderBottom: "1px solid #f1f5f9" }}>
            <div style={{ width: 30, fontSize: 11, color: "#64748b", fontWeight: 700 }}>{formatDate(log.created_at)}</div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontWeight: 600, color: "#0f172a" }}>{log.actor_name || "System"}</div>
              <div style={{ fontSize: 11.5, color: "#64748b" }}>{log.action.replaceAll("_", " ")} {log.target_name ? `· ${log.target_name}` : ""}</div>
            </div>
          </div>
        ))
      )}
    </div>
  );
}

function AuditLogBlock() {
  const [logs, setLogs] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const pageSize = 20;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiRequest(`/admin/activity-logs?page=${page}&page_size=${pageSize}`);
      setLogs(data.logs || []);
      setTotal(data.total || 0);
    } catch (err) {
      setLogs([]);
    } finally {
      setLoading(false);
    }
  }, [page]);

  useEffect(() => { load(); }, [load]);

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <>
      <div className="admin-table-wrap">
        <table className="admin-table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Actor</th>
              <th>Action</th>
              <th>Target</th>
              <th>Details</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan="5" className="admin-empty-cell"><div className="admin-loading" style={{ padding: 16 }}>Loading audit logs…</div></td></tr>
            ) : logs.length === 0 ? (
              <tr><td colSpan="5" className="admin-empty-cell"><div className="admin-empty-state">No activity records found.</div></td></tr>
            ) : (
              logs.map((log) => (
                <tr key={log.id}>
                  <td style={{ fontSize: 12.5, color: "#64748b" }}>{formatDateTime(log.created_at)}</td>
                  <td style={{ fontSize: 13, color: "#0f172a", fontWeight: 600 }}>{log.actor_name || "System"}</td>
                  <td style={{ fontSize: 12.5, color: "#334155" }}>{log.action.replaceAll("_", " ")}</td>
                  <td style={{ fontSize: 12.5, color: "#64748b" }}>{log.target_type ? `${log.target_type}` : "—"}{log.target_name ? ` · ${log.target_name}` : ""}</td>
                  <td style={{ fontSize: 12.5, color: "#64748b" }}>{log.details || "—"}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <div className="admin-pagination">
        <button className="admin-page-btn" disabled={page <= 1 || loading} onClick={() => setPage((p) => p - 1)}>← Prev</button>
        <span className="admin-page-info">Page {page} of {totalPages} &nbsp;·&nbsp; {total} records</span>
        <button className="admin-page-btn" disabled={page >= totalPages || loading} onClick={() => setPage((p) => p + 1)}>Next →</button>
      </div>
    </>
  );
}

function EditUserForm({ user: editUser, onSave, onClose, loading }) {
  const [fullName, setFullName] = useState(editUser.full_name);
  const [role, setRole] = useState(editUser.role);
  const [isActive, setIsActive] = useState(editUser.is_active);

  const handleSave = async (e) => {
    e.preventDefault();
    await onSave(editUser.id, { full_name: fullName, role, is_active: isActive });
    onClose();
  };

  return (
    <form onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: 14, maxWidth: 420 }}>
      <div>
        <label style={{ display: "block", fontSize: 11.5, fontWeight: 700, color: "#64748b", marginBottom: 6, textTransform: "uppercase", letterSpacing: "0.5px" }}>Full name</label>
        <input value={fullName} onChange={(e) => setFullName(e.target.value)} className="admin-search" />
      </div>
      <div>
        <label style={{ display: "block", fontSize: 11.5, fontWeight: 700, color: "#64748b", marginBottom: 6, textTransform: "uppercase", letterSpacing: "0.5px" }}>Role</label>
        <select value={role} onChange={(e) => setRole(e.target.value)} className="admin-select">
          {["creator", "agency", "marketing_team", "administrator"].map((r) => (
            <option key={r} value={r}>{formatRole(r)}</option>
          ))}
        </select>
      </div>
      <div>
        <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 11.5, fontWeight: 700, color: "#64748b", textTransform: "uppercase", letterSpacing: "0.5px" }}>
          <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
          Account active
        </label>
      </div>
      <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 8 }}>
        <button type="button" className="admin-btn sm" onClick={onClose}>Cancel</button>
        <button type="submit" className="admin-btn sm primary" disabled={loading}>{loading ? "Saving…" : "Save changes"}</button>
      </div>
    </form>
  );
}

function UserTable({
  users,
  actionLoading,
  usersLoading,
  onToggleStatus,
  onUpdateUser,
  onDeleteUser,
  onViewUser,
  onEditUser,
  hideRoleColumn = false,
  emptyText,
}) {
  return (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead>
          <tr>
            <th>User</th>
            {!hideRoleColumn && <th>Role</th>}
            <th>Email</th>
            <th>Status</th>
            <th>Registered</th>
            <th style={{ textAlign: "right" }}>Actions</th>
          </tr>
        </thead>
        <tbody>
          {users.length === 0 ? (
            <tr>
              <td colSpan={hideRoleColumn ? 5 : 6} className="admin-empty-cell">
                <div className="admin-empty-state">{emptyText}</div>
              </td>
            </tr>
          ) : (
            users.map((item) => (
              <tr key={item.id}>
                <td>
                  <div className="admin-table-cell-user">
                    <div className="admin-table-avatar">{item.full_name.charAt(0).toUpperCase()}</div>
                    <div className="admin-table-user-info">
                      <strong>{item.full_name}</strong>
                      <span>{item.email}</span>
                    </div>
                  </div>
                </td>
                {!hideRoleColumn && (
                  <td>
                    <span className={`admin-table-role-badge ${item.role}`}>{formatRole(item.role)}</span>
                  </td>
                )}
                <td style={{ fontSize: 12.5, color: "#64748b" }}>{item.email}</td>
                <td>
                  <span className={`admin-table-status ${item.is_active ? "active" : "inactive"}`}>
                    <span className="admin-status-dot"></span>
                    {item.is_active ? "Active" : "Inactive"}
                  </span>
                </td>
                <td style={{ fontSize: 12.5, color: "#64748b" }}>{formatDate(item.created_at)}</td>
                <td style={{ textAlign: "right" }}>
                  <div className="admin-table-actions">
                    <button className="admin-action-btn" title="View details" onClick={() => onViewUser(item)} disabled={actionLoading === item.id || usersLoading}>
                      <User size={14} />
                    </button>
                    <button className="admin-action-btn primary" title="Edit user" onClick={() => onEditUser(item)} disabled={actionLoading === item.id || usersLoading}>
                      <Edit size={14} strokeWidth={2} />
                    </button>
                    {item.is_active ? (
                      <button className="admin-action-btn" title="Deactivate user" onClick={() => onToggleStatus(item.id, true)} disabled={actionLoading === item.id || usersLoading}>
                        <UserMinus size={14} strokeWidth={2} />
                      </button>
                    ) : (
                      <button className="admin-action-btn" title="Activate user" onClick={() => onToggleStatus(item.id, false)} disabled={actionLoading === item.id || usersLoading}>
                        <UserPlus size={14} strokeWidth={2} />
                      </button>
                    )}
                    <button className="admin-action-btn danger" title="Delete user" onClick={() => onDeleteUser(item.id)} disabled={actionLoading === item.id || usersLoading}>
                      <Trash2 size={14} strokeWidth={2} />
                    </button>
                  </div>
                </td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}

export default AdminDashboard;
