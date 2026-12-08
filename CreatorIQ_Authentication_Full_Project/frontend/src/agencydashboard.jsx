import React, { useState, useEffect, useMemo } from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import {
  Users,
  Briefcase,
  Layers,
  Video,
  Eye,
  Activity,
  Award,
  Bell,
  Search,
  Plus,
  Edit2,
  Trash2,
  ExternalLink,
  Download,
  Printer,
  X,
  CheckCircle,
  AlertCircle,
  Calendar,
  DollarSign,
  TrendingUp,
  Globe,
  Mail,
  Phone,
  BarChart2,
  Check,
  Shield,
  KeyRound,
  UserCheck,
} from "lucide-react";
import { apiRequest } from "./api";
import "./agency-dashboard.css";

const chartColors = ["#6558f5", "#18a984", "#f5a623", "#e65485", "#5b9af5"];

function AgencyDashboard({ user }) {
  const [activeTab, setActiveTab] = useState("Overview");
  const [loading, setLoading] = useState(false);
  const [alert, setAlert] = useState(null); // { type: 'success' | 'error', message: '' }

  // ---------------------------------------------------------------------------
  // Data States
  // ---------------------------------------------------------------------------
  const [overview, setOverview] = useState(null);
  const [clients, setClients] = useState([]);
  const [creators, setCreators] = useState([]);
  const [campaigns, setCampaigns] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [analyticsRange, setAnalyticsRange] = useState("30d");
  const [notifications, setNotifications] = useState({ items: [], unread_count: 0 });
  const [showNotifDropdown, setShowNotifDropdown] = useState(false);
  const [registeredCreators, setRegisteredCreators] = useState([]);

  // Search & Filter States
  const [clientSearch, setClientSearch] = useState("");
  const [clientStatusFilter, setClientStatusFilter] = useState("All");

  const [creatorSearch, setCreatorSearch] = useState("");
  const [creatorPlatformFilter, setCreatorPlatformFilter] = useState("All");
  const [creatorStatusFilter, setCreatorStatusFilter] = useState("All");

  const [campaignStatusFilter, setCampaignStatusFilter] = useState("All");

  // Reports State
  const [reportType, setReportType] = useState("all");
  const [reportStartDate, setReportStartDate] = useState("");
  const [reportEndDate, setReportEndDate] = useState("");
  const [reportData, setReportData] = useState(null);
  const [reportLoading, setReportLoading] = useState(false);

  // Settings State
  const [settingsForm, setSettingsForm] = useState({
    agency_name: "",
    website: "",
    description: "",
    contact_number: "",
    full_name: "",
    email_notifications: true,
    theme_preference: "system",
  });
  const [passwordForm, setPasswordForm] = useState({
    current_password: "",
    new_password: "",
    confirm_password: "",
  });

  // ---------------------------------------------------------------------------
  // Modals States
  // ---------------------------------------------------------------------------
  // Client Modals
  const [clientModalOpen, setClientModalOpen] = useState(false);
  const [editingClient, setEditingClient] = useState(null);
  const [clientFormData, setClientFormData] = useState({
    name: "",
    email: "",
    phone: "",
    company: "",
    status: "Active",
    website: "",
    social_accounts: "",
    notes: "",
  });
  const [selectedClientDetail, setSelectedClientDetail] = useState(null);
  const [clientDeleteConfirm, setClientDeleteConfirm] = useState(null);

  // Creator Modals
  const [creatorModalOpen, setCreatorModalOpen] = useState(false);
  const [creatorInviteMode, setCreatorInviteMode] = useState("registered"); // 'registered' | 'manual'
  const [creatorFormData, setCreatorFormData] = useState({
    creator_name: "",
    creator_email: "",
    platform: "YouTube",
    status: "Active",
    notes: "",
  });
  const [selectedCreatorDetail, setSelectedCreatorDetail] = useState(null);
  const [creatorDeleteConfirm, setCreatorDeleteConfirm] = useState(null);
  const [creatorComparisonOpen, setCreatorComparisonOpen] = useState(false);
  const [assignCreatorModal, setAssignCreatorModal] = useState(null); // { creatorId, creatorName }
  const [assignCampaignId, setAssignCampaignId] = useState("");

  // Campaign Modals
  const [campaignModalOpen, setCampaignModalOpen] = useState(false);
  const [editingCampaign, setEditingCampaign] = useState(null);
  const [campaignFormData, setCampaignFormData] = useState({
    name: "",
    client_id: "",
    description: "",
    status: "Active",
    budget: "",
    currency: "USD",
    start_date: "",
    end_date: "",
    target_views: "",
    target_engagement_rate: "",
    target_conversions: "",
    creator_ids: [],
  });
  const [selectedCampaignDetail, setSelectedCampaignDetail] = useState(null);
  const [campaignDeleteConfirm, setCampaignDeleteConfirm] = useState(null);

  // ---------------------------------------------------------------------------
  // Data Fetching
  // ---------------------------------------------------------------------------
  function showAlert(message, type = "success") {
    setAlert({ message, type });
    setTimeout(() => {
      setAlert((curr) => (curr?.message === message ? null : curr));
    }, 4500);
  }

  async function fetchOverview() {
    try {
      const data = await apiRequest("/agency/overview");
      setOverview(data);
    } catch (err) {
      console.error("Failed to fetch overview:", err);
    }
  }

  async function fetchClients() {
    try {
      const params = new URLSearchParams();
      if (clientSearch) params.set("search", clientSearch);
      if (clientStatusFilter !== "All") params.set("status", clientStatusFilter);
      const queryStr = params.toString() ? `?${params.toString()}` : "";
      const data = await apiRequest(`/agency/clients${queryStr}`);
      setClients(data);
    } catch (err) {
      console.error("Failed to fetch clients:", err);
    }
  }

  async function fetchCreators() {
    try {
      const params = new URLSearchParams();
      if (creatorSearch) params.set("search", creatorSearch);
      if (creatorPlatformFilter !== "All") params.set("platform", creatorPlatformFilter);
      if (creatorStatusFilter !== "All") params.set("status", creatorStatusFilter);
      const queryStr = params.toString() ? `?${params.toString()}` : "";
      const data = await apiRequest(`/agency/creators${queryStr}`);
      setCreators(data);
    } catch (err) {
      console.error("Failed to fetch creators:", err);
    }
  }

  async function fetchCampaigns() {
    try {
      const params = new URLSearchParams();
      if (campaignStatusFilter !== "All") params.set("status", campaignStatusFilter);
      const queryStr = params.toString() ? `?${params.toString()}` : "";
      const data = await apiRequest(`/agency/campaigns${queryStr}`);
      setCampaigns(data);
    } catch (err) {
      console.error("Failed to fetch campaigns:", err);
    }
  }

  async function fetchAnalytics(range = analyticsRange) {
    try {
      const data = await apiRequest(`/agency/analytics?range=${range}`);
      setAnalytics(data);
    } catch (err) {
      console.error("Failed to fetch analytics:", err);
    }
  }

  async function fetchNotifications() {
    try {
      const data = await apiRequest("/agency/notifications");
      setNotifications(data);
    } catch (err) {
      console.error("Failed to fetch notifications:", err);
    }
  }

  async function fetchRegisteredCreators() {
    try {
      const data = await apiRequest("/agency/registered-creators");
      setRegisteredCreators(data);
    } catch (err) {
      console.error("Failed to fetch registered creators:", err);
    }
  }

  async function fetchSettings() {
    try {
      const data = await apiRequest("/agency/settings");
      setSettingsForm({
        agency_name: data.agency_name || "",
        website: data.website || "",
        description: data.description || "",
        contact_number: data.contact_number || "",
        full_name: data.full_name || "",
        email_notifications: data.email_notifications,
        theme_preference: data.theme_preference,
      });
    } catch (err) {
      console.error("Failed to fetch settings:", err);
    }
  }

  async function generateReport() {
    setReportLoading(true);
    try {
      const params = new URLSearchParams();
      params.set("report_type", reportType);
      if (reportStartDate) params.set("start_date", reportStartDate);
      if (reportEndDate) params.set("end_date", reportEndDate);
      const data = await apiRequest(`/agency/reports?${params.toString()}`);
      setReportData(data);
    } catch (err) {
      showAlert(err.message || "Failed to generate report", "error");
    } finally {
      setReportLoading(false);
    }
  }

  // Initial load
  useEffect(() => {
    setLoading(true);
    Promise.all([
      fetchOverview(),
      fetchClients(),
      fetchCreators(),
      fetchCampaigns(),
      fetchAnalytics(analyticsRange),
      fetchNotifications(),
      fetchRegisteredCreators(),
      fetchSettings(),
      generateReport(),
    ]).finally(() => setLoading(false));
  }, []);

  // Search/filter triggers
  useEffect(() => {
    fetchClients();
  }, [clientSearch, clientStatusFilter]);

  useEffect(() => {
    fetchCreators();
  }, [creatorSearch, creatorPlatformFilter, creatorStatusFilter]);

  useEffect(() => {
    fetchCampaigns();
  }, [campaignStatusFilter]);

  useEffect(() => {
    fetchAnalytics(analyticsRange);
  }, [analyticsRange]);

  // ---------------------------------------------------------------------------
  // Client Management Handlers
  // ---------------------------------------------------------------------------
  function openAddClientModal() {
    setEditingClient(null);
    setClientFormData({
      name: "",
      email: "",
      phone: "",
      company: "",
      status: "Active",
      website: "",
      social_accounts: "",
      notes: "",
    });
    setClientModalOpen(true);
  }

  function openEditClientModal(client) {
    setEditingClient(client);
    setClientFormData({
      name: client.name || "",
      email: client.email || "",
      phone: client.phone || "",
      company: client.company || "",
      status: client.status || "Active",
      website: client.website || "",
      social_accounts: client.social_accounts || "",
      notes: client.notes || "",
    });
    setClientModalOpen(true);
  }

  async function handleSaveClient(e) {
    e.preventDefault();
    if (!clientFormData.name.trim() || !clientFormData.email.trim()) {
      return showAlert("Name and email are required.", "error");
    }
    setLoading(true);
    try {
      if (editingClient) {
        await apiRequest(`/agency/clients/${editingClient.id}`, {
          method: "PUT",
          body: JSON.stringify(clientFormData),
        });
        showAlert("Client updated successfully.");
      } else {
        await apiRequest("/agency/clients", {
          method: "POST",
          body: JSON.stringify(clientFormData),
        });
        showAlert("Client created successfully.");
      }
      setClientModalOpen(false);
      fetchClients();
      fetchOverview();
      fetchNotifications();
    } catch (err) {
      showAlert(err.message || "Failed to save client.", "error");
    } finally {
      setLoading(false);
    }
  }

  async function handleDeleteClient(clientId) {
    setLoading(true);
    try {
      await apiRequest(`/agency/clients/${clientId}`, { method: "DELETE" });
      showAlert("Client deleted successfully.");
      setClientDeleteConfirm(null);
      fetchClients();
      fetchOverview();
      fetchNotifications();
    } catch (err) {
      showAlert(err.message || "Failed to delete client.", "error");
    } finally {
      setLoading(false);
    }
  }

  async function viewClientDetails(clientId) {
    try {
      const data = await apiRequest(`/agency/clients/${clientId}`);
      setSelectedClientDetail(data);
    } catch (err) {
      showAlert(err.message || "Failed to load client details.", "error");
    }
  }

  async function handleConnectCreatorToClient(clientId, creatorId) {
    try {
      await apiRequest(`/agency/clients/${clientId}/creators`, {
        method: "POST",
        body: JSON.stringify({ creator_id: creatorId }),
      });
      showAlert("Creator linked to client.");
      viewClientDetails(clientId);
      fetchClients();
    } catch (err) {
      showAlert(err.message || "Failed to connect creator.", "error");
    }
  }

  async function handleDisconnectCreatorFromClient(clientId, creatorId) {
    try {
      await apiRequest(`/agency/clients/${clientId}/creators/${creatorId}`, {
        method: "DELETE",
      });
      showAlert("Creator disconnected from client.");
      viewClientDetails(clientId);
      fetchClients();
    } catch (err) {
      showAlert(err.message || "Failed to disconnect creator.", "error");
    }
  }

  // ---------------------------------------------------------------------------
  // Creator Management Handlers
  // ---------------------------------------------------------------------------
  function openAddCreatorModal() {
    setCreatorFormData({
      creator_name: "",
      creator_email: "",
      platform: "YouTube",
      status: "Active",
      notes: "",
    });
    fetchRegisteredCreators();
    setCreatorModalOpen(true);
  }

  async function handleAddRegisteredCreator(regCreator) {
    setLoading(true);
    try {
      await apiRequest("/agency/creators", {
        method: "POST",
        body: JSON.stringify({
          creator_name: regCreator.name,
          creator_email: regCreator.email,
          platform: regCreator.platform || "YouTube",
          status: "Active",
        }),
      });
      showAlert(`Creator ${regCreator.name} added to agency roster!`);
      setCreatorModalOpen(false);
      fetchCreators();
      fetchOverview();
      fetchAnalytics();
      fetchNotifications();
    } catch (err) {
      showAlert(err.message || "Failed to add creator.", "error");
    } finally {
      setLoading(false);
    }
  }

  async function handleSaveCreator(e) {
    e.preventDefault();
    if (!creatorFormData.creator_email.trim()) {
      return showAlert("Creator email is required.", "error");
    }
    setLoading(true);
    try {
      await apiRequest("/agency/creators", {
        method: "POST",
        body: JSON.stringify(creatorFormData),
      });
      showAlert("Creator added / invitation registered.");
      setCreatorModalOpen(false);
      fetchCreators();
      fetchOverview();
      fetchAnalytics();
      fetchNotifications();
    } catch (err) {
      showAlert(err.message || "Failed to save creator.", "error");
    } finally {
      setLoading(false);
    }
  }

  async function handleDeleteCreator(creatorId) {
    setLoading(true);
    try {
      await apiRequest(`/agency/creators/${creatorId}`, { method: "DELETE" });
      showAlert("Creator removed from roster.");
      setCreatorDeleteConfirm(null);
      fetchCreators();
      fetchOverview();
      fetchAnalytics();
      fetchNotifications();
    } catch (err) {
      showAlert(err.message || "Failed to remove creator.", "error");
    } finally {
      setLoading(false);
    }
  }

  async function viewCreatorProfile(creatorId) {
    try {
      const data = await apiRequest(`/agency/creators/${creatorId}`);
      setSelectedCreatorDetail(data);
    } catch (err) {
      showAlert(err.message || "Failed to load creator profile.", "error");
    }
  }

  async function handleAssignCreatorToCampaign() {
    if (!assignCampaignId) {
      return showAlert("Please choose a campaign.", "error");
    }
    setLoading(true);
    try {
      const camp = campaigns.find((c) => c.id === parseInt(assignCampaignId));
      if (!camp) return;
      const currentCreatorIds = camp.assigned_creators.map((c) => c.id);
      if (!currentCreatorIds.includes(assignCreatorModal.creatorId)) {
        currentCreatorIds.push(assignCreatorModal.creatorId);
      }
      await apiRequest(`/agency/campaigns/${camp.id}`, {
        method: "PUT",
        body: JSON.stringify({ creator_ids: currentCreatorIds }),
      });
      showAlert(`Assigned ${assignCreatorModal.creatorName} to ${camp.name}!`);
      setAssignCreatorModal(null);
      fetchCampaigns();
      fetchOverview();
    } catch (err) {
      showAlert(err.message || "Failed to assign creator to campaign.", "error");
    } finally {
      setLoading(false);
    }
  }

  // ---------------------------------------------------------------------------
  // Campaign Management Handlers
  // ---------------------------------------------------------------------------
  function openCreateCampaignModal() {
    setEditingCampaign(null);
    setCampaignFormData({
      name: "",
      client_id: clients.length > 0 ? clients[0].id : "",
      description: "",
      status: "Active",
      budget: "",
      currency: "USD",
      start_date: "",
      end_date: "",
      target_views: "",
      target_engagement_rate: "",
      target_conversions: "",
      creator_ids: [],
    });
    setCampaignModalOpen(true);
  }

  function openEditCampaignModal(campaign) {
    setEditingCampaign(campaign);
    setCampaignFormData({
      name: campaign.name || "",
      client_id: campaign.client_id || "",
      description: campaign.description || "",
      status: campaign.status || "Active",
      budget: campaign.budget !== null ? campaign.budget : "",
      currency: campaign.currency || "USD",
      start_date: campaign.start_date || "",
      end_date: campaign.end_date || "",
      target_views: campaign.target_views !== null ? campaign.target_views : "",
      target_engagement_rate:
        campaign.target_engagement_rate !== null ? campaign.target_engagement_rate : "",
      target_conversions:
        campaign.target_conversions !== null ? campaign.target_conversions : "",
      creator_ids: campaign.assigned_creators.map((c) => c.id),
    });
    setCampaignModalOpen(true);
  }

  async function handleSaveCampaign(e) {
    e.preventDefault();
    if (!campaignFormData.name.trim()) {
      return showAlert("Campaign name is required.", "error");
    }
    setLoading(true);
    const payload = {
      ...campaignFormData,
      client_id: campaignFormData.client_id ? parseInt(campaignFormData.client_id) : null,
      budget: campaignFormData.budget ? parseInt(campaignFormData.budget) : null,
      target_views: campaignFormData.target_views
        ? parseInt(campaignFormData.target_views)
        : null,
      target_engagement_rate: campaignFormData.target_engagement_rate
        ? parseFloat(campaignFormData.target_engagement_rate)
        : null,
      target_conversions: campaignFormData.target_conversions
        ? parseInt(campaignFormData.target_conversions)
        : null,
      start_date: campaignFormData.start_date || null,
      end_date: campaignFormData.end_date || null,
    };
    try {
      if (editingCampaign) {
        await apiRequest(`/agency/campaigns/${editingCampaign.id}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        showAlert("Campaign updated successfully.");
      } else {
        await apiRequest("/agency/campaigns", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showAlert("Campaign created successfully.");
      }
      setCampaignModalOpen(false);
      fetchCampaigns();
      fetchOverview();
      fetchAnalytics();
      fetchNotifications();
    } catch (err) {
      showAlert(err.message || "Failed to save campaign.", "error");
    } finally {
      setLoading(false);
    }
  }

  async function handleDeleteCampaign(campaignId) {
    setLoading(true);
    try {
      await apiRequest(`/agency/campaigns/${campaignId}`, { method: "DELETE" });
      showAlert("Campaign deleted successfully.");
      setCampaignDeleteConfirm(null);
      fetchCampaigns();
      fetchOverview();
      fetchAnalytics();
      fetchNotifications();
    } catch (err) {
      showAlert(err.message || "Failed to delete campaign.", "error");
    } finally {
      setLoading(false);
    }
  }

  async function viewCampaignDetails(campaignId) {
    try {
      const data = await apiRequest(`/agency/campaigns/${campaignId}`);
      setSelectedCampaignDetail(data);
    } catch (err) {
      showAlert(err.message || "Failed to load campaign details.", "error");
    }
  }

  // ---------------------------------------------------------------------------
  // Reports Handlers
  // ---------------------------------------------------------------------------
  function exportCSV() {
    const params = new URLSearchParams();
    params.set("report_type", reportType);
    if (reportStartDate) params.set("start_date", reportStartDate);
    if (reportEndDate) params.set("end_date", reportEndDate);
    const url = `${import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api"}/agency/reports/export?${params.toString()}`;
    const token = sessionStorage.getItem("access_token");

    fetch(url, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => res.blob())
      .then((blob) => {
        const link = document.createElement("a");
        link.href = window.URL.createObjectURL(blob);
        link.download = `agency_report_${reportType}_${new Date().toISOString().slice(0, 10)}.csv`;
        link.click();
      })
      .catch((err) => showAlert("CSV Export failed: " + err.message, "error"));
  }

  function printPDF() {
    window.print();
  }

  // ---------------------------------------------------------------------------
  // Notifications Handlers
  // ---------------------------------------------------------------------------
  async function markNotificationAsRead(notifId) {
    try {
      await apiRequest(`/agency/notifications/${notifId}/read`, { method: "PUT" });
      fetchNotifications();
    } catch (err) {
      console.error(err);
    }
  }

  async function markAllNotificationsAsRead() {
    try {
      await apiRequest("/agency/notifications/read-all", { method: "POST" });
      fetchNotifications();
      showAlert("All notifications marked as read.");
    } catch (err) {
      console.error(err);
    }
  }

  // ---------------------------------------------------------------------------
  // Settings Handlers
  // ---------------------------------------------------------------------------
  async function handleSaveSettings(e) {
    e.preventDefault();
    setLoading(true);
    try {
      await apiRequest("/agency/settings", {
        method: "PUT",
        body: JSON.stringify(settingsForm),
      });
      showAlert("Agency settings saved successfully.");
      fetchSettings();
    } catch (err) {
      showAlert(err.message || "Failed to save settings.", "error");
    } finally {
      setLoading(false);
    }
  }

  async function handleChangePassword(e) {
    e.preventDefault();
    if (passwordForm.new_password !== passwordForm.confirm_password) {
      return showAlert("New passwords do not match.", "error");
    }
    if (passwordForm.new_password.length < 8) {
      return showAlert("New password must be at least 8 characters.", "error");
    }
    setLoading(true);
    try {
      await apiRequest("/agency/change-password", {
        method: "PUT",
        body: JSON.stringify(passwordForm),
      });
      showAlert("Password updated successfully.");
      setPasswordForm({ current_password: "", new_password: "", confirm_password: "" });
      fetchNotifications();
    } catch (err) {
      showAlert(err.message || "Failed to update password.", "error");
    } finally {
      setLoading(false);
    }
  }

  // ---------------------------------------------------------------------------
  // Helpers
  // ---------------------------------------------------------------------------
  const formatNumber = (num) => {
    if (num === null || num === undefined) return "--";
    if (num >= 1000000000) return (num / 1000000000).toFixed(1) + "B";
    if (num >= 1000000) return (num / 1000000).toFixed(1) + "M";
    if (num >= 1000) return (num / 1000).toFixed(1) + "K";
    return num.toLocaleString();
  };

  const formatCurrency = (amount, currency = "USD") => {
    if (amount === null || amount === undefined) return "--";
    const symbol = currency === "INR" ? "₹" : currency === "EUR" ? "€" : "$";
    return `${symbol}${amount.toLocaleString()}`;
  };

  const statusClass = (status) =>
    (status || "").toLowerCase().replace(/\s+/g, "-");

  const menuItems = [
    { name: "Overview", icon: "◫" },
    { name: "Client Management", icon: "👥" },
    { name: "Creator Management", icon: "♙" },
    { name: "Campaigns", icon: "▣" },
    { name: "Analytics", icon: "▥" },
    { name: "Reports", icon: "▤" },
    { name: "Notifications", icon: "🔔" },
    { name: "Settings", icon: "⚙" },
  ];

  // 8 Dynamic Overview Cards
  const overviewCards = [
    {
      title: "Total Clients",
      value: overview ? overview.total_clients : 0,
      icon: <Briefcase size={20} />,
      color: "purple",
      note: "Authorized agency clients",
    },
    {
      title: "Active Creators",
      value: overview ? overview.active_creators : 0,
      icon: <Users size={20} />,
      color: "green",
      note: "Connected & roster creators",
    },
    {
      title: "Total Campaigns",
      value: overview ? overview.total_campaigns : 0,
      icon: <Layers size={20} />,
      color: "orange",
      note: "All planned collaborations",
    },
    {
      title: "Active Campaigns",
      value: overview ? overview.active_campaigns : 0,
      icon: <TrendingUp size={20} />,
      color: "pink",
      note: "Currently live campaigns",
    },
    {
      title: "Total Content Published",
      value: overview ? overview.total_content_published : 0,
      icon: <Video size={20} />,
      color: "purple",
      note: "Videos across roster creators",
    },
    {
      title: "Total Campaign Views",
      value: overview ? formatNumber(overview.total_campaign_views) : 0,
      icon: <Eye size={20} />,
      color: "green",
      note: "Real views from creator content",
    },
    {
      title: "Avg. Engagement Rate",
      value: overview ? `${overview.average_engagement_rate}%` : "0.0%",
      icon: <Activity size={20} />,
      color: "orange",
      note: "(Likes + Comments) / Views",
    },
    {
      title: "Total Audience Reach",
      value:
        overview && overview.total_audience_reach !== null
          ? formatNumber(overview.total_audience_reach)
          : "Data pending",
      icon: <Award size={20} />,
      color: "pink",
      note:
        overview && overview.total_audience_reach !== null
          ? "Connected creator subscribers"
          : "Awaiting connected channels",
    },
  ];

  // Chart data from real DB
  const campaignStatusData = useMemo(() => {
    if (!campaigns.length) return [];
    const counts = {};
    campaigns.forEach((c) => {
      counts[c.status] = (counts[c.status] || 0) + 1;
    });
    return Object.keys(counts).map((k) => ({ name: k, value: counts[k] }));
  }, [campaigns]);

  const creatorBarData = useMemo(() => {
    if (!analytics || !analytics.creator_comparison.length) return [];
    return analytics.creator_comparison.map((c) => ({
      name: c.name,
      subscribers: c.subscribers,
      views: c.views,
      engagement: c.engagement_rate,
    }));
  }, [analytics]);

  const campaignBarData = useMemo(() => {
    if (!analytics || !analytics.campaign_comparison.length) return [];
    return analytics.campaign_comparison.map((c) => ({
      name: c.name.length > 14 ? c.name.slice(0, 14) + "..." : c.name,
      views: c.views,
      target: c.target_views,
      progress: c.progress,
    }));
  }, [analytics]);

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------
  return (
    <div className="agency-dashboard">
      {/* Toast Alert */}
      {alert && (
        <div
          style={{
            position: "fixed",
            top: "24px",
            right: "24px",
            zIndex: 10000,
            maxWidth: "400px",
          }}
          className={`agency-alert-banner ${alert.type}`}
        >
          <span>{alert.message}</span>
          <button type="button" onClick={() => setAlert(null)}>
            ×
          </button>
        </div>
      )}

      {/* Sidebar */}
      <aside className="agency-sidebar">
        <div className="agency-brand">
          <div className="agency-brand-icon">C</div>
          <div>
            <h2>CreatorIQ</h2>
            <span>Agency Portal</span>
          </div>
        </div>

        <div className="agency-menu-label">WORKSPACE</div>

        <nav className="agency-nav">
          {menuItems.map((item) => (
            <button
              type="button"
              key={item.name}
              className={`agency-nav-item ${activeTab === item.name ? "selected" : ""}`}
              onClick={() => {
                setActiveTab(item.name);
                setShowNotifDropdown(false);
              }}
            >
              <span className="agency-nav-icon">{item.icon}</span>
              <span>{item.name}</span>
              {item.name === "Notifications" && notifications.unread_count > 0 && (
                <span
                  style={{
                    marginLeft: "auto",
                    background: "#e65485",
                    color: "#fff",
                    borderRadius: "10px",
                    padding: "2px 7px",
                    fontSize: "10px",
                    fontWeight: "800",
                  }}
                >
                  {notifications.unread_count}
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className="agency-sidebar-bottom">
          <div className="agency-help-icon">?</div>
          <h4>Need help?</h4>
          <p>Manage your clients, creators, campaigns, and reports seamlessly.</p>
          <button type="button" onClick={() => setActiveTab("Reports")}>
            Generate reports
          </button>
        </div>

        <div className="agency-sidebar-footer">
          <div className="agency-avatar">
            {(settingsForm.agency_name || user?.full_name || user?.email || "A")
              .charAt(0)
              .toUpperCase()}
          </div>
          <div className="agency-footer-user">
            <strong>
              {settingsForm.agency_name || user?.full_name || user?.email || "Agency Account"}
            </strong>
            <span>{user?.email || "agency@creatoriq.com"}</span>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <main className="agency-main">
        <header className="agency-topbar">
          <div>
            <div className="agency-breadcrumb">Workspace / {activeTab}</div>
            <h1>{activeTab}</h1>
            <p>Empower your agency with dynamic creator metrics, client workflows, and live data.</p>
          </div>

          <div className="agency-top-actions" style={{ position: "relative" }}>
            <button
              type="button"
              className="agency-notification"
              aria-label="Notifications"
              onClick={() => setShowNotifDropdown(!showNotifDropdown)}
            >
              <Bell size={18} />
              {notifications.unread_count > 0 && <span />}
            </button>

            {/* Notification Dropdown Flyout */}
            {showNotifDropdown && (
              <div className="agency-notif-dropdown">
                <div className="agency-notif-header">
                  <h4>Notifications ({notifications.unread_count} unread)</h4>
                  {notifications.unread_count > 0 && (
                    <button type="button" onClick={markAllNotificationsAsRead}>
                      Mark all as read
                    </button>
                  )}
                </div>
                <div className="agency-notif-list">
                  {notifications.items.length === 0 ? (
                    <p style={{ color: "#858ba5", fontSize: "12px", textAlign: "center", padding: "10px" }}>
                      No notifications yet.
                    </p>
                  ) : (
                    notifications.items.map((n) => (
                      <div
                        key={n.id}
                        className={`agency-notif-item ${!n.is_read ? "unread" : ""}`}
                        onClick={() => markNotificationAsRead(n.id)}
                      >
                        <div className="agency-notif-icon">
                          <Bell size={14} />
                        </div>
                        <div className="agency-notif-content">
                          <strong>{n.title}</strong>
                          <p>{n.message}</p>
                          <small>{new Date(n.created_at).toLocaleString()}</small>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}

            <div className="agency-profile" onClick={() => setActiveTab("Settings")} style={{ cursor: "pointer" }}>
              <div className="agency-avatar">
                {(settingsForm.agency_name || user?.full_name || user?.email || "A")
                  .charAt(0)
                  .toUpperCase()}
              </div>
              <div>
                <strong>{settingsForm.agency_name || user?.full_name || "Agency Manager"}</strong>
                <span>Agency Account</span>
              </div>
            </div>
          </div>
        </header>

        {/* ------------------------------------------------------------------
            TAB 1: OVERVIEW
        ------------------------------------------------------------------- */}
        {activeTab === "Overview" && (
          <>
            <section className="agency-welcome">
              <div>
                <span className="agency-eyebrow">AGENCY WORKSPACE</span>
                <h2>Welcome back, {settingsForm.agency_name || user?.full_name || "Agency Manager"}! ✨</h2>
                <p>
                  Here is your real-time creator network, live campaign performance, and client insights.
                </p>
                <div style={{ display: "flex", gap: "10px", marginTop: "15px" }}>
                  <button type="button" onClick={() => setActiveTab("Campaigns")}>
                    Track campaigns <span>→</span>
                  </button>
                  <button
                    type="button"
                    style={{ background: "#ffffff", color: "#6558ed", border: "1px solid #dcd7ff" }}
                    onClick={() => setActiveTab("Client Management")}
                  >
                    Manage clients <span>→</span>
                  </button>
                </div>
              </div>
              <div className="agency-welcome-art">✦</div>
            </section>

            {/* 8 Dynamic Metric Cards */}
            <section className="agency-stats-grid" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))" }}>
              {overviewCards.map((stat) => (
                <article className="agency-stat-card" key={stat.title}>
                  <div className="agency-stat-top">
                    <span>{stat.title}</span>
                    <div className={`agency-stat-icon ${stat.color}`}>{stat.icon}</div>
                  </div>
                  <h2>{stat.value}</h2>
                  <p>{stat.note}</p>
                </article>
              ))}
            </section>

            {/* Real Data Charts */}
            <section className="agency-graphs-grid">
              <article className="agency-panel">
                <div className="agency-panel-heading">
                  <div>
                    <h3>Creator Channel Performance</h3>
                    <p>Subscribers and video views across connected creators</p>
                  </div>
                </div>
                <div className="agency-chart">
                  {creatorBarData.length > 0 ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={creatorBarData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e8eaf3" />
                        <XAxis dataKey="name" />
                        <YAxis />
                        <Tooltip />
                        <Legend />
                        <Bar dataKey="subscribers" name="Subscribers" fill="#6558f5" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="views" name="Channel Views" fill="#18a984" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  ) : (
                    <div style={{ textAlign: "center", padding: "80px 20px", color: "#9297ad" }}>
                      <p>No creators in roster yet.</p>
                      <button className="agency-action-btn" onClick={() => setActiveTab("Creator Management")}>
                        Add creator to view analytics
                      </button>
                    </div>
                  )}
                </div>
              </article>

              <article className="agency-panel">
                <div className="agency-panel-heading">
                  <div>
                    <h3>Campaign Status Breakdown</h3>
                    <p>Current distribution of active and completed campaigns</p>
                  </div>
                </div>
                <div className="agency-chart">
                  {campaignStatusData.length > 0 ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={campaignStatusData}
                          dataKey="value"
                          nameKey="name"
                          cx="50%"
                          cy="50%"
                          outerRadius={90}
                          label
                        >
                          {campaignStatusData.map((entry, index) => (
                            <Cell key={entry.name} fill={chartColors[index % chartColors.length]} />
                          ))}
                        </Pie>
                        <Tooltip />
                        <Legend />
                      </PieChart>
                    </ResponsiveContainer>
                  ) : (
                    <div style={{ textAlign: "center", padding: "80px 20px", color: "#9297ad" }}>
                      <p>No campaigns created yet.</p>
                      <button className="agency-action-btn" onClick={() => setActiveTab("Campaigns")}>
                        Create your first campaign
                      </button>
                    </div>
                  )}
                </div>
              </article>
            </section>

            {/* Recent Campaigns Table */}
            <section className="agency-panel agency-campaign-panel" style={{ marginBottom: "24px" }}>
              <div className="agency-panel-heading">
                <div>
                  <h3>Recent Campaigns</h3>
                  <p>Track ongoing campaigns and actual metrics</p>
                </div>
                <button type="button" onClick={() => setActiveTab("Campaigns")}>
                  View all campaigns →
                </button>
              </div>

              <div className="agency-table-wrapper">
                <table className="agency-table">
                  <thead>
                    <tr>
                      <th>Campaign</th>
                      <th>Client</th>
                      <th>Creators</th>
                      <th>Budget</th>
                      <th>Actual Views</th>
                      <th>Status</th>
                      <th>Progress</th>
                    </tr>
                  </thead>
                  <tbody>
                    {campaigns.slice(0, 5).map((campaign) => (
                      <tr key={campaign.id}>
                        <td>
                          <strong>{campaign.name}</strong>
                          <small className="agency-cell-subtitle">
                            {campaign.start_date || "No start date"} → {campaign.end_date || "Open"}
                          </small>
                        </td>
                        <td>{campaign.client_name || "Unassigned"}</td>
                        <td>{campaign.creator_count} assigned</td>
                        <td>{formatCurrency(campaign.budget, campaign.currency)}</td>
                        <td>{formatNumber(campaign.actual_views)} views</td>
                        <td>
                          <span className={`agency-status ${statusClass(campaign.status)}`}>
                            {campaign.status}
                          </span>
                        </td>
                        <td>
                          <div style={{ width: "90px" }}>
                            <div className="agency-progress-track">
                              <div
                                className="agency-progress-fill purple"
                                style={{ width: `${Math.min(campaign.progress_percent, 100)}%` }}
                              />
                            </div>
                            <small style={{ fontSize: "10px", color: "#858ba5" }}>
                              {campaign.progress_percent}%
                            </small>
                          </div>
                        </td>
                      </tr>
                    ))}
                    {campaigns.length === 0 && (
                      <tr>
                        <td colSpan="7" className="agency-empty">
                          No campaigns yet. Click "Campaigns" to create one.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>

            {/* Quick Actions */}
            <section className="agency-panel agency-activity-panel">
              <div className="agency-panel-heading">
                <div>
                  <h3>Quick Actions</h3>
                  <p>Jump directly to manage your agency operations</p>
                </div>
              </div>
              <div className="agency-quick-actions">
                <button type="button" onClick={() => setActiveTab("Client Management")}>
                  <span>👥</span>
                  <div>
                    <strong>Manage Clients</strong>
                    <small>Add, edit & connect brand clients</small>
                  </div>
                  <b>→</b>
                </button>
                <button type="button" onClick={() => setActiveTab("Creator Management")}>
                  <span>♙</span>
                  <div>
                    <strong>Roster & Creators</strong>
                    <small>Invite creators & analyze channels</small>
                  </div>
                  <b>→</b>
                </button>
                <button type="button" onClick={() => setActiveTab("Campaigns")}>
                  <span>▣</span>
                  <div>
                    <strong>Launch Campaign</strong>
                    <small>Set goals, assign creators & track</small>
                  </div>
                  <b>→</b>
                </button>
              </div>
            </section>
          </>
        )}

        {/* ------------------------------------------------------------------
            TAB 2: CLIENT MANAGEMENT
        ------------------------------------------------------------------- */}
        {activeTab === "Client Management" && (
          <section className="agency-panel agency-page-panel">
            <div className="agency-panel-heading">
              <div>
                <h3>Client Management</h3>
                <p>Manage your client directory, social accounts, and creator connections.</p>
              </div>
              <div style={{ display: "flex", gap: "10px", alignItems: "center" }}>
                <span className="agency-count-badge">{clients.length} clients</span>
                <button
                  type="button"
                  className="agency-primary-button"
                  style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}
                  onClick={openAddClientModal}
                >
                  <Plus size={16} /> Add Client
                </button>
              </div>
            </div>

            {/* Search and Status Filters */}
            <div className="agency-controls-bar">
              <div style={{ position: "relative", width: "100%", maxWidth: "340px" }}>
                <Search
                  size={16}
                  style={{ position: "absolute", left: "12px", top: "14px", color: "#8a90aa" }}
                />
                <input
                  className="agency-search"
                  style={{ paddingLeft: "36px", marginBottom: 0 }}
                  type="search"
                  placeholder="Search by client name, email or company..."
                  value={clientSearch}
                  onChange={(e) => setClientSearch(e.target.value)}
                />
              </div>

              <div className="agency-filter-pills">
                {["All", "Active", "Lead", "Onboarding", "Inactive"].map((st) => (
                  <button
                    key={st}
                    type="button"
                    className={`agency-filter-pill ${clientStatusFilter === st ? "active" : ""}`}
                    onClick={() => setClientStatusFilter(st)}
                  >
                    {st}
                  </button>
                ))}
              </div>
            </div>

            {/* Clients Table */}
            <div className="agency-table-wrapper">
              <table className="agency-table">
                <thead>
                  <tr>
                    <th>Client</th>
                    <th>Contact Info</th>
                    <th>Status</th>
                    <th>Creators Linked</th>
                    <th>Campaigns</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {clients.map((client) => (
                    <tr key={client.id}>
                      <td>
                        <strong>{client.name}</strong>
                        <small className="agency-cell-subtitle">
                          {client.company || "Individual Brand"}
                        </small>
                      </td>
                      <td>
                        <div>{client.email}</div>
                        {client.phone && (
                          <small className="agency-cell-subtitle">{client.phone}</small>
                        )}
                      </td>
                      <td>
                        <span className={`agency-status ${statusClass(client.status)}`}>
                          {client.status}
                        </span>
                      </td>
                      <td>
                        <span
                          style={{
                            background: "#efedff",
                            color: "#6558ed",
                            padding: "3px 8px",
                            borderRadius: "12px",
                            fontWeight: "700",
                          }}
                        >
                          {client.creator_count} creators
                        </span>
                      </td>
                      <td>{client.campaign_count} campaigns</td>
                      <td>
                        <div className="agency-actions-cell">
                          <button
                            type="button"
                            className="agency-action-btn"
                            title="View Client Details"
                            onClick={() => viewClientDetails(client.id)}
                          >
                            <Eye size={14} /> View
                          </button>
                          <button
                            type="button"
                            className="agency-action-btn"
                            title="Edit Client"
                            onClick={() => openEditClientModal(client)}
                          >
                            <Edit2 size={14} /> Edit
                          </button>
                          <button
                            type="button"
                            className="agency-action-btn danger"
                            title="Delete Client"
                            onClick={() => setClientDeleteConfirm(client)}
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {clients.length === 0 && (
                    <tr>
                      <td colSpan="6" className="agency-empty">
                        <p style={{ color: "#777d94" }}>No clients found matching your filter.</p>
                        <button
                          type="button"
                          className="agency-action-btn"
                          style={{ marginTop: "10px" }}
                          onClick={openAddClientModal}
                        >
                          + Add your first client
                        </button>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* ------------------------------------------------------------------
            TAB 3: CREATOR MANAGEMENT
        ------------------------------------------------------------------- */}
        {activeTab === "Creator Management" && (
          <section className="agency-panel agency-page-panel">
            <div className="agency-panel-heading">
              <div>
                <h3>Creator Management</h3>
                <p>Manage registered creators, verify connected channels, and review video metrics.</p>
              </div>
              <div style={{ display: "flex", gap: "10px", alignItems: "center" }}>
                <button
                  type="button"
                  className="agency-action-btn"
                  onClick={() => setCreatorComparisonOpen(true)}
                  disabled={creators.length < 2}
                  title="Compare creator statistics side by side"
                >
                  <BarChart2 size={16} /> Compare Creators
                </button>
                <span className="agency-count-badge">{creators.length} creators</span>
                <button
                  type="button"
                  className="agency-primary-button"
                  style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}
                  onClick={openAddCreatorModal}
                >
                  <Plus size={16} /> Add / Invite Creator
                </button>
              </div>
            </div>

            {/* Controls */}
            <div className="agency-controls-bar">
              <div style={{ position: "relative", width: "100%", maxWidth: "340px" }}>
                <Search
                  size={16}
                  style={{ position: "absolute", left: "12px", top: "14px", color: "#8a90aa" }}
                />
                <input
                  className="agency-search"
                  style={{ paddingLeft: "36px", marginBottom: 0 }}
                  type="search"
                  placeholder="Search creators by name or email..."
                  value={creatorSearch}
                  onChange={(e) => setCreatorSearch(e.target.value)}
                />
              </div>

              <div className="agency-filter-pills">
                {["All", "YouTube", "Instagram", "Multi-Platform"].map((plat) => (
                  <button
                    key={plat}
                    type="button"
                    className={`agency-filter-pill ${creatorPlatformFilter === plat ? "active" : ""}`}
                    onClick={() => setCreatorPlatformFilter(plat)}
                  >
                    {plat}
                  </button>
                ))}
              </div>
            </div>

            {/* Creators Table */}
            <div className="agency-table-wrapper">
              <table className="agency-table">
                <thead>
                  <tr>
                    <th>Creator</th>
                    <th>Platform & Channel</th>
                    <th>Subscribers / Followers</th>
                    <th>Videos / Posts</th>
                    <th>Total Views</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {creators.map((creator) => (
                    <tr key={creator.id}>
                      <td>
                        <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                          {creator.thumbnail_url ? (
                            <img
                              src={creator.thumbnail_url}
                              alt=""
                              style={{ width: "32px", height: "32px", borderRadius: "50%" }}
                            />
                          ) : (
                            <div className="agency-avatar" style={{ width: "32px", height: "32px", fontSize: "13px" }}>
                              {creator.creator_name.charAt(0).toUpperCase()}
                            </div>
                          )}
                          <div>
                            <strong>{creator.creator_name}</strong>
                            <small className="agency-cell-subtitle">{creator.creator_email}</small>
                          </div>
                        </div>
                      </td>
                      <td>
                        <div>
                          <strong>{creator.platform}</strong>
                        </div>
                        {creator.channel_title ? (
                          <small style={{ color: "#138b67", fontWeight: "600" }}>
                            ✓ {creator.channel_title}
                          </small>
                        ) : (
                          <small style={{ color: "#9aa0b8" }}>No public channel connected</small>
                        )}
                      </td>
                      <td>
                        {creator.subscriber_count !== null
                          ? formatNumber(creator.subscriber_count)
                          : "--"}
                      </td>
                      <td>{creator.video_count !== null ? creator.video_count : "--"}</td>
                      <td>{creator.view_count !== null ? formatNumber(creator.view_count) : "--"}</td>
                      <td>
                        <span className={`agency-status ${statusClass(creator.status)}`}>
                          {creator.status}
                        </span>
                      </td>
                      <td>
                        <div className="agency-actions-cell">
                          <button
                            type="button"
                            className="agency-action-btn"
                            title="View Profile & Content"
                            onClick={() => viewCreatorProfile(creator.id)}
                          >
                            <Eye size={14} /> Profile
                          </button>
                          <button
                            type="button"
                            className="agency-action-btn"
                            title="Assign to Campaign"
                            onClick={() => {
                              if (!creator.creator_id) {
                                return showAlert("This creator must be registered to assign to campaigns.", "error");
                              }
                              setAssignCreatorModal({
                                creatorId: creator.creator_id,
                                creatorName: creator.creator_name,
                              });
                            }}
                          >
                            Assign
                          </button>
                          <button
                            type="button"
                            className="agency-action-btn danger"
                            title="Remove Creator from Roster"
                            onClick={() => setCreatorDeleteConfirm(creator)}
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {creators.length === 0 && (
                    <tr>
                      <td colSpan="7" className="agency-empty">
                        <p style={{ color: "#777d94" }}>No creators in your roster.</p>
                        <button
                          type="button"
                          className="agency-action-btn"
                          style={{ marginTop: "10px" }}
                          onClick={openAddCreatorModal}
                        >
                          + Add or invite creators
                        </button>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* ------------------------------------------------------------------
            TAB 4: CAMPAIGNS
        ------------------------------------------------------------------- */}
        {activeTab === "Campaigns" && (
          <section className="agency-panel agency-page-panel">
            <div className="agency-panel-heading">
              <div>
                <h3>Campaign Management</h3>
                <p>Create, track and analyze campaigns using real metrics from assigned creators.</p>
              </div>
              <div style={{ display: "flex", gap: "10px", alignItems: "center" }}>
                <span className="agency-count-badge">{campaigns.length} campaigns</span>
                <button
                  type="button"
                  className="agency-primary-button"
                  style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}
                  onClick={openCreateCampaignModal}
                >
                  <Plus size={16} /> Create Campaign
                </button>
              </div>
            </div>

            {/* Filter Pills */}
            <div className="agency-controls-bar">
              <div className="agency-filter-pills">
                {["All", "Active", "Draft", "Completed", "Paused"].map((st) => (
                  <button
                    key={st}
                    type="button"
                    className={`agency-filter-pill ${campaignStatusFilter === st ? "active" : ""}`}
                    onClick={() => setCampaignStatusFilter(st)}
                  >
                    {st}
                  </button>
                ))}
              </div>
            </div>

            {/* Campaigns Table */}
            <div className="agency-table-wrapper">
              <table className="agency-table">
                <thead>
                  <tr>
                    <th>Campaign</th>
                    <th>Client</th>
                    <th>Creators Assigned</th>
                    <th>Budget</th>
                    <th>Timeline</th>
                    <th>Actual Views / Target</th>
                    <th>Status</th>
                    <th>Progress</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {campaigns.map((camp) => (
                    <tr key={camp.id}>
                      <td>
                        <strong>{camp.name}</strong>
                        {camp.description && (
                          <small
                            className="agency-cell-subtitle"
                            style={{
                              maxWidth: "200px",
                              overflow: "hidden",
                              textOverflow: "ellipsis",
                              whiteSpace: "nowrap",
                            }}
                          >
                            {camp.description}
                          </small>
                        )}
                      </td>
                      <td>{camp.client_name || "Unassigned"}</td>
                      <td>
                        <span
                          style={{
                            background: "#efedff",
                            color: "#6558ed",
                            padding: "3px 8px",
                            borderRadius: "12px",
                            fontWeight: "700",
                          }}
                        >
                          {camp.creator_count} creators
                        </span>
                      </td>
                      <td>{formatCurrency(camp.budget, camp.currency)}</td>
                      <td>
                        <small>
                          {camp.start_date || "Open"} → {camp.end_date || "Open"}
                        </small>
                      </td>
                      <td>
                        <div>
                          <strong>{formatNumber(camp.actual_views)}</strong>
                          <span style={{ color: "#9297ad" }}>
                            {" "}
                            / {camp.target_views ? formatNumber(camp.target_views) : "None set"}
                          </span>
                        </div>
                      </td>
                      <td>
                        <span className={`agency-status ${statusClass(camp.status)}`}>
                          {camp.status}
                        </span>
                      </td>
                      <td>
                        <div style={{ width: "90px" }}>
                          <div className="agency-progress-track">
                            <div
                              className="agency-progress-fill purple"
                              style={{ width: `${Math.min(camp.progress_percent, 100)}%` }}
                            />
                          </div>
                          <small style={{ fontSize: "10px", color: "#858ba5" }}>
                            {camp.progress_percent}%
                          </small>
                        </div>
                      </td>
                      <td>
                        <div className="agency-actions-cell">
                          <button
                            type="button"
                            className="agency-action-btn"
                            title="View Campaign Details"
                            onClick={() => viewCampaignDetails(camp.id)}
                          >
                            <Eye size={14} /> View
                          </button>
                          <button
                            type="button"
                            className="agency-action-btn"
                            title="Edit Campaign"
                            onClick={() => openEditCampaignModal(camp)}
                          >
                            <Edit2 size={14} /> Edit
                          </button>
                          <button
                            type="button"
                            className="agency-action-btn danger"
                            title="Delete Campaign"
                            onClick={() => setCampaignDeleteConfirm(camp)}
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {campaigns.length === 0 && (
                    <tr>
                      <td colSpan="9" className="agency-empty">
                        <p style={{ color: "#777d94" }}>No campaigns found.</p>
                        <button
                          type="button"
                          className="agency-action-btn"
                          style={{ marginTop: "10px" }}
                          onClick={openCreateCampaignModal}
                        >
                          + Create new campaign
                        </button>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* ------------------------------------------------------------------
            TAB 5: ANALYTICS
        ------------------------------------------------------------------- */}
        {activeTab === "Analytics" && (
          <>
            <div className="agency-controls-bar">
              <div>
                <h3 style={{ margin: "0 0 4px", fontSize: "18px" }}>Agency Performance Analytics</h3>
                <p style={{ margin: 0, color: "#858ba5", fontSize: "12px" }}>
                  Aggregated from connected creators and authorized social platform data.
                </p>
              </div>

              <div className="agency-filter-pills">
                {["7d", "30d", "90d"].map((r) => (
                  <button
                    key={r}
                    type="button"
                    className={`agency-filter-pill ${analyticsRange === r ? "active" : ""}`}
                    onClick={() => setAnalyticsRange(r)}
                  >
                    {r === "7d" ? "Last 7 Days" : r === "30d" ? "Last 30 Days" : "Last 90 Days"}
                  </button>
                ))}
              </div>
            </div>

            {/* Analytics Metric Cards */}
            <section className="agency-stats-grid" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))" }}>
              <article className="agency-stat-card">
                <div className="agency-stat-top">
                  <span>Total Video Views</span>
                  <div className="agency-stat-icon purple"><Eye size={18} /></div>
                </div>
                <h2>{analytics ? formatNumber(analytics.total_views) : 0}</h2>
                <p>Across authorized creator videos</p>
              </article>

              <article className="agency-stat-card">
                <div className="agency-stat-top">
                  <span>Total Engagement</span>
                  <div className="agency-stat-icon green"><Activity size={18} /></div>
                </div>
                <h2>{analytics ? formatNumber(analytics.total_engagement) : 0}</h2>
                <p>Total real likes & comments</p>
              </article>

              <article className="agency-stat-card">
                <div className="agency-stat-top">
                  <span>Avg. Engagement Rate</span>
                  <div className="agency-stat-icon orange"><TrendingUp size={18} /></div>
                </div>
                <h2>{analytics ? `${analytics.average_engagement_rate}%` : "0.0%"}</h2>
                <p>Calculated: (likes+comments)/views</p>
              </article>

              <article className="agency-stat-card">
                <div className="agency-stat-top">
                  <span>Total Audience Reach</span>
                  <div className="agency-stat-icon pink"><Users size={18} /></div>
                </div>
                <h2>
                  {analytics && analytics.total_reach !== null
                    ? formatNumber(analytics.total_reach)
                    : "--"}
                </h2>
                <p>Connected subscribers / followers</p>
              </article>
            </section>

            {/* Charts Grid */}
            <section className="agency-graphs-grid">
              <article className="agency-panel">
                <div className="agency-panel-heading">
                  <div>
                    <h3>Creator Performance Comparison</h3>
                    <p>Subscribers and total channel views</p>
                  </div>
                </div>
                <div className="agency-chart">
                  {creatorBarData.length > 0 ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={creatorBarData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e8eaf3" />
                        <XAxis dataKey="name" />
                        <YAxis />
                        <Tooltip />
                        <Legend />
                        <Bar dataKey="subscribers" name="Subscribers" fill="#6558f5" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="views" name="Views" fill="#18a984" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  ) : (
                    <div style={{ textAlign: "center", padding: "80px 20px", color: "#9297ad" }}>
                      <p>No creator channel data available yet.</p>
                    </div>
                  )}
                </div>
              </article>

              <article className="agency-panel">
                <div className="agency-panel-heading">
                  <div>
                    <h3>Campaign Goal Progress</h3>
                    <p>Actual views vs Target goals per campaign</p>
                  </div>
                </div>
                <div className="agency-chart">
                  {campaignBarData.length > 0 ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={campaignBarData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e8eaf3" />
                        <XAxis dataKey="name" />
                        <YAxis />
                        <Tooltip />
                        <Legend />
                        <Bar dataKey="views" name="Actual Views" fill="#18a984" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="target" name="Target Views" fill="#f5a623" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  ) : (
                    <div style={{ textAlign: "center", padding: "80px 20px", color: "#9297ad" }}>
                      <p>No campaigns with metrics recorded.</p>
                    </div>
                  )}
                </div>
              </article>
            </section>

            {/* Audience Growth Trends / Empty State */}
            <section className="agency-panel" style={{ marginBottom: "24px" }}>
              <div className="agency-panel-heading">
                <div>
                  <h3>Audience & Views Growth Trend ({analyticsRange})</h3>
                  <p>Historical trends based on daily YouTube channel snapshots</p>
                </div>
              </div>
              <div className="agency-chart">
                {analytics && analytics.has_historical_data && analytics.audience_growth.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={analytics.audience_growth}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e8eaf3" />
                      <XAxis dataKey="date" />
                      <YAxis />
                      <Tooltip />
                      <Legend />
                      <Line type="monotone" dataKey="views" name="Views Trend" stroke="#6558f5" strokeWidth={2} dot={{ r: 3 }} />
                      <Line type="monotone" dataKey="subscribers" name="Subscribers Trend" stroke="#18a984" strokeWidth={2} dot={{ r: 3 }} />
                    </LineChart>
                  </ResponsiveContainer>
                ) : (
                  <div style={{ textAlign: "center", padding: "60px 20px", color: "#777d94" }}>
                    <div style={{ fontSize: "32px", marginBottom: "8px" }}>📈</div>
                    <h4>No historical snapshot trends captured yet</h4>
                    <p style={{ maxWidth: "500px", margin: "6px auto 0", fontSize: "12px", lineHeight: "1.6" }}>
                      Snapshot trends are compiled from daily channel snapshots captured by the background synchronization job. Once multiple days of snapshots are recorded for your connected creators, dynamic trend lines will automatically render here.
                    </p>
                  </div>
                )}
              </div>
            </section>

            {/* Top Performing Content */}
            <section className="agency-panel">
              <div className="agency-panel-heading">
                <div>
                  <h3>Top Performing Content</h3>
                  <p>Highest viewed videos from connected creators</p>
                </div>
              </div>
              {analytics && analytics.top_content.length > 0 ? (
                <div className="agency-video-grid">
                  {analytics.top_content.map((video, idx) => (
                    <div key={idx} className="agency-video-card">
                      {video.thumbnail_url && <img src={video.thumbnail_url} alt="" />}
                      <div className="agency-video-info">
                        <strong>{video.title}</strong>
                        <div className="agency-video-metrics">
                          <span>👁 {formatNumber(video.views)} views</span>
                          <span>👍 {formatNumber(video.likes)}</span>
                          <span>💬 {formatNumber(video.comments)}</span>
                          <span style={{ color: "#6558ed", fontWeight: "700" }}>
                            {video.engagement_rate}% eng.
                          </span>
                        </div>
                        <small style={{ fontSize: "10px", color: "#9aa0b8" }}>{video.published_at}</small>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p style={{ color: "#858ba5", textAlign: "center", padding: "30px" }}>
                  No published content found across connected creators yet.
                </p>
              )}
            </section>
          </>
        )}

        {/* ------------------------------------------------------------------
            TAB 6: REPORTS
        ------------------------------------------------------------------- */}
        {activeTab === "Reports" && (
          <section className="agency-panel agency-page-panel agency-report-printable">
            <div className="agency-panel-heading">
              <div>
                <h3>Agency Reports</h3>
                <p>Generate, filter and export comprehensive reports for campaigns, creators, and clients.</p>
              </div>
              <div style={{ display: "flex", gap: "10px" }}>
                <button
                  type="button"
                  className="agency-action-btn"
                  onClick={exportCSV}
                  title="Export real CSV report"
                >
                  <Download size={14} /> Export CSV
                </button>
                <button
                  type="button"
                  className="agency-primary-button"
                  style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}
                  onClick={printPDF}
                  title="Print or Save as PDF"
                >
                  <Printer size={16} /> Print / Save PDF
                </button>
              </div>
            </div>

            {/* Controls */}
            <div className="agency-controls-bar">
              <div style={{ display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" }}>
                <select
                  value={reportType}
                  onChange={(e) => setReportType(e.target.value)}
                  style={{
                    padding: "9px 12px",
                    borderRadius: "8px",
                    border: "1px solid #dce0ed",
                    fontSize: "13px",
                  }}
                >
                  <option value="all">All Categories Overview</option>
                  <option value="campaign">Campaign Performance Report</option>
                  <option value="creator">Creator Roster Report</option>
                  <option value="client">Client Portfolio Report</option>
                </select>

                <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                  <small style={{ color: "#777d94" }}>From:</small>
                  <input
                    type="date"
                    value={reportStartDate}
                    onChange={(e) => setReportStartDate(e.target.value)}
                    style={{
                      padding: "8px 10px",
                      borderRadius: "8px",
                      border: "1px solid #dce0ed",
                      fontSize: "12px",
                    }}
                  />
                  <small style={{ color: "#777d94" }}>To:</small>
                  <input
                    type="date"
                    value={reportEndDate}
                    onChange={(e) => setReportEndDate(e.target.value)}
                    style={{
                      padding: "8px 10px",
                      borderRadius: "8px",
                      border: "1px solid #dce0ed",
                      fontSize: "12px",
                    }}
                  />
                </div>

                <button
                  type="button"
                  className="agency-action-btn"
                  onClick={generateReport}
                  disabled={reportLoading}
                >
                  {reportLoading ? "Generating..." : "Apply Filters"}
                </button>
              </div>
            </div>

            {/* Report Summary Cards */}
            {reportData && (
              <section className="agency-stats-grid" style={{ marginBottom: "20px" }}>
                <article className="agency-stat-card">
                  <div className="agency-stat-top">
                    <span>Total Views</span>
                    <div className="agency-stat-icon purple"><Eye size={18} /></div>
                  </div>
                  <h2>{formatNumber(reportData.total_views)}</h2>
                </article>

                <article className="agency-stat-card">
                  <div className="agency-stat-top">
                    <span>Total Engagement</span>
                    <div className="agency-stat-icon green"><Activity size={18} /></div>
                  </div>
                  <h2>{formatNumber(reportData.total_engagement)}</h2>
                </article>

                <article className="agency-stat-card">
                  <div className="agency-stat-top">
                    <span>Avg. Engagement Rate</span>
                    <div className="agency-stat-icon orange"><TrendingUp size={18} /></div>
                  </div>
                  <h2>{reportData.average_engagement_rate}%</h2>
                </article>

                <article className="agency-stat-card">
                  <div className="agency-stat-top">
                    <span>Total Audience Reach</span>
                    <div className="agency-stat-icon pink"><Users size={18} /></div>
                  </div>
                  <h2>
                    {reportData.total_reach !== null
                      ? formatNumber(reportData.total_reach)
                      : "--"}
                  </h2>
                </article>
              </section>
            )}

            {/* Report Table */}
            <div className="agency-table-wrapper">
              <table className="agency-table">
                <thead>
                  <tr>
                    <th>Category</th>
                    <th>Name</th>
                    <th>Status</th>
                    <th>Client / Brand</th>
                    <th>Budget</th>
                    <th>Views</th>
                    <th>Reach</th>
                    <th>Engagement Rate</th>
                  </tr>
                </thead>
                <tbody>
                  {reportData && reportData.rows.length > 0 ? (
                    reportData.rows.map((row, i) => (
                      <tr key={i}>
                        <td>
                          <span
                            style={{
                              background:
                                row.category === "Campaign"
                                  ? "#eeedff"
                                  : row.category === "Creator"
                                  ? "#e2f8ef"
                                  : "#fff1dc",
                              color:
                                row.category === "Campaign"
                                  ? "#6255dc"
                                  : row.category === "Creator"
                                  ? "#138b67"
                                  : "#b77a1c",
                              padding: "3px 8px",
                              borderRadius: "12px",
                              fontWeight: "700",
                              fontSize: "11px",
                            }}
                          >
                            {row.category}
                          </span>
                        </td>
                        <td>
                          <strong>{row.name}</strong>
                        </td>
                        <td>
                          <span className={`agency-status ${statusClass(row.status)}`}>
                            {row.status}
                          </span>
                        </td>
                        <td>{row.client}</td>
                        <td>{row.budget}</td>
                        <td>{typeof row.views === "number" ? formatNumber(row.views) : row.views}</td>
                        <td>{typeof row.reach === "number" ? formatNumber(row.reach) : row.reach}</td>
                        <td>{row.engagement_rate}</td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan="8" className="agency-empty">
                        No report records matching criteria.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* ------------------------------------------------------------------
            TAB 7: NOTIFICATIONS
        ------------------------------------------------------------------- */}
        {activeTab === "Notifications" && (
          <section className="agency-panel agency-page-panel">
            <div className="agency-panel-heading">
              <div>
                <h3>Agency Notifications</h3>
                <p>Stay updated on creator invites, campaign deadlines, and key client activities.</p>
              </div>
              <div style={{ display: "flex", gap: "10px", alignItems: "center" }}>
                <span className="agency-count-badge">{notifications.items.length} total</span>
                {notifications.unread_count > 0 && (
                  <button type="button" className="agency-action-btn" onClick={markAllNotificationsAsRead}>
                    Mark all as read
                  </button>
                )}
              </div>
            </div>

            <div className="agency-notif-list">
              {notifications.items.map((n) => (
                <div
                  key={n.id}
                  className={`agency-notif-item ${!n.is_read ? "unread" : ""}`}
                  style={{ padding: "14px", border: "1px solid #ebedf5" }}
                  onClick={() => markNotificationAsRead(n.id)}
                >
                  <div className="agency-notif-icon">
                    <Bell size={18} />
                  </div>
                  <div className="agency-notif-content" style={{ flex: 1 }}>
                    <div style={{ display: "flex", justifyContent: "space-between" }}>
                      <strong style={{ fontSize: "14px" }}>{n.title}</strong>
                      <small>{new Date(n.created_at).toLocaleString()}</small>
                    </div>
                    <p style={{ fontSize: "13px", marginTop: "4px" }}>{n.message}</p>
                    <span
                      style={{
                        fontSize: "10px",
                        color: "#6558ed",
                        background: "#efedff",
                        padding: "2px 6px",
                        borderRadius: "8px",
                      }}
                    >
                      {n.type}
                    </span>
                  </div>
                </div>
              ))}
              {notifications.items.length === 0 && (
                <p style={{ color: "#858ba5", textAlign: "center", padding: "40px" }}>
                  No notifications recorded.
                </p>
              )}
            </div>
          </section>
        )}

        {/* ------------------------------------------------------------------
            TAB 8: SETTINGS
        ------------------------------------------------------------------- */}
        {activeTab === "Settings" && (
          <div style={{ display: "grid", gap: "24px" }}>
            {/* Agency Profile Settings */}
            <section className="agency-panel agency-page-panel">
              <div className="agency-panel-heading">
                <div>
                  <h3>Agency Profile</h3>
                  <p>Manage your agency branding, contact information, and public details.</p>
                </div>
              </div>

              <form onSubmit={handleSaveSettings}>
                <div className="agency-form-row">
                  <div className="agency-form-group">
                    <label>Agency Name <span>*</span></label>
                    <input
                      type="text"
                      required
                      value={settingsForm.agency_name}
                      onChange={(e) => setSettingsForm({ ...settingsForm, agency_name: e.target.value })}
                    />
                  </div>
                  <div className="agency-form-group">
                    <label>Manager Full Name <span>*</span></label>
                    <input
                      type="text"
                      required
                      value={settingsForm.full_name}
                      onChange={(e) => setSettingsForm({ ...settingsForm, full_name: e.target.value })}
                    />
                  </div>
                </div>

                <div className="agency-form-row">
                  <div className="agency-form-group">
                    <label>Email Address</label>
                    <input type="email" value={user?.email || ""} disabled style={{ background: "#f5f6fa" }} />
                    <span className="agency-form-hint">Email address cannot be changed directly.</span>
                  </div>
                  <div className="agency-form-group">
                    <label>Contact Phone</label>
                    <input
                      type="tel"
                      value={settingsForm.contact_number}
                      onChange={(e) => setSettingsForm({ ...settingsForm, contact_number: e.target.value })}
                      placeholder="+1 (555) 000-0000"
                    />
                  </div>
                </div>

                <div className="agency-form-group">
                  <label>Website URL</label>
                  <input
                    type="url"
                    value={settingsForm.website}
                    onChange={(e) => setSettingsForm({ ...settingsForm, website: e.target.value })}
                    placeholder="https://youragency.com"
                  />
                </div>

                <div className="agency-form-group">
                  <label>Agency Description</label>
                  <textarea
                    rows={3}
                    value={settingsForm.description}
                    onChange={(e) => setSettingsForm({ ...settingsForm, description: e.target.value })}
                    placeholder="Brief description of your agency services, clients and creator roster..."
                  />
                </div>

                <div className="agency-form-row" style={{ marginTop: "10px" }}>
                  <div className="agency-form-group">
                    <label>Theme Preference</label>
                    <select
                      value={settingsForm.theme_preference}
                      onChange={(e) => setSettingsForm({ ...settingsForm, theme_preference: e.target.value })}
                    >
                      <option value="system">System Default</option>
                      <option value="light">Light Theme</option>
                      <option value="dark">Dark Theme</option>
                    </select>
                  </div>
                  <div className="agency-form-group" style={{ justifyContent: "center" }}>
                    <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer", marginTop: "18px" }}>
                      <input
                        type="checkbox"
                        style={{ width: "auto" }}
                        checked={settingsForm.email_notifications}
                        onChange={(e) => setSettingsForm({ ...settingsForm, email_notifications: e.target.checked })}
                      />
                      <span>Receive email alerts for campaign and creator updates</span>
                    </label>
                  </div>
                </div>

                <div style={{ marginTop: "20px" }}>
                  <button type="submit" className="agency-primary-button" disabled={loading}>
                    {loading ? "Saving Changes..." : "Save Agency Profile"}
                  </button>
                </div>
              </form>
            </section>

            {/* Change Password Form */}
            <section className="agency-panel agency-page-panel">
              <div className="agency-panel-heading">
                <div>
                  <h3>Security & Password</h3>
                  <p>Update your agency account password using the secure authentication service.</p>
                </div>
              </div>

              <form onSubmit={handleChangePassword} style={{ maxWidth: "480px" }}>
                <div className="agency-form-group">
                  <label>Current Password <span>*</span></label>
                  <input
                    type="password"
                    required
                    value={passwordForm.current_password}
                    onChange={(e) => setPasswordForm({ ...passwordForm, current_password: e.target.value })}
                  />
                </div>

                <div className="agency-form-group">
                  <label>New Password <span>*</span></label>
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={passwordForm.new_password}
                    onChange={(e) => setPasswordForm({ ...passwordForm, new_password: e.target.value })}
                    placeholder="At least 8 characters, with letters and numbers"
                  />
                </div>

                <div className="agency-form-group">
                  <label>Confirm New Password <span>*</span></label>
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={passwordForm.confirm_password}
                    onChange={(e) => setPasswordForm({ ...passwordForm, confirm_password: e.target.value })}
                  />
                </div>

                <button type="submit" className="agency-primary-button" disabled={loading}>
                  {loading ? "Updating..." : "Update Password"}
                </button>
              </form>
            </section>
          </div>
        )}
      </main>

      {/* ==================================================================
          MODALS & DIALOGS
      ================================================================== */}

      {/* 1. Add / Edit Client Modal */}
      {clientModalOpen && (
        <div className="agency-modal-overlay" onClick={() => setClientModalOpen(false)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-header">
              <h2>{editingClient ? "Edit Client" : "Add New Client"}</h2>
              <button type="button" className="agency-modal-close" onClick={() => setClientModalOpen(false)}>
                ×
              </button>
            </div>
            <form onSubmit={handleSaveClient}>
              <div className="agency-form-row">
                <div className="agency-form-group">
                  <label>Client / Brand Name <span>*</span></label>
                  <input
                    type="text"
                    required
                    value={clientFormData.name}
                    onChange={(e) => setClientFormData({ ...clientFormData, name: e.target.value })}
                    placeholder="e.g. Nike, Acme Corp"
                  />
                </div>
                <div className="agency-form-group">
                  <label>Company / Organization</label>
                  <input
                    type="text"
                    value={clientFormData.company}
                    onChange={(e) => setClientFormData({ ...clientFormData, company: e.target.value })}
                    placeholder="e.g. Retail & Apparel"
                  />
                </div>
              </div>

              <div className="agency-form-row">
                <div className="agency-form-group">
                  <label>Contact Email <span>*</span></label>
                  <input
                    type="email"
                    required
                    value={clientFormData.email}
                    onChange={(e) => setClientFormData({ ...clientFormData, email: e.target.value })}
                    placeholder="contact@brand.com"
                  />
                </div>
                <div className="agency-form-group">
                  <label>Phone Number</label>
                  <input
                    type="tel"
                    value={clientFormData.phone}
                    onChange={(e) => setClientFormData({ ...clientFormData, phone: e.target.value })}
                    placeholder="+1 555-0199"
                  />
                </div>
              </div>

              <div className="agency-form-row">
                <div className="agency-form-group">
                  <label>Status</label>
                  <select
                    value={clientFormData.status}
                    onChange={(e) => setClientFormData({ ...clientFormData, status: e.target.value })}
                  >
                    <option value="Active">Active</option>
                    <option value="Lead">Lead</option>
                    <option value="Onboarding">Onboarding</option>
                    <option value="Inactive">Inactive</option>
                  </select>
                </div>
                <div className="agency-form-group">
                  <label>Website URL</label>
                  <input
                    type="url"
                    value={clientFormData.website}
                    onChange={(e) => setClientFormData({ ...clientFormData, website: e.target.value })}
                    placeholder="https://brand.com"
                  />
                </div>
              </div>

              <div className="agency-form-group">
                <label>Social Accounts / Handles</label>
                <input
                  type="text"
                  value={clientFormData.social_accounts}
                  onChange={(e) => setClientFormData({ ...clientFormData, social_accounts: e.target.value })}
                  placeholder="e.g. @brand on Instagram, youtube.com/@brand"
                />
              </div>

              <div className="agency-form-group">
                <label>Notes & Partnership Goals</label>
                <textarea
                  rows={2}
                  value={clientFormData.notes}
                  onChange={(e) => setClientFormData({ ...clientFormData, notes: e.target.value })}
                  placeholder="Key deliverables, brand guidelines or budget expectations..."
                />
              </div>

              <div className="agency-modal-actions">
                <button type="button" className="agency-cancel-btn" onClick={() => setClientModalOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="agency-primary-button" disabled={loading}>
                  {loading ? "Saving..." : editingClient ? "Save Changes" : "Create Client"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 2. Client Details Modal */}
      {selectedClientDetail && (
        <div className="agency-modal-overlay" onClick={() => setSelectedClientDetail(null)}>
          <div className="agency-modal agency-modal-lg" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-header">
              <div>
                <h2>{selectedClientDetail.name}</h2>
                <span className="agency-cell-subtitle">{selectedClientDetail.company || "Brand Client"}</span>
              </div>
              <button type="button" className="agency-modal-close" onClick={() => setSelectedClientDetail(null)}>
                ×
              </button>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: "12px", marginBottom: "20px" }}>
              <div style={{ padding: "12px", background: "#f8f9fe", borderRadius: "10px" }}>
                <small style={{ color: "#777d94" }}>Status</small>
                <div>
                  <span className={`agency-status ${statusClass(selectedClientDetail.status)}`}>
                    {selectedClientDetail.status}
                  </span>
                </div>
              </div>
              <div style={{ padding: "12px", background: "#f8f9fe", borderRadius: "10px" }}>
                <small style={{ color: "#777d94" }}>Total Spend / Budget</small>
                <div style={{ fontWeight: "700", fontSize: "16px", marginTop: "4px" }}>
                  {formatCurrency(selectedClientDetail.total_budget)}
                </div>
              </div>
              <div style={{ padding: "12px", background: "#f8f9fe", borderRadius: "10px" }}>
                <small style={{ color: "#777d94" }}>Campaigns Running</small>
                <div style={{ fontWeight: "700", fontSize: "16px", marginTop: "4px" }}>
                  {selectedClientDetail.campaign_count}
                </div>
              </div>
            </div>

            <div style={{ marginBottom: "20px" }}>
              <h4 style={{ margin: "0 0 8px" }}>Contact & Social Details</h4>
              <p style={{ margin: "2px 0", fontSize: "13px" }}>
                <strong>Email:</strong> {selectedClientDetail.email}
              </p>
              {selectedClientDetail.phone && (
                <p style={{ margin: "2px 0", fontSize: "13px" }}>
                  <strong>Phone:</strong> {selectedClientDetail.phone}
                </p>
              )}
              {selectedClientDetail.website && (
                <p style={{ margin: "2px 0", fontSize: "13px" }}>
                  <strong>Website:</strong>{" "}
                  <a href={selectedClientDetail.website} target="_blank" rel="noreferrer" style={{ color: "#6558ed" }}>
                    {selectedClientDetail.website} <ExternalLink size={12} />
                  </a>
                </p>
              )}
              {selectedClientDetail.social_accounts && (
                <p style={{ margin: "2px 0", fontSize: "13px" }}>
                  <strong>Socials:</strong> {selectedClientDetail.social_accounts}
                </p>
              )}
            </div>

            {/* Connected Creators Section */}
            <div style={{ marginBottom: "20px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "10px" }}>
                <h4 style={{ margin: 0 }}>Connected Creators ({selectedClientDetail.connected_creators.length})</h4>
                {creators.length > 0 && (
                  <select
                    style={{ padding: "6px 10px", fontSize: "12px", borderRadius: "6px" }}
                    onChange={(e) => {
                      if (e.target.value) {
                        handleConnectCreatorToClient(selectedClientDetail.id, parseInt(e.target.value));
                        e.target.value = "";
                      }
                    }}
                    defaultValue=""
                  >
                    <option value="" disabled>+ Connect a Creator...</option>
                    {creators
                      .filter((c) => c.creator_id && !selectedClientDetail.connected_creators.some((cc) => cc.id === c.creator_id))
                      .map((c) => (
                        <option key={c.creator_id} value={c.creator_id}>
                          {c.creator_name} ({c.creator_email})
                        </option>
                      ))}
                  </select>
                )}
              </div>

              <div className="agency-table-wrapper">
                <table className="agency-table">
                  <thead>
                    <tr>
                      <th>Creator</th>
                      <th>Platform Channel</th>
                      <th>Subscribers</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selectedClientDetail.connected_creators.map((cc) => (
                      <tr key={cc.id}>
                        <td>
                          <strong>{cc.name}</strong>
                          <small className="agency-cell-subtitle">{cc.email}</small>
                        </td>
                        <td>{cc.channel_title || cc.platform}</td>
                        <td>{cc.subscribers ? formatNumber(cc.subscribers) : "--"}</td>
                        <td>
                          <button
                            type="button"
                            className="agency-action-btn danger"
                            onClick={() => handleDisconnectCreatorFromClient(selectedClientDetail.id, cc.id)}
                          >
                            Disconnect
                          </button>
                        </td>
                      </tr>
                    ))}
                    {selectedClientDetail.connected_creators.length === 0 && (
                      <tr>
                        <td colSpan="4" style={{ textAlign: "center", padding: "16px", color: "#858ba5" }}>
                          No creators connected to this client yet.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="agency-modal-actions">
              <button type="button" className="agency-cancel-btn" onClick={() => setSelectedClientDetail(null)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 3. Delete Client Confirmation */}
      {clientDeleteConfirm && (
        <div className="agency-modal-overlay" onClick={() => setClientDeleteConfirm(null)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-header">
              <h2>Confirm Delete Client</h2>
              <button type="button" className="agency-modal-close" onClick={() => setClientDeleteConfirm(null)}>
                ×
              </button>
            </div>
            <p style={{ color: "#474b68", lineHeight: "1.6" }}>
              Are you sure you want to delete client <strong>{clientDeleteConfirm.name}</strong>? All associated agency-client links will be removed.
            </p>
            <div className="agency-modal-actions">
              <button type="button" className="agency-cancel-btn" onClick={() => setClientDeleteConfirm(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="agency-danger-btn"
                onClick={() => handleDeleteClient(clientDeleteConfirm.id)}
              >
                Delete Client
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 4. Add / Invite Creator Modal */}
      {creatorModalOpen && (
        <div className="agency-modal-overlay" onClick={() => setCreatorModalOpen(false)}>
          <div className="agency-modal agency-modal-lg" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-header">
              <h2>Add or Invite Creator</h2>
              <button type="button" className="agency-modal-close" onClick={() => setCreatorModalOpen(false)}>
                ×
              </button>
            </div>

            {/* Mode selection tabs */}
            <div style={{ display: "flex", gap: "10px", marginBottom: "20px" }}>
              <button
                type="button"
                className={`agency-filter-pill ${creatorInviteMode === "registered" ? "active" : ""}`}
                onClick={() => setCreatorInviteMode("registered")}
              >
                Choose from Registered Creators
              </button>
              <button
                type="button"
                className={`agency-filter-pill ${creatorInviteMode === "manual" ? "active" : ""}`}
                onClick={() => setCreatorInviteMode("manual")}
              >
                Invite by Email
              </button>
            </div>

            {creatorInviteMode === "registered" ? (
              <div>
                <p style={{ fontSize: "12px", color: "#858ba5", marginBottom: "14px" }}>
                  Select an existing registered creator from the platform to add to your agency roster. Connected channel stats will sync immediately.
                </p>

                <div className="agency-table-wrapper" style={{ maxHeight: "300px", overflowY: "auto" }}>
                  <table className="agency-table">
                    <thead>
                      <tr>
                        <th>Creator</th>
                        <th>Connected Channel</th>
                        <th>Subscribers</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {registeredCreators.map((reg) => (
                        <tr key={reg.id}>
                          <td>
                            <strong>{reg.name}</strong>
                            <small className="agency-cell-subtitle">{reg.email}</small>
                          </td>
                          <td>{reg.channel_title || "No channel connected"}</td>
                          <td>{reg.subscribers ? formatNumber(reg.subscribers) : "--"}</td>
                          <td>
                            {reg.in_roster ? (
                              <span style={{ color: "#138b67", fontSize: "12px", fontWeight: "700" }}>
                                ✓ In Roster
                              </span>
                            ) : (
                              <button
                                type="button"
                                className="agency-action-btn"
                                onClick={() => handleAddRegisteredCreator(reg)}
                              >
                                + Add to Roster
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                      {registeredCreators.length === 0 && (
                        <tr>
                          <td colSpan="4" className="agency-empty">
                            No registered creators found.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <form onSubmit={handleSaveCreator}>
                <div className="agency-form-row">
                  <div className="agency-form-group">
                    <label>Creator Full Name <span>*</span></label>
                    <input
                      type="text"
                      required
                      value={creatorFormData.creator_name}
                      onChange={(e) => setCreatorFormData({ ...creatorFormData, creator_name: e.target.value })}
                      placeholder="e.g. Alex Johnson"
                    />
                  </div>
                  <div className="agency-form-group">
                    <label>Creator Email <span>*</span></label>
                    <input
                      type="email"
                      required
                      value={creatorFormData.creator_email}
                      onChange={(e) => setCreatorFormData({ ...creatorFormData, creator_email: e.target.value })}
                      placeholder="creator@example.com"
                    />
                  </div>
                </div>

                <div className="agency-form-row">
                  <div className="agency-form-group">
                    <label>Primary Platform</label>
                    <select
                      value={creatorFormData.platform}
                      onChange={(e) => setCreatorFormData({ ...creatorFormData, platform: e.target.value })}
                    >
                      <option value="YouTube">YouTube</option>
                      <option value="Instagram">Instagram</option>
                      <option value="TikTok">TikTok</option>
                      <option value="Multi-Platform">Multi-Platform</option>
                    </select>
                  </div>
                  <div className="agency-form-group">
                    <label>Status</label>
                    <select
                      value={creatorFormData.status}
                      onChange={(e) => setCreatorFormData({ ...creatorFormData, status: e.target.value })}
                    >
                      <option value="Active">Active</option>
                      <option value="Pending">Pending</option>
                      <option value="Invited">Invited</option>
                    </select>
                  </div>
                </div>

                <div className="agency-form-group">
                  <label>Notes / Niche</label>
                  <textarea
                    rows={2}
                    value={creatorFormData.notes}
                    onChange={(e) => setCreatorFormData({ ...creatorFormData, notes: e.target.value })}
                    placeholder="Content niche, specializations, rate card notes..."
                  />
                </div>

                <div className="agency-modal-actions">
                  <button type="button" className="agency-cancel-btn" onClick={() => setCreatorModalOpen(false)}>
                    Cancel
                  </button>
                  <button type="submit" className="agency-primary-button" disabled={loading}>
                    {loading ? "Adding..." : "Send Invitation"}
                  </button>
                </div>
              </form>
            )}

            <div className="agency-modal-actions">
              <button type="button" className="agency-cancel-btn" onClick={() => setCreatorModalOpen(false)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 5. Creator Profile & Video Performance Modal */}
      {selectedCreatorDetail && (
        <div className="agency-modal-overlay" onClick={() => setSelectedCreatorDetail(null)}>
          <div className="agency-modal agency-modal-lg" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-header">
              <h2>Creator Profile & Performance</h2>
              <button type="button" className="agency-modal-close" onClick={() => setSelectedCreatorDetail(null)}>
                ×
              </button>
            </div>

            <div className="agency-creator-header">
              {selectedCreatorDetail.thumbnail_url ? (
                <img src={selectedCreatorDetail.thumbnail_url} alt="" />
              ) : (
                <div className="agency-avatar" style={{ width: "64px", height: "64px", fontSize: "24px" }}>
                  {selectedCreatorDetail.creator_name.charAt(0).toUpperCase()}
                </div>
              )}
              <div>
                <h3 style={{ margin: "0 0 4px" }}>{selectedCreatorDetail.creator_name}</h3>
                <p style={{ margin: "0 0 6px", color: "#777d94", fontSize: "13px" }}>
                  {selectedCreatorDetail.creator_email} • {selectedCreatorDetail.platform}
                </p>
                {selectedCreatorDetail.channel_title && (
                  <span style={{ color: "#138b67", fontWeight: "700", fontSize: "12px" }}>
                    ✓ Connected: {selectedCreatorDetail.channel_title}
                  </span>
                )}
              </div>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: "10px", marginBottom: "20px" }}>
              <div style={{ padding: "12px", background: "#f8f9fe", borderRadius: "10px" }}>
                <small style={{ color: "#777d94" }}>Subscribers</small>
                <div style={{ fontWeight: "700", fontSize: "16px", marginTop: "4px" }}>
                  {selectedCreatorDetail.subscriber_count !== null
                    ? formatNumber(selectedCreatorDetail.subscriber_count)
                    : "--"}
                </div>
              </div>
              <div style={{ padding: "12px", background: "#f8f9fe", borderRadius: "10px" }}>
                <small style={{ color: "#777d94" }}>Channel Views</small>
                <div style={{ fontWeight: "700", fontSize: "16px", marginTop: "4px" }}>
                  {selectedCreatorDetail.view_count !== null
                    ? formatNumber(selectedCreatorDetail.view_count)
                    : "--"}
                </div>
              </div>
              <div style={{ padding: "12px", background: "#f8f9fe", borderRadius: "10px" }}>
                <small style={{ color: "#777d94" }}>Total Videos</small>
                <div style={{ fontWeight: "700", fontSize: "16px", marginTop: "4px" }}>
                  {selectedCreatorDetail.video_count !== null
                    ? selectedCreatorDetail.video_count
                    : "--"}
                </div>
              </div>
              <div style={{ padding: "12px", background: "#f8f9fe", borderRadius: "10px" }}>
                <small style={{ color: "#777d94" }}>Avg. Engagement</small>
                <div style={{ fontWeight: "700", fontSize: "16px", marginTop: "4px" }}>
                  {selectedCreatorDetail.average_engagement_rate !== null
                    ? `${selectedCreatorDetail.average_engagement_rate}%`
                    : "--"}
                </div>
              </div>
            </div>

            {/* Video content */}
            <div>
              <h4 style={{ margin: "0 0 12px" }}>Recent Video Performance</h4>
              {selectedCreatorDetail.recent_videos.length > 0 ? (
                <div className="agency-video-grid">
                  {selectedCreatorDetail.recent_videos.map((vid, idx) => (
                    <div key={idx} className="agency-video-card">
                      {vid.thumbnail_url && <img src={vid.thumbnail_url} alt="" />}
                      <div className="agency-video-info">
                        <strong>{vid.title}</strong>
                        <div className="agency-video-metrics">
                          <span>👁 {formatNumber(vid.views)}</span>
                          <span>👍 {formatNumber(vid.likes)}</span>
                          <span>💬 {formatNumber(vid.comments)}</span>
                          {vid.engagement_rate !== null && (
                            <span style={{ color: "#6558ed", fontWeight: "700" }}>
                              {vid.engagement_rate}% eng.
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p style={{ color: "#858ba5", fontSize: "12px" }}>
                  No published video snapshots retrieved yet for this creator.
                </p>
              )}
            </div>

            <div className="agency-modal-actions">
              <button type="button" className="agency-cancel-btn" onClick={() => setSelectedCreatorDetail(null)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 6. Creator Comparison Modal */}
      {creatorComparisonOpen && (
        <div className="agency-modal-overlay" onClick={() => setCreatorComparisonOpen(false)}>
          <div className="agency-modal agency-modal-lg" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-header">
              <h2>Creator Performance Comparison</h2>
              <button type="button" className="agency-modal-close" onClick={() => setCreatorComparisonOpen(false)}>
                ×
              </button>
            </div>

            <p style={{ color: "#777d94", fontSize: "12px", marginBottom: "16px" }}>
              Side-by-side comparison of creator subscribers, total views, and calculated engagement metrics.
            </p>

            <div className="agency-table-wrapper">
              <table className="agency-table">
                <thead>
                  <tr>
                    <th>Creator</th>
                    <th>Platform</th>
                    <th>Subscribers</th>
                    <th>Total Views</th>
                    <th>Videos</th>
                    <th>Engagement Rate</th>
                  </tr>
                </thead>
                <tbody>
                  {creators.map((c) => (
                    <tr key={c.id}>
                      <td>
                        <strong>{c.creator_name}</strong>
                      </td>
                      <td>{c.platform}</td>
                      <td>{c.subscriber_count !== null ? formatNumber(c.subscriber_count) : "--"}</td>
                      <td>{c.view_count !== null ? formatNumber(c.view_count) : "--"}</td>
                      <td>{c.video_count !== null ? c.video_count : "--"}</td>
                      <td>
                        {analytics?.creator_comparison.find((item) => item.name === c.creator_name)
                          ?.engagement_rate
                          ? `${analytics.creator_comparison.find((item) => item.name === c.creator_name).engagement_rate}%`
                          : "--"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="agency-modal-actions">
              <button type="button" className="agency-cancel-btn" onClick={() => setCreatorComparisonOpen(false)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 7. Delete Creator Confirmation */}
      {creatorDeleteConfirm && (
        <div className="agency-modal-overlay" onClick={() => setCreatorDeleteConfirm(null)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-header">
              <h2>Remove Creator from Roster</h2>
              <button type="button" className="agency-modal-close" onClick={() => setCreatorDeleteConfirm(null)}>
                ×
              </button>
            </div>
            <p style={{ color: "#474b68", lineHeight: "1.6" }}>
              Are you sure you want to remove <strong>{creatorDeleteConfirm.creator_name}</strong> from your agency roster?
            </p>
            <div className="agency-modal-actions">
              <button type="button" className="agency-cancel-btn" onClick={() => setCreatorDeleteConfirm(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="agency-danger-btn"
                onClick={() => handleDeleteCreator(creatorDeleteConfirm.id)}
              >
                Remove Creator
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 8. Assign Creator to Campaign Modal */}
      {assignCreatorModal && (
        <div className="agency-modal-overlay" onClick={() => setAssignCreatorModal(null)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-header">
              <h2>Assign Creator to Campaign</h2>
              <button type="button" className="agency-modal-close" onClick={() => setAssignCreatorModal(null)}>
                ×
              </button>
            </div>

            <p style={{ fontSize: "13px", color: "#383c56" }}>
              Assign <strong>{assignCreatorModal.creatorName}</strong> to an active or planned campaign:
            </p>

            <div className="agency-form-group" style={{ marginTop: "16px" }}>
              <label>Select Campaign</label>
              <select
                value={assignCampaignId}
                onChange={(e) => setAssignCampaignId(e.target.value)}
              >
                <option value="">Choose a campaign...</option>
                {campaigns.map((camp) => (
                  <option key={camp.id} value={camp.id}>
                    {camp.name} ({camp.status}) - Budget: {formatCurrency(camp.budget, camp.currency)}
                  </option>
                ))}
              </select>
            </div>

            <div className="agency-modal-actions">
              <button type="button" className="agency-cancel-btn" onClick={() => setAssignCreatorModal(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="agency-primary-button"
                onClick={handleAssignCreatorToCampaign}
              >
                Assign Creator
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 9. Create / Edit Campaign Modal */}
      {campaignModalOpen && (
        <div className="agency-modal-overlay" onClick={() => setCampaignModalOpen(false)}>
          <div className="agency-modal agency-modal-lg" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-header">
              <h2>{editingCampaign ? "Edit Campaign" : "Create New Campaign"}</h2>
              <button type="button" className="agency-modal-close" onClick={() => setCampaignModalOpen(false)}>
                ×
              </button>
            </div>

            <form onSubmit={handleSaveCampaign}>
              <div className="agency-form-row">
                <div className="agency-form-group">
                  <label>Campaign Name <span>*</span></label>
                  <input
                    type="text"
                    required
                    value={campaignFormData.name}
                    onChange={(e) => setCampaignFormData({ ...campaignFormData, name: e.target.value })}
                    placeholder="e.g. Summer Fashion Launch 2026"
                  />
                </div>
                <div className="agency-form-group">
                  <label>Client</label>
                  <select
                    value={campaignFormData.client_id}
                    onChange={(e) => setCampaignFormData({ ...campaignFormData, client_id: e.target.value })}
                  >
                    <option value="">Unassigned (Direct Agency Campaign)</option>
                    {clients.map((cl) => (
                      <option key={cl.id} value={cl.id}>
                        {cl.name} ({cl.company || cl.email})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="agency-form-group">
                <label>Description & Objectives</label>
                <textarea
                  rows={2}
                  value={campaignFormData.description}
                  onChange={(e) => setCampaignFormData({ ...campaignFormData, description: e.target.value })}
                  placeholder="Campaign goals, creative brief, and deliverables..."
                />
              </div>

              <div className="agency-form-row">
                <div className="agency-form-group">
                  <label>Status</label>
                  <select
                    value={campaignFormData.status}
                    onChange={(e) => setCampaignFormData({ ...campaignFormData, status: e.target.value })}
                  >
                    <option value="Active">Active</option>
                    <option value="Draft">Draft</option>
                    <option value="Completed">Completed</option>
                    <option value="Paused">Paused</option>
                  </select>
                </div>
                <div className="agency-form-group">
                  <label>Budget</label>
                  <div style={{ display: "flex", gap: "8px" }}>
                    <select
                      style={{ width: "90px" }}
                      value={campaignFormData.currency}
                      onChange={(e) => setCampaignFormData({ ...campaignFormData, currency: e.target.value })}
                    >
                      <option value="USD">USD ($)</option>
                      <option value="INR">INR (₹)</option>
                      <option value="EUR">EUR (€)</option>
                      <option value="GBP">GBP (£)</option>
                    </select>
                    <input
                      type="number"
                      min="0"
                      value={campaignFormData.budget}
                      onChange={(e) => setCampaignFormData({ ...campaignFormData, budget: e.target.value })}
                      placeholder="e.g. 50000"
                    />
                  </div>
                </div>
              </div>

              <div className="agency-form-row">
                <div className="agency-form-group">
                  <label>Start Date</label>
                  <input
                    type="date"
                    value={campaignFormData.start_date}
                    onChange={(e) => setCampaignFormData({ ...campaignFormData, start_date: e.target.value })}
                  />
                </div>
                <div className="agency-form-group">
                  <label>End Date</label>
                  <input
                    type="date"
                    value={campaignFormData.end_date}
                    onChange={(e) => setCampaignFormData({ ...campaignFormData, end_date: e.target.value })}
                  />
                </div>
              </div>

              <div className="agency-form-row">
                <div className="agency-form-group">
                  <label>Target Views Goal</label>
                  <input
                    type="number"
                    min="0"
                    value={campaignFormData.target_views}
                    onChange={(e) => setCampaignFormData({ ...campaignFormData, target_views: e.target.value })}
                    placeholder="e.g. 250000"
                  />
                </div>
                <div className="agency-form-group">
                  <label>Target Engagement Rate (%)</label>
                  <input
                    type="number"
                    step="0.1"
                    min="0"
                    max="100"
                    value={campaignFormData.target_engagement_rate}
                    onChange={(e) => setCampaignFormData({ ...campaignFormData, target_engagement_rate: e.target.value })}
                    placeholder="e.g. 4.5"
                  />
                </div>
              </div>

              {/* Multi-select Creator Assignments */}
              <div className="agency-form-group">
                <label>Assign Creators to Campaign</label>
                <div
                  style={{
                    maxHeight: "130px",
                    overflowY: "auto",
                    border: "1px solid #dce0ed",
                    borderRadius: "8px",
                    padding: "10px",
                  }}
                >
                  {creators
                    .filter((c) => c.creator_id)
                    .map((c) => {
                      const checked = campaignFormData.creator_ids.includes(c.creator_id);
                      return (
                        <label
                          key={c.creator_id}
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: "8px",
                            padding: "4px 0",
                            cursor: "pointer",
                          }}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={(e) => {
                              const newIds = e.target.checked
                                ? [...campaignFormData.creator_ids, c.creator_id]
                                : campaignFormData.creator_ids.filter((id) => id !== c.creator_id);
                              setCampaignFormData({ ...campaignFormData, creator_ids: newIds });
                            }}
                          />
                          <span>
                            {c.creator_name} ({c.platform} • {c.subscriber_count ? formatNumber(c.subscriber_count) + " subs" : "unlinked"})
                          </span>
                        </label>
                      );
                    })}
                  {creators.filter((c) => c.creator_id).length === 0 && (
                    <small style={{ color: "#858ba5" }}>
                      No registered creators available. Add registered creators to your roster first.
                    </small>
                  )}
                </div>
              </div>

              <div className="agency-modal-actions">
                <button type="button" className="agency-cancel-btn" onClick={() => setCampaignModalOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="agency-primary-button" disabled={loading}>
                  {loading ? "Saving..." : editingCampaign ? "Save Changes" : "Create Campaign"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 10. Campaign Details Modal */}
      {selectedCampaignDetail && (
        <div className="agency-modal-overlay" onClick={() => setSelectedCampaignDetail(null)}>
          <div className="agency-modal agency-modal-lg" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-header">
              <div>
                <h2>{selectedCampaignDetail.name}</h2>
                <span className="agency-cell-subtitle">
                  Client: {selectedCampaignDetail.client_name || "Unassigned"}
                </span>
              </div>
              <button type="button" className="agency-modal-close" onClick={() => setSelectedCampaignDetail(null)}>
                ×
              </button>
            </div>

            {selectedCampaignDetail.description && (
              <p style={{ color: "#4a4f6d", fontSize: "13px", lineHeight: "1.6", marginBottom: "18px" }}>
                {selectedCampaignDetail.description}
              </p>
            )}

            <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: "10px", marginBottom: "20px" }}>
              <div style={{ padding: "12px", background: "#f8f9fe", borderRadius: "10px" }}>
                <small style={{ color: "#777d94" }}>Status</small>
                <div>
                  <span className={`agency-status ${statusClass(selectedCampaignDetail.status)}`}>
                    {selectedCampaignDetail.status}
                  </span>
                </div>
              </div>
              <div style={{ padding: "12px", background: "#f8f9fe", borderRadius: "10px" }}>
                <small style={{ color: "#777d94" }}>Budget</small>
                <div style={{ fontWeight: "700", fontSize: "16px", marginTop: "4px" }}>
                  {formatCurrency(selectedCampaignDetail.budget, selectedCampaignDetail.currency)}
                </div>
              </div>
              <div style={{ padding: "12px", background: "#f8f9fe", borderRadius: "10px" }}>
                <small style={{ color: "#777d94" }}>Actual Views</small>
                <div style={{ fontWeight: "700", fontSize: "16px", marginTop: "4px" }}>
                  {formatNumber(selectedCampaignDetail.actual_views)}
                </div>
              </div>
              <div style={{ padding: "12px", background: "#f8f9fe", borderRadius: "10px" }}>
                <small style={{ color: "#777d94" }}>Goal Progress</small>
                <div style={{ fontWeight: "700", fontSize: "16px", marginTop: "4px" }}>
                  {selectedCampaignDetail.progress_percent}%
                </div>
              </div>
            </div>

            {/* Assigned Creators in campaign */}
            <div>
              <h4 style={{ margin: "0 0 10px" }}>
                Assigned Creators ({selectedCampaignDetail.assigned_creators.length})
              </h4>
              <div className="agency-table-wrapper">
                <table className="agency-table">
                  <thead>
                    <tr>
                      <th>Creator</th>
                      <th>Connected Channel</th>
                      <th>Actual Views</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selectedCampaignDetail.assigned_creators.map((c) => (
                      <tr key={c.id}>
                        <td>
                          <strong>{c.name}</strong>
                          <small className="agency-cell-subtitle">{c.email}</small>
                        </td>
                        <td>{c.channel_title || "General"}</td>
                        <td>{formatNumber(c.views)} views</td>
                        <td>
                          <span className="agency-status active">{c.status}</span>
                        </td>
                      </tr>
                    ))}
                    {selectedCampaignDetail.assigned_creators.length === 0 && (
                      <tr>
                        <td colSpan="4" className="agency-empty">
                          No creators currently assigned to this campaign.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="agency-modal-actions">
              <button type="button" className="agency-cancel-btn" onClick={() => setSelectedCampaignDetail(null)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 11. Delete Campaign Confirmation */}
      {campaignDeleteConfirm && (
        <div className="agency-modal-overlay" onClick={() => setCampaignDeleteConfirm(null)}>
          <div className="agency-modal" onClick={(e) => e.stopPropagation()}>
            <div className="agency-modal-header">
              <h2>Confirm Delete Campaign</h2>
              <button type="button" className="agency-modal-close" onClick={() => setCampaignDeleteConfirm(null)}>
                ×
              </button>
            </div>
            <p style={{ color: "#474b68", lineHeight: "1.6" }}>
              Are you sure you want to delete campaign <strong>{campaignDeleteConfirm.name}</strong>?
            </p>
            <div className="agency-modal-actions">
              <button type="button" className="agency-cancel-btn" onClick={() => setCampaignDeleteConfirm(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="agency-danger-btn"
                onClick={() => handleDeleteCampaign(campaignDeleteConfirm.id)}
              >
                Delete Campaign
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default AgencyDashboard;
