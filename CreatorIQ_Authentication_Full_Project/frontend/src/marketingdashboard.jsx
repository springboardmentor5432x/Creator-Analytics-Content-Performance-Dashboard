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
  LayoutDashboard,
  Megaphone,
  Users,
  Video,
  BarChart3,
  Target,
  Handshake,
  FileText,
  Bell,
  Settings,
  LogOut,
  Plus,
  Search,
  Filter,
  Download,
  Printer,
  ExternalLink,
  Check,
  CheckCircle,
  X,
  AlertCircle,
  Calendar,
  DollarSign,
  TrendingUp,
  Globe,
  Mail,
  Phone,
  Eye,
  Heart,
  MessageSquare,
  Bookmark,
  Edit2,
  Trash2,
  Clock,
  ArrowUpRight,
  RefreshCw,
  Award,
  Layers,
  KeyRound,
  Shield,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { apiRequest } from "./api";
import "./marketing-dashboard.css";

const CHART_COLORS = ["#6253df", "#19b89a", "#f4b544", "#e84855", "#4ea8de", "#7209b7"];

export default function MarketingDashboard({ user }) {
  // Navigation & UI States
  const [activeTab, setActiveTab] = useState("Overview");
  const [loading, setLoading] = useState(false);
  const [alert, setAlert] = useState(null); // { type: 'success' | 'error' | 'info', message: '' }
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  // 1. Overview State
  const [overview, setOverview] = useState(null);

  // 2. Campaigns State
  const [campaigns, setCampaigns] = useState([]);
  const [campaignSearch, setCampaignSearch] = useState("");
  const [campaignStatusFilter, setCampaignStatusFilter] = useState("All");
  const [campaignModalOpen, setCampaignModalOpen] = useState(false);
  const [editingCampaign, setEditingCampaign] = useState(null);
  const [viewingCampaign, setViewingCampaign] = useState(null);
  const [deleteCampaignConfirm, setDeleteCampaignConfirm] = useState(null);
  const [campaignForm, setCampaignForm] = useState({
    name: "",
    description: "",
    brand_name: "",
    platform: "",
    target_audience: "",
    target_reach: 0,
    status: "Draft",
    budget: 0,
    spent: 0,
    start_date: "",
    end_date: "",
    target_views: 0,
    target_engagement_rate: 0,
    creator_ids: [],
  });

  // 3. Creators State
  const [creators, setCreators] = useState([]);
  const [creatorSearch, setCreatorSearch] = useState("");
  const [creatorPlatformFilter, setCreatorPlatformFilter] = useState("All");
  const [creatorCategoryFilter, setCreatorCategoryFilter] = useState("All");
  const [creatorViewMode, setCreatorViewMode] = useState("all"); // 'all' | 'shortlist'
  const [shortlistIds, setShortlistIds] = useState(new Set());
  const [selectedCreatorProfile, setSelectedCreatorProfile] = useState(null);
  const [creatorProfileLoading, setCreatorProfileLoading] = useState(false);
  const [selectedForCompare, setSelectedForCompare] = useState([]);
  const [compareModalOpen, setCompareModalOpen] = useState(false);
  const [assignCreatorModal, setAssignCreatorModal] = useState(null);
  const [assignToCampaignId, setAssignToCampaignId] = useState("");

  // 4. Content Performance State
  const [contentData, setContentData] = useState({ total_content: 0, total_views: 0, total_likes: 0, total_comments: 0, average_engagement_rate: 0, items: [] });
  const [contentLoading, setContentLoading] = useState(false);
  const [contentError, setContentError] = useState(null);
  const [contentPlatformFilter, setContentPlatformFilter] = useState("All");
  const [contentCreatorFilter, setContentCreatorFilter] = useState("");
  const [contentCampaignFilter, setContentCampaignFilter] = useState("");

  // 5. Audience Analytics State
  const [audienceData, setAudienceData] = useState(null);
  const [audienceLoading, setAudienceLoading] = useState(false);
  const [audienceError, setAudienceError] = useState(null);
  const [audienceTimeframe, setAudienceTimeframe] = useState("30d");

  // 6. Marketing Strategy State
  const [strategies, setStrategies] = useState([]);
  const [strategyStatusFilter, setStrategyStatusFilter] = useState("All");
  const [strategyModalOpen, setStrategyModalOpen] = useState(false);
  const [editingStrategy, setEditingStrategy] = useState(null);
  const [deleteStrategyConfirm, setDeleteStrategyConfirm] = useState(null);
  const [strategyForm, setStrategyForm] = useState({
    title: "",
    objective: "",
    target_audience: "",
    platforms: "YouTube, Instagram",
    content_strategy: "",
    planned_budget: 0,
    start_date: "",
    end_date: "",
    assigned_to: "",
    progress_percentage: 0,
    status: "In Planning",
  });

  // 7. Influencer Collaborations State
  const [collaborations, setCollaborations] = useState([]);
  const [collabStatusFilter, setCollabStatusFilter] = useState("All");
  const [collabModalOpen, setCollabModalOpen] = useState(false);
  const [editingCollab, setEditingCollab] = useState(null);
  const [deleteCollabConfirm, setDeleteCollabConfirm] = useState(null);
  const [collabForm, setCollabForm] = useState({
    campaign_id: "",
    creator_id: "",
    brand_name: "",
    deliverables: "",
    agreed_compensation: 0,
    deadline: "",
    status: "Requested",
  });
  const [submitDraftModal, setSubmitDraftModal] = useState(null);
    const [draftForm, setDraftForm] = useState({ content_url: "" });
  const [reviewModal, setReviewModal] = useState(null);
  const [reviewForm, setReviewForm] = useState({ decision: "Approved", feedback: "" });

  // 8. Content Calendar State
  const [contentPlans, setContentPlans] = useState([]);
  const [contentPlanStatusFilter, setContentPlanStatusFilter] = useState("All");
  const [contentPlanModalOpen, setContentPlanModalOpen] = useState(false);
  const [editingContentPlan, setEditingContentPlan] = useState(null);
  const [deleteContentPlanConfirm, setDeleteContentPlanConfirm] = useState(null);
  const [contentPlanForm, setContentPlanForm] = useState({
    title: "",
    description: "",
    platform: "YouTube",
    status: "Planned",
    publish_date: "",
    publish_time: "",
    content_url: "",
    campaign_id: "",
    creator_id: "",
  });
  // Calendar view state
  const [calendarDate, setCalendarDate] = useState(new Date());
  const [calendarLoading, setCalendarLoading] = useState(false);
  const [calendarError, setCalendarError] = useState(null);

  // 9. Audience Segments State
  const [audienceSegments, setAudienceSegments] = useState([]);

  // 10. Leads & Conversions State
  const [leads, setLeads] = useState([]);
  const [leadStatusFilter, setLeadStatusFilter] = useState("All");
  const [leadCampaignFilter, setLeadCampaignFilter] = useState("");
  const [leadModalOpen, setLeadModalOpen] = useState(false);
  const [leadForm, setLeadForm] = useState({
    campaign_id: "",
    lead_name: "",
    lead_email: "",
    source: "organic",
    status: "new",
  });

  // 11. Reports State
  const [reportsData, setReportsData] = useState(null);
  const [reportType, setReportType] = useState("all");
  const [reportCampaignId, setReportCampaignId] = useState("");
  const [reportCreatorId, setReportCreatorId] = useState("");
  const [reportPlatform, setReportPlatform] = useState("");
  const [reportStartDate, setReportStartDate] = useState("");
  const [reportEndDate, setReportEndDate] = useState("");
  const [reportLoading, setReportLoading] = useState(false);

  // 9. Notifications State
  const [notifications, setNotifications] = useState([]);

  // 10. Settings State
  const [settingsForm, setSettingsForm] = useState({
    team_name: "",
    company_name: "",
    department: "",
    contact_email: "",
    contact_phone: "",
    bio: "",
    email_alerts: true,
    campaign_deadline_alerts: true,
    creator_submission_alerts: true,
    theme_preference: "light",
  });
  const [passwordForm, setPasswordForm] = useState({
    current_password: "",
    new_password: "",
    confirm_password: "",
  });
  const [savingSettings, setSavingSettings] = useState(false);
  const [savingPassword, setSavingPassword] = useState(false);

  // Helper alert function
  const showAlert = (message, type = "success") => {
    setAlert({ message, type });
    setTimeout(() => {
      setAlert(null);
    }, 4500);
  };

  // Helper logout
  const handleLogout = () => {
    sessionStorage.removeItem("access_token");
    sessionStorage.removeItem("user");
    window.location.href = "/login";
  };

  // ---------------------------------------------------------------------------
  // Data Fetchers
  // ---------------------------------------------------------------------------
  const fetchOverview = async () => {
    try {
      const data = await apiRequest("/marketing/overview");
      setOverview(data);
    } catch (err) {
      console.error("fetchOverview error:", err);
    }
  };

  const fetchCampaigns = async () => {
    try {
      const data = await apiRequest("/marketing/campaigns");
      setCampaigns(data || []);
    } catch (err) {
      console.error("fetchCampaigns error:", err);
    }
  };

  const fetchCreators = async () => {
    try {
      const data = await apiRequest("/marketing/creators");
      const list = data || [];
      setCreators(list);
      // populate shortlist set
      const shortlisted = new Set(list.filter((c) => c.is_shortlisted).map((c) => c.id));
      setShortlistIds(shortlisted);
    } catch (err) {
      console.error("fetchCreators error:", err);
    }
  };

  const fetchContent = async () => {
    setContentLoading(true);
    setContentError(null);
    try {
      const params = new URLSearchParams();
      if (contentPlatformFilter && contentPlatformFilter !== "All") {
        params.set("platform", contentPlatformFilter);
      }
      if (contentCreatorFilter) {
        params.set("creator_id", contentCreatorFilter);
      }
      if (contentCampaignFilter) {
        params.set("campaign_id", contentCampaignFilter);
      }
      const qs = params.toString() ? `?${params.toString()}` : "";
      const data = await apiRequest(`/marketing/content${qs}`);
      setContentData(data || { total_content: 0, total_views: 0, total_likes: 0, total_comments: 0, average_engagement_rate: 0, items: [] });
    } catch (err) {
      console.error("fetchContent error:", err);
      setContentError(err.message || "Failed to load content performance");
    } finally {
      setContentLoading(false);
    }
  };

  const fetchAudience = async (tf = audienceTimeframe) => {
    setAudienceLoading(true);
    setAudienceError(null);
    try {
      const data = await apiRequest(`/marketing/audience?range=${tf}`);
      setAudienceData(data);
    } catch (err) {
      console.error("fetchAudience error:", err);
      setAudienceError(err.message || "Failed to load audience analytics");
    } finally {
      setAudienceLoading(false);
    }
  };

  const fetchStrategies = async () => {
    try {
      const data = await apiRequest("/marketing/strategies");
      setStrategies(data || []);
    } catch (err) {
      console.error("fetchStrategies error:", err);
    }
  };

  const fetchCollaborations = async () => {
    try {
      const data = await apiRequest("/marketing/collaborations");
      setCollaborations(data || []);
    } catch (err) {
      console.error("fetchCollaborations error:", err);
    }
  };

  const fetchContentPlans = async () => {
    try {
      const params = new URLSearchParams();
      if (contentPlanStatusFilter && contentPlanStatusFilter !== "All") {
        params.set("status", contentPlanStatusFilter);
      }
      const qs = params.toString() ? `?${params.toString()}` : "";
      const data = await apiRequest(`/marketing/content-plans${qs}`);
      setContentPlans(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error("fetchContentPlans error:", err);
      setContentPlans([]);
    }
  };

  // ---------------------------------------------------------------------------
  // Calendar Helpers
  // ---------------------------------------------------------------------------
  const fetchContentPlansForCalendar = async () => {
    setCalendarLoading(true);
    setCalendarError(null);
    try {
      const data = await apiRequest("/marketing/content-plans");
      setContentPlans(Array.isArray(data) ? data : []);
    } catch (err) {
      setCalendarError(err.message || "Failed to load calendar content.");
      console.error("fetchContentPlansForCalendar error:", err);
    } finally {
      setCalendarLoading(false);
    }
  };

  const getContentPlansForDate = (dateStr) => {
    return contentPlans.filter((p) => p.publish_date === dateStr);
  };

  const goToPreviousMonth = () => {
    setCalendarDate((prev) => {
      const d = new Date(prev);
      d.setMonth(d.getMonth() - 1);
      return d;
    });
  };

  const goToNextMonth = () => {
    setCalendarDate((prev) => {
      const d = new Date(prev);
      d.setMonth(d.getMonth() + 1);
      return d;
    });
  };

  const getDaysInMonth = (year, month) => {
    return new Date(year, month + 1, 0).getDate();
  };

  const getFirstDayOfMonth = (year, month) => {
    return new Date(year, month, 1).getDay();
  };

  const formatDisplayDate = (dateStr) => {
    if (!dateStr) return "—";
    const d = new Date(dateStr);
    return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  };

  const formatDisplayTime = (timeStr) => {
    if (!timeStr) return "—";
    return timeStr;
  };

  const monthNames = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
  ];

  const dayNames = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

  const fetchAudienceSegments = async () => {
    try {
      const data = await apiRequest("/marketing/audience-segments");
      setAudienceSegments(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error("fetchAudienceSegments error:", err);
      setAudienceSegments([]);
    }
  };

  const fetchLeads = async () => {
    try {
      const params = new URLSearchParams();
      if (leadStatusFilter && leadStatusFilter !== "All") {
        params.set("status", leadStatusFilter);
      }
      if (leadCampaignFilter) {
        params.set("campaign_id", leadCampaignFilter);
      }
      const qs = params.toString() ? `?${params.toString()}` : "";
      const data = await apiRequest(`/marketing/leads${qs}`);
      setLeads(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error("fetchLeads error:", err);
      setLeads([]);
    }
  };

  const handleSaveContentPlan = async (e) => {
    e.preventDefault();
    if (!contentPlanForm.title.trim()) {
      showAlert("Please enter a content title.", "error");
      return;
    }
    try {
      const payload = {
        title: contentPlanForm.title.trim(),
        description: contentPlanForm.description.trim() || null,
        platform: contentPlanForm.platform,
        status: contentPlanForm.status,
        publish_date: contentPlanForm.publish_date || null,
        publish_time: contentPlanForm.publish_time || null,
        content_url: contentPlanForm.content_url.trim() || null,
        campaign_id:
          contentPlanForm.campaign_id && contentPlanForm.campaign_id.trim()
            ? Number(contentPlanForm.campaign_id)
            : null,
        creator_id:
          contentPlanForm.creator_id && contentPlanForm.creator_id.trim()
            ? Number(contentPlanForm.creator_id)
            : null,
      };

      if (editingContentPlan) {
        await apiRequest(`/marketing/content-plans/${editingContentPlan.id}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        showAlert("Content plan updated successfully.");
      } else {
        await apiRequest("/marketing/content-plans", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showAlert("Content plan created successfully.");
      }
      setContentPlanModalOpen(false);
      setEditingContentPlan(null);
      fetchContentPlans();
      fetchOverview();
    } catch (err) {
      showAlert(err.message || "Failed to save content plan", "error");
    }
  };

  const handleDeleteContentPlan = async () => {
    if (!deleteContentPlanConfirm) return;
    try {
      await apiRequest(
        `/marketing/content-plans/${deleteContentPlanConfirm.id}`,
        { method: "DELETE" }
      );
      showAlert("Content plan deleted successfully.");
      setDeleteContentPlanConfirm(null);
      fetchContentPlans();
      fetchOverview();
    } catch (err) {
      showAlert(err.message || "Failed to delete content plan", "error");
    }
  };

  const handleCreateLead = async (e) => {
    e.preventDefault();
    if (!leadForm.lead_name.trim()) {
      showAlert("Please enter the lead's name.", "error");
      return;
    }
    try {
      const payload = {
        campaign_id: leadForm.campaign_id ? Number(leadForm.campaign_id) : null,
        lead_name: leadForm.lead_name.trim(),
        lead_email: leadForm.lead_email.trim() || null,
        source: leadForm.source,
        status: leadForm.status,
      };
      await apiRequest("/marketing/leads", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showAlert("Lead created successfully.");
      setLeadModalOpen(false);
      fetchLeads();
      fetchOverview();
    } catch (err) {
      showAlert(err.message || "Failed to create lead", "error");
    }
  };

  const handleUpdateLeadStatus = async (leadId, newStatus) => {
    try {
      await apiRequest(`/marketing/leads/${leadId}`, {
        method: "PUT",
        body: JSON.stringify({ status: newStatus }),
      });
      showAlert(`Lead status updated to ${newStatus}.`);
      fetchLeads();
      fetchOverview();
    } catch (err) {
      showAlert(err.message || "Failed to update lead status", "error");
    }
  };

  const handleDeleteLead = async (leadId) => {
    if (!window.confirm("Delete this lead?")) return;
    try {
      await apiRequest(`/marketing/leads/${leadId}`, { method: "DELETE" });
      showAlert("Lead deleted successfully.");
      fetchLeads();
      fetchOverview();
    } catch (err) {
      showAlert(err.message || "Failed to delete lead", "error");
    }
  };

  const fetchReports = async () => {
    setReportLoading(true);
    try {
      const params = new URLSearchParams();
      if (reportType && reportType !== "all") params.set("report_type", reportType);
      if (reportCampaignId) params.set("campaign_id", reportCampaignId);
      if (reportCreatorId) params.set("creator_id", reportCreatorId);
      if (reportPlatform && reportPlatform !== "All") params.set("platform", reportPlatform);
      if (reportStartDate) params.set("start_date", reportStartDate);
      if (reportEndDate) params.set("end_date", reportEndDate);

      const qs = params.toString() ? `?${params.toString()}` : "";
      const data = await apiRequest(`/marketing/reports${qs}`);
      setReportsData(data);
    } catch (err) {
      console.error("fetchReports error:", err);
    } finally {
      setReportLoading(false);
    }
  };

  const fetchNotifications = async () => {
    try {
      const data = await apiRequest("/marketing/notifications");
      if (Array.isArray(data)) {
        setNotifications(data);
      } else if (data && Array.isArray(data.items)) {
        setNotifications(data.items);
      } else if (data && Array.isArray(data.notifications)) {
        setNotifications(data.notifications);
      } else if (data && Array.isArray(data.data)) {
        setNotifications(data.data);
      } else {
        setNotifications([]);
      }
    } catch (err) {
      console.error("fetchNotifications error:", err);
      setNotifications([]);
    }
  };

  const fetchSettings = async () => {
    try {
      const data = await apiRequest("/marketing/settings");
      if (data) {
        setSettingsForm({
          team_name: data.team_name || "",
          company_name: data.company_name || "",
          department: data.department || "",
          contact_email: data.contact_email || "",
          contact_phone: data.contact_phone || "",
          bio: data.bio || "",
          email_alerts: data.email_alerts ?? true,
          campaign_deadline_alerts: data.campaign_deadline_alerts ?? true,
          creator_submission_alerts: data.creator_submission_alerts ?? true,
          theme_preference: data.theme_preference || "light",
        });
      }
    } catch (err) {
      console.error("fetchSettings error:", err);
    }
  };

  // Initial load
  useEffect(() => {
    setLoading(true);
    Promise.all([
      fetchOverview(),
      fetchCampaigns(),
      fetchCreators(),
      fetchContent(),
      fetchAudience(audienceTimeframe),
      fetchStrategies(),
      fetchCollaborations(),
      fetchContentPlans(),
      fetchAudienceSegments(),
      fetchLeads(),
      fetchReports(),
      fetchNotifications(),
      fetchSettings(),
    ]).finally(() => setLoading(false));
  }, []);

  // Content filter change
  useEffect(() => {
    fetchContent();
  }, [contentPlatformFilter, contentCreatorFilter, contentCampaignFilter]);

  // Content plan filter change
  useEffect(() => {
    fetchContentPlans();
  }, [contentPlanStatusFilter]);

  // Lead filter change
  useEffect(() => {
    fetchLeads();
  }, [leadStatusFilter, leadCampaignFilter]);

  // Audience timeframe change
  useEffect(() => {
    fetchAudience(audienceTimeframe);
  }, [audienceTimeframe]);

  // ---------------------------------------------------------------------------
  // Handlers: Campaigns
  // ---------------------------------------------------------------------------
  const openCreateCampaignModal = () => {
    setEditingCampaign(null);
    setCampaignForm({
      name: "",
      description: "",
      brand_name: "",
      platform: "All Platforms",
      target_audience: "",
      target_reach: 0,
      status: "Draft",
      budget: 0,
      spent: 0,
      start_date: new Date().toISOString().slice(0, 10),
      end_date: "",
      target_views: 10000,
      target_engagement_rate: 5.0,
      creator_ids: [],
    });
    setCampaignModalOpen(true);
  };

  const openEditCampaignModal = (camp) => {
    setEditingCampaign(camp);
    setCampaignForm({
      name: camp.name || "",
      description: camp.description || "",
      brand_name: camp.brand_name || "",
      platform: camp.platform || "All Platforms",
      target_audience: camp.target_audience || "",
      target_reach: camp.target_reach || 0,
      status: camp.status || "Draft",
      budget: camp.budget || 0,
      spent: camp.spent || 0,
      start_date: camp.start_date ? String(camp.start_date).slice(0, 10) : "",
      end_date: camp.end_date ? String(camp.end_date).slice(0, 10) : "",
      target_views: camp.target_views || 0,
      target_engagement_rate: camp.target_engagement_rate || 0,
      creator_ids: (camp.assigned_creators || []).map((c) => c.id),
    });
    setCampaignModalOpen(true);
  };

  const handleSaveCampaign = async (e) => {
    e.preventDefault();
    if (!campaignForm.name.trim()) {
      showAlert("Please enter a campaign name.", "error");
      return;
    }
    if (campaignForm.start_date && campaignForm.end_date && campaignForm.end_date < campaignForm.start_date) {
      showAlert("End date cannot be before start date.", "error");
      return;
    }
    try {
      const payload = {
        name: campaignForm.name.trim(),
        description: (campaignForm.description || "").trim() || null,
        brand_name: (campaignForm.brand_name || "").trim() || null,
        platform: campaignForm.platform || null,
        status: campaignForm.status,
        budget: Number(campaignForm.budget) || 0,
        spent: Number(campaignForm.spent) || 0,
        start_date: campaignForm.start_date || null,
        end_date: campaignForm.end_date || null,
        target_views: Number(campaignForm.target_views) || 0,
        target_engagement_rate: Number(campaignForm.target_engagement_rate) || 0,
        target_audience: (campaignForm.target_audience || "").trim() || null,
        target_reach: Number(campaignForm.target_reach) || 0,
        currency: "INR",
        creator_ids: campaignForm.creator_ids,
      };

      if (editingCampaign) {
        await apiRequest(`/marketing/campaigns/${editingCampaign.id}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        showAlert("Campaign updated successfully.");
      } else {
        await apiRequest("/marketing/campaigns", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showAlert("Campaign created successfully.");
      }
      setCampaignModalOpen(false);
      fetchCampaigns();
      fetchOverview();
      fetchReports();
    } catch (err) {
      showAlert(err.message || "Failed to save campaign", "error");
    }
  };

  const handleDeleteCampaign = async () => {
    if (!deleteCampaignConfirm) return;
    try {
      await apiRequest(`/marketing/campaigns/${deleteCampaignConfirm.id}`, { method: "DELETE" });
      showAlert("Campaign deleted successfully.");
      setDeleteCampaignConfirm(null);
      fetchCampaigns();
      fetchOverview();
      fetchReports();
    } catch (err) {
      showAlert(err.message || "Failed to delete campaign", "error");
    }
  };

  const toggleCampaignCreatorSelection = (creatorId) => {
    setCampaignForm((prev) => {
      const exists = prev.creator_ids.includes(creatorId);
      const updated = exists
        ? prev.creator_ids.filter((id) => id !== creatorId)
        : [...prev.creator_ids, creatorId];
      return { ...prev, creator_ids: updated };
    });
  };

  // ---------------------------------------------------------------------------
  // Handlers: Creators & Shortlist
  // ---------------------------------------------------------------------------
  const handleToggleShortlist = async (creator) => {
    const isCurrentlyShortlisted = shortlistIds.has(creator.id);
    try {
      if (isCurrentlyShortlisted) {
        await apiRequest(`/marketing/shortlist/${creator.id}`, { method: "DELETE" });
        setShortlistIds((prev) => {
          const next = new Set(prev);
          next.delete(creator.id);
          return next;
        });
        showAlert(`Removed ${creator.name} from shortlist.`);
      } else {
        await apiRequest("/marketing/shortlist", {
          method: "POST",
          body: JSON.stringify({ creator_id: creator.id }),
        });
        setShortlistIds((prev) => new Set([...prev, creator.id]));
        showAlert(`Added ${creator.name} to shortlist.`);
      }
      fetchCreators();
    } catch (err) {
      showAlert(err.message || "Failed to update shortlist", "error");
    }
  };

  const handleOpenCreatorProfile = async (creatorId) => {
    setCreatorProfileLoading(true);
    setSelectedCreatorProfile(null);
    try {
      const detail = await apiRequest(`/marketing/creators/${creatorId}`);
      setSelectedCreatorProfile(detail);
    } catch (err) {
      showAlert(err.message || "Failed to load creator profile", "error");
    } finally {
      setCreatorProfileLoading(false);
    }
  };

  const handleToggleCompare = (creatorId) => {
    setSelectedForCompare((prev) => {
      if (prev.includes(creatorId)) {
        return prev.filter((id) => id !== creatorId);
      }
      if (prev.length >= 3) {
        showAlert("You can compare up to 3 creators at once.", "info");
        return prev;
      }
      return [...prev, creatorId];
    });
  };

  const handleAssignToCampaign = async (e) => {
    e.preventDefault();
    if (!assignToCampaignId || !assignCreatorModal) return;
    try {
      const campaign = campaigns.find((c) => c.id === Number(assignToCampaignId));
      if (!campaign) throw new Error("Campaign not found");
      const currentIds = (campaign.assigned_creators || []).map((c) => c.id);
      if (!currentIds.includes(assignCreatorModal.id)) {
        currentIds.push(assignCreatorModal.id);
      }
      await apiRequest(`/marketing/campaigns/${campaign.id}`, {
        method: "PUT",
        body: JSON.stringify({ name: campaign.name, creator_ids: currentIds }),
      });
      showAlert(`Assigned ${assignCreatorModal.name} to "${campaign.name}".`);
      setAssignCreatorModal(null);
      setAssignToCampaignId("");
      fetchCampaigns();
    } catch (err) {
      showAlert(err.message || "Failed to assign creator to campaign", "error");
    }
  };

  // ---------------------------------------------------------------------------
  // Handlers: Marketing Strategy
  // ---------------------------------------------------------------------------
  const openCreateStrategyModal = () => {
    setEditingStrategy(null);
    setStrategyForm({
      title: "",
      objective: "",
      target_audience: "",
      platforms: "YouTube, Instagram",
      content_strategy: "",
      planned_budget: 0,
      start_date: new Date().toISOString().slice(0, 10),
      end_date: "",
      assigned_to: "",
      progress_percentage: 0,
      status: "In Planning",
    });
    setStrategyModalOpen(true);
  };

  const openEditStrategyModal = (strat) => {
    setEditingStrategy(strat);
    setStrategyForm({
      title: strat.title || "",
      objective: strat.objective || "",
      target_audience: strat.target_audience || "",
      platforms: strat.platforms || "YouTube, Instagram",
      content_strategy: strat.content_strategy || "",
      planned_budget: strat.planned_budget || 0,
      start_date: strat.start_date || "",
      end_date: strat.end_date || "",
      assigned_to: strat.assigned_to || "",
      progress_percentage: strat.progress_percentage || 0,
      status: strat.status || "In Planning",
    });
    setStrategyModalOpen(true);
  };

  const handleSaveStrategy = async (e) => {
    e.preventDefault();
    if (!strategyForm.title.trim()) {
      showAlert("Please enter a strategy title.", "error");
      return;
    }
    try {
      const payload = {
        title: strategyForm.title.trim(),
        objective: strategyForm.objective.trim() || null,
        target_audience: strategyForm.target_audience.trim() || null,
        platforms: strategyForm.platforms.trim() || null,
        content_strategy: strategyForm.content_strategy.trim() || null,
        planned_budget: Number(strategyForm.planned_budget) || 0,
        start_date: strategyForm.start_date || null,
        end_date: strategyForm.end_date || null,
        assigned_to: strategyForm.assigned_to.trim() || null,
        progress_percentage: Math.min(100, Math.max(0, Number(strategyForm.progress_percentage) || 0)),
        status: strategyForm.status,
      };

      if (editingStrategy) {
        await apiRequest(`/marketing/strategies/${editingStrategy.id}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        showAlert("Strategy plan updated.");
      } else {
        await apiRequest("/marketing/strategies", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showAlert("Marketing strategy created.");
      }
      setStrategyModalOpen(false);
      fetchStrategies();
    } catch (err) {
      showAlert(err.message || "Failed to save strategy", "error");
    }
  };

  const handleDeleteStrategy = async () => {
    if (!deleteStrategyConfirm) return;
    try {
      await apiRequest(`/marketing/strategies/${deleteStrategyConfirm.id}`, { method: "DELETE" });
      showAlert("Strategy plan deleted.");
      setDeleteStrategyConfirm(null);
      fetchStrategies();
    } catch (err) {
      showAlert(err.message || "Failed to delete strategy", "error");
    }
  };

  // ---------------------------------------------------------------------------
  // Handlers: Influencer Collaborations
  // ---------------------------------------------------------------------------
  const openCreateCollabModal = () => {
    setEditingCollab(null);
    setCollabForm({
      campaign_id: campaigns[0]?.id ? String(campaigns[0].id) : "",
      creator_id: creators[0]?.id ? String(creators[0].id) : "",
      brand_name: "",
      deliverables: "1 Dedicated YouTube Video, 2 Shorts",
      agreed_compensation: 25000,
      deadline: "",
      status: "Requested",
    });
    setCollabModalOpen(true);
  };

  const openEditCollabModal = (collab) => {
    setEditingCollab(collab);
    setCollabForm({
      campaign_id: collab.campaign_id ? String(collab.campaign_id) : "",
      creator_id: collab.creator_id ? String(collab.creator_id) : "",
      brand_name: collab.brand_name || "",
      deliverables: collab.deliverables || "",
      agreed_compensation: collab.agreed_compensation || 0,
      deadline: collab.deadline || "",
      status: collab.status || "Requested",
    });
    setCollabModalOpen(true);
  };

  const handleSaveCollaboration = async (e) => {
    e.preventDefault();
    if (!collabForm.creator_id) {
      showAlert("Please select a creator.", "error");
      return;
    }
    try {
      const payload = {
        campaign_id: collabForm.campaign_id ? Number(collabForm.campaign_id) : null,
        creator_id: Number(collabForm.creator_id),
        brand_name: collabForm.brand_name.trim() || null,
        deliverables: collabForm.deliverables.trim() || null,
        agreed_compensation: Number(collabForm.agreed_compensation) || 0,
        deadline: collabForm.deadline || null,
        status: collabForm.status,
      };

      if (editingCollab) {
        await apiRequest(`/marketing/collaborations/${editingCollab.id}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        showAlert("Collaboration updated.");
      } else {
        await apiRequest("/marketing/collaborations", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showAlert("Collaboration tracking created.");
      }
      setCollabModalOpen(false);
      fetchCollaborations();
    } catch (err) {
      showAlert(err.message || "Failed to save collaboration", "error");
    }
  };

  const handleDeleteCollab = async () => {
    if (!deleteCollabConfirm) return;
    try {
      await apiRequest(`/marketing/collaborations/${deleteCollabConfirm.id}`, { method: "DELETE" });
      showAlert("Collaboration removed.");
      setDeleteCollabConfirm(null);
      fetchCollaborations();
    } catch (err) {
      showAlert(err.message || "Failed to delete collaboration", "error");
    }
  };

  const handleSubmitDraftContent = async (e) => {
    e.preventDefault();
    if (!submitDraftModal || !draftForm.content_url.trim()) {
      showAlert("Please provide a submission link / URL.", "error");
      return;
    }
    try {
      await apiRequest(`/marketing/collaborations/${submitDraftModal.id}/submit-content`, {
        method: "POST",
        body: JSON.stringify({
          content_url: draftForm.content_url.trim(),
        }),
      });
      showAlert("Content draft submitted successfully.");
      setSubmitDraftModal(null);
      setDraftForm({ content_url: "" });
      fetchCollaborations();
    } catch (err) {
      showAlert(err.message || "Failed to submit draft", "error");
    }
  };

  const handleReviewContent = async (e) => {
    e.preventDefault();
    if (!reviewModal) return;
    try {
      await apiRequest(`/marketing/collaborations/${reviewModal.id}/review`, {
        method: "POST",
        body: JSON.stringify({
          decision: reviewForm.decision,
          feedback: reviewForm.feedback.trim() || null,
        }),
      });
      showAlert(`Content ${reviewForm.decision.toLowerCase()} successfully.`);
      setReviewModal(null);
      setReviewForm({ decision: "Approved", feedback: "" });
      fetchCollaborations();
    } catch (err) {
      showAlert(err.message || "Failed to review content", "error");
    }
  };

  // ---------------------------------------------------------------------------
  // Handlers: Reports & Export
  // ---------------------------------------------------------------------------
  const handleExportCSV = () => {
    const params = new URLSearchParams();
    if (reportType && reportType !== "all") params.set("report_type", reportType);
    if (reportCampaignId) params.set("campaign_id", reportCampaignId);
    if (reportCreatorId) params.set("creator_id", reportCreatorId);
    if (reportPlatform && reportPlatform !== "All") params.set("platform", reportPlatform);
    if (reportStartDate) params.set("start_date", reportStartDate);
    if (reportEndDate) params.set("end_date", reportEndDate);

    const baseUrl = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api";
    const url = `${baseUrl}/marketing/reports/export?${params.toString()}`;
    const token = sessionStorage.getItem("access_token");

    fetch(url, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => {
        if (!res.ok) throw new Error("Failed to export CSV");
        return res.blob();
      })
      .then((blob) => {
        const link = document.createElement("a");
        link.href = window.URL.createObjectURL(blob);
        link.download = `creatoriq_marketing_report_${new Date().toISOString().slice(0, 10)}.csv`;
        link.click();
        showAlert("CSV Report downloaded.");
      })
      .catch((err) => showAlert("CSV Export failed: " + err.message, "error"));
  };

  const handlePrintPDF = () => {
    window.print();
  };

  // ---------------------------------------------------------------------------
  // Handlers: Notifications
  // ---------------------------------------------------------------------------
  const handleMarkNotificationRead = async (notifId) => {
    try {
      await apiRequest(`/marketing/notifications/${notifId}/read`, { method: "PUT" });
      setNotifications((prev) =>
        prev.map((n) => (n.id === notifId ? { ...n, is_read: true } : n))
      );
    } catch (err) {
      showAlert("Failed to mark notification as read", "error");
    }
  };

  const handleMarkAllNotificationsRead = async () => {
    try {
      await apiRequest("/marketing/notifications/read-all", { method: "POST" });
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
      showAlert("All notifications marked as read.");
    } catch (err) {
      showAlert("Failed to mark all as read", "error");
    }
  };

  // ---------------------------------------------------------------------------
  // Handlers: Settings & Password Change
  // ---------------------------------------------------------------------------
  const handleSaveSettings = async (e) => {
    e.preventDefault();
    setSavingSettings(true);
    try {
      const updated = await apiRequest("/marketing/settings", {
        method: "PUT",
        body: JSON.stringify(settingsForm),
      });
      showAlert("Team settings saved successfully.");
      if (updated) {
        setSettingsForm({
          team_name: updated.team_name || "",
          company_name: updated.company_name || "",
          department: updated.department || "",
          contact_email: updated.contact_email || "",
          contact_phone: updated.contact_phone || "",
          bio: updated.bio || "",
          email_alerts: updated.email_alerts ?? true,
          campaign_deadline_alerts: updated.campaign_deadline_alerts ?? true,
          creator_submission_alerts: updated.creator_submission_alerts ?? true,
          theme_preference: updated.theme_preference || "light",
        });
      }
    } catch (err) {
      showAlert(err.message || "Failed to save settings", "error");
    } finally {
      setSavingSettings(false);
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    if (passwordForm.new_password.length < 8) {
      showAlert("New password must be at least 8 characters long.", "error");
      return;
    }
    if (!/[A-Za-z]/.test(passwordForm.new_password) || !/[0-9]/.test(passwordForm.new_password)) {
      showAlert("New password must contain at least one letter and one number.", "error");
      return;
    }
    if (passwordForm.new_password !== passwordForm.confirm_password) {
      showAlert("Passwords do not match.", "error");
      return;
    }
    setSavingPassword(true);
    try {
      await apiRequest("/marketing/change-password", {
        method: "PUT",
        body: JSON.stringify({
          current_password: passwordForm.current_password,
          new_password: passwordForm.new_password,
        }),
      });
      showAlert("Password updated successfully.");
      setPasswordForm({ current_password: "", new_password: "", confirm_password: "" });
    } catch (err) {
      showAlert(err.message || "Failed to change password", "error");
    } finally {
      setSavingPassword(false);
    }
  };

  // ---------------------------------------------------------------------------
  // Computed / Filtered Views
  // ---------------------------------------------------------------------------
  const filteredCampaigns = useMemo(() => {
    return campaigns.filter((c) => {
      const matchesSearch =
        (c.name || "").toLowerCase().includes(campaignSearch.toLowerCase()) ||
        (c.brand_name && c.brand_name.toLowerCase().includes(campaignSearch.toLowerCase())) ||
        (c.platform && c.platform.toLowerCase().includes(campaignSearch.toLowerCase()));
      const matchesStatus =
        campaignStatusFilter === "All" ||
        (c.status || "").toLowerCase() === campaignStatusFilter.toLowerCase();
      return matchesSearch && matchesStatus;
    });
  }, [campaigns, campaignSearch, campaignStatusFilter]);

  const filteredCreators = useMemo(() => {
    return creators.filter((c) => {
      const matchesSearch =
        (c.name || "").toLowerCase().includes(creatorSearch.toLowerCase()) ||
        (c.email && c.email.toLowerCase().includes(creatorSearch.toLowerCase())) ||
        (c.channel_title && c.channel_title.toLowerCase().includes(creatorSearch.toLowerCase()));
      const matchesPlatform =
        creatorPlatformFilter === "All" ||
        c.platform?.toLowerCase() === creatorPlatformFilter.toLowerCase();
      const matchesCategory =
        creatorCategoryFilter === "All" || true;
      const matchesShortlist = creatorViewMode === "all" || shortlistIds.has(c.id);
      return matchesSearch && matchesPlatform && matchesCategory && matchesShortlist;
    });
  }, [creators, creatorSearch, creatorPlatformFilter, creatorCategoryFilter, creatorViewMode, shortlistIds]);

  const filteredStrategies = useMemo(() => {
    return strategies.filter((s) => {
      if (strategyStatusFilter === "All") return true;
      return (s.status || "").toLowerCase() === strategyStatusFilter.toLowerCase();
    });
  }, [strategies, strategyStatusFilter]);

  const filteredCollaborations = useMemo(() => {
    return collaborations.filter((c) => {
      if (collabStatusFilter === "All") return true;
      return (c.status || "").toLowerCase() === collabStatusFilter.toLowerCase();
    });
  }, [collaborations, collabStatusFilter]);

  const safeNotifications = Array.isArray(notifications)
    ? notifications
    : Array.isArray(notifications?.items)
      ? notifications.items
      : Array.isArray(notifications?.notifications)
        ? notifications.notifications
        : Array.isArray(notifications?.data)
          ? notifications.data
          : [];

  const unreadNotificationsCount = useMemo(() => {
    return safeNotifications.filter((n) => !n.is_read).length;
  }, [safeNotifications]);

  // Sidebar navigation menu items
  const navTabs = [
    { id: "Overview", label: "Overview", icon: LayoutDashboard },
    { id: "Campaigns", label: "Campaigns", icon: Megaphone },
    { id: "Creators", label: "Creators", icon: Users },
    { id: "Content", label: "Content Performance", icon: Video },
    { id: "Audience", label: "Audience Analytics", icon: BarChart3 },
    { id: "ContentCalendar", label: "Content Calendar", icon: Calendar },
    { id: "Leads", label: "Leads & Conversions", icon: TrendingUp },
    { id: "Strategy", label: "Marketing Strategy", icon: Target },
    { id: "Collaborations", label: "Collaborations", icon: Handshake },
    { id: "Reports", label: "Reports & Export", icon: FileText },
    { id: "Notifications", label: "Notifications", icon: Bell, badge: unreadNotificationsCount },
    { id: "Settings", label: "Settings", icon: Settings },
  ];

  return (
    <div className="marketing-dashboard">
      {/* Toast Alert Banner */}
      {alert && (
        <div className={`marketing-alert-banner ${alert.type}`}>
          {alert.type === "error" ? (
            <AlertCircle size={18} />
          ) : (
            <CheckCircle size={18} />
          )}
          <span>{alert.message}</span>
          <button
            type="button"
            className="marketing-modal-close"
            style={{ width: "24px", height: "24px", marginLeft: "auto" }}
            onClick={() => setAlert(null)}
          >
            <X size={14} />
          </button>
        </div>
      )}

      {/* -----------------------------------------------------------------------
          Sidebar
      ------------------------------------------------------------------------ */}
      <aside className="marketing-sidebar">
        <div className="marketing-brand">
          <div className="marketing-logo">C</div>
          <div>
            <h2>CreatorIQ</h2>
            <span>Marketing Studio</span>
          </div>
        </div>

        <div className="marketing-user">
          <div className="marketing-avatar">
            {(user?.full_name || settingsForm.team_name || "M").charAt(0).toUpperCase()}
          </div>
          <div style={{ minWidth: 0, overflow: "hidden" }}>
            <strong>{user?.full_name || settingsForm.team_name || "Marketing Team"}</strong>
            <span>{settingsForm.company_name || "Marketing Specialist"}</span>
          </div>
        </div>

        <p className="marketing-menu-label">WORKSPACE</p>

        {navTabs.map((item) => {
          const Icon = item.icon;
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              className={`marketing-nav-item ${isActive ? "selected" : ""}`}
              onClick={() => setActiveTab(item.id)}
            >
              <span>
                <Icon size={16} />
              </span>
              <span style={{ flex: 1, textAlign: "left" }}>{item.label}</span>
              {Boolean(item.badge && item.badge > 0) && (
                <span
                  style={{
                    background: "#e84855",
                    color: "white",
                    borderRadius: "10px",
                    padding: "2px 7px",
                    fontSize: "10px",
                    fontWeight: 700,
                  }}
                >
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}

        <div style={{ marginTop: "auto", paddingTop: "20px" }}>
          <button
            className="marketing-nav-item marketing-logout-item"
            onClick={handleLogout}
            style={{ color: "#f87171", border: "1px solid rgba(248,113,113,0.2)" }}
          >
            <span>
              <LogOut size={16} />
            </span>
            <span>Sign Out</span>
          </button>
        </div>

        <div className="marketing-sidebar-bottom">
          <span>CAMPAIGN INSIGHTS</span>
          <p>Real-time analytics and creator collaboration for modern marketing.</p>
        </div>
      </aside>

      {/* -----------------------------------------------------------------------
          Main Content Area
      ------------------------------------------------------------------------ */}
      <main className="marketing-main">
        {/* Topbar */}
        <header className="marketing-topbar">
          <div>
            <p>CreatorIQ / Marketing Team</p>
            <h1>{activeTab}</h1>
          </div>

          <div className="marketing-top-actions">
            <span className="marketing-status">{loading ? "⟳ Refreshing…" : "● Workspace Active"}</span>

            {/* Quick Refresh */}
            <button
              type="button"
              className="marketing-modal-close"
              title="Refresh Dashboard Data"
              onClick={() => {
                setLoading(true);
                Promise.all([
                  fetchOverview(),
                  fetchCampaigns(),
                  fetchCreators(),
                  fetchContent(),
                  fetchAudience(),
                  fetchAudienceSegments(),
                  fetchStrategies(),
                  fetchCollaborations(),
                  fetchContentPlans(),
                  fetchLeads(),
                  fetchReports(),
                  fetchNotifications(),
                ]).finally(() => {
                  setLoading(false);
                  showAlert("Dashboard data refreshed.");
                });
              }}
            >
              <RefreshCw size={15} />
            </button>

            {/* Topbar Notification Bell */}
            <div style={{ position: "relative" }}>
              <button
                type="button"
                className="marketing-notification-bell"
                onClick={() => setNotificationsOpen(!notificationsOpen)}
                title="Notifications"
              >
                <Bell size={18} />
                {unreadNotificationsCount > 0 && (
                  <span className="marketing-bell-badge">{unreadNotificationsCount}</span>
                )}
              </button>

              {notificationsOpen && (
                <div className="marketing-notifications-dropdown">
                  <div className="marketing-notifications-header">
                    <h4>Notifications ({unreadNotificationsCount} unread)</h4>
                    {unreadNotificationsCount > 0 && (
                      <button
                        type="button"
                        className="marketing-text-link"
                        onClick={handleMarkAllNotificationsRead}
                      >
                        Mark all read
                      </button>
                    )}
                  </div>
                  <div className="marketing-notifications-list">
                    {safeNotifications.length === 0 ? (
                      <div style={{ padding: "16px", color: "#85899d", fontSize: "12px", textAlign: "center" }}>
                        No notifications yet.
                      </div>
                    ) : (
                      safeNotifications.slice(0, 5).map((n) => (
                        <div
                          key={n.id}
                          className={`marketing-notification-item ${!n.is_read ? "unread" : ""}`}
                          onClick={() => handleMarkNotificationRead(n.id)}
                        >
                          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "4px" }}>
                            <strong>{n.title}</strong>
                            <span style={{ fontSize: "10px", color: "#85899d" }}>
                              {new Date(n.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                            </span>
                          </div>
                          <p style={{ margin: 0, fontSize: "12px", color: "#555b70" }}>{n.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                  <div className="marketing-notifications-footer">
                    <button
                      type="button"
                      className="marketing-text-link"
                      onClick={() => {
                        setActiveTab("Notifications");
                        setNotificationsOpen(false);
                      }}
                    >
                      View all in Notifications tab →
                    </button>
                  </div>
                </div>
              )}
            </div>

            <div className="marketing-avatar small">
              {(user?.full_name || "M").charAt(0).toUpperCase()}
            </div>
          </div>
        </header>

        {/* ---------------------------------------------------------------------
            TAB 1: OVERVIEW
        ---------------------------------------------------------------------- */}
        {activeTab === "Overview" && (
          <div className="marketing-overview-page">
            <section className="marketing-welcome">
              <div>
                <span className="marketing-eyebrow">MARKETING PERFORMANCE</span>
                <h2>Make every campaign count.</h2>
                <p>Plan smarter campaigns, discover creators and understand what drives your audience.</p>
              </div>
              <div className="marketing-welcome-art"><TrendingUp size={42} /></div>
            </section>

            <section className="marketing-stats" aria-label="Marketing summary">
              <article className="marketing-stat">
                <div className="marketing-stat-heading"><span>Total Campaigns</span><span className="marketing-stat-icon purple"><Megaphone size={19} /></span></div>
                <h2>{Number(overview?.total_campaigns ?? campaigns.length ?? 0).toLocaleString("en-IN")}</h2>
                <p><strong className="positive">{Number(overview?.active_campaigns ?? 0)}</strong> active campaigns</p>
              </article>
              <article className="marketing-stat">
                <div className="marketing-stat-heading"><span>Total Reach</span><span className="marketing-stat-icon green"><Eye size={19} /></span></div>
                <h2>{Number(overview?.total_campaign_views ?? 0).toLocaleString("en-IN")}</h2>
                <p>Views and impressions reported by connected platforms</p>
              </article>
              <article className="marketing-stat">
                <div className="marketing-stat-heading"><span>Creator Partners</span><span className="marketing-stat-icon orange"><Users size={19} /></span></div>
                <h2>{Number(overview?.total_creators ?? creators.length ?? 0).toLocaleString("en-IN")}</h2>
                <p>Registered creator partners</p>
              </article>
              <article className="marketing-stat">
                <div className="marketing-stat-heading"><span>Published Content</span><span className="marketing-stat-icon pink"><Video size={19} /></span></div>
                <h2>{Number(overview?.total_content_published ?? 0).toLocaleString("en-IN")}</h2>
                <p>Published posts and videos</p>
              </article>
            </section>

            <section className="marketing-overview-grid">
              <article className="marketing-card">
                <div className="marketing-card-heading">
                  <div><h3>Campaign Performance</h3><p>Reach and engagement trends over time</p></div>
                  <span className="marketing-chip">Last 6 months</span>
                </div>
                {Array.isArray(overview?.performance_trends) && overview.performance_trends.length > 0 ? (
                  <ResponsiveContainer width="100%" height={260}>
                    <LineChart data={overview.performance_trends} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#edf0f6" vertical={false} />
                      <XAxis dataKey="month" axisLine={false} tickLine={false} tick={{ fill: "#8991a8", fontSize: 11 }} />
                      <YAxis axisLine={false} tickLine={false} tick={{ fill: "#8991a8", fontSize: 11 }} />
                      <Tooltip contentStyle={{ border: "1px solid #e8eaf2", borderRadius: 12 }} />
                      <Legend />
                      <Line type="monotone" dataKey="views" name="Reach / Views" stroke="#6758e8" strokeWidth={3} dot={false} activeDot={{ r: 5 }} />
                      <Line type="monotone" dataKey="engagement" name="Engagement" stroke="#20b78b" strokeWidth={3} dot={false} activeDot={{ r: 5 }} />
                    </LineChart>
                  </ResponsiveContainer>
                ) : <div className="marketing-empty-state"><div className="marketing-empty-icon"><TrendingUp size={26} /></div><p>No campaign performance data yet.</p><span>Create campaigns and connect creator content to see trends here.</span></div>}
              </article>

              <article className="marketing-card">
                <div className="marketing-card-heading"><div><h3>Top Performing Campaigns</h3><p>Campaign reach / views</p></div><button type="button" className="marketing-text-link" onClick={() => setActiveTab("Campaigns")}>View all</button></div>
                {Array.isArray(campaigns) && campaigns.length > 0 ? (
                  <div className="marketing-top-campaigns">
                    {[...campaigns].sort((a,b) => Number(b.total_views ?? b.views ?? b.reach ?? 0) - Number(a.total_views ?? a.views ?? a.reach ?? 0)).slice(0,5).map((camp, index) => {
                      const value = Number(camp.total_views ?? camp.views ?? camp.reach ?? 0);
                      const max = Math.max(1, ...campaigns.map(x => Number(x.total_views ?? x.views ?? x.reach ?? 0)));
                      return <div className="marketing-campaign-rank" key={camp.id ?? camp.name ?? index}><div className="marketing-campaign-rank-label"><span>{camp.name || `Campaign ${index + 1}`}</span><strong>{value.toLocaleString("en-IN")}</strong></div><div className="marketing-rank-track"><span style={{ width: `${Math.max(3, value / max * 100)}%` }} /></div></div>;
                    })}
                  </div>
                ) : <div className="marketing-empty-state compact"><p>No campaigns created yet.</p><button type="button" className="marketing-btn-primary marketing-btn-sm" onClick={openCreateCampaignModal}><Plus size={14}/> Create campaign</button></div>}
              </article>
            </section>

            <section className="marketing-overview-grid marketing-overview-lower">
              <article className="marketing-card marketing-table-card">
                <div className="marketing-card-heading"><div><h3>Recent Campaigns</h3><p>Latest campaign activity and status</p></div><button type="button" className="marketing-text-link" onClick={() => setActiveTab("Campaigns")}>View all</button></div>
                <div className="marketing-table-wrap">
                  <table className="marketing-table"><thead><tr><th>Campaign</th><th>Platform</th><th>Budget</th><th>Status</th></tr></thead>
                    <tbody>{Array.isArray(campaigns) && campaigns.slice(0,5).map((camp) => <tr key={camp.id}><td><strong>{camp.name || "Untitled campaign"}</strong><span className="marketing-cell-subtitle">{camp.brand_name || camp.client_name || "Marketing campaign"}</span></td><td>{camp.platform || "—"}</td><td>₹{Number(camp.budget || 0).toLocaleString("en-IN")}</td><td><span className={`marketing-badge ${(camp.status || "draft").toLowerCase().replaceAll(" ", "-")}`}>{camp.status || "Draft"}</span></td></tr>)}
                    {(!Array.isArray(campaigns) || campaigns.length === 0) && <tr><td colSpan="4" className="marketing-table-empty">No campaigns yet. Create your first campaign to get started.</td></tr>}</tbody>
                  </table>
                </div>
              </article>

              <article className="marketing-card">
                <div className="marketing-card-heading"><div><h3>Creator Distribution</h3><p>Creators by platform</p></div></div>
                {Array.isArray(overview?.platform_distribution) && overview.platform_distribution.length > 0 ? <ResponsiveContainer width="100%" height={220}><PieChart><Pie data={overview.platform_distribution} dataKey="reach" nameKey="platform" cx="50%" cy="48%" innerRadius={55} outerRadius={82} paddingAngle={3}>{overview.platform_distribution.map((entry,index)=><Cell key={entry.platform || index} fill={CHART_COLORS[index % CHART_COLORS.length]}/>)}</Pie><Tooltip/><Legend verticalAlign="bottom" height={30}/></PieChart></ResponsiveContainer> : <div className="marketing-empty-state"><div className="marketing-empty-icon"><Users size={25}/></div><p>No platform distribution available.</p><span>Connect creator platforms to compare channel activity.</span></div>}
              </article>
            </section>
          </div>
        )}

        {/* ---------------------------------------------------------------------
            TAB 2: CAMPAIGN MANAGEMENT
        ---------------------------------------------------------------------- */}
        {activeTab === "Campaigns" && (
          <section className="marketing-card marketing-table-card">
            <div className="marketing-card-heading">
              <div>
                <h3>Campaign Management</h3>
                <p>Create, track, and optimize marketing campaigns across creator channels.</p>
              </div>
              <button
                type="button"
                className="marketing-btn-primary"
                onClick={openCreateCampaignModal}
              >
                <Plus size={16} /> Create Campaign
              </button>
            </div>

            {/* Filter and Search Bar */}
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "12px",
                alignItems: "center",
                marginBottom: "20px",
                padding: "0 22px",
              }}
            >
              <div style={{ position: "relative", flex: 1, minWidth: "220px" }}>
                <Search
                  size={15}
                  style={{ position: "absolute", left: "12px", top: "11px", color: "#85899d" }}
                />
                <input
                  type="text"
                  className="marketing-input"
                  style={{ paddingLeft: "36px" }}
                  placeholder="Search campaigns by name, client, platform..."
                  value={campaignSearch}
                  onChange={(e) => setCampaignSearch(e.target.value)}
                />
              </div>

              <div className="marketing-tab-pills">
                {["All", "Active", "Draft", "Paused", "Completed"].map((st) => (
                  <button
                    key={st}
                    type="button"
                    className={`marketing-tab-pill ${campaignStatusFilter === st ? "active" : ""}`}
                    onClick={() => setCampaignStatusFilter(st)}
                  >
                    {st}
                  </button>
                ))}
              </div>
            </div>

            {/* Campaigns Table */}
            <div className="marketing-table-wrap">
              <table className="marketing-table">
                <thead>
                  <tr>
                    <th>Campaign Details</th>
                    <th>Brand</th>
                    <th>Platform</th>
                    <th>Budget & Spent</th>
                    <th>Target vs Actual Views</th>
                    <th>Duration</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredCampaigns.map((camp) => {
                    const actualViews = Number(camp.actual_views || 0);
                    const targetViews = Number(camp.target_views || 0);
                    const budgetVal = Number(camp.budget || 0);
                    const spentVal = Number(camp.spent || 0);
                    const viewsProgress = Number(camp.progress_percent || 0);
                    return (
                      <tr key={camp.id}>
                        <td>
                          <strong>{camp.name}</strong>
                          {camp.description && (
                            <p
                              style={{
                                margin: "2px 0 0",
                                fontSize: "11px",
                                color: "#85899d",
                                maxWidth: "220px",
                                overflow: "hidden",
                                textOverflow: "ellipsis",
                                whiteSpace: "nowrap",
                              }}
                            >
                              {camp.description}
                            </p>
                          )}
                          <div style={{ marginTop: "4px", fontSize: "11px", color: "#6253df" }}>
                             👥 {camp.assigned_creators ? camp.assigned_creators.length : 0} Creator(s) assigned
                          </div>
                        </td>
                        <td>{camp.brand_name || "—"}</td>
                        <td>
                          <span className="marketing-chip">{camp.platform || "—"}</span>
                        </td>
                        <td>
                          <strong>₹{budgetVal.toLocaleString("en-IN")}</strong>
                          <div style={{ fontSize: "11px", color: "#85899d" }}>
                            Spent: ₹{spentVal.toLocaleString("en-IN")}
                          </div>
                        </td>
                        <td>
                          <div style={{ fontSize: "12px", fontWeight: 600 }}>
                            {actualViews.toLocaleString("en-IN")} /{" "}
                            {targetViews.toLocaleString("en-IN")}
                          </div>
                          <div className="marketing-progress-bar">
                            <div
                              className="marketing-progress-fill"
                              style={{ width: `${viewsProgress}%` }}
                            />
                          </div>
                          <span style={{ fontSize: "10px", color: "#85899d" }}>
                            {viewsProgress}% of target
                          </span>
                        </td>
                        <td>
                          <div style={{ fontSize: "11px" }}>
                            {camp.start_date || "—"} to {camp.end_date || "—"}
                          </div>
                          <div style={{ fontSize: "10px", color: "#85899d" }}>
                            {camp.days_remaining != null
                              ? camp.days_remaining > 0
                                ? `${camp.days_remaining} days left`
                                : "Ended"
                              : "No end date"}
                          </div>
                        </td>
                        <td>
                          <span className={`marketing-badge ${(camp.status || "draft").toLowerCase()}`}>
                            {camp.status || "Draft"}
                          </span>
                        </td>
                        <td>
                          <div style={{ display: "flex", gap: "6px" }}>
                            <button
                              type="button"
                              className="marketing-modal-close"
                              title="View Details"
                              onClick={() => setViewingCampaign(camp)}
                            >
                              <Eye size={13} />
                            </button>
                            <button
                              type="button"
                              className="marketing-modal-close"
                              title="Edit Campaign"
                              onClick={() => openEditCampaignModal(camp)}
                            >
                              <Edit2 size={13} />
                            </button>
                            <button
                              type="button"
                              className="marketing-modal-close"
                              title="Delete Campaign"
                              style={{ color: "#e84855" }}
                              onClick={() => setDeleteCampaignConfirm(camp)}
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                  {filteredCampaigns.length === 0 && (
                    <tr>
                      <td colSpan="8" style={{ textAlign: "center", padding: "30px" }}>
                        No campaigns found matching your search and filter criteria.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* ---------------------------------------------------------------------
            TAB 3: CREATOR DISCOVERY & MANAGEMENT
        ---------------------------------------------------------------------- */}
        {activeTab === "Creators" && (
          <section className="marketing-card marketing-table-card">
            <div className="marketing-card-heading">
              <div>
                <h3>Creator Discovery & Management</h3>
                <p>Discover real creators, inspect channel analytics, and shortlist for campaigns.</p>
              </div>

              {selectedForCompare.length >= 2 && (
                <button
                  type="button"
                  className="marketing-btn-primary"
                  onClick={() => setCompareModalOpen(true)}
                >
                  <TrendingUp size={15} /> Compare Creators ({selectedForCompare.length})
                </button>
              )}
            </div>

            {/* Filter Bar */}
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "12px",
                alignItems: "center",
                marginBottom: "20px",
                padding: "0 22px",
              }}
            >
              <div style={{ position: "relative", flex: 1, minWidth: "220px" }}>
                <Search
                  size={15}
                  style={{ position: "absolute", left: "12px", top: "11px", color: "#85899d" }}
                />
                <input
                  type="text"
                  className="marketing-input"
                  style={{ paddingLeft: "36px" }}
                  placeholder="Search creators by name, handle, channel..."
                  value={creatorSearch}
                  onChange={(e) => setCreatorSearch(e.target.value)}
                />
              </div>

              <select
                className="marketing-select"
                style={{ width: "auto" }}
                value={creatorPlatformFilter}
                onChange={(e) => setCreatorPlatformFilter(e.target.value)}
              >
                <option value="All">All Platforms</option>
                <option value="YouTube">YouTube</option>
                <option value="Instagram">Instagram</option>
                <option value="TikTok">TikTok</option>
              </select>

              <select
                className="marketing-select"
                style={{ width: "auto" }}
                value={creatorCategoryFilter}
                onChange={(e) => setCreatorCategoryFilter(e.target.value)}
              >
                <option value="All">All Categories</option>
                <option value="Cooking & Food">Cooking & Food</option>
                <option value="Tech">Tech</option>
                <option value="Lifestyle">Lifestyle</option>
                <option value="Entertainment">Entertainment</option>
                <option value="Gaming">Gaming</option>
              </select>

              <div className="marketing-tab-pills">
                <button
                  type="button"
                  className={`marketing-tab-pill ${creatorViewMode === "all" ? "active" : ""}`}
                  onClick={() => setCreatorViewMode("all")}
                >
                  All Creators ({creators.length})
                </button>
                <button
                  type="button"
                  className={`marketing-tab-pill ${creatorViewMode === "shortlist" ? "active" : ""}`}
                  onClick={() => setCreatorViewMode("shortlist")}
                >
                  ⭐ Shortlisted ({shortlistIds.size})
                </button>
              </div>
            </div>

            {/* Creators Table */}
            <div className="marketing-table-wrap">
              <table className="marketing-table">
                <thead>
                  <tr>
                    <th style={{ width: "36px" }}>Compare</th>
                    <th>Creator</th>
                    <th>Channel / Handle</th>
                    <th>Platform</th>
                    <th>Subscribers / Reach</th>
                    <th>Videos / Posts</th>
                    <th>Total Views</th>
                    <th>Avg Engagement</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredCreators.map((c) => {
                    const isShortlisted = shortlistIds.has(c.id);
                    const isSelectedCompare = selectedForCompare.includes(c.id);
                    return (
                      <tr key={c.id}>
                        <td>
                          <input
                            type="checkbox"
                            checked={isSelectedCompare}
                            onChange={() => handleToggleCompare(c.id)}
                            title="Select for comparison"
                          />
                        </td>
                        <td>
                          <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                            <div className="marketing-avatar small">
                              {c.name.charAt(0).toUpperCase()}
                            </div>
                            <div>
                              <strong>{c.name}</strong>
                              <div style={{ fontSize: "11px", color: "#85899d" }}>{c.email}</div>
                            </div>
                          </div>
                        </td>
                        <td>
                          {c.channel_title ? (
                            <span style={{ fontWeight: 600, color: "#1e2340" }}>
                              {c.channel_title}
                            </span>
                          ) : (
                            <span style={{ color: "#85899d" }}>—</span>
                          )}
                        </td>
                        <td>
                          <div style={{ display: "flex", gap: "4px" }}>
                            {c.platform ? (
                              <span className="marketing-chip">{c.platform}</span>
                            ) : (
                              <span className="marketing-chip">General</span>
                            )}
                          </div>
                        </td>
                        <td>
                          <strong>{c.subscriber_count?.toLocaleString("en-IN") || "—"}</strong>
                        </td>
                        <td>{c.video_count?.toLocaleString("en-IN") || "0"}</td>
                        <td>{c.view_count?.toLocaleString("en-IN") || "0"}</td>
                        <td><span className="marketing-engagement">{c.average_engagement_rate != null ? `${Number(c.average_engagement_rate).toFixed(1)}%` : "—"}</span></td>
                        <td>
                          <div style={{ display: "flex", gap: "6px" }}>
                            <button
                              type="button"
                              className="marketing-modal-close"
                              title={isShortlisted ? "Remove from Shortlist" : "Add to Shortlist"}
                              style={{ color: isShortlisted ? "#f4b544" : "#85899d" }}
                              onClick={() => handleToggleShortlist(c)}
                            >
                              <Bookmark size={14} fill={isShortlisted ? "#f4b544" : "none"} />
                            </button>
                            <button
                              type="button"
                              className="marketing-btn-outline marketing-btn-sm"
                              onClick={() => handleOpenCreatorProfile(c.id)}
                            >
                              Profile
                            </button>
                            <button
                              type="button"
                              className="marketing-btn-primary marketing-btn-sm"
                              onClick={() => {
                                setAssignCreatorModal(c);
                                setAssignToCampaignId(campaigns[0]?.id ? String(campaigns[0].id) : "");
                              }}
                            >
                              Assign
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                  {filteredCreators.length === 0 && (
                    <tr>
                      <td colSpan="9" style={{ textAlign: "center", padding: "30px" }}>
                        No creators found matching current criteria.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* ---------------------------------------------------------------------
            TAB 4: CONTENT PERFORMANCE
        ---------------------------------------------------------------------- */}
        {activeTab === "Content" && (
          <section className="marketing-card marketing-table-card">
            <div className="marketing-card-heading">
              <div>
                <h3>Content Performance</h3>
                <p>Track live performance of videos and posts published by connected creators.</p>
              </div>
            </div>

            {contentLoading && (
              <div style={{ padding: "40px", textAlign: "center", color: "#85899d" }}>
                <span style={{ fontSize: "14px" }}>Loading content performance...</span>
              </div>
            )}

            {contentError && !contentLoading && (
              <div style={{ padding: "20px", textAlign: "center", color: "#e84855" }}>
                <span style={{ fontSize: "13px" }}>{contentError}</span>
                <button type="button" className="marketing-btn-primary marketing-btn-sm" style={{ marginTop: "10px" }} onClick={fetchContent}>
                  Retry
                </button>
              </div>
            )}

            {!contentLoading && !contentError && (
              <>

            {/* Performance Summary Stats */}
            <div
              className="marketing-stats"
              style={{ padding: "0 22px 20px", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))" }}
            >
              <article className="marketing-stat">
                <span>Total Videos</span>
                <h2>{contentData.total_content ?? 0}</h2>
                <p>Across active creators</p>
              </article>
              <article className="marketing-stat">
                <span>Total Views</span>
                <h2>{(contentData.total_views ?? 0).toLocaleString("en-IN")}</h2>
                <p>Cumulative video views</p>
              </article>
              <article className="marketing-stat">
                <span>Total Likes</span>
                <h2>{(contentData.total_likes ?? 0).toLocaleString("en-IN")}</h2>
                <p>Audience appreciation</p>
              </article>
              <article className="marketing-stat">
                <span>Total Comments</span>
                <h2>{(contentData.total_comments ?? 0).toLocaleString("en-IN")}</h2>
                <p>Direct conversations</p>
              </article>
              <article className="marketing-stat">
                <span>Avg Engagement</span>
                <h2>{contentData.average_engagement_rate ?? 0}%</h2>
                <p className="positive">Likes + Comments / Views</p>
              </article>
            </div>

            {/* Filter Bar */}
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "12px",
                alignItems: "center",
                marginBottom: "20px",
                padding: "0 22px",
              }}
            >
              <select
                className="marketing-select"
                style={{ width: "auto" }}
                value={contentPlatformFilter}
                onChange={(e) => setContentPlatformFilter(e.target.value)}
              >
                <option value="All">All Platforms</option>
                <option value="YouTube">YouTube</option>
                <option value="Instagram">Instagram</option>
                <option value="Facebook">Facebook</option>
              </select>

              <select
                className="marketing-select"
                style={{ width: "auto" }}
                value={contentCreatorFilter}
                onChange={(e) => setContentCreatorFilter(e.target.value)}
              >
                <option value="">All Creators</option>
                {creators.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.channel_title || "Channel"})
                  </option>
                ))}
              </select>

              <select
                className="marketing-select"
                style={{ width: "auto" }}
                value={contentCampaignFilter}
                onChange={(e) => setContentCampaignFilter(e.target.value)}
              >
                <option value="">All Campaigns</option>
                {campaigns.map((camp) => (
                  <option key={camp.id} value={camp.id}>
                    {camp.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Content Video Grid */}
            <div style={{ padding: "0 22px 24px" }}>
              {contentData.items && contentData.items.length > 0 ? (
                <div className="marketing-video-grid">
                  {contentData.items.map((item) => (
                    <div key={item.video_id} className="marketing-video-card">
                      <div className="marketing-video-thumb-wrap" style={{ position: "relative" }}>
                        <img
                          src={
                            item.thumbnail_url ||
                            "https://images.unsplash.com/photo-1611162617213-7d7a39e9b1d7?w=500&auto=format&fit=crop&q=60"
                          }
                          alt={item.title}
                          className="marketing-video-thumb"
                        />
                        <span
                          className="marketing-chip"
                          style={{
                            position: "absolute",
                            bottom: "8px",
                            right: "8px",
                            background: "rgba(23,23,46,0.8)",
                            color: "white",
                          }}
                        >
                          {item.platform}
                        </span>
                      </div>

                      <div className="marketing-video-info">
                        <h4
                          style={{
                            margin: "0 0 6px",
                            fontSize: "14px",
                            color: "#1e2340",
                            lineHeight: 1.4,
                            display: "-webkit-box",
                            WebkitLineClamp: 2,
                            WebkitBoxOrient: "vertical",
                            overflow: "hidden",
                          }}
                        >
                          {item.title}
                        </h4>

                        <div style={{ fontSize: "12px", color: "#85899d", marginBottom: "10px" }}>
                          By <strong>{item.creator_name}</strong>
                          {item.channel_name && ` (${item.channel_name})`}
                        </div>

                        <div className="marketing-video-stats">
                          <span>
                            <Eye size={12} /> {Number(item.views || 0).toLocaleString("en-IN")}
                          </span>
                          <span>
                            <Heart size={12} /> {Number(item.likes || 0).toLocaleString("en-IN")}
                          </span>
                          <span>
                            <MessageSquare size={12} /> {Number(item.comments || 0).toLocaleString("en-IN")}
                          </span>
                          <span className="marketing-engagement">{item.engagement_rate ?? 0}% ER</span>
                        </div>

                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            marginTop: "12px",
                            paddingTop: "8px",
                            borderTop: "1px solid #f0f1f7",
                            fontSize: "11px",
                            color: "#85899d",
                          }}
                        >
                          <span>
                            {item.published_at ? item.published_at.slice(0, 10) : "Recently"}
                          </span>
                          {item.video_url && (
                            <a
                              href={item.video_url}
                              target="_blank"
                              rel="noreferrer"
                              className="marketing-text-link"
                              style={{ display: "inline-flex", alignItems: "center", gap: "3px" }}
                            >
                              Watch <ExternalLink size={11} />
                            </a>
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="marketing-empty-state">
                  <div className="marketing-empty-icon">🎬</div>
                  <p>No published content found for the selected criteria.</p>
                  <span style={{ fontSize: "12px", color: "#85899d" }}>
                    When creators connect their YouTube or social accounts, their latest videos appear here automatically.
                  </span>
                </div>
              )}
            </div>
            </>
          )}
          </section>
        )}

        {/* ---------------------------------------------------------------------
            TAB 5: AUDIENCE ANALYTICS
        ---------------------------------------------------------------------- */}
        {activeTab === "Audience" && (
          <section className="marketing-card">
            <div className="marketing-card-heading">
              <div>
                <h3>Audience Analytics</h3>
                <p>Deep-dive into audience demographics, growth trends, and cross-creator audience overlap.</p>
              </div>

              {/* Timeframe selector */}
              <div className="marketing-tab-pills">
                {["7d", "30d", "90d"].map((tf) => (
                  <button
                    key={tf}
                    type="button"
                    className={`marketing-tab-pill ${audienceTimeframe === tf ? "active" : ""}`}
                    onClick={() => setAudienceTimeframe(tf)}
                  >
                    {tf.toUpperCase()}
                  </button>
                ))}
              </div>
            </div>

            {audienceLoading && (
              <div style={{ padding: "40px", textAlign: "center", color: "#85899d" }}>
                <span style={{ fontSize: "14px" }}>Loading audience analytics...</span>
              </div>
            )}

            {audienceError && !audienceLoading && (
              <div style={{ padding: "20px", textAlign: "center", color: "#e84855" }}>
                <span style={{ fontSize: "13px" }}>{audienceError}</span>
                <button type="button" className="marketing-btn-primary marketing-btn-sm" style={{ marginTop: "10px" }} onClick={() => fetchAudience(audienceTimeframe)}>
                  Retry
                </button>
              </div>
            )}

{!audienceLoading && !audienceError && (
              <>

              {/* Audience Summary Stat Cards */}
              <div
                className="marketing-stats"
                style={{ padding: "0 0 20px", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}
              >
                <article className="marketing-stat">
                  <span>Total Audience Reach</span>
                  <h2>{(audienceData?.total_audience || 0).toLocaleString("en-IN")}</h2>
                  <p>Unique subscribers & followers</p>
                </article>
                <article className="marketing-stat">
                  <span>Total Channel Views</span>
                  <h2>{((audienceData?.creator_comparison || []).reduce((sum, c) => sum + (c.views || 0), 0)).toLocaleString("en-IN")}</h2>
                  <p>Lifetime across connected accounts</p>
                </article>
                <article className="marketing-stat">
                  <span>Tracked Creators</span>
                  <h2>{audienceData?.creator_comparison?.length || 0}</h2>
                  <p>Contributing audience data</p>
                </article>
              </div>

{/* Visualizations Grid */}
              <div className="marketing-chart-grid">
                {/* Audience Growth Trend */}
                <article className="marketing-card marketing-wide">
                  <div className="marketing-card-heading">
                    <div>
                      <h4>Audience Growth Curve ({audienceTimeframe.toUpperCase()})</h4>
                      <p>Historical subscriber trends from snapshots</p>
                    </div>
                  </div>
                  {(() => {
                    let growthData = [];
                    if (audienceTimeframe === "7d") growthData = audienceData?.trends_7d || [];
                    else if (audienceTimeframe === "30d") growthData = audienceData?.trends_30d || [];
                    else if (audienceTimeframe === "90d") growthData = audienceData?.trends_90d || [];
                    else growthData = audienceData?.audience_growth || [];
                    return growthData.length > 0 ? (
                      <ResponsiveContainer width="100%" height={260}>
                        <LineChart data={growthData}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e9edf5" />
                          <XAxis dataKey="date" />
                          <YAxis />
                          <Tooltip />
                          <Legend />
                          <Line
                            type="monotone"
                            dataKey="subscribers"
                            name="Subscribers"
                            stroke="#6253df"
                            strokeWidth={3}
                          />
                          <Line
                            type="monotone"
                            dataKey="views"
                            name="Views"
                            stroke="#19b89a"
                            strokeWidth={3}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    ) : (
                      <div className="marketing-empty-state" style={{ padding: "35px 20px" }}>
                        <div className="marketing-empty-icon">📉</div>
                        <p>No historical snapshots recorded yet for this timeframe.</p>
                        <span style={{ fontSize: "12px", color: "#85899d" }}>
                          As daily channel snapshots accumulate, verified growth curves will display here without fabricated numbers.
                        </span>
                      </div>
                    );
                  })()}
                </article>

{/* Platform Share */}
                <article className="marketing-card">
                  <div className="marketing-card-heading">
                    <div>
                      <h4>Platform Audience Share</h4>
                      <p>Follower split by platform</p>
                    </div>
                  </div>
                  {audienceData?.platform_distribution && audienceData.platform_distribution.length > 0 ? (
                    <ResponsiveContainer width="100%" height={240}>
                      <PieChart>
                        <Pie
                          data={audienceData.platform_distribution}
                          dataKey="count"
                          nameKey="platform"
                          cx="50%"
                          cy="50%"
                          outerRadius={80}
                          label={({ platform, percentage }) => `${platform} ${percentage}%`}
                        >
                          {audienceData.platform_distribution.map((entry, index) => (
                            <Cell
                              key={entry.platform}
                              fill={CHART_COLORS[index % CHART_COLORS.length]}
                            />
                          ))}
                        </Pie>
                        <Tooltip />
                      </PieChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="marketing-empty-state" style={{ padding: "35px 20px" }}>
                      <div className="marketing-empty-icon">🌐</div>
                      <p>No connected platform audience yet.</p>
                    </div>
                  )}
                </article>

                {/* Creator Reach Comparison */}
                <article className="marketing-card marketing-wide">
                  <div className="marketing-card-heading">
                    <div>
                      <h4>Creator Audience Comparison</h4>
                      <p>Compare audience reach across creators</p>
                    </div>
                  </div>
                  {audienceData?.creator_comparison && audienceData.creator_comparison.length > 0 ? (
                    <ResponsiveContainer width="100%" height={260}>
                      <BarChart data={audienceData.creator_comparison}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e9edf5" />
                        <XAxis dataKey="name" />
                        <YAxis />
                        <Tooltip />
                        <Legend />
                        <Bar dataKey="audience" name="Reach / Followers" fill="#6253df" radius={[5, 5, 0, 0]} />
                        <Bar dataKey="views" name="Channel Views" fill="#19b89a" radius={[5, 5, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="marketing-empty-state" style={{ padding: "35px 20px" }}>
                      <div className="marketing-empty-icon">📊</div>
                      <p>No creators available for audience comparison.</p>
</div>
                  )}
                </article>
              </div>
              </>
            )}
          </section>
        )}

        {/* ---------------------------------------------------------------------
            TAB 6: CONTENT CALENDAR
        ---------------------------------------------------------------------- */}
        {activeTab === "ContentCalendar" && (
          <section className="marketing-card marketing-table-card">
            <div className="marketing-card-heading">
              <div>
                <h3>Content Calendar</h3>
                <p>Plan, schedule, and track your marketing content across platforms.</p>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                <button
                  type="button"
                  className="marketing-btn-secondary"
                  onClick={goToPreviousMonth}
                  disabled={calendarLoading}
                >
                  <ChevronLeft size={14} />
                </button>
                <span
                  style={{
                    fontWeight: 700,
                    fontSize: "16px",
                    color: "#1e2340",
                    minWidth: "150px",
                    textAlign: "center",
                  }}
                >
                  {monthNames[calendarDate.getMonth()]} {calendarDate.getFullYear()}
                </span>
                <button
                  type="button"
                  className="marketing-btn-secondary"
                  onClick={goToNextMonth}
                  disabled={calendarLoading}
                >
                  <ChevronRight size={14} />
                </button>
                <button
                  type="button"
                  className="marketing-btn-primary"
                  onClick={() => {
                    setEditingContentPlan(null);
                    setContentPlanForm({
                      title: "",
                      description: "",
                      platform: "YouTube",
                      status: "Planned",
                      publish_date: new Date().toISOString().slice(0, 10),
                      publish_time: "",
                      content_url: "",
                      campaign_id: "",
                      creator_id: "",
                    });
                    setContentPlanModalOpen(true);
                  }}
                >
                  <Plus size={16} /> Add Content Plan
                </button>
              </div>
            </div>

            {calendarLoading && (
              <div style={{ padding: "40px", textAlign: "center", color: "#85899d" }}>
                <span style={{ fontSize: "14px" }}>Loading calendar content...</span>
              </div>
            )}

            {calendarError && (
              <div style={{ padding: "20px", textAlign: "center", color: "#e84855" }}>
                <span style={{ fontSize: "13px" }}>{calendarError}</span>
              </div>
            )}

            {!calendarLoading && !calendarError && (
              <>
                {/* Weekday Headers */}
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(7, 1fr)",
                    gap: "1px",
                    background: "#e9edf5",
                    borderRadius: "8px",
                    overflow: "hidden",
                    marginBottom: "8px",
                  }}
                >
                  {dayNames.map((day) => (
                    <div
                      key={day}
                      style={{
                        padding: "8px",
                        textAlign: "center",
                        fontSize: "11px",
                        fontWeight: 700,
                        color: "#85899d",
                        background: "#fff",
                      }}
                    >
                      {day}
                    </div>
                  ))}
                </div>

                {/* Calendar Grid */}
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(7, 1fr)",
                    gap: "1px",
                    background: "#e9edf5",
                    borderRadius: "8px",
                    overflow: "hidden",
                  }}
                >
                  {/* Previous month padding days */}
                  {Array.from(
                    { length: getFirstDayOfMonth(calendarDate.getFullYear(), calendarDate.getMonth()) },
                    (_, i) => (
                      <div key={`pad-${i}`} style={{ height: "100px" }} />
                    )
                  )}
                  {/* Current month days */}
                  {Array.from(
                    { length: getDaysInMonth(calendarDate.getFullYear(), calendarDate.getMonth()) },
                    (_, i) => {
                      const day = i + 1;
                      const date = new Date(
                        calendarDate.getFullYear(),
                        calendarDate.getMonth(),
                        day
                      );
                      const dateStr = date.toISOString().slice(0, 10);
                      const today = new Date();
                      const isToday =
                        today.getFullYear() === date.getFullYear() &&
                        today.getMonth() === date.getMonth() &&
                        today.getDate() === day;
                      const plans = getContentPlansForDate(dateStr);

                      return (
                        <div
                          key={`day-${dateStr}`}
                          style={{
                            height: "110px",
                            padding: "6px",
                            background: isToday ? "#f0f4ff" : "#fff",
                            border: isToday ? "2px solid #6253df" : "none",
                            borderRadius: "6px",
                            overflow: "hidden",
                            display: "flex",
                            flexDirection: "column",
                            gap: "4px",
                            position: "relative",
                            cursor: "pointer",
                          }}
                          onClick={() => {
                            setEditingContentPlan(null);
                            setContentPlanForm({
                              title: "",
                              description: "",
                              platform: "YouTube",
                              status: "Planned",
                              publish_date: dateStr,
                              publish_time: "10:00",
                              content_url: "",
                              campaign_id: "",
                              creator_id: "",
                            });
                            setContentPlanModalOpen(true);
                          }}
                        >
                          <div style={{ fontSize: "12px", fontWeight: 700, color: "#1e2340" }}>
                            {day}
                          </div>
                          {isToday && (
                            <span
                              style={{
                                position: "absolute",
                                top: "4px",
                                right: "4px",
                                fontSize: "10px",
                                background: "#6253df",
                                color: "#fff",
                                padding: "1px 4px",
                                borderRadius: "4px",
                              }}
                            >
                              Today
                            </span>
                          )}
                          {plans.length > 0 ? (
                            <div style={{ flex: 1, overflow: "hidden", display: "flex", flexDirection: "column", gap: "2px" }}>
                              {plans.slice(0, 3).map((p) => (
                                <div
                                  key={p.id}
                                  style={{
                                    fontSize: "10px",
                                    padding: "2px 4px",
                                    borderRadius: "3px",
                                    background: "#f3f4f6",
                                    color: "#374151",
                                    overflow: "hidden",
                                    whiteSpace: "nowrap",
                                    textOverflow: "ellipsis",
                                    borderLeft: `3px solid ${
                                      p.status === "Published"
                                        ? "#19b89a"
                                        : p.status === "Approved"
                                        ? "#6253df"
                                        : p.status === "Pending Approval"
                                        ? "#f4b544"
                                        : "#9ca3af"
                                    }`,
                                  }}
                                >
                                  {p.title}
                                </div>
                              ))}
                              {plans.length > 3 && (
                                <div style={{ fontSize: "9px", color: "#85899d", padding: "1px 4px" }}>
                                  +{plans.length - 3} more
                                </div>
                              )}
                            </div>
                          ) : (
                            <div style={{ flex: 1, fontSize: "10px", color: "#d1d5db", textAlign: "center", marginTop: "4px" }}>
                              No content
                            </div>
                          )}
                        </div>
                      );
                    }
                  )}
                </div>

                {/* Calendar Legend */}
                <div style={{ display: "flex", gap: "16px", marginTop: "12px", padding: "0 6px" }}>
                  <span style={{ fontSize: "11px", color: "#85899d", display: "flex", alignItems: "center", gap: "4px" }}>
                    <span style={{ width: "8px", height: "8px", background: "#19b89a", borderRadius: "2px" }} />
                    Published
                  </span>
                  <span style={{ fontSize: "11px", color: "#85899d", display: "flex", alignItems: "center", gap: "4px" }}>
                    <span style={{ width: "8px", height: "8px", background: "#6253df", borderRadius: "2px" }} />
                    Approved
                  </span>
                  <span style={{ fontSize: "11px", color: "#85899d", display: "flex", alignItems: "center", gap: "4px" }}>
                    <span style={{ width: "8px", height: "8px", background: "#f4b544", borderRadius: "2px" }} />
                    Pending
                  </span>
                  <span style={{ fontSize: "11px", color: "#85899d", display: "flex", alignItems: "center", gap: "4px" }}>
                    <span style={{ width: "8px", height: "8px", background: "#9ca3af", borderRadius: "2px" }} />
                    Planned
                  </span>
                </div>
              </>
            )}
          </section>
        )}

        {/* ---------------------------------------------------------------------
            TAB: LEADS & CONVERSIONS
        ---------------------------------------------------------------------- */}
        {activeTab === "Leads" && (
          <section className="marketing-card marketing-table-card">
            <div className="marketing-card-heading">
              <div>
                <h3>Leads & Conversions</h3>
                <p>Track leads generated by campaigns and move them through the funnel.</p>
              </div>
              <button
                type="button"
                className="marketing-btn-primary"
                onClick={() => {
                  setLeadForm({
                    campaign_id: leadCampaignFilter || "",
                    lead_name: "",
                    lead_email: "",
                    source: "organic",
                    status: "new",
                  });
                  setLeadModalOpen(true);
                }}
              >
                <Plus size={16} /> Add Lead
              </button>
            </div>

            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "12px",
                alignItems: "center",
                marginBottom: "20px",
                padding: "0 22px",
              }}
            >
              <div className="marketing-tab-pills">
                {["All", "new", "contacted", "qualified", "converted", "lost"].map((st) => (
                  <button
                    key={st}
                    type="button"
                    className={`marketing-tab-pill ${leadStatusFilter === st ? "active" : ""}`}
                    onClick={() => setLeadStatusFilter(st)}
                  >
                    {st === "All" ? "All" : st.charAt(0).toUpperCase() + st.slice(1)}
                  </button>
                ))}
              </div>
              <select
                className="marketing-select"
                style={{ width: "auto" }}
                value={leadCampaignFilter}
                onChange={(e) => setLeadCampaignFilter(e.target.value)}
              >
                <option value="">All Campaigns</option>
                {campaigns.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="marketing-table-wrap">
              <table className="marketing-table">
                <thead>
                  <tr>
                    <th>Lead</th>
                    <th>Campaign</th>
                    <th>Source</th>
                    <th>Status</th>
                    <th>Created</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {leads.map((l) => (
                    <tr key={l.id}>
                      <td>
                        <strong>{l.lead_name || "Unnamed lead"}</strong>
                        <div style={{ fontSize: "11px", color: "#85899d" }}>{l.lead_email || "—"}</div>
                      </td>
                      <td>{l.campaign_name || "—"}</td>
                      <td>
                        <span className="marketing-chip">{l.source || "—"}</span>
                      </td>
                      <td>
                        <select
                          className="marketing-select"
                          style={{ width: "auto" }}
                          value={(l.status || "new").toLowerCase()}
                          onChange={(e) => handleUpdateLeadStatus(l.id, e.target.value)}
                        >
                          <option value="new">New</option>
                          <option value="contacted">Contacted</option>
                          <option value="qualified">Qualified</option>
                          <option value="converted">Converted</option>
                          <option value="lost">Lost</option>
                        </select>
                      </td>
                      <td>{l.created_at ? String(l.created_at).slice(0, 10) : "—"}</td>
                      <td>
                        <button
                          type="button"
                          className="marketing-modal-close"
                          title="Delete Lead"
                          style={{ color: "#e84855" }}
                          onClick={() => handleDeleteLead(l.id)}
                        >
                          <Trash2 size={13} />
                        </button>
                      </td>
                    </tr>
                  ))}
                  {leads.length === 0 && (
                    <tr>
                      <td colSpan="6" style={{ textAlign: "center", padding: "30px" }}>
                        No leads found. Click "+ Add Lead" to record one.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* ---------------------------------------------------------------------
            TAB 7: MARKETING STRATEGY & PLANNING
        ---------------------------------------------------------------------- */}
        {activeTab === "Strategy" && (
          <section className="marketing-card marketing-table-card">
            <div className="marketing-card-heading">
              <div>
                <h3>Marketing Strategy & Planning</h3>
                <p>Define quarterly roadmaps, budget allocation, channel strategies, and timeline deliverables.</p>
              </div>
              <button
                type="button"
                className="marketing-btn-primary"
                onClick={openCreateStrategyModal}
              >
                <Plus size={16} /> New Strategy Plan
              </button>
            </div>

            {/* Filter Bar */}
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "12px",
                alignItems: "center",
                marginBottom: "20px",
                padding: "0 22px",
              }}
            >
              <div className="marketing-tab-pills">
                {["All", "In Planning", "In Execution", "Under Review", "Completed", "Archived"].map(
                  (st) => (
                    <button
                      key={st}
                      type="button"
                      className={`marketing-tab-pill ${strategyStatusFilter === st ? "active" : ""}`}
                      onClick={() => setStrategyStatusFilter(st)}
                    >
                      {st.replace("_", " ")}
                    </button>
                  )
                )}
              </div>
            </div>

            {/* Strategy List Table */}
            <div className="marketing-table-wrap">
              <table className="marketing-table">
                <thead>
                  <tr>
                    <th>Strategy Title & Objective</th>
                    <th>Target Audience & Channels</th>
                    <th>Planned Budget</th>
                    <th>Timeline</th>
                    <th>Assigned Lead</th>
                    <th>Progress</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredStrategies.map((s) => (
                    <tr key={s.id}>
                      <td>
                        <strong>{s.title}</strong>
                        {s.objective && (
                          <div style={{ fontSize: "11px", color: "#85899d", marginTop: "3px" }}>
                            {s.objective}
                          </div>
                        )}
                        {s.content_strategy && (
                          <div style={{ fontSize: "11px", color: "#6253df", marginTop: "3px" }}>
                            💡 {s.content_strategy}
                          </div>
                        )}
                      </td>
                      <td>
                        <div style={{ fontWeight: 600 }}>{s.target_audience || "General Audience"}</div>
                        <div style={{ fontSize: "11px", color: "#85899d" }}>{s.platforms}</div>
                      </td>
                      <td>
                        <strong>₹{(s.planned_budget || 0).toLocaleString("en-IN")}</strong>
                      </td>
                      <td>
                        <div style={{ fontSize: "11px" }}>
                          {s.start_date || "—"} to {s.end_date || "—"}
                        </div>
                      </td>
                      <td>{s.assigned_to || "Team"}</td>
                      <td style={{ minWidth: "120px" }}>
                        <div className="marketing-progress-bar">
                          <div
                            className="marketing-progress-fill"
                            style={{ width: `${s.progress_percentage || 0}%` }}
                          />
                        </div>
                        <span style={{ fontSize: "11px", color: "#85899d" }}>
                          {s.progress_percentage || 0}%
                        </span>
                      </td>
                      <td>
                        <span className={`marketing-badge ${s.status.toLowerCase()}`}>
                          {s.status.replace("_", " ")}
                        </span>
                      </td>
                      <td>
                        <div style={{ display: "flex", gap: "6px" }}>
                          <button
                            type="button"
                            className="marketing-modal-close"
                            title="Edit Strategy"
                            onClick={() => openEditStrategyModal(s)}
                          >
                            <Edit2 size={13} />
                          </button>
                          <button
                            type="button"
                            className="marketing-modal-close"
                            title="Delete Strategy"
                            style={{ color: "#e84855" }}
                            onClick={() => setDeleteStrategyConfirm(s)}
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {filteredStrategies.length === 0 && (
                    <tr>
                      <td colSpan="8" style={{ textAlign: "center", padding: "30px" }}>
                        No strategy plans found. Click "+ New Strategy Plan" to formulate your next roadmap.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* ---------------------------------------------------------------------
            TAB 7: INFLUENCER COLLABORATION TRACKING
        ---------------------------------------------------------------------- */}
        {activeTab === "Collaborations" && (
          <section className="marketing-card marketing-table-card">
            <div className="marketing-card-heading">
              <div>
                <h3>Influencer Collaboration Tracking</h3>
                <p>Manage brand partnerships, creator deliverables, draft submissions, and content approvals.</p>
              </div>
              <button
                type="button"
                className="marketing-btn-primary"
                onClick={openCreateCollabModal}
              >
                <Plus size={16} /> New Collaboration
              </button>
            </div>

            {/* Filter Bar */}
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "12px",
                alignItems: "center",
                marginBottom: "20px",
                padding: "0 22px",
              }}
            >
              <div className="marketing-tab-pills">
                {["All", "Requested", "Negotiating", "Approved", "In Progress", "Completed", "Rejected"].map(
                  (st) => (
                    <button
                      key={st}
                      type="button"
                      className={`marketing-tab-pill ${collabStatusFilter === st ? "active" : ""}`}
                      onClick={() => setCollabStatusFilter(st)}
                    >
                      {st}
                    </button>
                  )
                )}
              </div>
            </div>

            {/* Collaborations Table */}
            <div className="marketing-table-wrap">
              <table className="marketing-table">
                <thead>
                  <tr>
                    <th>Creator & Brand</th>
                    <th>Campaign</th>
                    <th>Deliverables</th>
                    <th>Compensation</th>
                    <th>Deadline</th>
                    <th>Status</th>
                    <th>Submission & Review</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredCollaborations.map((collab) => (
                    <tr key={collab.id}>
                      <td>
                        <strong>{collab.creator_name || "Creator"}</strong>
                        <div style={{ fontSize: "11px", color: "#85899d" }}>
                          Brand: {collab.brand_name || "Self"}
                        </div>
                      </td>
                      <td>{collab.campaign_name || "General Partnership"}</td>
                      <td>
                        <div style={{ fontSize: "12px", maxWidth: "200px" }}>
                          {collab.deliverables || "Standard package"}
                        </div>
                      </td>
                      <td>
                        <strong>₹{(collab.agreed_compensation || 0).toLocaleString("en-IN")}</strong>
                      </td>
                      <td>
                        <div style={{ fontSize: "12px" }}>{collab.deadline || "—"}</div>
                      </td>
                      <td>
                        <span className={`marketing-badge ${collab.status.toLowerCase().replace(" ", "-")}`}>
                          {collab.status}
                        </span>
                      </td>
                      <td>
                        {collab.content_url ? (
                          <div>
                            <span
                              style={{
                                color: "#19b89a",
                                fontSize: "11px",
                                fontWeight: 600,
                                display: "inline-flex",
                                alignItems: "center",
                                gap: "3px",
                              }}
                            >
                              <CheckCircle size={11} /> Content Submitted
                            </span>
                            {collab.content_url && (
                              <div>
                                <a
                                  href={collab.content_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="marketing-text-link"
                                  style={{ fontSize: "11px", display: "inline-flex", alignItems: "center", gap: "2px" }}
                                >
                                  View Draft <ExternalLink size={10} />
                                </a>
                              </div>
                            )}
                            <button
                              type="button"
                              className="marketing-btn-primary marketing-btn-sm"
                              style={{ marginTop: "4px" }}
                              onClick={() => {
                                setReviewModal(collab);
                                setReviewForm({ decision: "Approved", feedback: "" });
                              }}
                            >
                              Review Draft
                            </button>
                          </div>
                        ) : (
                          <div>
                            <span style={{ color: "#85899d", fontSize: "11px" }}>Pending Draft</span>
                            <div>
                              <button
                                type="button"
                                className="marketing-btn-outline marketing-btn-sm"
                                style={{ marginTop: "4px" }}
                                onClick={() => {
                                  setSubmitDraftModal(collab);
                                  setDraftForm({ content_url: "" });
                                }}
                              >
                                Submit Draft
                              </button>
                            </div>
                          </div>
                        )}
                      </td>
                      <td>
                        <div style={{ display: "flex", gap: "6px" }}>
                          <button
                            type="button"
                            className="marketing-modal-close"
                            title="Edit Collaboration"
                            onClick={() => openEditCollabModal(collab)}
                          >
                            <Edit2 size={13} />
                          </button>
                          <button
                            type="button"
                            className="marketing-modal-close"
                            title="Delete Collaboration"
                            style={{ color: "#e84855" }}
                            onClick={() => setDeleteCollabConfirm(collab)}
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {filteredCollaborations.length === 0 && (
                    <tr>
                      <td colSpan="8" style={{ textAlign: "center", padding: "30px" }}>
                        No collaborations found. Click "+ New Collaboration" to initiate influencer partnerships.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* ---------------------------------------------------------------------
            TAB 8: REPORTS & EXPORT
        ---------------------------------------------------------------------- */}
        {activeTab === "Reports" && (
          <section className="marketing-card marketing-table-card">
            <div className="marketing-card-heading">
              <div>
                <h3>Marketing Reports & Analytics Export</h3>
                <p>Generate, filter, and export performance reports for campaigns, creators, and content.</p>
              </div>

              <div style={{ display: "flex", gap: "10px" }}>
                <button
                  type="button"
                  className="marketing-btn-outline"
                  onClick={handleExportCSV}
                  title="Export raw CSV data"
                >
                  <Download size={14} /> Export CSV
                </button>
                <button
                  type="button"
                  className="marketing-btn-primary"
                  onClick={handlePrintPDF}
                  title="Print or Save as PDF"
                >
                  <Printer size={14} /> Print / Save PDF
                </button>
              </div>
            </div>

            {/* Filter Controls */}
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "12px",
                alignItems: "center",
                marginBottom: "20px",
                padding: "0 22px",
              }}
            >
              <select
                className="marketing-select"
                style={{ width: "auto" }}
                value={reportType}
                onChange={(e) => setReportType(e.target.value)}
              >
                <option value="all">All Modules</option>
                <option value="campaigns">Campaigns Only</option>
                <option value="creators">Creators Only</option>
                <option value="content">Content Only</option>
              </select>

              <select
                className="marketing-select"
                style={{ width: "auto" }}
                value={reportCampaignId}
                onChange={(e) => setReportCampaignId(e.target.value)}
              >
                <option value="">All Campaigns</option>
                {campaigns.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>

              <select
                className="marketing-select"
                style={{ width: "auto" }}
                value={reportPlatform}
                onChange={(e) => setReportPlatform(e.target.value)}
              >
                <option value="">All Platforms</option>
                <option value="YouTube">YouTube</option>
                <option value="Instagram">Instagram</option>
                <option value="TikTok">TikTok</option>
              </select>

              <input
                type="date"
                className="marketing-input"
                style={{ width: "auto" }}
                value={reportStartDate}
                onChange={(e) => setReportStartDate(e.target.value)}
                placeholder="Start Date"
              />

              <input
                type="date"
                className="marketing-input"
                style={{ width: "auto" }}
                value={reportEndDate}
                onChange={(e) => setReportEndDate(e.target.value)}
                placeholder="End Date"
              />

              <button
                type="button"
                className="marketing-btn-primary marketing-btn-sm"
                onClick={fetchReports}
                disabled={reportLoading}
              >
                {reportLoading ? "Generating..." : "Generate Report"}
              </button>
            </div>

            {/* Report Summary Cards */}
            {reportsData && reportsData.summary_metrics && (
              <div
                className="marketing-stats"
                style={{
                  padding: "0 22px 20px",
                  gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
                }}
              >
                <article className="marketing-stat">
                  <span>Total Records</span>
                  <h2>{reportsData.total_records || 0}</h2>
                  <p>In generated report</p>
                </article>
                <article className="marketing-stat">
                  <span>Total Budget</span>
                  <h2>₹{(reportsData.summary_metrics.total_budget || 0).toLocaleString("en-IN")}</h2>
                  <p>Allocated campaign funds</p>
                </article>
                <article className="marketing-stat">
                  <span>Total Spent</span>
                  <h2>₹{(reportsData.summary_metrics.total_spent || 0).toLocaleString("en-IN")}</h2>
                  <p>Realized expenditures</p>
                </article>
                <article className="marketing-stat">
                  <span>Total Views</span>
                  <h2>{(reportsData.summary_metrics.total_views || 0).toLocaleString("en-IN")}</h2>
                  <p>Aggregated impressions</p>
                </article>
                <article className="marketing-stat">
                  <span>Avg Engagement</span>
                  <h2>{reportsData.summary_metrics.average_engagement_rate || 0}%</h2>
                  <p className="positive">Average performance</p>
                </article>
              </div>
            )}

            {/* Breakdown Table */}
            <div className="marketing-table-wrap">
              <table className="marketing-table">
                <thead>
                  <tr>
                    <th>Category</th>
                    <th>Name</th>
                    <th>Brand / Channel</th>
                    <th>Status</th>
                    <th>Budget</th>
                    <th>Spent</th>
                    <th>Views</th>
                    <th>Reach</th>
                    <th>Engagement</th>
                  </tr>
                </thead>
                <tbody>
                  {reportsData?.breakdown_items && reportsData.breakdown_items.length > 0 ? (
                    reportsData.breakdown_items.map((row, idx) => (
                      <tr key={idx}>
                        <td>
                          <span className="marketing-chip">{row.category}</span>
                        </td>
                        <td>
                          <strong>{row.name}</strong>
                        </td>
                        <td>{row.brand_or_channel || "—"}</td>
                        <td>
                          <span className={`marketing-badge ${(row.status || "").toLowerCase().replace(" ", "-")}`}>
                            {row.status || "—"}
                          </span>
                        </td>
                        <td>
                          {row.budget != null ? `₹${Number(row.budget).toLocaleString("en-IN")}` : "—"}
                        </td>
                        <td>
                          {row.spent != null ? `₹${Number(row.spent).toLocaleString("en-IN")}` : "—"}
                        </td>
                        <td>{Number(row.views || 0).toLocaleString("en-IN")}</td>
                        <td>{Number(row.reach || 0).toLocaleString("en-IN")}</td>
                        <td>
                          <span className="marketing-engagement">{row.engagement_rate ?? 0}%</span>
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan="9" style={{ textAlign: "center", padding: "30px" }}>
                        No records match the current report filters. Adjust parameters and click "Generate Report".
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* ---------------------------------------------------------------------
            TAB 9: NOTIFICATIONS
        ---------------------------------------------------------------------- */}
        {activeTab === "Notifications" && (
          <section className="marketing-card marketing-table-card">
            <div className="marketing-card-heading">
              <div>
                <h3>Notifications & System Alerts</h3>
                <p>Stay updated on creator shortlisting, content draft approvals, deadlines, and campaign events.</p>
              </div>

              {unreadNotificationsCount > 0 && (
                <button
                  type="button"
                  className="marketing-btn-outline"
                  onClick={handleMarkAllNotificationsRead}
                >
                  <Check size={14} /> Mark All as Read
                </button>
              )}
            </div>

            <div style={{ padding: "0 22px 24px" }}>
              {safeNotifications.length > 0 ? (
                <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
                  {safeNotifications.map((n) => (
                    <div
                      key={n.id}
                      className={`marketing-notification-item ${!n.is_read ? "unread" : ""}`}
                      style={{
                        padding: "16px 20px",
                        border: "1px solid #ebedf5",
                        borderRadius: "12px",
                        background: n.is_read ? "#ffffff" : "#fbfbfe",
                      }}
                    >
                      <div
                        style={{
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "space-between",
                          marginBottom: "6px",
                        }}
                      >
                        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                          <span className="marketing-chip">{(n.category || "general").toUpperCase()}</span>
                          <strong style={{ fontSize: "14px", color: "#1e2340" }}>{n.title}</strong>
                        </div>
                        <span style={{ fontSize: "11px", color: "#85899d" }}>
                          {new Date(n.created_at).toLocaleString()}
                        </span>
                      </div>

                      <p style={{ margin: "0 0 10px", fontSize: "13px", color: "#4f556b", lineHeight: 1.5 }}>
                        {n.message}
                      </p>

                      <div style={{ display: "flex", justifyContent: "flex-end" }}>
                        {!n.is_read && (
                          <button
                            type="button"
                            className="marketing-btn-outline marketing-btn-sm"
                            onClick={() => handleMarkNotificationRead(n.id)}
                          >
                            Mark as Read
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="marketing-empty-state">
                  <div className="marketing-empty-icon">🔔</div>
                  <p>You have no notifications right now.</p>
                  <span style={{ fontSize: "12px", color: "#85899d" }}>
                    Campaign updates, creator responses, and approval notices will arrive here.
                  </span>
                </div>
              )}
            </div>
          </section>
        )}

        {/* ---------------------------------------------------------------------
            TAB 10: MARKETING SETTINGS
        ---------------------------------------------------------------------- */}
        {activeTab === "Settings" && (
          <div style={{ display: "flex", flexDirection: "column", gap: "24px" }}>
            {/* Team Profile Settings */}
            <section className="marketing-card">
              <div className="marketing-card-heading">
                <div>
                  <h3>Marketing Team & Profile Information</h3>
                  <p>Update your marketing team identity, contact details, and organization profile.</p>
                </div>
              </div>

              <form onSubmit={handleSaveSettings}>
                <div className="marketing-form-row">
                  <div className="marketing-form-group">
                    <label>Marketing Team / Department Name</label>
                    <input
                      type="text"
                      className="marketing-input"
                      value={settingsForm.team_name}
                      onChange={(e) =>
                        setSettingsForm({ ...settingsForm, team_name: e.target.value })
                      }
                      placeholder="e.g. CreatorIQ Growth Marketing"
                    />
                  </div>

                  <div className="marketing-form-group">
                    <label>Company / Agency Name</label>
                    <input
                      type="text"
                      className="marketing-input"
                      value={settingsForm.company_name}
                      onChange={(e) =>
                        setSettingsForm({ ...settingsForm, company_name: e.target.value })
                      }
                      placeholder="e.g. Global Media Corp"
                    />
                  </div>
                </div>

                <div className="marketing-form-row">
                  <div className="marketing-form-group">
                    <label>Contact Email</label>
                    <input
                      type="email"
                      className="marketing-input"
                      value={settingsForm.contact_email}
                      onChange={(e) =>
                        setSettingsForm({ ...settingsForm, contact_email: e.target.value })
                      }
                      placeholder="marketing@example.com"
                    />
                  </div>

                  <div className="marketing-form-group">
                    <label>Contact Phone</label>
                    <input
                      type="text"
                      className="marketing-input"
                      value={settingsForm.contact_phone}
                      onChange={(e) =>
                        setSettingsForm({ ...settingsForm, contact_phone: e.target.value })
                      }
                      placeholder="+91 98765 43210"
                    />
                  </div>
                </div>

                <div className="marketing-form-group">
                  <label>Team Mission / Bio</label>
                  <textarea
                    className="marketing-textarea"
                    rows={3}
                    value={settingsForm.bio}
                    onChange={(e) => setSettingsForm({ ...settingsForm, bio: e.target.value })}
                    placeholder="Brief description of your brand guidelines and marketing objectives..."
                  />
                </div>

                {/* Preference Toggles */}
                <h4 style={{ margin: "24px 0 14px", color: "#1e2340", fontSize: "15px" }}>
                  Notification & Dashboard Preferences
                </h4>

                <div style={{ display: "flex", flexDirection: "column", gap: "12px", marginBottom: "20px" }}>
                  <label style={{ display: "flex", alignItems: "center", gap: "10px", fontSize: "13px", cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={settingsForm.email_alerts}
                      onChange={(e) =>
                        setSettingsForm({ ...settingsForm, email_alerts: e.target.checked })
                      }
                    />
                    <span>Receive email notifications for important alerts</span>
                  </label>

                  <label style={{ display: "flex", alignItems: "center", gap: "10px", fontSize: "13px", cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={settingsForm.campaign_deadline_alerts}
                      onChange={(e) =>
                        setSettingsForm({
                          ...settingsForm,
                          campaign_deadline_alerts: e.target.checked,
                        })
                      }
                    />
                    <span>Alert me 3 days before a campaign deadline expires</span>
                  </label>

                  <label style={{ display: "flex", alignItems: "center", gap: "10px", fontSize: "13px", cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={settingsForm.creator_submission_alerts}
                      onChange={(e) =>
                        setSettingsForm({
                          ...settingsForm,
                          creator_submission_alerts: e.target.checked,
                        })
                      }
                    />
                    <span>Alert me immediately when a creator submits draft content</span>
                  </label>
                </div>

                <button
                  type="submit"
                  className="marketing-btn-primary"
                  disabled={savingSettings}
                >
                  {savingSettings ? "Saving Settings..." : "Save Settings"}
                </button>
              </form>
            </section>

            {/* Change Password */}
            <section className="marketing-card">
              <div className="marketing-card-heading">
                <div>
                  <h3>Security & Password Management</h3>
                  <p>Change your account password securely using authentication safeguards.</p>
                </div>
              </div>

              <form onSubmit={handleChangePassword}>
                <div className="marketing-form-row">
                  <div className="marketing-form-group">
                    <label>Current Password</label>
                    <input
                      type="password"
                      className="marketing-input"
                      value={passwordForm.current_password}
                      onChange={(e) =>
                        setPasswordForm({ ...passwordForm, current_password: e.target.value })
                      }
                      placeholder="••••••••"
                      required
                    />
                  </div>

                  <div className="marketing-form-group">
                    <label>New Password (min 8 chars, letter + number)</label>
                    <input
                      type="password"
                      className="marketing-input"
                      value={passwordForm.new_password}
                      onChange={(e) =>
                        setPasswordForm({ ...passwordForm, new_password: e.target.value })
                      }
                      placeholder="••••••••"
                      required
                    />
                  </div>

                  <div className="marketing-form-group">
                    <label>Confirm New Password</label>
                    <input
                      type="password"
                      className="marketing-input"
                      value={passwordForm.confirm_password}
                      onChange={(e) =>
                        setPasswordForm({ ...passwordForm, confirm_password: e.target.value })
                      }
                      placeholder="••••••••"
                      required
                    />
                  </div>
                </div>

                <button
                  type="submit"
                  className="marketing-btn-primary"
                  disabled={savingPassword}
                >
                  {savingPassword ? "Updating Password..." : "Update Password"}
                </button>
              </form>
            </section>
          </div>
        )}
      </main>

      {/* =======================================================================
          MODALS
      ======================================================================== */}

      {/* 0. Add Lead Modal */}
      {leadModalOpen && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal" style={{ maxWidth: "520px" }}>
            <div className="marketing-modal-header">
              <h2>Add Lead</h2>
              <button type="button" className="marketing-modal-close" onClick={() => setLeadModalOpen(false)}>
                <X size={16} />
              </button>
            </div>
            <form onSubmit={handleCreateLead}>
              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Lead Name *</label>
                  <input
                    type="text"
                    className="marketing-input"
                    value={leadForm.lead_name}
                    onChange={(e) => setLeadForm({ ...leadForm, lead_name: e.target.value })}
                    required
                  />
                </div>
                <div className="marketing-form-group">
                  <label>Email</label>
                  <input
                    type="email"
                    className="marketing-input"
                    value={leadForm.lead_email}
                    onChange={(e) => setLeadForm({ ...leadForm, lead_email: e.target.value })}
                  />
                </div>
              </div>
              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Campaign</label>
                  <select
                    className="marketing-select"
                    value={leadForm.campaign_id}
                    onChange={(e) => setLeadForm({ ...leadForm, campaign_id: e.target.value })}
                  >
                    <option value="">-- None --</option>
                    {campaigns.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="marketing-form-group">
                  <label>Source</label>
                  <select
                    className="marketing-select"
                    value={leadForm.source}
                    onChange={(e) => setLeadForm({ ...leadForm, source: e.target.value })}
                  >
                    <option value="organic">Organic</option>
                    <option value="creator">Creator referral</option>
                    <option value="paid">Paid</option>
                    <option value="email">Email</option>
                  </select>
                </div>
              </div>
              <div className="marketing-modal-footer">
                <button type="button" className="marketing-btn-secondary" onClick={() => setLeadModalOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="marketing-btn-primary">
                  Create Lead
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 1. Create / Edit Campaign Modal */}
      {campaignModalOpen && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal marketing-modal-xl">
            <div className="marketing-modal-header">
              <h2>{editingCampaign ? "Edit Campaign" : "Create New Marketing Campaign"}</h2>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setCampaignModalOpen(false)}
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={handleSaveCampaign}>
              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Campaign Name *</label>
                  <input
                    type="text"
                    className="marketing-input"
                    value={campaignForm.name}
                    onChange={(e) => setCampaignForm({ ...campaignForm, name: e.target.value })}
                    placeholder="e.g. Summer Brand Awareness 2026"
                    required
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Brand / Client Name</label>
                  <input
                    type="text"
                    className="marketing-input"
                    value={campaignForm.brand_name}
                    onChange={(e) =>
                      setCampaignForm({ ...campaignForm, brand_name: e.target.value })
                    }
                    placeholder="e.g. Apex Consumer Tech"
                  />
                </div>
              </div>

              <div className="marketing-form-group">
                <label>Description & Objectives</label>
                <textarea
                  className="marketing-textarea"
                  rows={4}
                  value={campaignForm.description}
                  onChange={(e) =>
                    setCampaignForm({ ...campaignForm, description: e.target.value })
                  }
                  placeholder="Outline key campaign objectives and deliverable expectations..."
                />
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Primary Platform</label>
                  <select
                    className="marketing-select"
                    value={campaignForm.platform}
                    onChange={(e) => setCampaignForm({ ...campaignForm, platform: e.target.value })}
                  >
                    <option value="All Platforms">All Platforms</option>
                    <option value="YouTube">YouTube</option>
                    <option value="Instagram">Instagram</option>
                    <option value="TikTok">TikTok</option>
                    <option value="Facebook">Facebook</option>
                  </select>
                </div>

                <div className="marketing-form-group">
                  <label>Status</label>
                  <select
                    className="marketing-select"
                    value={campaignForm.status}
                    onChange={(e) => setCampaignForm({ ...campaignForm, status: e.target.value })}
                  >
                    <option value="Draft">Draft</option>
                    <option value="Active">Active</option>
                    <option value="Paused">Paused</option>
                    <option value="Completed">Completed</option>
                  </select>
                </div>
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Target Audience</label>
                  <input
                    className="marketing-input"
                    type="text"
                    value={campaignForm.target_audience}
                    onChange={(e) => setCampaignForm({ ...campaignForm, target_audience: e.target.value })}
                    placeholder="e.g. Gen Z, urban professionals, parents"
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Target Reach</label>
                  <input
                    className="marketing-input"
                    type="number"
                    value={campaignForm.target_reach}
                    onChange={(e) => setCampaignForm({ ...campaignForm, target_reach: e.target.value })}
                    placeholder="e.g. 500000"
                  />
                </div>
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Campaign Budget (₹)</label>
                  <input
                    type="number"
                    className="marketing-input"
                    value={campaignForm.budget}
                    onChange={(e) => setCampaignForm({ ...campaignForm, budget: e.target.value })}
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Spent So Far (₹)</label>
                  <input
                    type="number"
                    className="marketing-input"
                    value={campaignForm.spent}
                    onChange={(e) => setCampaignForm({ ...campaignForm, spent: e.target.value })}
                  />
                </div>
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Start Date</label>
                  <input
                    type="date"
                    className="marketing-input"
                    value={campaignForm.start_date}
                    onChange={(e) =>
                      setCampaignForm({ ...campaignForm, start_date: e.target.value })
                    }
                  />
                </div>

                <div className="marketing-form-group">
                  <label>End Date</label>
                  <input
                    type="date"
                    className="marketing-input"
                    value={campaignForm.end_date}
                    onChange={(e) => setCampaignForm({ ...campaignForm, end_date: e.target.value })}
                  />
                </div>
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Target Views</label>
                  <input
                    type="number"
                    className="marketing-input"
                    value={campaignForm.target_views}
                    onChange={(e) =>
                      setCampaignForm({ ...campaignForm, target_views: e.target.value })
                    }
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Target Engagement Rate (%)</label>
                  <input
                    type="number"
                    step="0.1"
                    className="marketing-input"
                    value={campaignForm.target_engagement_rate}
                    onChange={(e) =>
                      setCampaignForm({
                        ...campaignForm,
                        target_engagement_rate: e.target.value,
                      })
                    }
                  />
                </div>
              </div>

              {/* Creator Assignments Checkboxes */}
              <div className="marketing-form-group">
                <label>Assign Creators to Campaign ({campaignForm.creator_ids.length} selected)</label>
                <div
                  style={{
                    maxHeight: "150px",
                    overflowY: "auto",
                    border: "1px solid #ebedf5",
                    borderRadius: "9px",
                    padding: "10px",
                    display: "flex",
                    flexDirection: "column",
                    gap: "8px",
                  }}
                >
                  {creators.map((c) => (
                    <label
                      key={c.id}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "10px",
                        fontSize: "13px",
                        cursor: "pointer",
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={campaignForm.creator_ids.includes(c.id)}
                        onChange={() => toggleCampaignCreatorSelection(c.id)}
                      />
                      <span>
                        <strong>{c.name}</strong>
                        {c.channel_title ? ` (${c.channel_title})` : ""} —{" "}
                        <span style={{ color: "#85899d" }}>
                          {c.subscriber_count?.toLocaleString("en-IN") || "—"} reach
                        </span>
                      </span>
                    </label>
                  ))}
                  {creators.length === 0 && (
                    <div style={{ color: "#85899d", fontSize: "12px" }}>
                      No registered creators available.
                    </div>
                  )}
                </div>
              </div>

              <div className="marketing-modal-footer">
                <button
                  type="button"
                  className="marketing-btn-secondary"
                  onClick={() => setCampaignModalOpen(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="marketing-btn-primary">
                  {editingCampaign ? "Save Changes" : "Create Campaign"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 2. View Campaign Detail Modal */}
      {viewingCampaign && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal marketing-modal-lg">
            <div className="marketing-modal-header">
              <div>
                <h2>{viewingCampaign.name}</h2>
                <span className="marketing-chip" style={{ marginTop: "4px" }}>
                  {viewingCampaign.platform || "All Platforms"}
                </span>
              </div>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setViewingCampaign(null)}
              >
                <X size={16} />
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              {viewingCampaign.description && (
                <p style={{ margin: 0, color: "#4f556b", fontSize: "14px", lineHeight: 1.6 }}>
                  {viewingCampaign.description}
                </p>
              )}

              <div className="marketing-stats" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
                <article className="marketing-stat">
                  <span>Status</span>
                  <h2 style={{ fontSize: "18px" }}>
                    <span className={`marketing-badge ${(viewingCampaign.status || "draft").toLowerCase()}`}>
                      {viewingCampaign.status || "Draft"}
                    </span>
                  </h2>
                </article>
                <article className="marketing-stat">
                  <span>Budget vs Spent</span>
                  <h2 style={{ fontSize: "18px" }}>
                    ₹{Number(viewingCampaign.budget || 0).toLocaleString("en-IN")}
                  </h2>
                  <p>Spent: ₹{Number(viewingCampaign.spent || 0).toLocaleString("en-IN")}</p>
                </article>
                <article className="marketing-stat">
                  <span>Views Progress</span>
                  <h2 style={{ fontSize: "18px" }}>
                    {Number(viewingCampaign.actual_views || 0).toLocaleString("en-IN")}
                  </h2>
                  <p>Target: {Number(viewingCampaign.target_views || 0).toLocaleString("en-IN")}</p>
                </article>
              </div>

              <div>
                <h4>Assigned Creators ({viewingCampaign.assigned_creators?.length || 0})</h4>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "10px", marginTop: "8px" }}>
                  {viewingCampaign.assigned_creators && viewingCampaign.assigned_creators.length > 0 ? (
                    viewingCampaign.assigned_creators.map((c) => (
                      <div
                        key={c.id}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: "8px",
                          padding: "8px 12px",
                          background: "#f8f9fd",
                          borderRadius: "10px",
                          border: "1px solid #ebedf5",
                        }}
                      >
                        <div className="marketing-avatar small" style={{ width: "28px", height: "28px" }}>
                          {c.name.charAt(0).toUpperCase()}
                        </div>
                        <div>
                          <strong style={{ fontSize: "13px" }}>{c.name}</strong>
                          <div style={{ fontSize: "11px", color: "#85899d" }}>
                            {c.views?.toLocaleString("en-IN") || "0"} views
                          </div>
                        </div>
                      </div>
                    ))
                  ) : (
                    <div style={{ color: "#85899d", fontSize: "13px" }}>
                      No creators assigned yet.
                    </div>
                  )}
                </div>
              </div>
            </div>

            <div className="marketing-modal-footer">
              <button
                type="button"
                className="marketing-btn-secondary"
                onClick={() => setViewingCampaign(null)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 3. Delete Campaign Confirmation Modal */}
      {deleteCampaignConfirm && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal" style={{ maxWidth: "440px" }}>
            <div className="marketing-modal-header">
              <h2>Confirm Deletion</h2>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setDeleteCampaignConfirm(null)}
              >
                <X size={16} />
              </button>
            </div>
            <p style={{ color: "#4f556b", fontSize: "14px" }}>
              Are you sure you want to delete campaign{" "}
              <strong>"{deleteCampaignConfirm.name}"</strong>? This will permanently remove its tracking records.
            </p>
            <div className="marketing-modal-footer">
              <button
                type="button"
                className="marketing-btn-secondary"
                onClick={() => setDeleteCampaignConfirm(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="marketing-btn-danger"
                onClick={handleDeleteCampaign}
              >
                Delete Campaign
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 4. Creator Profile Detail Modal (Real YouTube Analytics) */}
      {selectedCreatorProfile && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal marketing-modal-lg">
            <div className="marketing-modal-header">
              <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                <div className="marketing-avatar">
                  {selectedCreatorProfile.name.charAt(0).toUpperCase()}
                </div>
                <div>
                  <h2>{selectedCreatorProfile.name}</h2>
                  <span style={{ fontSize: "12px", color: "#85899d" }}>
                    {selectedCreatorProfile.channel_title || "Connected Creator"}
                  </span>
                </div>
              </div>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setSelectedCreatorProfile(null)}
              >
                <X size={16} />
              </button>
            </div>

            {/* Profile Overview Stats */}
            <div className="marketing-stats" style={{ gridTemplateColumns: "repeat(4, 1fr)", marginBottom: "20px" }}>
              <article className="marketing-stat">
                <span>Subscribers</span>
                <h2>{selectedCreatorProfile.subscriber_count?.toLocaleString("en-IN")}</h2>
              </article>
              <article className="marketing-stat">
                <span>Total Videos</span>
                <h2>{selectedCreatorProfile.video_count?.toLocaleString("en-IN")}</h2>
              </article>
              <article className="marketing-stat">
                <span>Total Views</span>
                <h2>{selectedCreatorProfile.view_count?.toLocaleString("en-IN")}</h2>
              </article>
              <article className="marketing-stat">
                <span>Engagement Rate</span>
                <h2>{selectedCreatorProfile.average_engagement_rate?.toFixed(1) || 0}%</h2>
              </article>
            </div>

            {/* Recent Uploaded Videos */}
            <div>
              <h4 style={{ margin: "0 0 12px", color: "#1e2340", fontSize: "15px" }}>
                Recent Published Videos ({selectedCreatorProfile.recent_videos?.length || 0})
              </h4>

              <div
                style={{
                  display: "flex",
                  flexDirection: "column",
                  gap: "10px",
                  maxHeight: "320px",
                  overflowY: "auto",
                }}
              >
                {selectedCreatorProfile.recent_videos && selectedCreatorProfile.recent_videos.length > 0 ? (
                  selectedCreatorProfile.recent_videos.map((vid) => (
                    <div
                      key={vid.id}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "12px",
                        padding: "10px",
                        background: "#f8f9fd",
                        borderRadius: "10px",
                        border: "1px solid #ebedf5",
                      }}
                    >
                      <img
                        src={
                          vid.thumbnail_url ||
                          "https://images.unsplash.com/photo-1611162617213-7d7a39e9b1d7?w=500&auto=format&fit=crop&q=60"
                        }
                        alt={vid.title}
                        style={{ width: "90px", height: "55px", objectFit: "cover", borderRadius: "6px" }}
                      />
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <strong
                          style={{
                            fontSize: "13px",
                            color: "#1e2340",
                            display: "block",
                            whiteSpace: "nowrap",
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                          }}
                        >
                          {vid.title}
                        </strong>
                        <div style={{ display: "flex", gap: "12px", fontSize: "11px", color: "#85899d", marginTop: "4px" }}>
                          <span>👁 {Number(vid.views || 0).toLocaleString("en-IN")}</span>
                          <span>♥ {Number(vid.likes || 0).toLocaleString("en-IN")}</span>
                          <span>💬 {Number(vid.comments || 0).toLocaleString("en-IN")}</span>
                          <span style={{ color: "#19b89a", fontWeight: 600 }}>{vid.engagement_rate}% ER</span>
                        </div>
                      </div>
                      {vid.video_url && (
                        <a
                          href={vid.video_url}
                          target="_blank"
                          rel="noreferrer"
                          className="marketing-btn-outline marketing-btn-sm"
                          style={{ textDecoration: "none" }}
                        >
                          <ExternalLink size={12} /> Watch
                        </a>
                      )}
                    </div>
                  ))
                ) : (
                  <div style={{ color: "#85899d", fontSize: "13px", padding: "16px", textAlign: "center" }}>
                    No recent uploaded videos recorded for this creator.
                  </div>
                )}
              </div>
            </div>

            <div className="marketing-modal-footer">
              <button
                type="button"
                className="marketing-btn-secondary"
                onClick={() => setSelectedCreatorProfile(null)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 5. Compare Creators Modal */}
      {compareModalOpen && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal marketing-modal-lg">
            <div className="marketing-modal-header">
              <h2>Creator Performance Comparison</h2>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setCompareModalOpen(false)}
              >
                <X size={16} />
              </button>
            </div>

            <div className="marketing-table-wrap">
              <table className="marketing-table">
                <thead>
                  <tr>
                    <th>Metric</th>
                    {selectedForCompare.map((id) => {
                      const c = creators.find((cr) => cr.id === id);
                      return (
                        <th key={id}>
                          <strong>{c?.name}</strong>
                          <div style={{ fontSize: "10px", color: "#85899d" }}>
                            {c?.channel_title || "Channel"}
                          </div>
                        </th>
                      );
                    })}
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td><strong>Platform</strong></td>
                    {selectedForCompare.map((id) => {
                      const c = creators.find((cr) => cr.id === id);
                      return <td key={id}>{c?.platforms?.join(", ") || "YouTube"}</td>;
                    })}
                  </tr>
                  <tr>
                    <td><strong>Subscribers / Reach</strong></td>
                    {selectedForCompare.map((id) => {
                      const c = creators.find((cr) => cr.id === id);
                      return <td key={id}><strong>{c?.subscriber_count?.toLocaleString("en-IN") || "—"}</strong></td>;
                    })}
                  </tr>
                  <tr>
                    <td><strong>Total Videos</strong></td>
                    {selectedForCompare.map((id) => {
                      const c = creators.find((cr) => cr.id === id);
                      return <td key={id}>{c?.video_count?.toLocaleString("en-IN") || "0"}</td>;
                    })}
                  </tr>
                  <tr>
                    <td><strong>Total Views</strong></td>
                    {selectedForCompare.map((id) => {
                      const c = creators.find((cr) => cr.id === id);
                      return <td key={id}>{c?.view_count?.toLocaleString("en-IN") || "0"}</td>;
                    })}
                  </tr>
                  <tr>
                    <td><strong>Engagement Rate</strong></td>
                    {selectedForCompare.map((id) => {
                      const c = creators.find((cr) => cr.id === id);
                      return (
                        <td key={id}>
                          <span className="marketing-engagement">—%</span>
                        </td>
                      );
                    })}
                  </tr>
                </tbody>
              </table>
            </div>

            <div className="marketing-modal-footer">
              <button
                type="button"
                className="marketing-btn-secondary"
                onClick={() => {
                  setSelectedForCompare([]);
                  setCompareModalOpen(false);
                }}
              >
                Clear Comparison
              </button>
              <button
                type="button"
                className="marketing-btn-primary"
                onClick={() => setCompareModalOpen(false)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 6. Assign Creator to Campaign Modal */}
      {assignCreatorModal && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal" style={{ maxWidth: "480px" }}>
            <div className="marketing-modal-header">
              <h2>Assign to Campaign</h2>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setAssignCreatorModal(null)}
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={handleAssignToCampaign}>
              <p style={{ color: "#4f556b", fontSize: "14px", marginBottom: "16px" }}>
                Assign <strong>{assignCreatorModal.name}</strong> to one of your active marketing campaigns:
              </p>

              <div className="marketing-form-group">
                <label>Select Campaign</label>
                <select
                  className="marketing-select"
                  value={assignToCampaignId}
                  onChange={(e) => setAssignToCampaignId(e.target.value)}
                  required
                >
                  <option value="">-- Choose Campaign --</option>
                  {campaigns.map((camp) => (
                    <option key={camp.id} value={camp.id}>
                      {camp.name} ({camp.status})
                    </option>
                  ))}
                </select>
              </div>

              <div className="marketing-modal-footer">
                <button
                  type="button"
                  className="marketing-btn-secondary"
                  onClick={() => setAssignCreatorModal(null)}
                >
                  Cancel
                </button>
                <button type="submit" className="marketing-btn-primary">
                  Confirm Assignment
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 7. Create / Edit Marketing Strategy Modal */}
      {strategyModalOpen && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal marketing-modal-lg">
            <div className="marketing-modal-header">
              <h2>{editingStrategy ? "Edit Marketing Strategy" : "New Marketing Strategy Plan"}</h2>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setStrategyModalOpen(false)}
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={handleSaveStrategy}>
              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Strategy Title *</label>
                  <input
                    type="text"
                    className="marketing-input"
                    value={strategyForm.title}
                    onChange={(e) => setStrategyForm({ ...strategyForm, title: e.target.value })}
                    placeholder="e.g. Q3 Influencer Product Launch"
                    required
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Target Audience</label>
                  <input
                    type="text"
                    className="marketing-input"
                    value={strategyForm.target_audience}
                    onChange={(e) =>
                      setStrategyForm({ ...strategyForm, target_audience: e.target.value })
                    }
                    placeholder="e.g. Gen-Z Tech Enthusiasts (18-28)"
                  />
                </div>
              </div>

              <div className="marketing-form-group">
                <label>Core Objective</label>
                <textarea
                  className="marketing-textarea"
                  rows={2}
                  value={strategyForm.objective}
                  onChange={(e) => setStrategyForm({ ...strategyForm, objective: e.target.value })}
                  placeholder="Drive app installations and generate 500K social impressions..."
                />
              </div>

              <div className="marketing-form-group">
                <label>Content Strategy & Messaging Guidelines</label>
                <textarea
                  className="marketing-textarea"
                  rows={2}
                  value={strategyForm.content_strategy}
                  onChange={(e) =>
                    setStrategyForm({ ...strategyForm, content_strategy: e.target.value })
                  }
                  placeholder="Focus on unboxing videos, hands-on tutorials, and creator promo codes..."
                />
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Platforms</label>
                  <input
                    type="text"
                    className="marketing-input"
                    value={strategyForm.platforms}
                    onChange={(e) => setStrategyForm({ ...strategyForm, platforms: e.target.value })}
                    placeholder="YouTube, Instagram, TikTok"
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Planned Budget (₹)</label>
                  <input
                    type="number"
                    className="marketing-input"
                    value={strategyForm.planned_budget}
                    onChange={(e) =>
                      setStrategyForm({ ...strategyForm, planned_budget: e.target.value })
                    }
                  />
                </div>
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Start Date</label>
                  <input
                    type="date"
                    className="marketing-input"
                    value={strategyForm.start_date}
                    onChange={(e) => setStrategyForm({ ...strategyForm, start_date: e.target.value })}
                  />
                </div>

                <div className="marketing-form-group">
                  <label>End Date</label>
                  <input
                    type="date"
                    className="marketing-input"
                    value={strategyForm.end_date}
                    onChange={(e) => setStrategyForm({ ...strategyForm, end_date: e.target.value })}
                  />
                </div>
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Assigned Lead / Team</label>
                  <input
                    type="text"
                    className="marketing-input"
                    value={strategyForm.assigned_to}
                    onChange={(e) =>
                      setStrategyForm({ ...strategyForm, assigned_to: e.target.value })
                    }
                    placeholder="e.g. Growth Marketing Lead"
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Progress Percentage (%)</label>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    className="marketing-input"
                    value={strategyForm.progress_percentage}
                    onChange={(e) =>
                      setStrategyForm({
                        ...strategyForm,
                        progress_percentage: e.target.value,
                      })
                    }
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Status</label>
                  <select
                    className="marketing-select"
                    value={strategyForm.status}
                    onChange={(e) => setStrategyForm({ ...strategyForm, status: e.target.value })}
                  >
                    <option value="In Planning">In Planning</option>
                    <option value="In Execution">In Execution</option>
                    <option value="Under Review">Under Review</option>
                    <option value="Completed">Completed</option>
                    <option value="Archived">Archived</option>
                  </select>
                </div>
              </div>

              <div className="marketing-modal-footer">
                <button
                  type="button"
                  className="marketing-btn-secondary"
                  onClick={() => setStrategyModalOpen(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="marketing-btn-primary">
                  {editingStrategy ? "Save Changes" : "Create Strategy"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 8. Delete Strategy Confirmation */}
      {deleteStrategyConfirm && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal" style={{ maxWidth: "440px" }}>
            <div className="marketing-modal-header">
              <h2>Delete Strategy Plan</h2>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setDeleteStrategyConfirm(null)}
              >
                <X size={16} />
              </button>
            </div>
            <p style={{ color: "#4f556b", fontSize: "14px" }}>
              Are you sure you want to delete strategy plan <strong>"{deleteStrategyConfirm.title}"</strong>?
            </p>
            <div className="marketing-modal-footer">
              <button
                type="button"
                className="marketing-btn-secondary"
                onClick={() => setDeleteStrategyConfirm(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="marketing-btn-danger"
                onClick={handleDeleteStrategy}
              >
                Delete Plan
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 9. Create / Edit Collaboration Modal */}
      {collabModalOpen && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal">
            <div className="marketing-modal-header">
              <h2>{editingCollab ? "Edit Collaboration" : "New Influencer Collaboration"}</h2>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setCollabModalOpen(false)}
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={handleSaveCollaboration}>
              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Creator *</label>
                  <select
                    className="marketing-select"
                    value={collabForm.creator_id}
                    onChange={(e) => setCollabForm({ ...collabForm, creator_id: e.target.value })}
                    required
                  >
                    <option value="">-- Select Creator --</option>
                    {creators.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.channel_title || "Creator"})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="marketing-form-group">
                  <label>Campaign (Optional)</label>
                  <select
                    className="marketing-select"
                    value={collabForm.campaign_id}
                    onChange={(e) => setCollabForm({ ...collabForm, campaign_id: e.target.value })}
                  >
                    <option value="">-- General Partnership --</option>
                    {campaigns.map((camp) => (
                      <option key={camp.id} value={camp.id}>
                        {camp.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Brand / Partner Name</label>
                  <input
                    type="text"
                    className="marketing-input"
                    value={collabForm.brand_name}
                    onChange={(e) => setCollabForm({ ...collabForm, brand_name: e.target.value })}
                    placeholder="e.g. Apex Tech"
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Agreed Compensation (₹)</label>
                  <input
                    type="number"
                    className="marketing-input"
                    value={collabForm.agreed_compensation}
                    onChange={(e) =>
                      setCollabForm({ ...collabForm, agreed_compensation: e.target.value })
                    }
                  />
                </div>
              </div>

              <div className="marketing-form-group">
                <label>Deliverables Description</label>
                <textarea
                  className="marketing-textarea"
                  rows={2}
                  value={collabForm.deliverables}
                  onChange={(e) => setCollabForm({ ...collabForm, deliverables: e.target.value })}
                  placeholder="e.g. 1 Dedicated YouTube Video, 2 Instagram Reels with product tag"
                />
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Deliverable Deadline</label>
                  <input
                    type="date"
                    className="marketing-input"
                    value={collabForm.deadline}
                    onChange={(e) => setCollabForm({ ...collabForm, deadline: e.target.value })}
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Collaboration Status</label>
                  <select
                    className="marketing-select"
                    value={collabForm.status}
                    onChange={(e) => setCollabForm({ ...collabForm, status: e.target.value })}
                  >
                    <option value="Requested">Requested</option>
                    <option value="Negotiating">Negotiating</option>
                    <option value="Approved">Approved</option>
                    <option value="In Progress">In Progress</option>
                    <option value="Completed">Completed</option>
                    <option value="Rejected">Rejected</option>
                  </select>
                </div>
              </div>

              <div className="marketing-modal-footer">
                <button
                  type="button"
                  className="marketing-btn-secondary"
                  onClick={() => setCollabModalOpen(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="marketing-btn-primary">
                  {editingCollab ? "Save Changes" : "Create Collaboration"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 10. Submit Draft Content Modal */}
      {submitDraftModal && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal" style={{ maxWidth: "520px" }}>
            <div className="marketing-modal-header">
              <h2>Submit Draft Content</h2>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setSubmitDraftModal(null)}
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={handleSubmitDraftContent}>
              <p style={{ color: "#4f556b", fontSize: "14px" }}>
                Submit content draft link for collaboration with{" "}
                <strong>{submitDraftModal.creator_name || "Creator"}</strong>:
              </p>

              <div className="marketing-form-group">
                <label>Draft / Video URL *</label>
                <input
                  type="url"
                  className="marketing-input"
                  value={draftForm.content_url}
                  onChange={(e) => setDraftForm({ ...draftForm, content_url: e.target.value })}
                  placeholder="https://youtu.be/example or https://drive.google.com/..."
                  required
                />
              </div>

              <div className="marketing-modal-footer">
                <button
                  type="button"
                  className="marketing-btn-secondary"
                  onClick={() => setSubmitDraftModal(null)}
                >
                  Cancel
                </button>
                <button type="submit" className="marketing-btn-primary">
                  Submit Draft
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 11. Review Content Modal (Approve / Reject) */}
      {reviewModal && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal" style={{ maxWidth: "520px" }}>
            <div className="marketing-modal-header">
              <h2>Review Creator Deliverable</h2>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setReviewModal(null)}
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={handleReviewContent}>
              <div style={{ marginBottom: "14px" }}>
                <span style={{ fontSize: "12px", color: "#85899d" }}>Submitted Link:</span>
                <div style={{ wordBreak: "break-all", fontSize: "13px", marginTop: "4px" }}>
                  <a
                    href={reviewModal.content_url}
                    target="_blank"
                    rel="noreferrer"
                    className="marketing-text-link"
                  >
                    {reviewModal.content_url} <ExternalLink size={12} />
                  </a>
                </div>
                {reviewModal.feedback && (
                  <div style={{ fontSize: "12px", color: "#6253df", marginTop: "6px" }}>
                    Creator note: {reviewModal.feedback}
                  </div>
                )}
              </div>

              <div className="marketing-form-group">
                <label>Review Decision</label>
                <select
                  className="marketing-select"
                  value={reviewForm.decision}
                  onChange={(e) => setReviewForm({ ...reviewForm, decision: e.target.value })}
                >
                  <option value="Approved">Approve Content</option>
                  <option value="Rejected">Request Revisions / Reject</option>
                </select>
              </div>

              <div className="marketing-form-group">
                <label>Review Notes / Feedback</label>
                <textarea
                  className="marketing-textarea"
                  rows={3}
                  value={reviewForm.feedback}
                  onChange={(e) => setReviewForm({ ...reviewForm, feedback: e.target.value })}
                  placeholder="Provide detailed feedback or reason for revision..."
                />
              </div>

              <div className="marketing-modal-footer">
                <button
                  type="button"
                  className="marketing-btn-secondary"
                  onClick={() => setReviewModal(null)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className={reviewForm.decision === "Approved" ? "marketing-btn-primary" : "marketing-btn-danger"}
                >
                  Confirm Decision
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* 12. Delete Collaboration Confirmation */}
      {deleteCollabConfirm && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal" style={{ maxWidth: "440px" }}>
            <div className="marketing-modal-header">
              <h2>Remove Collaboration</h2>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setDeleteCollabConfirm(null)}
              >
                <X size={16} />
              </button>
            </div>
            <p style={{ color: "#4f556b", fontSize: "14px" }}>
              Are you sure you want to remove collaboration with{" "}
              <strong>{deleteCollabConfirm.creator_name || "Creator"}</strong>?
            </p>
            <div className="marketing-modal-footer">
              <button
                type="button"
                className="marketing-btn-secondary"
                onClick={() => setDeleteCollabConfirm(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="marketing-btn-danger"
                onClick={handleDeleteCollab}
              >
                Remove
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 13. Create / Edit Content Plan Modal */}
      {contentPlanModalOpen && (
        <div className="marketing-modal-overlay">
          <div className="marketing-modal marketing-modal-xl">
            <div className="marketing-modal-header">
              <h2>
                {editingContentPlan ? "Edit Content Plan" : "Schedule New Content"}
              </h2>
              <button
                type="button"
                className="marketing-modal-close"
                onClick={() => setContentPlanModalOpen(false)}
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={handleSaveContentPlan}>
              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Content Title *</label>
                  <input
                    type="text"
                    className="marketing-input"
                    value={contentPlanForm.title}
                    onChange={(e) =>
                      setContentPlanForm({ ...contentPlanForm, title: e.target.value })
                    }
                    placeholder="e.g. Product Launch Video"
                    required
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Platform</label>
                  <select
                    className="marketing-select"
                    value={contentPlanForm.platform}
                    onChange={(e) =>
                      setContentPlanForm({ ...contentPlanForm, platform: e.target.value })
                    }
                  >
                    <option value="YouTube">YouTube</option>
                    <option value="Instagram">Instagram</option>
                    <option value="TikTok">TikTok</option>
                    <option value="Facebook">Facebook</option>
                  </select>
                </div>
              </div>

              <div className="marketing-form-group">
                <label>Description</label>
                <textarea
                  className="marketing-textarea"
                  rows={3}
                  value={contentPlanForm.description}
                  onChange={(e) =>
                    setContentPlanForm({
                      ...contentPlanForm,
                      description: e.target.value,
                    })
                  }
                  placeholder="Describe the content to be published..."
                />
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Publish Date *</label>
                  <input
                    type="date"
                    className="marketing-input"
                    value={contentPlanForm.publish_date}
                    onChange={(e) =>
                      setContentPlanForm({
                        ...contentPlanForm,
                        publish_date: e.target.value,
                      })
                    }
                    required
                  />
                </div>

                <div className="marketing-form-group">
                  <label>Publish Time</label>
                  <input
                    type="time"
                    className="marketing-input"
                    value={contentPlanForm.publish_time}
                    onChange={(e) =>
                      setContentPlanForm({
                        ...contentPlanForm,
                        publish_time: e.target.value,
                      })
                    }
                  />
                </div>
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Status</label>
                  <select
                    className="marketing-select"
                    value={contentPlanForm.status}
                    onChange={(e) =>
                      setContentPlanForm({ ...contentPlanForm, status: e.target.value })
                    }
                  >
                    <option value="Planned">Planned</option>
                    <option value="Pending Approval">Pending Approval</option>
                    <option value="Approved">Approved</option>
                    <option value="Published">Published</option>
                  </select>
                </div>

                <div className="marketing-form-group">
                  <label>Assign Creator</label>
                  <select
                    className="marketing-select"
                    value={contentPlanForm.creator_id}
                    onChange={(e) =>
                      setContentPlanForm({
                        ...contentPlanForm,
                        creator_id: e.target.value,
                      })
                    }
                  >
                    <option value="">Unassigned</option>
                    {creators.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.channel_title || "Channel"})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="marketing-form-row">
                <div className="marketing-form-group">
                  <label>Campaign</label>
                  <select
                    className="marketing-select"
                    value={contentPlanForm.campaign_id}
                    onChange={(e) =>
                      setContentPlanForm({
                        ...contentPlanForm,
                        campaign_id: e.target.value,
                      })
                    }
                  >
                    <option value="">No Campaign</option>
                    {campaigns.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="marketing-form-group">
                  <label>Content URL</label>
                  <input
                    type="text"
                    className="marketing-input"
                    value={contentPlanForm.content_url}
                    onChange={(e) =>
                      setContentPlanForm({ ...contentPlanForm, content_url: e.target.value })
                    }
                    placeholder="https://..."
                  />
                </div>
              </div>

              <div className="marketing-modal-footer">
                <button
                  type="button"
                  className="marketing-btn-secondary"
                  onClick={() => setContentPlanModalOpen(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="marketing-btn-primary">
                  {editingContentPlan ? "Save Changes" : "Schedule Content"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
