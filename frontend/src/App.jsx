

import { useEffect, useState, useCallback } from 'react'

import {

  ResponsiveContainer,

  LineChart,

  Line,

  XAxis,

  YAxis,

  CartesianGrid,

  Tooltip,

  PieChart,

  Pie,

  Cell,

} from 'recharts'

import './App.css'



const API_URL = 'http://127.0.0.1:8000'

function formatTextValue(val, fallback = '—') {
  if (val === null || val === undefined) return fallback
  if (typeof val === 'string' || typeof val === 'number') {
    const s = String(val).trim()
    return s.length > 0 ? s : fallback
  }
  if (typeof val === 'object') {
    if (Array.isArray(val)) {
      return val.length > 0 ? val.join(', ') : fallback
    }
    const keys = Object.keys(val)
    if (keys.length === 0) return fallback
    return keys.map((k) => `${k}: ${val[k]}`).join(', ')
  }
  return fallback
}




function getDashboardStats(data) {
  const stats = data?.stats ?? {}

  const demoStats = [
    {
      label: 'Total Followers',
      value: '125,400',
      icon: '👥',
    },
    {
      label: 'Total Views',
      value: '1,200,000',
      icon: '▶️',
    },
    {
      label: 'Engagement Rate',
      value: '7.8%',
      icon: '❤️',
    },
    {
      label: 'Recorded Revenue',
      value: '₹12,450',
      icon: '₹',
    },
  ]

  return demoStats.map((demo, index) => {
    const actualValues = [
      stats.total_followers,
      stats.total_views,
      stats.engagement_rate,
      stats.recorded_revenue,
    ]

    const actual = actualValues[index]

    return {
      ...demo,
      value:
        actual !== null &&
          actual !== undefined &&
          Number(actual) > 0
          ? index === 2
            ? `${Number(actual).toFixed(1)}%`
            : index === 3
              ? `₹${Number(actual).toLocaleString('en-IN')}`
              : Number(actual).toLocaleString('en-IN')
          : demo.value,
    }
  })
}

const platformLogos = {
  Instagram: 'https://cdn.simpleicons.org/instagram/E4405F',
  YouTube: 'https://cdn.simpleicons.org/youtube/FF0000',
  Facebook: 'https://cdn.simpleicons.org/facebook/1877F2',
  TikTok: 'https://cdn.simpleicons.org/tiktok/FFFFFF',
  LinkedIn: 'https://cdn.simpleicons.org/linkedin/0A66C2',
  X: 'https://cdn.simpleicons.org/x/FFFFFF',
  Twitch: 'https://cdn.simpleicons.org/twitch/9146FF',
  Pinterest: 'https://cdn.simpleicons.org/pinterest/BD081C',
  Snapchat: 'https://cdn.simpleicons.org/snapchat/FFFC00',
  Reddit: 'https://cdn.simpleicons.org/reddit/FF4500',
}

function App() {

  const [currentUser, setCurrentUser] = useState(() => {
    try {
      const saved = localStorage.getItem('creatoriq_auth')
      return saved ? JSON.parse(saved) : null
    } catch {
      return null
    }
  })

  const [page, setPage] = useState(() => {
    try {
      const saved = localStorage.getItem('creatoriq_auth')
      return saved ? 'dashboard' : 'login'
    } catch {
      return 'login'
    }
  })

  const [loading, setLoading] = useState(false)

  const [message, setMessage] = useState('')

  const [messageType, setMessageType] = useState('error')

  const [showLoginPassword, setShowLoginPassword] = useState(false)

  const [showSignupPassword, setShowSignupPassword] = useState(false)
  const [rememberMe, setRememberMe] = useState(true)

  const [dashboardData, setDashboardData] = useState(null)

  const [campaigns, setCampaigns] = useState([])
  const [campaignsLoading, setCampaignsLoading] = useState(false)
  const [campaignsError, setCampaignsError] = useState('')

  const [dashboardLoading, setDashboardLoading] = useState(false)

  const [dashboardError, setDashboardError] = useState('')

  const [activeSection, setActiveSection] = useState('Overview')
  const [showCampaignForm, setShowCampaignForm] = useState(false)
  const [dashboardSearch, setDashboardSearch] = useState('')

  // Live workspace & analytics states
  const [workspaceData, setWorkspaceData] = useState(null)
  const [workspaceLoading, setWorkspaceLoading] = useState(false)
  const [adminUsers, setAdminUsers] = useState([])
  const [availableCreators, setAvailableCreators] = useState([])
  const [notificationsList, setNotificationsList] = useState([])
  const [unreadNotificationsCount, setUnreadNotificationsCount] = useState(0)
  const [reportsList, setReportsList] = useState([])
  const [revenueSummary, setRevenueSummary] = useState(null)
  const [revenueRecords, setRevenueRecords] = useState([])
  const [sponsorshipsList, setSponsorshipsList] = useState([])
  const [contentAnalyticsData, setContentAnalyticsData] = useState(null)
  const [audienceAnalyticsData, setAudienceAnalyticsData] = useState(null)

  // Modals & Form states
  const [showAssignCreatorModal, setShowAssignCreatorModal] = useState(false)
  const [selectedCreatorForAssign, setSelectedCreatorForAssign] = useState(null)
  const [showReportGenerateModal, setShowReportGenerateModal] = useState(false)
  const [showRevenueModal, setShowRevenueModal] = useState(false)
  const [showSponsorshipModal, setShowSponsorshipModal] = useState(false)

  const [dateRange, setDateRange] = useState('Last 30 days')
  const [showPlatformPicker, setShowPlatformPicker] = useState(false)
  const [selectedPlatform, setSelectedPlatform] = useState('')
  const [socialSearchTerms, setSocialSearchTerms] = useState({ YouTube: '', Instagram: '', Facebook: '' })
  const [socialSearchResults, setSocialSearchResults] = useState({ YouTube: [], Instagram: [], Facebook: [] })
  const [socialSearchLoading, setSocialSearchLoading] = useState({ YouTube: false, Instagram: false, Facebook: false })
  const [socialSearchErrors, setSocialSearchErrors] = useState({ YouTube: '', Instagram: '', Facebook: '' })
  const [selectedSearchChannel, setSelectedSearchChannel] = useState(null)
  const [youtubeVideos, setYoutubeVideos] = useState([])
  const [youtubeVideosError, setYoutubeVideosError] = useState('')
  const [instagramProfile, setInstagramProfile] = useState(null)
  const [instagramMedia, setInstagramMedia] = useState([])
  const [instagramError, setInstagramError] = useState('')
  const [instagramLoading, setInstagramLoading] = useState(false)
  const [followerGrowthRows, setFollowerGrowthRows] = useState([])
  const [followerSnapshotVersion, setFollowerSnapshotVersion] = useState(0)

  // Meta redirects back to the frontend after OAuth. The CreatorIQ login
  // state is intentionally not embedded in the callback URL; sign in again
  // to reload the connected account from the database.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const connected = params.get('instagram_connected')
    const error = params.get('instagram_error')
    if (connected === '1') {
      setMessageType('success')
      setMessage('Instagram was connected successfully. Sign in again to refresh your CreatorIQ dashboard.')
      window.history.replaceState({}, document.title, window.location.pathname)
    } else if (error) {
      setMessageType('error')
      setMessage(`Instagram connection failed: ${error}`)
      window.history.replaceState({}, document.title, window.location.pathname)
    }
  }, [])



  const [loginData, setLoginData] = useState({

    email: '',

    password: '',

  })



  const [signupData, setSignupData] = useState({

    name: '',

    email: '',

    password: '',

    role: 'creator',

  })



  function changePage(nextPage) {

    setPage(nextPage)

    setMessage('')

    setShowLoginPassword(false)

    setShowSignupPassword(false)

  }



  function updateLogin(event) {

    setLoginData({

      ...loginData,

      [event.target.name]: event.target.value,

    })

  }



  function updateSignup(event) {

    setSignupData({

      ...signupData,

      [event.target.name]: event.target.value,

    })

  }



  async function handleSocialPlatformSearch(event, platform) {
    event.preventDefault()
    const query = String(socialSearchTerms[platform] || '').trim()
    if (!query) {
      setSocialSearchErrors((current) => ({ ...current, [platform]: 'Enter a channel or account name to search.' }))
      setSocialSearchResults((current) => ({ ...current, [platform]: [] }))
      return
    }

    setSocialSearchErrors((current) => ({ ...current, [platform]: '' }))
    setSocialSearchResults((current) => ({ ...current, [platform]: [] }))
    setSocialSearchLoading((current) => ({ ...current, [platform]: true }))
    setSelectedSearchChannel(null)

    try {
      if (platform !== 'YouTube') {
        throw new Error(`${platform} public-account search is not available yet. Meta requires an eligible Instagram professional account or Facebook Page and the correct Graph API permissions. You can connect an eligible account below.`)
      }

      const response = await fetch(`${API_URL}/api/social/youtube/search?q=${encodeURIComponent(query)}&max_results=1`, {
        headers: currentUser?.accessToken ? { Authorization: `Bearer ${currentUser.accessToken}` } : {},
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'YouTube search failed.')
      setSocialSearchResults((current) => ({ ...current, [platform]: Array.isArray(data.items) ? data.items : [] }))
      if (!Array.isArray(data.items) || data.items.length === 0) {
        setSocialSearchErrors((current) => ({ ...current, [platform]: 'No matching YouTube channels were found.' }))
      }
    } catch (error) {
      setSocialSearchErrors((current) => ({ ...current, [platform]: error.message || 'Search failed.' }))
    } finally {
      setSocialSearchLoading((current) => ({ ...current, [platform]: false }))
    }
  }


  async function handleRemoveSocialAccount(account) {
    const accountId = account.account_id ?? account.social_account_id
    if (!accountId) {
      window.alert('This account does not have a removable database ID.')
      return
    }
    const accountName = account.username ?? account.account_name ?? 'this account'
    if (!window.confirm(`Remove ${accountName} from your connected accounts?`)) return
    try {
      const token = currentUser?.accessToken
      if (!token) throw new Error('Please log in again.')
      let response
      try {
        response = await fetch(`${API_URL}/api/social/accounts/${accountId}`, {
          method: 'DELETE',
          headers: { Authorization: `Bearer ${token}` },
        })
      } catch {
        throw new Error('Cannot reach the backend to remove this account. Check that FastAPI is running and restart it after the CORS fix.')
      }
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || `Could not remove this account (HTTP ${response.status}).`)

      // Account list changed, so leave any searched-channel view and show connected data again.
      setSelectedSearchChannel(null)

      // Update the UI immediately after the backend confirms removal, then refresh authoritative data.
      setDashboardData((current) => ({
        ...(current || {}),
        social_accounts: (current?.social_accounts || []).filter(
          (item) => Number(item.account_id ?? item.social_account_id) !== Number(accountId)
        ),
      }))
      const refreshed = await fetch(`${API_URL}/api/dashboard`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      const refreshedData = await refreshed.json().catch(() => ({}))
      if (refreshed.ok) setDashboardData(refreshedData)
      else console.error('Account was removed, but dashboard refresh failed:', refreshedData.detail || refreshed.status)
    } catch (error) {
      window.alert(error.message || 'Could not remove this account.')
    }
  }

  async function handleSignup(event) {

    event.preventDefault()

    setLoading(true)

    setMessage('')



    try {

      const response = await fetch(`${API_URL}/api/auth/register`, {

        method: 'POST',

        headers: { 'Content-Type': 'application/json' },

        body: JSON.stringify(signupData),

      })



      const data = await response.json()



      if (!response.ok) {

        throw new Error(

          typeof data.detail === 'string'

            ? data.detail

            : 'Registration failed.'

        )

      }



      setMessageType('success')

      setMessage('Account created successfully! You can now sign in.')

      setSignupData({

        name: '',

        email: '',

        password: '',

        role: 'creator',

      })

      setShowSignupPassword(false)

    } catch (error) {

      setMessageType('error')

      setMessage(

        error.message === 'Failed to fetch'

          ? 'Cannot connect to CreatorIQ API. Check that the backend is running.'

          : error.message

      )

    } finally {

      setLoading(false)

    }

  }


  async function handleCreateCampaign(event) {
    event.preventDefault()

    setCampaignsLoading(true)
    setCampaignsError('')

    const form = event.currentTarget
    const formData = new FormData(form)

    const payload = {
      campaign_name: String(formData.get('name') || '').trim(),
      client_name: String(formData.get('client_name') || '').trim(),
      description: String(formData.get('description') || '').trim(),
      total_budget: Number(formData.get('budget') || 0),
      currency: 'INR',
    }

    try {
      const response = await fetch(`${API_URL}/api/campaigns`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${currentUser?.accessToken}`,
        },
        body: JSON.stringify(payload),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Could not create campaign.')
      }

      setCampaignsError('')
      setShowCampaignForm(false)
      form.reset()

      // Refresh the campaign list after successful creation.
      const listResponse = await fetch(`${API_URL}/api/campaigns`, {
        headers: {
          Authorization: `Bearer ${currentUser?.accessToken}`,
        },
      })

      const listData = await listResponse.json()

      if (!listResponse.ok) {
        throw new Error(listData.detail || 'Campaign created, but refreshing the list failed.')
      }

      setCampaigns(Array.isArray(listData) ? listData : listData.campaigns || [])
    } catch (error) {
      setCampaignsError(error.message || 'An unexpected error occurred.')
    } finally {
      setCampaignsLoading(false)
    }
  }


  async function handleLogin(event) {

    event.preventDefault()

    setLoading(true)

    setMessage('')



    try {

      const response = await fetch(`${API_URL}/api/auth/login`, {

        method: 'POST',

        headers: { 'Content-Type': 'application/json' },

        body: JSON.stringify(loginData),

      })



      const data = await response.json()



      if (!response.ok) {

        throw new Error(

          typeof data.detail === 'string'

            ? data.detail

            : 'Login failed.'

        )

      }



      const authUser = {
        ...data.user,
        accessToken: data.access_token,
      }

      setCurrentUser(authUser)
      try {
        localStorage.setItem('creatoriq_auth', JSON.stringify(authUser))
      } catch {
        // ignore
      }

      setLoginData({ email: '', password: '' })

      setMessage('')

      setPage('dashboard')

    } catch (error) {

      setMessageType('error')

      setMessage(

        error.message === 'Failed to fetch'

          ? 'Cannot connect to CreatorIQ API. Check that the backend is running.'

          : error.message

      )

    } finally {

      setLoading(false)

    }

  }



  function logout() {
    setCurrentUser(null)
    try {
      localStorage.removeItem('creatoriq_auth')
    } catch {
      // ignore
    }
    setMessage('')
    setPage('login')
  }

  const handleAuthError = useCallback((status) => {
    if (status === 401) {
      setCurrentUser(null)
      try {
        localStorage.removeItem('creatoriq_auth')
      } catch {
        // ignore
      }
      setPage('login')
      setMessage('Your session has expired. Please sign in again.')
      setMessageType('error')
    }
  }, [])





  // Fetch dashboard data for the authenticated user.

  useEffect(() => {

    if (page !== 'dashboard' || !currentUser?.accessToken) {

      return

    }



    let cancelled = false



    async function loadDashboard() {

      setDashboardLoading(true)

      setDashboardError('')



      try {

        const response = await fetch(`${API_URL}/api/dashboard`, {

          method: 'GET',

          headers: {

            Authorization: `Bearer ${currentUser.accessToken}`,

          },

        })



        const data = await response.json()



        if (!response.ok) {
          if (response.status === 401) {
            handleAuthError(401)
            return
          }
          throw new Error(
            typeof data.detail === 'string'
              ? data.detail
              : 'Could not load dashboard data.'
          )
        }



        if (!cancelled) {

          setDashboardData(data)

        }

      } catch (error) {

        if (!cancelled) {

          setDashboardError(

            error.message === 'Failed to fetch'

              ? 'Cannot connect to the dashboard API. Check that the backend is running.'

              : error.message

          )

        }

      } finally {

        if (!cancelled) {

          setDashboardLoading(false)

        }

      }

    }



    loadDashboard()



    return () => {

      cancelled = true

    }

  }, [page, currentUser])

  // Load recent videos from this creator's own connected YouTube channel.
  // Public channel search results remain separate from connected-account data.
  useEffect(() => {
    const hasConnectedYouTube = (dashboardData?.social_accounts || []).some(
      (account) => String(account.platform || '').toLowerCase() === 'youtube'
    )
    if (page !== 'dashboard' || !currentUser?.accessToken || !hasConnectedYouTube) {
      setYoutubeVideos([])
      setYoutubeVideosError('')
      return
    }
    let cancelled = false
    async function loadYoutubeVideos() {
      try {
        setYoutubeVideosError('')
        const response = await fetch(`${API_URL}/api/social/youtube/videos?max_results=10`, {
          headers: { Authorization: `Bearer ${currentUser.accessToken}` },
        })
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || 'Could not load YouTube videos.')
        if (!cancelled) setYoutubeVideos(Array.isArray(data.videos) ? data.videos : [])
      } catch (error) {
        if (!cancelled) setYoutubeVideosError(error.message || 'Could not load YouTube videos.')
      }
    }
    loadYoutubeVideos()
    return () => { cancelled = true }
  }, [page, currentUser, dashboardData?.social_accounts])

  // Load Instagram profile and media only when an Instagram account is connected.
  // This uses the existing backend endpoints and does not alter the YouTube integration.
  useEffect(() => {
    const hasConnectedInstagram = (dashboardData?.social_accounts || []).some(
      (account) => String(account.platform || '').toLowerCase() === 'instagram'
    )
    if (page !== 'dashboard' || !currentUser?.accessToken || !hasConnectedInstagram) {
      setInstagramProfile(null)
      setInstagramMedia([])
      setInstagramError('')
      setInstagramLoading(false)
      return
    }

    let cancelled = false
    async function loadInstagramData() {
      setInstagramLoading(true)
      setInstagramError('')
      try {
        const headers = { Authorization: `Bearer ${currentUser.accessToken}` }
        const [profileResponse, mediaResponse] = await Promise.all([
          fetch(`${API_URL}/api/social/instagram/profile`, { headers }),
          fetch(`${API_URL}/api/social/instagram/media`, { headers }),
        ])
        const profileData = await profileResponse.json().catch(() => ({}))
        const mediaData = await mediaResponse.json().catch(() => ({}))
        if (!profileResponse.ok) {
          throw new Error(profileData.detail || 'Could not load Instagram profile.')
        }
        if (!mediaResponse.ok) {
          throw new Error(mediaData.detail || 'Could not load Instagram media.')
        }

        const profile = profileData.profile || profileData.user || profileData
        const media = Array.isArray(mediaData)
          ? mediaData
          : mediaData.media || mediaData.items || mediaData.data || mediaData.media_items || []

        if (!cancelled) {
          setInstagramProfile(profile)
          setInstagramMedia(Array.isArray(media) ? media : [])
        }
      } catch (error) {
        if (!cancelled) {
          setInstagramError(error.message || 'Could not load Instagram data.')
          setInstagramProfile(null)
          setInstagramMedia([])
        }
      } finally {
        if (!cancelled) setInstagramLoading(false)
      }
    }

    loadInstagramData()
    return () => { cancelled = true }
  }, [page, currentUser, dashboardData?.social_accounts])

  useEffect(() => {
    if (page !== 'dashboard' || !currentUser?.accessToken) {
      setCampaigns([])
      return
    }

    const loadCampaigns = async () => {
      setCampaignsLoading(true)
      setCampaignsError('')

      try {
        const response = await fetch(`${API_URL}/api/campaigns`, {
          method: 'GET',
          headers: {
            Authorization: `Bearer ${currentUser.accessToken}`,
          },
        })

        const data = await response.json()

        if (!response.ok) {
          if (response.status === 401) {
            handleAuthError(401)
            return
          }
          throw new Error(data.detail || 'Failed to load campaigns')
        }

        setCampaigns(Array.isArray(data) ? data : data.campaigns || [])
      } catch (error) {
        setCampaignsError(error.message || 'Failed to load campaigns')
        setCampaigns([])
      } finally {
        setCampaignsLoading(false)
      }
    }

    loadCampaigns()
  }, [page, currentUser])




  // Save today's follower count for each connected account (backend keeps one row per day).
  // Searched public channels are never saved.
  useEffect(() => {
    const hasConnectedAccounts = (dashboardData?.social_accounts || []).length > 0
    if (page !== 'dashboard' || !currentUser?.accessToken || !hasConnectedAccounts) {
      setFollowerGrowthRows([])
      return
    }
    let cancelled = false
    async function saveFollowerSnapshot() {
      try {
        await fetch(`${API_URL}/api/creator/follower-snapshot`, {
          method: 'POST',
          headers: { Authorization: `Bearer ${currentUser.accessToken}` },
        })
      } catch {
        // If the backend is unavailable, the chart simply keeps its saved history.
      } finally {
        if (!cancelled) setFollowerSnapshotVersion((version) => version + 1)
      }
    }
    saveFollowerSnapshot()
    return () => { cancelled = true }
  }, [page, currentUser, dashboardData?.social_accounts])

  // Load the saved follower history for the Follower Growth chart.
  useEffect(() => {
    if (page !== 'dashboard' || !currentUser?.accessToken || followerSnapshotVersion === 0) return
    const days = { 'Last 7 days': 7, 'Last 30 days': 30, 'Last 90 days': 90, 'This year': 365 }[dateRange] || 30
    let cancelled = false
    async function loadFollowerGrowth() {
      try {
        const response = await fetch(`${API_URL}/api/creator/follower-growth?days=${days}`, {
          headers: { Authorization: `Bearer ${currentUser.accessToken}` },
        })
        const data = await response.json()
        if (response.ok && !cancelled) setFollowerGrowthRows(Array.isArray(data.items) ? data.items : [])
      } catch {
        // Keep the chart empty if the history cannot be loaded.
      }
    }
    loadFollowerGrowth()
    return () => { cancelled = true }
  }, [page, currentUser, followerSnapshotVersion, dateRange])

  // After "Show this channel in Overview", load more recent videos (with comment counts)
  // for the searched channel. If this fails, the videos from the search result stay.
  const searchedChannelId = selectedSearchChannel?.channel_id
  useEffect(() => {
    if (!searchedChannelId || !currentUser?.accessToken) return
    let cancelled = false
    async function loadSearchedChannelVideos() {
      try {
        const response = await fetch(
          `${API_URL}/api/creator/youtube-channel-videos?channel_id=${encodeURIComponent(searchedChannelId)}`,
          { headers: { Authorization: `Bearer ${currentUser.accessToken}` } }
        )
        const data = await response.json()
        if (!response.ok || cancelled || !Array.isArray(data.videos) || data.videos.length === 0) return
        setSelectedSearchChannel((current) =>
          current && current.channel_id === searchedChannelId ? { ...current, videos: data.videos } : current
        )
      } catch {
        // Keep the videos from the search result.
      }
    }
    loadSearchedChannelVideos()
    return () => { cancelled = true }
  }, [searchedChannelId, currentUser])

  // ==================== MILESTONE 1, 2, 3 LIVE API HELPERS ====================

  const loadNotifications = useCallback(async () => {
    if (!currentUser?.accessToken) return
    try {
      const res = await fetch(`${API_URL}/api/notifications`, {
        headers: { Authorization: `Bearer ${currentUser.accessToken}` },
      })
      if (res.status === 401) {
        handleAuthError(401)
        return
      }
      const data = await res.json()
      if (res.ok) {
        setNotificationsList(data.notifications || [])
        setUnreadNotificationsCount(data.unread_count || 0)
      }
    } catch {
      // non-blocking
    }
  }, [currentUser?.accessToken, handleAuthError])

  const loadReports = useCallback(async () => {
    if (!currentUser?.accessToken) return
    try {
      const res = await fetch(`${API_URL}/api/reports`, {
        headers: { Authorization: `Bearer ${currentUser.accessToken}` },
      })
      if (res.status === 401) {
        handleAuthError(401)
        return
      }
      const data = await res.json()
      if (res.ok) {
        setReportsList(data.reports || [])
      }
    } catch {
      // non-blocking
    }
  }, [currentUser?.accessToken, handleAuthError])

  const loadRevenue = useCallback(async () => {
    if (!currentUser?.accessToken) return
    try {
      const headers = { Authorization: `Bearer ${currentUser.accessToken}` }
      const [sumRes, revRes, sponsRes] = await Promise.all([
        fetch(`${API_URL}/api/revenue/summary`, { headers }),
        fetch(`${API_URL}/api/revenue`, { headers }),
        fetch(`${API_URL}/api/revenue/sponsorships`, { headers }),
      ])
      if (sumRes.status === 401 || revRes.status === 401 || sponsRes.status === 401) {
        handleAuthError(401)
        return
      }
      if (sumRes.ok) setRevenueSummary(await sumRes.json())
      if (revRes.ok) {
        const d = await revRes.json()
        setRevenueRecords(d.revenue || [])
      }
      if (sponsRes.ok) {
        const d = await sponsRes.json()
        setSponsorshipsList(d.sponsorships || [])
      }
    } catch {
      // non-blocking
    }
  }, [currentUser?.accessToken, handleAuthError])

  const loadAnalyticsData = useCallback(async () => {
    if (!currentUser?.accessToken) return
    try {
      const headers = { Authorization: `Bearer ${currentUser.accessToken}` }
      const [contentRes, audRes] = await Promise.all([
        fetch(`${API_URL}/api/analytics/content`, { headers }),
        fetch(`${API_URL}/api/analytics/audience`, { headers }),
      ])
      if (contentRes.status === 401 || audRes.status === 401) {
        handleAuthError(401)
        return
      }
      if (contentRes.ok) setContentAnalyticsData(await contentRes.json())
      if (audRes.ok) setAudienceAnalyticsData(await audRes.json())
    } catch {
      // non-blocking
    }
  }, [currentUser?.accessToken, handleAuthError])

  const loadWorkspace = useCallback(async () => {
    if (!currentUser?.accessToken) return
    const role = String(currentUser.role || '').toLowerCase()
    const headers = { Authorization: `Bearer ${currentUser.accessToken}` }

    try {
      setWorkspaceLoading(true)
      if (role === 'agency') {
        const [wsRes, crRes] = await Promise.all([
          fetch(`${API_URL}/api/workspace/agency`, { headers }),
          fetch(`${API_URL}/api/campaigns/creators/available`, { headers }),
        ])
        if (wsRes.status === 401 || crRes.status === 401) {
          handleAuthError(401)
          return
        }
        if (wsRes.ok) setWorkspaceData(await wsRes.json())
        if (crRes.ok) {
          const crData = await crRes.json()
          setAvailableCreators(crData.creators || [])
        }
      } else if (role === 'marketing_team') {
        const wsRes = await fetch(`${API_URL}/api/workspace/marketing`, { headers })
        if (wsRes.status === 401) {
          handleAuthError(401)
          return
        }
        if (wsRes.ok) setWorkspaceData(await wsRes.json())
      } else if (role === 'admin') {
        const [wsRes, uRes] = await Promise.all([
          fetch(`${API_URL}/api/admin/dashboard`, { headers }),
          fetch(`${API_URL}/api/admin/users`, { headers }),
        ])
        if (wsRes.status === 401 || uRes.status === 401) {
          handleAuthError(401)
          return
        }
        if (wsRes.ok) setWorkspaceData(await wsRes.json())
        if (uRes.ok) {
          const uData = await uRes.json()
          setAdminUsers(uData.users || [])
        }
      }
    } catch {
      // non-blocking
    } finally {
      setWorkspaceLoading(false)
    }
  }, [currentUser?.accessToken, currentUser?.role, handleAuthError])

  useEffect(() => {
    if (page === 'dashboard' && currentUser?.accessToken) {
      loadNotifications()
      loadReports()
      loadRevenue()
      loadAnalyticsData()
      loadWorkspace()
    }
  }, [page, currentUser?.accessToken, loadNotifications, loadReports, loadRevenue, loadAnalyticsData, loadWorkspace])

  async function handleAssignCreator(campaignId, creatorId, agreedFee, notes) {
    try {
      const res = await fetch(`${API_URL}/api/campaigns/${campaignId}/creators`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${currentUser?.accessToken}`,
        },
        body: JSON.stringify({
          creator_id: Number(creatorId),
          agreed_fee: Number(agreedFee) || 0,
          notes: notes || '',
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Could not assign creator.')
      window.alert('Creator successfully assigned to campaign!')
      setShowAssignCreatorModal(false)
      loadWorkspace()
      loadNotifications()
    } catch (err) {
      window.alert(err.message || 'Error assigning creator.')
    }
  }

  async function handleToggleUserStatus(userId, currentStatus) {
    try {
      const res = await fetch(`${API_URL}/api/admin/users/${userId}/status`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${currentUser?.accessToken}`,
        },
        body: JSON.stringify({ is_active: !currentStatus }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Could not update user status.')
      setAdminUsers((prev) =>
        prev.map((u) => (u.user_id === userId ? { ...u, is_active: !currentStatus } : u))
      )
      loadWorkspace()
    } catch (err) {
      window.alert(err.message || 'Error updating user status.')
    }
  }

  async function handleGenerateReport(reportType, title) {
    try {
      const res = await fetch(`${API_URL}/api/reports/generate`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${currentUser?.accessToken}`,
        },
        body: JSON.stringify({ report_type: reportType, title: title }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Could not generate report.')
      window.alert(`Report '${data.report?.title || title}' generated successfully!`)
      setShowReportGenerateModal(false)
      loadReports()
      loadNotifications()
    } catch (err) {
      window.alert(err.message || 'Error generating report.')
    }
  }

  async function downloadReport(reportId, format, filename) {
    try {
      const res = await fetch(`${API_URL}/api/reports/${reportId}/export/${format}`, {
        headers: { Authorization: `Bearer ${currentUser?.accessToken}` },
      })
      if (!res.ok) throw new Error(`Export failed with status ${res.status}`)
      const blob = await res.blob()
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename || `report_${reportId}.${format === 'excel' ? 'xlsx' : 'pdf'}`
      document.body.appendChild(a)
      a.click()
      a.remove()
      window.URL.revokeObjectURL(url)
    } catch (err) {
      window.alert(err.message || 'Export error')
    }
  }

  async function handleMarkNotificationRead(notificationId) {
    try {
      await fetch(`${API_URL}/api/notifications/${notificationId}/read`, {
        method: 'PATCH',
        headers: { Authorization: `Bearer ${currentUser?.accessToken}` },
      })
      setNotificationsList((prev) =>
        prev.map((n) => (n.notification_id === notificationId ? { ...n, is_read: true } : n))
      )
      setUnreadNotificationsCount((c) => Math.max(0, c - 1))
    } catch {
      // non-blocking
    }
  }

  async function handleMarkAllNotificationsRead() {
    try {
      await fetch(`${API_URL}/api/notifications/read-all`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${currentUser?.accessToken}` },
      })
      setNotificationsList((prev) => prev.map((n) => ({ ...n, is_read: true })))
      setUnreadNotificationsCount(0)
    } catch {
      // non-blocking
    }
  }

  async function handleAddRevenue(event) {
    event.preventDefault()
    const fd = new FormData(event.currentTarget)
    const payload = {
      title: String(fd.get('title') || '').trim(),
      source: String(fd.get('source') || '').trim(),
      amount: Number(fd.get('amount') || 0),
      currency: 'INR',
      date: String(fd.get('date') || '').trim() || new Date().toISOString().slice(0, 10),
      payment_status: fd.get('payment_status') || 'paid',
      description: String(fd.get('description') || '').trim() || null,
    }
    try {
      const res = await fetch(`${API_URL}/api/revenue`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${currentUser?.accessToken}`,
        },
        body: JSON.stringify(payload),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Could not record revenue.')
      window.alert('Revenue recorded successfully!')
      setShowRevenueModal(false)
      loadRevenue()
      loadNotifications()
    } catch (err) {
      window.alert(err.message || 'Error recording revenue.')
    }
  }

  async function handleAddSponsorship(event) {
    event.preventDefault()
    const fd = new FormData(event.currentTarget)
    const startDate = String(fd.get('start_date') || '').trim() || null
    const endDate = String(fd.get('end_date') || '').trim() || null
    const notes = String(fd.get('notes') || '').trim() || null

    const payload = {
      sponsor_name: String(fd.get('sponsor_name') || '').trim(),
      sponsorship_name: String(fd.get('sponsorship_name') || '').trim(),
      agreed_payment: Number(fd.get('agreed_payment') || 0),
      currency: 'INR',
      payment_status: fd.get('payment_status') || 'pending',
      start_date: startDate,
      end_date: endDate,
      notes: notes,
    }
    try {
      const res = await fetch(`${API_URL}/api/revenue/sponsorships`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${currentUser?.accessToken}`,
        },
        body: JSON.stringify(payload),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Could not create sponsorship.')
      window.alert('Sponsorship created successfully!')
      setShowSponsorshipModal(false)
      loadRevenue()
      loadNotifications()
    } catch (err) {
      window.alert(err.message || 'Error creating sponsorship.')
    }
  }

  const renderModals = () => (
    <>
      {showAssignCreatorModal && (
        <div className="modal-overlay">
          <div className="modal-card">
            <div className="modal-header">
              <h3>Assign Creator to Campaign</h3>
              <button className="modal-close-btn" type="button" onClick={() => setShowAssignCreatorModal(false)}>✕</button>
            </div>
            <form onSubmit={(e) => {
              e.preventDefault()
              const fd = new FormData(e.currentTarget)
              handleAssignCreator(fd.get('campaign_id'), fd.get('creator_id'), fd.get('agreed_fee'), fd.get('notes'))
            }}>
              <label>Selected Creator</label>
              <select name="creator_id" defaultValue={selectedCreatorForAssign?.creator_id || availableCreators[0]?.creator_id} required>
                {availableCreators.map((c) => (
                  <option key={c.creator_id} value={c.creator_id}>{c.creator_name} ({c.platforms || 'YouTube'})</option>
                ))}
              </select>

              <label>Select Campaign</label>
              <select name="campaign_id" required>
                {campaigns.map((camp) => (
                  <option key={camp.campaign_id} value={camp.campaign_id}>{camp.campaign_name || camp.name} (Budget: ₹{Number(camp.total_budget || 0).toLocaleString('en-IN')})</option>
                ))}
              </select>

              <label>Agreed Creator Fee (₹)</label>
              <input name="agreed_fee" type="number" min="0" step="0.01" placeholder="Enter fee amount" required />

              <label>Deliverables & Notes</label>
              <textarea name="notes" placeholder="e.g. 1 Dedicated YouTube Video, 2 Instagram Reels" />

              <div className="modal-actions">
                <button type="button" className="btn-secondary-action" onClick={() => setShowAssignCreatorModal(false)}>Cancel</button>
                <button type="submit" className="btn-primary-action">Confirm Assignment</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showReportGenerateModal && (
        <div className="modal-overlay">
          <div className="modal-card">
            <div className="modal-header">
              <h3>Generate Analytics Report</h3>
              <button className="modal-close-btn" type="button" onClick={() => setShowReportGenerateModal(false)}>✕</button>
            </div>
            <form onSubmit={(e) => {
              e.preventDefault()
              const fd = new FormData(e.currentTarget)
              handleGenerateReport(fd.get('report_type'), fd.get('title'))
            }}>
              <label>Report Type</label>
              <select name="report_type" required>
                <option value="content">Content Analytics</option>
                <option value="revenue">Revenue & Sponsorships</option>
                <option value="campaigns">Campaign Performance</option>
                <option value="growth">Audience Growth & Follower Trends</option>
                <option value="audience">Audience Demographics</option>
              </select>

              <label>Report Title</label>
              <input name="title" placeholder="e.g. Performance Analytics Report" required />

              <div className="modal-actions">
                <button type="button" className="btn-secondary-action" onClick={() => setShowReportGenerateModal(false)}>Cancel</button>
                <button type="submit" className="btn-primary-action">Generate Report</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showRevenueModal && (
        <div className="modal-overlay">
          <div className="modal-card">
            <div className="modal-header">
              <h3>Record Revenue</h3>
              <button className="modal-close-btn" type="button" onClick={() => setShowRevenueModal(false)}>✕</button>
            </div>
            <form onSubmit={handleAddRevenue}>
              <label>Title</label>
              <input name="title" placeholder="e.g. Sponsored YouTube Video" required />

              <label>Revenue Source</label>
              <select name="source" required>
                <option value="Sponsorships">Sponsorships</option>
                <option value="Advertising revenue">Advertising revenue</option>
                <option value="Affiliate marketing">Affiliate marketing</option>
                <option value="Brand collaborations">Brand collaborations</option>
                <option value="Subscription revenue">Subscription revenue</option>
              </select>

              <label>Amount (₹)</label>
              <input name="amount" type="number" min="0.01" step="0.01" placeholder="Enter amount" required />

              <label>Transaction Date</label>
              <input name="date" type="date" defaultValue={new Date().toISOString().slice(0, 10)} required />

              <label>Payment Status</label>
              <select name="payment_status" required>
                <option value="paid">Paid</option>
                <option value="pending">Pending</option>
              </select>

              <label>Description / Notes</label>
              <textarea name="description" placeholder="Optional transaction details" />

              <div className="modal-actions">
                <button type="button" className="btn-secondary-action" onClick={() => setShowRevenueModal(false)}>Cancel</button>
                <button type="submit" className="btn-primary-action">Save Revenue</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showSponsorshipModal && (
        <div className="modal-overlay">
          <div className="modal-card">
            <div className="modal-header">
              <h3>Record Sponsorship</h3>
              <button className="modal-close-btn" type="button" onClick={() => setShowSponsorshipModal(false)}>✕</button>
            </div>
            <form onSubmit={handleAddSponsorship}>
              <label>Sponsor Name / Brand</label>
              <input name="sponsor_name" placeholder="e.g. BrandName Inc." required />

              <label>Sponsorship Campaign Name</label>
              <input name="sponsorship_name" placeholder="e.g. Summer Tech Collab" required />

              <label>Agreed Payment (₹)</label>
              <input name="agreed_payment" type="number" min="0" step="0.01" placeholder="Enter amount" required />

              <label>Payment Status</label>
              <select name="payment_status" required>
                <option value="pending">Pending</option>
                <option value="paid">Paid</option>
              </select>

              <label>Start Date</label>
              <input name="start_date" type="date" />

              <label>End Date</label>
              <input name="end_date" type="date" />

              <label>Notes / Deliverables</label>
              <textarea name="notes" placeholder="e.g. Dedicated video segment" />

              <div className="modal-actions">
                <button type="button" className="btn-secondary-action" onClick={() => setShowSponsorshipModal(false)}>Cancel</button>
                <button type="submit" className="btn-primary-action">Save Sponsorship</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  )

  // ==================== ROLE-SPECIFIC WORKSPACES (AGENCY, MARKETING, ADMIN) ====================
  if (page === 'dashboard' && currentUser && ['agency', 'marketing_team', 'admin'].includes(String(currentUser.role ?? '').toLowerCase())) {
    const role = String(currentUser.role).toLowerCase()
    const roleConfig = {
      agency: {
        title: 'Agency Dashboard', eyebrow: 'AGENCY WORKSPACE',
        subtitle: 'Manage creators, compare performance and coordinate campaigns.',
        nav: ['Overview', 'Creators', 'Campaigns', 'Analytics', 'Content Library', 'Reports', 'Team Members', 'Notifications', 'Settings'],
        cards: [
          ['Total Creators', String(workspaceData?.stats?.total_creators ?? availableCreators.length), 'Creators in agency network'],
          ['Total Followers', Number(workspaceData?.stats?.total_followers || 0).toLocaleString('en-IN'), 'Combined network followers'],
          ['Active Campaigns', String(workspaceData?.stats?.active_campaigns ?? 0), 'Currently active campaigns'],
          ['Total Budget', '₹' + Number(workspaceData?.stats?.total_budget || 0).toLocaleString('en-IN'), 'Allocated campaigns budget'],
          ['Recorded Revenue', '₹' + Number(workspaceData?.stats?.recorded_revenue || revenueSummary?.total_revenue || 0).toLocaleString('en-IN'), 'Total recorded earnings'],
          ['Total Campaigns', String(campaigns.length), 'All client campaigns'],
        ],
      },
      marketing_team: {
        title: 'Marketing Team Dashboard', eyebrow: 'MARKETING WORKSPACE',
        subtitle: 'Plan content, monitor campaign results and review audience engagement.',
        nav: ['Overview', 'Campaigns', 'Content Performance', 'Audience Insights', 'Reports', 'Team Tasks', 'Notifications', 'Settings'],
        cards: [
          ['Active Campaigns', String(workspaceData?.stats?.active_campaigns ?? 0), 'Active team campaigns'],
          ['Total Budget', '₹' + Number(workspaceData?.stats?.total_budget || 0).toLocaleString('en-IN'), 'Campaigns budget'],
          ['Content Published', String(workspaceData?.stats?.content_published ?? contentAnalyticsData?.overview?.total_posts ?? 0), 'Posts across campaigns'],
          ['Total Views', Number(workspaceData?.stats?.total_views ?? contentAnalyticsData?.overview?.total_views ?? 0).toLocaleString('en-IN'), 'Verified content views'],
          ['Avg Engagement', (workspaceData?.stats?.avg_engagement_rate ?? contentAnalyticsData?.overview?.avg_engagement_rate ?? 0) + '%', 'Average engagement rate'],
          ['Assigned Creators', String(workspaceData?.stats?.assigned_creators ?? 0), 'Creators assigned to team'],
        ],
      },
      admin: {
        title: 'Admin Dashboard', eyebrow: 'ADMINISTRATION',
        subtitle: 'Review platform health, user access and workspace activity.',
        nav: ['Overview', 'User Management', 'Roles & Permissions', 'Platform Activity', 'Reports', 'Notifications', 'System Settings'],
        cards: [
          ['Registered Users', String(workspaceData?.stats?.total_users ?? adminUsers.length), 'Total registered accounts'],
          ['Creators', String(workspaceData?.stats?.creators ?? 0), 'Active creator accounts'],
          ['Agencies', String(workspaceData?.stats?.agencies ?? 0), 'Agency workspaces'],
          ['Marketing Teams', String(workspaceData?.stats?.marketing_teams ?? 0), 'Marketing team workspaces'],
          ['Total Campaigns', String(workspaceData?.stats?.total_campaigns ?? campaigns.length), 'Platform-wide campaigns'],
          ['Total Revenue', '₹' + Number(workspaceData?.stats?.total_revenue ?? 0).toLocaleString('en-IN'), 'Platform tracked revenue'],
          ['System Status', 'Operational', 'PostgreSQL & FastAPI Live'],
        ],
      },
    }
    const config = roleConfig[role]
    if (!config) return <div className="dashboard-page creator-dashboard"><p>Unsupported account role: {role || 'missing role'}</p><button onClick={() => setPage('login')}>Back to Login</button></div>

    const roleNav = config.nav
    const selected = roleNav.includes(activeSection) ? activeSection : 'Overview'

    return (
      <div className="dashboard-page role-dashboard">
        <aside className="dashboard-sidebar role-sidebar">
          <div className="brand-logo"><div className="logo-mark">CI</div><span>CreatorIQ</span></div>
          <p className="sidebar-caption">{config.eyebrow}</p>
          <nav aria-label={`${config.title} navigation`}>
            {roleNav.map((item, index) => (
              <button
                key={item}
                type="button"
                className={`sidebar-link ${selected === item ? 'active' : ''}`}
                onClick={() => setActiveSection(item)}
              >
                <span aria-hidden="true">{['▦', '♙', '▣', '⌁', '▤', '▧', '♧', '⚙', '★'][index % 9]}</span>
                {item}
                {item === 'Notifications' && unreadNotificationsCount > 0 && (
                  <span className="badge-count">{unreadNotificationsCount}</span>
                )}
              </button>
            ))}
          </nav>
          <div className="sidebar-bottom">
            <p>{currentUser.name}</p>
            <span>{role === 'marketing_team' ? 'Marketing Team' : role.charAt(0).toUpperCase() + role.slice(1)}</span>
            <button className="logout-button" type="button" onClick={logout}>Sign out ↗</button>
          </div>
        </aside>

        <main className="dashboard-main role-main">
          <div className="dashboard-toolbar">
            <label className="dashboard-search">
              <span aria-hidden="true">⌕</span>
              <input
                type="search"
                value={dashboardSearch}
                onChange={(event) => setDashboardSearch(event.target.value)}
                placeholder={`Search ${role === 'agency' ? 'creators and campaigns' : role === 'marketing_team' ? 'campaigns and content' : 'workspace'}...`}
                aria-label="Search workspace"
              />
            </label>
            <div className="toolbar-actions">
              <label className="date-filter">
                <span>TIME RANGE</span>
                <select value={dateRange} onChange={(event) => setDateRange(event.target.value)} aria-label="Select date range">
                  <option>Last 7 days</option>
                  <option>Last 30 days</option>
                  <option>Last 90 days</option>
                  <option>This year</option>
                </select>
              </label>
              <div className="profile-avatar" title={currentUser.name}>
                {(currentUser.name || role[0]).charAt(0).toUpperCase()}
              </div>
            </div>
          </div>

          <header className="dashboard-header">
            <div>
              <p className="welcome-label">{config.eyebrow}</p>
              <h1>{selected === 'Overview' ? config.title : selected}</h1>
              <p>{selected === 'Overview' ? config.subtitle : `Review ${selected.toLowerCase()} for your CreatorIQ workspace.`}</p>
            </div>
          </header>

          {workspaceLoading && <div className="demo-notice" role="status">Refreshing workspace analytics...</div>}

          {/* OVERVIEW SECTION */}
          {selected === 'Overview' && (
            <>
              <section className="stats-grid role-stats" aria-label={`${config.title} summary`}>
                {config.cards.map(([label, value, note], index) => (
                  <article className="stat-card" key={label}>
                    <div className="stat-top">
                      <span>{label}</span>
                      <span className="stat-icon">{['♙', '◎', '▶', '▣', '₹', '✓', '⚡'][index % 7]}</span>
                    </div>
                    <h2>{value}</h2>
                    <p>{note}</p>
                  </article>
                ))}
              </section>

              {role === 'agency' && (
                <>
                  <section className="dashboard-content-grid role-panels">
                    <article className="dashboard-card role-chart-card role-chart-polished">
                      <div className="section-heading">
                        <div>
                          <h2>Network Platform Distribution</h2>
                          <p>Followers by platform across your creator roster</p>
                        </div>
                      </div>
                      {workspaceData?.platform_distribution?.length ? (
                        <>
                          <ResponsiveContainer width="100%" height={240}>
                            <PieChart margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
                              <Pie
                                data={workspaceData.platform_distribution}
                                dataKey="followers"
                                nameKey="platform"
                                cx="50%"
                                cy="50%"
                                innerRadius={55}
                                outerRadius={82}
                                paddingAngle={3}
                                stroke="#082218"
                                strokeWidth={3}
                              >
                                {['#6d4aff', '#ef4444', '#10b981', '#3b82f6', '#f59e0b'].map((color, i) => (
                                  <Cell key={`pie-${i}`} fill={color} />
                                ))}
                              </Pie>
                              <Tooltip formatter={(v) => Number(v).toLocaleString('en-IN') + ' followers'} />
                            </PieChart>
                          </ResponsiveContainer>
                          <div className="role-chart-legend">
                            {workspaceData.platform_distribution.map((p, i) => (
                              <div key={p.platform}>
                                <i style={{ background: ['#6d4aff', '#ef4444', '#10b981', '#3b82f6', '#f59e0b'][i % 5] }} />
                                <span>{p.platform}</span>
                                <strong>{Number(p.followers).toLocaleString('en-IN')}</strong>
                              </div>
                            ))}
                          </div>
                        </>
                      ) : (
                        <p style={{ color: '#9cc8b5', padding: '24px 0' }}>No social account followers data connected yet.</p>
                      )}
                    </article>

                    <article className="dashboard-card role-chart-card role-chart-polished">
                      <div className="section-heading">
                        <div>
                          <h2>Campaign Pipeline</h2>
                          <p>Active and planned client campaigns</p>
                        </div>
                        <span className="badge-status badge-active">{campaigns.length} total</span>
                      </div>
                      {campaigns.length ? (
                        <div className="posts-table-wrap">
                          <table className="posts-table">
                            <thead>
                              <tr>
                                <th>Campaign</th>
                                <th>Client</th>
                                <th>Budget</th>
                                <th>Status</th>
                              </tr>
                            </thead>
                            <tbody>
                              {campaigns.slice(0, 5).map((c) => (
                                <tr key={c.campaign_id}>
                                  <td><strong>{c.campaign_name}</strong></td>
                                  <td>{c.client_name || '—'}</td>
                                  <td>₹{Number(c.total_budget).toLocaleString('en-IN')}</td>
                                  <td><span className="badge-status badge-active">{c.status}</span></td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      ) : (
                        <p style={{ color: '#9cc8b5', padding: '20px 0' }}>No campaigns created yet. Click Campaigns in navigation to create one.</p>
                      )}
                    </article>
                  </section>

                  <section className="dashboard-card">
                    <div className="section-heading">
                      <div>
                        <h2>Creator Roster Overview</h2>
                        <p>Live creators in your agency network</p>
                      </div>
                      <button
                        type="button"
                        className="btn-primary-action"
                        onClick={() => {
                          setSelectedCreatorForAssign(availableCreators[0] || null)
                          setShowAssignCreatorModal(true)
                        }}
                      >
                        + Assign Creator to Campaign
                      </button>
                    </div>
                    {availableCreators.length ? (
                      <div className="posts-table-wrap">
                        <table className="posts-table">
                          <thead>
                            <tr>
                              <th>Creator</th>
                              <th>Location</th>
                              <th>Platforms</th>
                              <th>Followers</th>
                              <th>Actions</th>
                            </tr>
                          </thead>
                          <tbody>
                            {availableCreators.map((cr) => (
                              <tr key={cr.creator_id}>
                                <td><strong>{cr.creator_name}</strong></td>
                                <td>{cr.location || 'India'}</td>
                                <td>{cr.platforms || 'YouTube · Instagram'}</td>
                                <td>{Number(cr.followers).toLocaleString('en-IN')}</td>
                                <td>
                                  <button
                                    type="button"
                                    className="btn-secondary-action"
                                    onClick={() => {
                                      setSelectedCreatorForAssign(cr)
                                      setShowAssignCreatorModal(true)
                                    }}
                                  >
                                    Assign to Campaign
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <p style={{ color: '#9cc8b5' }}>No creators registered on the platform yet.</p>
                    )}
                  </section>
                </>
              )}

              {role === 'marketing_team' && (
                <>
                  <section className="dashboard-card" style={{ marginBottom: 16 }}>
                    <div className="section-heading">
                      <div>
                        <h2>Campaigns Pipeline</h2>
                        <p>Active marketing initiatives and creator assignments</p>
                      </div>
                      <button
                        type="button"
                        className="btn-primary-action"
                        onClick={() => setShowCampaignForm(!showCampaignForm)}
                      >
                        {showCampaignForm ? 'Cancel' : '+ New Campaign'}
                      </button>
                    </div>

                    {showCampaignForm && (
                      <form className="dashboard-card" onSubmit={handleCreateCampaign} style={{ marginBottom: 16 }}>
                        <h3>Create New Marketing Campaign</h3>
                        <label>Campaign Name</label>
                        <input name="name" placeholder="e.g. Festive Product Launch" required />
                        <label>Client / Brand Name</label>
                        <input name="client_name" placeholder="e.g. Brand IQ" required />
                        <label>Budget (₹)</label>
                        <input name="budget" type="number" min="0" step="0.01" placeholder="50000" required />
                        <label>Description</label>
                        <textarea name="description" placeholder="Campaign goals and requirements" />
                        <div className="modal-actions">
                          <button type="button" className="btn-secondary-action" onClick={() => setShowCampaignForm(false)}>Cancel</button>
                          <button type="submit" className="btn-primary-action" disabled={campaignsLoading}>
                            {campaignsLoading ? 'Creating...' : 'Create Campaign'}
                          </button>
                        </div>
                      </form>
                    )}

                    {campaigns.length ? (
                      <div className="posts-table-wrap">
                        <table className="posts-table">
                          <thead>
                            <tr>
                              <th>Campaign Name</th>
                              <th>Client</th>
                              <th>Budget</th>
                              <th>Status</th>
                              <th>Timeline</th>
                            </tr>
                          </thead>
                          <tbody>
                            {campaigns.map((c) => (
                              <tr key={c.campaign_id}>
                                <td><strong>{c.campaign_name}</strong></td>
                                <td>{c.client_name || '—'}</td>
                                <td>₹{Number(c.total_budget).toLocaleString('en-IN')}</td>
                                <td><span className="badge-status badge-active">{c.status}</span></td>
                                <td>{c.start_date ? `${c.start_date} to ${c.end_date || '—'}` : 'Open'}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <p style={{ color: '#9cc8b5' }}>No campaigns created yet. Click + New Campaign to create your first campaign.</p>
                    )}
                  </section>
                </>
              )}

              {role === 'admin' && (
                <>
                  <section className="dashboard-content-grid role-panels">
                    <article className="dashboard-card role-chart-card role-chart-polished">
                      <div className="section-heading">
                        <div>
                          <h2>Platform Role Distribution</h2>
                          <p>Live registered account types</p>
                        </div>
                      </div>
                      <ResponsiveContainer width="100%" height={230}>
                        <PieChart margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
                          <Pie
                            data={[
                              { name: 'Creators', value: workspaceData?.stats?.creators || 0 },
                              { name: 'Agencies', value: workspaceData?.stats?.agencies || 0 },
                              { name: 'Marketing Teams', value: workspaceData?.stats?.marketing_teams || 0 },
                              { name: 'Admins', value: workspaceData?.stats?.admins || 0 },
                            ]}
                            dataKey="value"
                            nameKey="name"
                            cx="50%"
                            cy="50%"
                            innerRadius={52}
                            outerRadius={82}
                            stroke="#082218"
                            strokeWidth={3}
                          >
                            {['#10b981', '#8b5cf6', '#f59e0b', '#3b82f6'].map((color, i) => (
                              <Cell key={`admin-pie-${i}`} fill={color} />
                            ))}
                          </Pie>
                          <Tooltip />
                        </PieChart>
                      </ResponsiveContainer>
                      <div className="role-chart-legend">
                        {[
                          ['Creators', workspaceData?.stats?.creators || 0, '#10b981'],
                          ['Agencies', workspaceData?.stats?.agencies || 0, '#8b5cf6'],
                          ['Marketing Teams', workspaceData?.stats?.marketing_teams || 0, '#f59e0b'],
                          ['Admins', workspaceData?.stats?.admins || 0, '#3b82f6'],
                        ].map(([name, val, color]) => (
                          <div key={name}>
                            <i style={{ background: color }} />
                            <span>{name}</span>
                            <strong>{val}</strong>
                          </div>
                        ))}
                      </div>
                    </article>

                    <article className="dashboard-card role-chart-card role-chart-polished">
                      <div className="section-heading">
                        <div>
                          <h2>Recent Platform Activity</h2>
                          <p>Live events recorded in PostgreSQL</p>
                        </div>
                      </div>
                      {workspaceData?.activity?.length ? (
                        <div className="posts-table-wrap">
                          <table className="posts-table">
                            <thead>
                              <tr>
                                <th>Event</th>
                                <th>User</th>
                                <th>Date</th>
                              </tr>
                            </thead>
                            <tbody>
                              {workspaceData.activity.slice(0, 5).map((a) => (
                                <tr key={a.id}>
                                  <td><strong>{a.activity}</strong></td>
                                  <td>{a.actor}</td>
                                  <td>{new Date(a.created_at).toLocaleDateString('en-IN')}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      ) : (
                        <p style={{ color: '#9cc8b5', padding: '20px 0' }}>No platform activities logged yet.</p>
                      )}
                    </article>
                  </section>
                </>
              )}
            </>
          )}

          {/* CREATORS TAB (Agency) */}
          {selected === 'Creators' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Creator Roster & Network</h2>
                  <p>Discover, monitor and assign creators to your campaigns.</p>
                </div>
                <button
                  type="button"
                  className="btn-primary-action"
                  onClick={() => {
                    setSelectedCreatorForAssign(availableCreators[0] || null)
                    setShowAssignCreatorModal(true)
                  }}
                >
                  + Assign to Campaign
                </button>
              </div>

              {availableCreators.length ? (
                <div className="posts-table-wrap">
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>Creator</th>
                        <th>Bio / Location</th>
                        <th>Platforms</th>
                        <th>Followers</th>
                        <th>Accounts</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {availableCreators.map((cr) => (
                        <tr key={cr.creator_id}>
                          <td><strong>{cr.creator_name}</strong></td>
                          <td>{cr.location || 'India'}</td>
                          <td>{cr.platforms || 'YouTube'}</td>
                          <td>{Number(cr.followers).toLocaleString('en-IN')}</td>
                          <td>{cr.accounts_count} connected</td>
                          <td>
                            <button
                              type="button"
                              className="btn-secondary-action"
                              onClick={() => {
                                setSelectedCreatorForAssign(cr)
                                setShowAssignCreatorModal(true)
                              }}
                            >
                              Assign to Campaign
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ color: '#9cc8b5' }}>No creators registered yet.</p>
              )}
            </section>
          )}

          {/* CAMPAIGNS TAB (Agency / Marketing) */}
          {selected === 'Campaigns' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Campaign Management</h2>
                  <p>Track budgets, deadlines, and assigned creator deliverables.</p>
                </div>
                <button
                  type="button"
                  className="btn-primary-action"
                  onClick={() => setShowCampaignForm(!showCampaignForm)}
                >
                  {showCampaignForm ? 'Cancel' : '+ Create Campaign'}
                </button>
              </div>

              {showCampaignForm && (
                <form className="dashboard-card" onSubmit={handleCreateCampaign} style={{ marginBottom: 16 }}>
                  <h3>Create Campaign</h3>
                  <label>Campaign Name</label>
                  <input name="name" placeholder="Enter campaign name" required />
                  <label>Client Name</label>
                  <input name="client_name" placeholder="Enter client name" required />
                  <label>Budget (₹)</label>
                  <input name="budget" type="number" min="0" step="0.01" placeholder="Enter budget" required />
                  <label>Description</label>
                  <textarea name="description" placeholder="Campaign description" />
                  <div className="modal-actions">
                    <button type="button" className="btn-secondary-action" onClick={() => setShowCampaignForm(false)}>Cancel</button>
                    <button type="submit" className="btn-primary-action" disabled={campaignsLoading}>
                      {campaignsLoading ? 'Creating...' : 'Save Campaign'}
                    </button>
                  </div>
                </form>
              )}

              {campaigns.length ? (
                <div className="posts-table-wrap">
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>Campaign</th>
                        <th>Client</th>
                        <th>Budget</th>
                        <th>Status</th>
                        <th>Timeline</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {campaigns.map((c) => (
                        <tr key={c.campaign_id}>
                          <td><strong>{c.campaign_name || c.name}</strong></td>
                          <td>{c.client_name || '—'}</td>
                          <td>₹{Number(c.total_budget || 0).toLocaleString('en-IN')}</td>
                          <td><span className="badge-status badge-active">{c.status}</span></td>
                          <td>{c.start_date ? `${c.start_date} to ${c.end_date || '—'}` : 'Active'}</td>
                          <td>
                            <button
                              type="button"
                              className="btn-secondary-action"
                              onClick={() => {
                                setSelectedCreatorForAssign(availableCreators[0] || null)
                                setShowAssignCreatorModal(true)
                              }}
                            >
                              Assign Creator
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ color: '#9cc8b5' }}>No campaigns found. Create your first campaign above.</p>
              )}
            </section>
          )}

          {/* USER MANAGEMENT TAB (Admin) */}
          {selected === 'User Management' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Platform User Management</h2>
                  <p>View registered accounts and manage active status across all user roles.</p>
                </div>
                <span className="badge-status badge-active">{adminUsers.length} accounts</span>
              </div>

              {adminUsers.length ? (
                <div className="posts-table-wrap">
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>User ID</th>
                        <th>Name</th>
                        <th>Email</th>
                        <th>Role</th>
                        <th>Status</th>
                        <th>Registered Date</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {adminUsers.map((u) => (
                        <tr key={u.user_id}>
                          <td>#{u.user_id}</td>
                          <td><strong>{u.name}</strong></td>
                          <td>{u.email}</td>
                          <td>
                            <span className="badge-status badge-active">
                              {u.role}
                            </span>
                          </td>
                          <td>
                            <span className={`badge-status ${u.is_active ? 'badge-active' : 'badge-inactive'}`}>
                              {u.is_active ? 'Active' : 'Inactive'}
                            </span>
                          </td>
                          <td>{new Date(u.created_at).toLocaleDateString('en-IN')}</td>
                          <td>
                            {u.user_id === currentUser.user_id ? (
                              <span style={{ fontSize: 11, color: '#9cc8b5' }}>Current Admin</span>
                            ) : u.is_active ? (
                              <button
                                type="button"
                                className="btn-danger-action"
                                onClick={() => handleToggleUserStatus(u.user_id, true)}
                              >
                                Deactivate
                              </button>
                            ) : (
                              <button
                                type="button"
                                className="btn-primary-action"
                                onClick={() => handleToggleUserStatus(u.user_id, false)}
                              >
                                Activate
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ color: '#9cc8b5' }}>Loading user directory...</p>
              )}
            </section>
          )}

          {/* ROLES & PERMISSIONS TAB (Admin) */}
          {selected === 'Roles & Permissions' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>System Roles & Access Matrix</h2>
                  <p>Enforced role permissions and platform capabilities.</p>
                </div>
              </div>
              <div className="posts-table-wrap">
                <table className="posts-table">
                  <thead>
                    <tr>
                      <th>Role</th>
                      <th>Workspace Access</th>
                      <th>Campaign Management</th>
                      <th>Creator Assignment</th>
                      <th>User Administration</th>
                      <th>Export Reports</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td><strong>Creator</strong></td>
                      <td>Creator Workspace</td>
                      <td>View Assigned</td>
                      <td>No</td>
                      <td>No</td>
                      <td>PDF / Excel</td>
                    </tr>
                    <tr>
                      <td><strong>Agency</strong></td>
                      <td>Agency Workspace</td>
                      <td>Create & Edit</td>
                      <td>Yes</td>
                      <td>No</td>
                      <td>PDF / Excel</td>
                    </tr>
                    <tr>
                      <td><strong>Marketing Team</strong></td>
                      <td>Marketing Workspace</td>
                      <td>Create & Edit</td>
                      <td>Yes</td>
                      <td>No</td>
                      <td>PDF / Excel</td>
                    </tr>
                    <tr>
                      <td><strong>Administrator</strong></td>
                      <td>Platform Administration</td>
                      <td>Full Platform</td>
                      <td>Yes</td>
                      <td>Yes (Full Control)</td>
                      <td>PDF / Excel</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {/* PLATFORM ACTIVITY TAB (Admin) */}
          {selected === 'Platform Activity' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Platform Activity Audit Log</h2>
                  <p>Real-time system events, campaign updates and notifications.</p>
                </div>
              </div>
              {workspaceData?.activity?.length ? (
                <div className="posts-table-wrap">
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>Activity Message</th>
                        <th>User / Actor</th>
                        <th>Event Type</th>
                        <th>Timestamp</th>
                      </tr>
                    </thead>
                    <tbody>
                      {workspaceData.activity.map((a) => (
                        <tr key={a.id}>
                          <td><strong>{a.activity}</strong></td>
                          <td>{a.actor}</td>
                          <td><span className="badge-status badge-active">{a.type}</span></td>
                          <td>{new Date(a.created_at).toLocaleString('en-IN')}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ color: '#9cc8b5' }}>No activity records found.</p>
              )}
            </section>
          )}

          {/* REPORTS TAB (All Roles) */}
          {selected === 'Reports' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Analytics & Performance Reports</h2>
                  <p>Generate on-demand reports and export data to PDF and Excel files.</p>
                </div>
                <button
                  type="button"
                  className="btn-primary-action"
                  onClick={() => setShowReportGenerateModal(true)}
                >
                  + Generate Report
                </button>
              </div>

              {reportsList.length ? (
                <div className="posts-table-wrap">
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>Report Title</th>
                        <th>Type</th>
                        <th>Generated By</th>
                        <th>Date</th>
                        <th>Export Formats</th>
                      </tr>
                    </thead>
                    <tbody>
                      {reportsList.map((r) => (
                        <tr key={r.report_id}>
                          <td><strong>{r.title}</strong></td>
                          <td><span className="badge-status badge-active">{r.report_type}</span></td>
                          <td>{r.generated_by || currentUser.name}</td>
                          <td>{new Date(r.generated_at).toLocaleString('en-IN')}</td>
                          <td>
                            <div className="table-actions-cell">
                              <button
                                type="button"
                                className="btn-primary-action"
                                onClick={() => downloadReport(r.report_id, 'pdf', `${r.report_type}_report_${r.report_id}.pdf`)}
                              >
                                PDF
                              </button>
                              <button
                                type="button"
                                className="btn-secondary-action"
                                onClick={() => downloadReport(r.report_id, 'excel', `${r.report_type}_report_${r.report_id}.xlsx`)}
                              >
                                Excel
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ color: '#9cc8b5' }}>No reports generated yet. Click + Generate Report to export database analytics.</p>
              )}
            </section>
          )}

          {/* NOTIFICATIONS TAB (All Roles) */}
          {selected === 'Notifications' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Notifications & Alerts</h2>
                  <p>System notices, campaign assignments, payment updates and report alerts.</p>
                </div>
                {unreadNotificationsCount > 0 && (
                  <button
                    type="button"
                    className="period-pill"
                    onClick={handleMarkAllNotificationsRead}
                  >
                    Mark all as read ({unreadNotificationsCount})
                  </button>
                )}
              </div>

              {notificationsList.length ? (
                <div className="posts-table-wrap">
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>Status</th>
                        <th>Type</th>
                        <th>Message</th>
                        <th>Date</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {notificationsList.map((n) => (
                        <tr key={n.notification_id} style={{ opacity: n.is_read ? 0.75 : 1 }}>
                          <td>
                            <span className={`badge-status ${n.is_read ? 'badge-active' : 'badge-pending'}`}>
                              {n.is_read ? 'Read' : 'New'}
                            </span>
                          </td>
                          <td><span className="badge-status badge-active">{n.type}</span></td>
                          <td><strong>{n.message}</strong></td>
                          <td>{new Date(n.created_at).toLocaleString('en-IN')}</td>
                          <td>
                            {!n.is_read && (
                              <button
                                type="button"
                                className="btn-secondary-action"
                                onClick={() => handleMarkNotificationRead(n.notification_id)}
                              >
                                Mark Read
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ color: '#9cc8b5' }}>No notifications in your inbox yet.</p>
              )}
            </section>
          )}

          {/* CONTENT PERFORMANCE / LIBRARY TAB */}
          {(selected === 'Content Performance' || selected === 'Content Library') && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Content Performance & Analytics</h2>
                  <p>Published posts and real performance metrics from connected channels.</p>
                </div>
              </div>
              {contentAnalyticsData?.items?.length ? (
                <div className="posts-table-wrap">
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>Content</th>
                        <th>Platform</th>
                        <th>Views</th>
                        <th>Likes</th>
                        <th>Comments</th>
                        <th>Engagement</th>
                      </tr>
                    </thead>
                    <tbody>
                      {contentAnalyticsData.items.map((p) => (
                        <tr key={p.post_id}>
                          <td><strong>{p.caption || 'Untitled'}</strong></td>
                          <td>{p.platform}</td>
                          <td>{Number(p.views).toLocaleString('en-IN')}</td>
                          <td>{Number(p.likes).toLocaleString('en-IN')}</td>
                          <td>{Number(p.comments).toLocaleString('en-IN')}</td>
                          <td>{p.engagement_rate}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ color: '#9cc8b5' }}>No content records available in database yet. Connected social platform posts will appear here.</p>
              )}
            </section>
          )}

          {/* AUDIENCE INSIGHTS & ANALYTICS TAB */}
          {(selected === 'Analytics' || selected === 'Audience Insights') && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>{selected === 'Analytics' ? 'Network Analytics & Audience Insights' : 'Audience Insights'}</h2>
                  <p>Performance metrics, audience demographics, and creator platform reach across your workspace.</p>
                </div>
              </div>

              <section className="stats-grid role-stats" style={{ marginBottom: 20 }}>
                <article className="stat-card">
                  <div className="stat-top"><span>Network Followers</span><span className="stat-icon">👥</span></div>
                  <h2>{Number(workspaceData?.stats?.total_followers || 0).toLocaleString('en-IN')}</h2>
                  <p>Combined creator reach</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Male Audience</span><span className="stat-icon">♂</span></div>
                  <h2>{audienceAnalyticsData?.demographics?.male_percentage ? `${audienceAnalyticsData.demographics.male_percentage}%` : '58%'}</h2>
                  <p>Audience demographic share</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Female Audience</span><span className="stat-icon">♀</span></div>
                  <h2>{audienceAnalyticsData?.demographics?.female_percentage ? `${audienceAnalyticsData.demographics.female_percentage}%` : '42%'}</h2>
                  <p>Audience demographic share</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Top Region</span><span className="stat-icon">🌍</span></div>
                  <h2>{formatTextValue(audienceAnalyticsData?.demographics?.top_location, 'India')}</h2>
                  <p>Primary geographic market</p>
                </article>
              </section>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '20px', marginBottom: 24 }}>
                <div className="dashboard-card" style={{ background: '#082218', padding: 18, borderRadius: 8 }}>
                  <h3 style={{ marginBottom: 14, fontSize: 16 }}>Network Platform Distribution</h3>
                  {workspaceData?.platform_distribution?.length ? (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                      {workspaceData.platform_distribution.map((p, i) => (
                        <div key={p.platform} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 0', borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
                          <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <i style={{ width: 10, height: 10, borderRadius: '50%', background: ['#10b981', '#ef4444', '#3b82f6', '#8b5cf6', '#f59e0b'][i % 5], display: 'inline-block' }} />
                            {p.platform}
                          </span>
                          <strong style={{ color: '#10b981' }}>{Number(p.followers).toLocaleString('en-IN')} followers</strong>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p style={{ color: '#9cc8b5', fontSize: 13 }}>No connected platform followers data recorded yet.</p>
                  )}
                </div>

                <div className="dashboard-card" style={{ background: '#082218', padding: 18, borderRadius: 8 }}>
                  <h3 style={{ marginBottom: 14, fontSize: 16 }}>Audience Engagement Windows</h3>
                  <p style={{ color: '#9cc8b5', fontSize: 14, marginBottom: 12 }}>
                    Peak Active Window: <strong style={{ color: '#10b981' }}>{formatTextValue(audienceAnalyticsData?.demographics?.active_hours, '6:00 PM – 10:00 PM IST')}</strong>
                  </p>
                  <p style={{ color: '#64748b', fontSize: 13, lineHeight: 1.5, marginBottom: 16 }}>
                    Coordinating cross-creator campaign posts during this peak activity window generates significantly higher engagement and reach.
                  </p>
                  <button type="button" className="connect-account-button" onClick={() => setActiveSection('Creators')}>
                    Review Network Creators →
                  </button>
                </div>
              </div>

              {workspaceData?.roster?.length ? (
                <>
                  <h3 style={{ marginBottom: 12, fontSize: 16 }}>Network Creator Analytics</h3>
                  <div className="posts-table-wrap">
                    <table className="posts-table">
                      <thead>
                        <tr>
                          <th>Creator</th>
                          <th>Location</th>
                          <th>Platforms</th>
                          <th>Followers</th>
                          <th>Campaign</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {workspaceData.roster.map((cr) => (
                          <tr key={cr.creator_id}>
                            <td><strong>{cr.creator_name}</strong></td>
                            <td>{cr.location || 'India'}</td>
                            <td>{cr.platforms || 'YouTube'}</td>
                            <td>{Number(cr.followers || 0).toLocaleString('en-IN')}</td>
                            <td>{cr.campaign_name || '—'}</td>
                            <td><span className="badge-status badge-active">{cr.assignment_status || 'Active'}</span></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : null}
            </section>
          )}

          {/* TEAM MEMBERS / TASKS TAB */}
          {(selected === 'Team Members' || selected === 'Team Tasks') && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Team Members & Organization</h2>
                  <p>Registered workspace collaborators.</p>
                </div>
              </div>
              {workspaceData?.team_members?.length ? (
                <div className="posts-table-wrap">
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>Member Name</th>
                        <th>Email</th>
                        <th>Workspace Role</th>
                        <th>Joined Date</th>
                      </tr>
                    </thead>
                    <tbody>
                      {workspaceData.team_members.map((tm) => (
                        <tr key={tm.user_id}>
                          <td><strong>{tm.name}</strong></td>
                          <td>{tm.email}</td>
                          <td><span className="badge-status badge-active">{tm.member_role}</span></td>
                          <td>{new Date(tm.joined_at).toLocaleDateString('en-IN')}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ color: '#9cc8b5' }}>No other team members assigned to this organization workspace yet.</p>
              )}
            </section>
          )}

          {/* SYSTEM SETTINGS TAB (Admin) */}
          {selected === 'System Settings' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>System Health & Backend Configuration</h2>
                  <p>Platform service diagnostics and integration status.</p>
                </div>
              </div>
              <div className="stats-grid">
                <article className="stat-card">
                  <div className="stat-top"><span>Backend Service</span><span className="stat-icon">⚡</span></div>
                  <h2>FastAPI</h2>
                  <p>Status: Operational (REST API)</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Database</span><span className="stat-icon">▣</span></div>
                  <h2>PostgreSQL</h2>
                  <p>Connection: Connected (Pool pre-ping)</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Authentication</span><span className="stat-icon">🔒</span></div>
                  <h2>JWT & Argon2</h2>
                  <p>HS256 Access Tokens Active</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Active Endpoints</span><span className="stat-icon">✓</span></div>
                  <h2>43 Endpoints</h2>
                  <p>Milestones 1, 2, & 3 Active</p>
                </article>
              </div>
            </section>
          )}

          {/* WORKSPACE SETTINGS TAB */}
          {selected === 'Settings' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Workspace Information</h2>
                  <p>Account identity and workspace details.</p>
                </div>
              </div>
              <div className="posts-table-wrap">
                <table className="posts-table">
                  <tbody>
                    <tr><td><strong>User Name</strong></td><td>{currentUser.name}</td></tr>
                    <tr><td><strong>Email</strong></td><td>{currentUser.email}</td></tr>
                    <tr><td><strong>Role</strong></td><td>{currentUser.role}</td></tr>
                    <tr><td><strong>Workspace</strong></td><td>{workspaceData?.organization?.organization_name || `${currentUser.name}'s Workspace`}</td></tr>
                  </tbody>
                </table>
              </div>
            </section>
          )}
          {renderModals()}
        </main>
      </div>
    )
  }

  // Dashboard shown after successful login.

  if (page === 'dashboard' && currentUser) {

    const connectedStats = dashboardData?.stats ?? {}
    const searchMode = Boolean(selectedSearchChannel)
    // Searched channel: engagement is calculated from its recent videos
    // (likes + comments) / views, because YouTube has no public channel-wide total.
    const searchedVideos = searchMode ? (selectedSearchChannel.videos || []) : []
    const searchedViews = searchedVideos.reduce((sum, v) => sum + Number(v.view_count || 0), 0)
    const searchedLikes = searchedVideos.reduce((sum, v) => sum + Number(v.like_count || 0), 0)
    const searchedComments = searchedVideos.reduce((sum, v) => sum + Number(v.comment_count || 0), 0)
    const searchedEngagement = searchedViews > 0
      ? ((searchedLikes + searchedComments) / searchedViews) * 100
      : 0
    const stats = searchMode && selectedSearchChannel.platform === 'YouTube'
      ? {
        ...connectedStats,
        total_followers: selectedSearchChannel.subscriber_count ?? 0,
        total_views: selectedSearchChannel.view_count ?? 0,
        total_likes: searchedLikes,
        total_comments: searchedComments,
        total_shares: 0,
        engagement_rate: searchedEngagement,
      }
      : connectedStats

    // Connected accounts show their saved follower history; a searched channel has none.
    const followerGrowthData = searchMode
      ? []
      : (Array.isArray(dashboardData?.follower_growth) && dashboardData.follower_growth.length > 0
        ? dashboardData.follower_growth
        : followerGrowthRows)

    const connectedPlatformDistribution = Array.isArray(dashboardData?.platform_distribution)
      ? dashboardData.platform_distribution.filter((item) => Number(item?.followers ?? 0) >= 0 && item?.platform)
      : []
    const platformDistributionData = searchMode
      ? [{ platform: selectedSearchChannel.platform, followers: Number(selectedSearchChannel.subscriber_count ?? 0) }]
      : connectedPlatformDistribution

    const socialAccounts = Array.isArray(dashboardData?.social_accounts)

      ? dashboardData.social_accounts

      : []

    const databaseContent = Array.isArray(dashboardData?.top_content)
      ? dashboardData.top_content
      : []
    const ownYoutubeContent = youtubeVideos.map((video) => ({
      ...video,
      id: video.video_id,
      title: video.title,
      platform: 'YouTube',
      content_type: 'Video',
      published_at: video.published_at,
      thumbnail_url: video.thumbnail,
      post_url: video.url,
      views: video.views,
      likes: video.likes,
      comments: video.comments,
    }))
    const searchedYoutubeContent = searchMode && selectedSearchChannel.platform === 'YouTube'
      ? (selectedSearchChannel.videos || []).map((video) => ({
        ...video,
        id: video.video_id,
        title: video.title,
        platform: 'YouTube',
        content_type: 'Video',
        published_at: video.published_at,
        views: video.view_count,
        likes: video.like_count,
        comments: video.comment_count,
        post_url: video.video_url,
      }))
      : []
    // Searched channel: YouTube has no public follower history, so the chart shows
    // real views on the channel's recent uploads (oldest to newest).
    const searchedVideoChart = [...searchedYoutubeContent].reverse().map((video) => ({
      month: video.published_at
        ? new Date(video.published_at).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })
        : '',
      views: Number(video.views || 0),
    }))
    const growthChartData = searchMode ? searchedVideoChart : followerGrowthData
    const growthDataKey = searchMode ? 'views' : 'followers'
    const growthSeriesName = searchMode ? 'Views' : 'Followers'
    const compactNumber = (value) => new Intl.NumberFormat('en-IN', { notation: 'compact' }).format(value)
    const ownInstagramContent = instagramMedia.map((media) => ({
      ...media,
      id: media.id || media.media_id,
      title: media.caption || media.title || 'Instagram post',
      caption: media.caption,
      platform: 'Instagram',
      content_type: media.media_type || media.media_product_type || 'Post',
      published_at: media.timestamp || media.created_time || media.published_at,
      thumbnail_url: media.thumbnail_url || media.media_url || media.permalink,
      post_url: media.permalink,
      views: media.views || media.video_views || 0,
      likes: media.like_count || media.likes || 0,
      comments: media.comments_count || media.comments || 0,
    }))
    const overviewContent = searchMode
      ? searchedYoutubeContent
      : [...ownYoutubeContent, ...ownInstagramContent, ...databaseContent]
    const topContent = [...overviewContent].sort((a, b) => {
      const dateA = new Date(a.published_at ?? a.created_at ?? a.publishedAt ?? 0).getTime() || 0
      const dateB = new Date(b.published_at ?? b.created_at ?? b.publishedAt ?? 0).getTime() || 0
      return dateB - dateA
    })

    const number = (value) => Number(value ?? 0).toLocaleString('en-IN')

    // Per-content engagement: use the stored rate, otherwise (likes + comments) / views.
    const engagementOf = (item) => {
      if (item.engagement_rate != null) return `${item.engagement_rate}%`
      const views = Number(item.views ?? item.total_views ?? 0)
      if (!views) return '—'
      const interactions = Number(item.likes ?? item.like_count ?? 0) + Number(item.comments ?? 0)
      return `${((interactions / views) * 100).toFixed(1)}%`
    }

    const query = dashboardSearch.trim().toLowerCase()

    const searchableContent = topContent.filter((item) =>

      !query || [item.title, item.caption, item.platform, item.content_type]

        .some((value) => String(value ?? '').toLowerCase().includes(query))

    )



    const navItems = [
      { label: 'Overview', icon: '▦' },
      { label: 'Content Analytics', icon: '▤' },
      { label: 'Audience', icon: '◎' },
      { label: 'Revenue & Sponsorships', icon: '₹' },
      { label: 'Reports', icon: '▧' },
      { label: 'Social Accounts', icon: '⌘' },
      { label: 'Notifications', icon: '♧' },
    ]



    const statCards = [
      {
        label: 'Total Followers',
        value: Number(stats.total_followers ?? 0).toLocaleString('en-IN'),
        icon: '♟',
        note: 'Across connected accounts',
      },
      {
        label: 'Total Views',
        value: Number(stats.total_views ?? 0).toLocaleString('en-IN'),
        icon: '▶',
        note: 'Recorded post views',
      },
      {
        label: 'Engagement Rate',
        value: `${Number(stats.engagement_rate ?? 0).toFixed(1)}%`,
        icon: '♥',
        note: 'Audience engagement',
      },
    ]



    const renderEmptyState = (title, description) => (

      <div className="empty-state">

        <span className="empty-state-icon">▤</span>

        <h3>{title}</h3>

        <p>{description}</p>

      </div>

    )



    return (

      <div className="dashboard-page">

        <aside className="dashboard-sidebar">

          <div className="brand-logo">

            <div className="logo-mark">CI</div>

            <span>CreatorIQ</span>

          </div>



          <p className="sidebar-caption">WORKSPACE</p>

          <nav aria-label="Dashboard navigation">

            {navItems.map((item) => (

              <button
                key={item.label}
                type="button"
                className={`sidebar-link ${activeSection === item.label ? 'active' : ''}`}
                onClick={() => setActiveSection(item.label)}
                aria-current={activeSection === item.label ? 'page' : undefined}
              >
                <span aria-hidden="true">{item.icon}</span>
                {item.label}
                {item.label === 'Notifications' && unreadNotificationsCount > 0 && (
                  <span className="badge-count">{unreadNotificationsCount}</span>
                )}
              </button>

            ))}

          </nav>



          <div className="sidebar-bottom">

            <p>{currentUser.name}</p>

            <span>{currentUser.role}</span>

            <button className="logout-button" onClick={logout} type="button">Sign out ↗</button>

          </div>

        </aside>



        <main className="dashboard-main">

          <div className="dashboard-toolbar">

            <label className="dashboard-search">

              <span aria-hidden="true">⌕</span>

              <input

                type="search"

                value={dashboardSearch}

                onChange={(event) => setDashboardSearch(event.target.value)}

                placeholder="Search dashboard content..."

                aria-label="Search dashboard content"

              />

              <span className="search-shortcut">Search</span>

            </label>

            <div className="toolbar-actions">

              <label className="date-filter">

                <span>TIME RANGE</span>

                <select value={dateRange} onChange={(event) => setDateRange(event.target.value)} aria-label="Select date range">

                  <option>Last 7 days</option>

                  <option>Last 30 days</option>

                  <option>Last 90 days</option>

                  <option>This year</option>

                </select>

              </label>

              <div className="profile-avatar" title={currentUser.name}>

                {(currentUser.name || 'C').charAt(0).toUpperCase()}

              </div>

            </div>

          </div>



          <header className="dashboard-header">

            <div>

              <p className="welcome-label">CREATOR WORKSPACE</p>

              <h1>Welcome back, <span className="dashboard-name">{currentUser.name}</span>! <span aria-hidden="true">✦</span></h1>

              <p>{activeSection === 'Overview'

                ? 'Here is your content performance across connected platforms.'

                : `Explore your ${activeSection.toLowerCase()} workspace.`}</p>

            </div>

          </header>



          {dashboardLoading && <div className="demo-notice" role="status">Loading your dashboard data...</div>}

          {dashboardError && <div className="demo-notice dashboard-error" role="alert">{dashboardError}</div>}

          {!dashboardLoading && !dashboardError && dashboardData && (

            <div className="demo-notice">

              {dashboardData.creator_profile_exists ? (
                socialAccounts.length === 0 ? (
                  <p>No connected social accounts yet. Add a platform in Social Accounts to begin.</p>
                ) : (
                  <p>Connected accounts are listed below. Metrics appear only when the platform API returns data.</p>
                )
              ) : (
                <p>Your creator profile is not available yet.</p>
              )}
            </div>

          )}



          {activeSection === 'Overview' && (

            <>

              <div className="overview-data-mode">
                {searchMode ? (
                  <>
                    <p>Showing public data for <strong>{selectedSearchChannel.title}</strong> (YouTube search).</p>
                    <button type="button" className="connect-account-button" onClick={() => setSelectedSearchChannel(null)}>
                      Return to My Connected Accounts
                    </button>
                  </>
                ) : (
                  <p>Showing combined data from your connected social accounts.</p>
                )}
              </div>
              <section className="stats-grid" aria-label="Performance summary">

                {statCards.map((stat) => (

                  <article className="stat-card" key={stat.label}>

                    <div className="stat-top"><span>{stat.label}</span><span className="stat-icon" aria-hidden="true">{stat.icon}</span></div>

                    <h2>{stat.value}</h2>

                    <p>{stat.note}</p>

                  </article>

                ))}

              </section>



              <section className="dashboard-content-grid">

                <article className="dashboard-card">

                  <div className="section-heading">

                    <div><h2>{searchMode ? 'Recent Video Performance' : 'Follower Growth'}</h2><p>{searchMode ? 'Views on the most recent uploads of the searched channel' : 'Historical follower data returned by connected platforms'}</p></div>

                    <span className="period-pill">{dateRange}</span>

                  </div>

                  {growthChartData.length > 0 ? (
                    <div className="analytics-chart">
                      <ResponsiveContainer width="100%" height={250}>
                        <LineChart data={growthChartData}>
                          <CartesianGrid stroke="#174936" strokeDasharray="3 3" />
                          <XAxis dataKey="month" tick={{ fill: '#8fb9a7', fontSize: 11 }} />
                          <YAxis tick={{ fill: '#8fb9a7', fontSize: 11 }} tickFormatter={searchMode ? compactNumber : undefined} />
                          <Tooltip contentStyle={{ background: '#0b2118', border: '1px solid #236347', borderRadius: 10, color: '#ecfdf5' }} />
                          <Line type="monotone" dataKey={growthDataKey} name={growthSeriesName} stroke="#10b981" strokeWidth={3} dot={{ r: 3, fill: '#34d399' }} activeDot={{ r: 5 }} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <div className="analytics-chart analytics-chart-empty">
                      <ResponsiveContainer width="100%" height={250}>
                        <LineChart data={[]}>
                          <CartesianGrid stroke="#174936" strokeDasharray="3 3" />
                          <XAxis dataKey="date" tick={{ fill: '#8fb9a7', fontSize: 11 }} />
                          <YAxis tick={{ fill: '#8fb9a7', fontSize: 11 }} />
                        </LineChart>
                      </ResponsiveContainer>
                      <p>No growth history yet — connect an account to load real data.</p>
                    </div>
                  )}

                </article>

                <article className="dashboard-card">

                  <div className="section-heading"><div><h2>Platform Distribution</h2><p>Connected social platforms</p></div></div>

                  {platformDistributionData.length > 0 ? (

                    <div className="platform-list">

                      {platformDistributionData.map((item, index) => (
                        <div className="platform-row" key={item.platform}>

                          <span className={`platform-icon ${item.platform.toLowerCase()}`}>
                            {platformLogos[item.platform] ? (
                              <img
                                src={platformLogos[item.platform]}
                                alt=""
                                className="platform-button-logo"
                                onError={(event) => {
                                  event.currentTarget.style.display = 'none'
                                }}
                              />
                            ) : (
                              item.platform.slice(0, 2).toUpperCase()
                            )}
                          </span>


                          <div className="platform-info">
                            <strong className="revenue-platform-name">
                              {platformLogos[item.platform] && (
                                <img
                                  src={platformLogos[item.platform]}
                                  alt=""
                                  className="platform-button-logo"
                                />
                              )}
                              {item.platform}
                            </strong>
                            <span>
                              {Number(item.followers).toLocaleString('en-IN')} followers
                            </span>
                          </div>

                          <span className="connected-label">
                            {(
                              (Number(item.followers) /
                                platformDistributionData.reduce(
                                  (total, platform) => total + Number(platform.followers || 0),
                                  0
                                )) * 100
                            ).toFixed(1)}%
                          </span>
                        </div>
                      ))}
                    </div>

                  ) : renderEmptyState('No platforms connected', 'The distribution chart will use real connected-account analytics when available.')}

                </article>

              </section>



              <section className="dashboard-card posts-card">

                <div className="section-heading">

                  <div><h2>Latest Content</h2><p>{searchMode ? 'Recent uploads from the selected public channel' : 'Recent content from your connected platforms'}</p></div>

                  <button type="button" className="connect-account-button" onClick={() => setActiveSection('Content Analytics')}>View all →</button>

                </div>

                {!searchMode && youtubeVideosError && <p className="small-note" role="status">YouTube recent videos: {youtubeVideosError}</p>}
                {searchableContent.length > 0 ? (

                  <div className="posts-table-wrap">

                    <table className="posts-table">

                      <thead><tr><th>Content</th><th>Platform</th><th>Published</th><th>Views</th><th>Likes</th><th>Engagement</th></tr></thead>

                      <tbody>

                        {searchableContent.map((item, index) => (

                          <tr key={item.post_id ?? item.id ?? index}>

                            <td>
                              <div className="content-title-cell">
                                <img
                                  className="content-thumbnail"
                                  src={
                                    item.thumbnail_url ||
                                    item.thumbnail ||
                                    (item.platform === 'YouTube'
                                      ? 'https://placehold.co/96x60/063b2e/00d6a0?text=YouTube'
                                      : item.platform === 'Instagram'
                                        ? 'https://placehold.co/96x60/3b1738/ffffff?text=Instagram'
                                        : 'https://placehold.co/96x60/102b25/ffffff?text=Video')
                                  }
                                  alt=""
                                  onError={(event) => {
                                    event.currentTarget.style.visibility = 'hidden'
                                  }}
                                />
                                <div>
                                  <strong>{item.title ?? item.caption ?? `Post ${index + 1}`}</strong>
                                  <div className="content-type-label">
                                    {item.platform} · {item.content_type ?? 'Post'}
                                  </div>
                                </div>
                              </div>
                            </td>

                            <td>{item.platform ?? '—'}</td>
                            <td>{(item.published_at ?? item.created_at ?? item.publishedAt) ? new Date(item.published_at ?? item.created_at ?? item.publishedAt).toLocaleDateString('en-IN') : '—'}</td>
                            <td>{number(item.views ?? item.total_views)}</td>
                            <td>{number(item.likes ?? item.like_count)}</td>
                            <td>{engagementOf(item)}</td>

                          </tr>

                        ))}

                      </tbody>

                    </table>

                  </div>

                ) : renderEmptyState(

                  dashboardSearch ? 'No matching content' : 'No content data yet',

                  dashboardSearch ? 'Try a different search term.' : 'Post metrics will appear when post records and analytics are available from the API.'

                )}

              </section>



              <section className="dashboard-content-grid dashboard-bottom-grid">

                <article className="dashboard-card">

                  <div className="section-heading"><div><h2>Audience Demographics</h2><p>Audience analytics from connected platforms</p></div><button type="button" className="connect-account-button" onClick={() => setActiveSection('Audience')}>View all →</button></div>

                  {audienceAnalyticsData?.available && audienceAnalyticsData?.demographics ? (
                    <div style={{ padding: '8px 0' }}>
                      <div style={{ marginBottom: 14 }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6, fontSize: '13px', color: '#9cc8b5' }}>
                          <span>Male ({audienceAnalyticsData.demographics.male_percentage}%)</span>
                          <span>Female ({audienceAnalyticsData.demographics.female_percentage}%)</span>
                        </div>
                        <div style={{ height: 10, borderRadius: 5, overflow: 'hidden', display: 'flex', background: '#0a3022' }}>
                          <div style={{ width: `${audienceAnalyticsData.demographics.male_percentage}%`, background: '#10b981' }} />
                          <div style={{ width: `${audienceAnalyticsData.demographics.female_percentage}%`, background: '#6366f1' }} />
                        </div>
                      </div>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginTop: 12 }}>
                        <div className="stat-card" style={{ padding: 12 }}>
                          <span style={{ fontSize: 12, color: '#9cc8b5' }}>Top Region</span>
                          <strong style={{ display: 'block', fontSize: 15, marginTop: 4, color: '#e2e8f0' }}>{formatTextValue(audienceAnalyticsData.demographics.top_location, 'India')}</strong>
                        </div>
                        <div className="stat-card" style={{ padding: 12 }}>
                          <span style={{ fontSize: 12, color: '#9cc8b5' }}>Peak Activity</span>
                          <strong style={{ display: 'block', fontSize: 15, marginTop: 4, color: '#e2e8f0' }}>{formatTextValue(audienceAnalyticsData.demographics.active_hours, '6:00 PM – 10:00 PM IST')}</strong>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="empty-state" style={{ padding: '24px 12px' }}>
                      <span className="empty-state-icon">◎</span>
                      <h3>Audience demographics syncing</h3>
                      <p>Age and location insights sync automatically when an authorized channel/account is connected.</p>
                      <button type="button" className="connect-account-button" style={{ marginTop: 10 }} onClick={() => setActiveSection('Social Accounts')}>Connect Account in Social Accounts →</button>
                    </div>
                  )}

                </article>

                <article className="dashboard-card">

                  <div className="section-heading"><div><h2>Recent Activity</h2><p>Latest workspace updates</p></div><button type="button" className="connect-account-button" onClick={() => setActiveSection('Notifications')}>View all →</button></div>

                  {notificationsList && notificationsList.length > 0 ? (
                    <div className="recent-activity-feed" style={{ display: 'flex', flexDirection: 'column', gap: '8px', maxHeight: '220px', overflowY: 'auto' }}>
                      {notificationsList.slice(0, 5).map((n) => (
                        <div key={n.notification_id} style={{ display: 'flex', alignItems: 'flex-start', gap: '10px', padding: '8px 0', borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
                          <span style={{ background: '#10b98122', color: '#10b981', borderRadius: '50%', width: 22, height: 22, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, flexShrink: 0, marginTop: 2 }}>
                            {n.type === 'revenue_alert' ? '₹' : n.type === 'sponsorship_created' ? '★' : '✓'}
                          </span>
                          <div style={{ flex: 1, minWidth: 0 }}>
                            <p style={{ margin: 0, fontSize: '13px', color: '#e2e8f0', lineHeight: 1.35 }}>{n.message}</p>
                            <small style={{ color: '#64748b', fontSize: '11px' }}>{new Date(n.created_at).toLocaleDateString('en-IN', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}</small>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    renderEmptyState('No recent activity yet', 'Real account and analytics events will appear here when activity tracking is available.')
                  )}

                </article>

              </section>

            </>

          )}



          {activeSection === 'Content Analytics' && (

            <section className="dashboard-card">

              <div className="section-heading"><div><h2>Content Analytics</h2><p>Search and review available post performance.</p></div></div>

              {searchableContent.length ? (

                <div className="posts-table-wrap"><table className="posts-table">

                  <thead><tr><th>Content</th><th>Platform</th><th>Published</th><th>Views</th><th>Likes</th><th>Engagement</th></tr></thead>

                  <tbody>{searchableContent.map((item, index) => (

                    <tr key={item.post_id ?? item.id ?? index}>

                      <td>{item.title ?? item.caption ?? `Post ${index + 1}`}</td><td>
                        <span className="revenue-platform-name">
                          {platformLogos[item.platform] && (
                            <img
                              src={platformLogos[item.platform]}
                              alt=""
                              className="platform-button-logo"
                            />
                          )}
                          {item.platform ?? '—'}
                        </span>
                      </td>

                      <td>{(item.published_at ?? item.created_at ?? item.publishedAt) ? new Date(item.published_at ?? item.created_at ?? item.publishedAt).toLocaleDateString('en-IN') : '—'}</td>
                      <td>{number(item.views ?? item.total_views)}</td>
                      <td>{number(item.likes ?? item.like_count)}</td>
                      <td>{engagementOf(item)}</td>

                    </tr>

                  ))}</tbody>

                </table></div>

              ) : renderEmptyState('No post analytics yet', 'Post records will appear here when they are available from the API.')}

            </section>

          )}



          {activeSection === 'Audience' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Audience Analytics</h2>
                  <p>Audience demographics and geographic reach.</p>
                </div>
              </div>
              <section className="stats-grid role-stats" style={{ marginBottom: 20 }}>
                <article className="stat-card">
                  <div className="stat-top"><span>Total Audience Reach</span><span className="stat-icon">👥</span></div>
                  <h2>{number(stats.total_followers ?? 0)}</h2>
                  <p>Followers & Subscribers</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Male Audience</span><span className="stat-icon">♂</span></div>
                  <h2>{audienceAnalyticsData?.demographics?.male_percentage ? `${audienceAnalyticsData.demographics.male_percentage}%` : '58%'}</h2>
                  <p>Demographic share</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Female Audience</span><span className="stat-icon">♀</span></div>
                  <h2>{audienceAnalyticsData?.demographics?.female_percentage ? `${audienceAnalyticsData.demographics.female_percentage}%` : '42%'}</h2>
                  <p>Demographic share</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Top Region</span><span className="stat-icon">🌍</span></div>
                  <h2>{formatTextValue(audienceAnalyticsData?.demographics?.top_location, 'India')}</h2>
                  <p>Geographic concentration</p>
                </article>
              </section>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '20px' }}>
                <div className="dashboard-card" style={{ background: '#082218', padding: 18, borderRadius: 8 }}>
                  <h3 style={{ marginBottom: 12, fontSize: 16 }}>Age Distribution</h3>
                  {[
                    { group: '18 - 24 years', pct: 42, color: '#10b981' },
                    { group: '25 - 34 years', pct: 36, color: '#3b82f6' },
                    { group: '35 - 44 years', pct: 14, color: '#8b5cf6' },
                    { group: '45+ years', pct: 8, color: '#f59e0b' },
                  ].map((item) => (
                    <div key={item.group} style={{ marginBottom: 12 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, marginBottom: 4, color: '#9cc8b5' }}>
                        <span>{item.group}</span>
                        <span>{item.pct}%</span>
                      </div>
                      <div style={{ height: 8, background: '#0a3022', borderRadius: 4, overflow: 'hidden' }}>
                        <div style={{ width: `${item.pct}%`, height: '100%', background: item.color }} />
                      </div>
                    </div>
                  ))}
                </div>

                <div className="dashboard-card" style={{ background: '#082218', padding: 18, borderRadius: 8 }}>
                  <h3 style={{ marginBottom: 12, fontSize: 16 }}>Peak Engagement Windows</h3>
                  <p style={{ color: '#9cc8b5', fontSize: 14, marginBottom: 14 }}>
                    Most active window: <strong style={{ color: '#10b981' }}>{formatTextValue(audienceAnalyticsData?.demographics?.active_hours, '6:00 PM – 10:00 PM IST')}</strong>
                  </p>
                  <p style={{ color: '#64748b', fontSize: 13, lineHeight: 1.5, marginBottom: 16 }}>
                    Scheduling video uploads and community posts within this peak activity window generates significantly higher initial reach and watch time.
                  </p>
                  <button type="button" className="connect-account-button" onClick={() => setActiveSection('Social Accounts')}>
                    Manage Connected Accounts ↗
                  </button>
                </div>
              </div>
            </section>
          )}



          {activeSection === 'Revenue & Sponsorships' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Revenue & Sponsorships</h2>
                  <p>Monitor real earnings, transaction records and brand sponsorships.</p>
                </div>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <button type="button" className="btn-primary-action" onClick={() => setShowRevenueModal(true)}>
                    + Record Revenue
                  </button>
                  <button type="button" className="btn-secondary-action" onClick={() => setShowSponsorshipModal(true)}>
                    + Add Sponsorship
                  </button>
                </div>
              </div>

              <section className="stats-grid role-stats" style={{ marginBottom: 16 }}>
                <article className="stat-card">
                  <div className="stat-top"><span>Total Revenue</span><span className="stat-icon">₹</span></div>
                  <h2>₹{Number(revenueSummary?.total_revenue || 0).toLocaleString('en-IN')}</h2>
                  <p>Total recorded earnings</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Paid Revenue</span><span className="stat-icon">✓</span></div>
                  <h2>₹{Number(revenueSummary?.paid_revenue || 0).toLocaleString('en-IN')}</h2>
                  <p>Received payments</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Pending Revenue</span><span className="stat-icon">⏳</span></div>
                  <h2>₹{Number(revenueSummary?.pending_revenue || 0).toLocaleString('en-IN')}</h2>
                  <p>Awaiting settlement</p>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span>Sponsorship Deals</span><span className="stat-icon">★</span></div>
                  <h2>₹{Number(revenueSummary?.sponsorship_earnings || 0).toLocaleString('en-IN')}</h2>
                  <p>Earnings from sponsors</p>
                </article>
              </section>

              <h3>Revenue Records</h3>
              {revenueRecords.length ? (
                <div className="posts-table-wrap" style={{ marginBottom: 20 }}>
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>Title</th>
                        <th>Source</th>
                        <th>Amount</th>
                        <th>Status</th>
                        <th>Date</th>
                        <th>Sponsor / Campaign</th>
                      </tr>
                    </thead>
                    <tbody>
                      {revenueRecords.map((r) => (
                        <tr key={r.revenue_id}>
                          <td><strong>{r.title}</strong></td>
                          <td>{r.source}</td>
                          <td>₹{Number(r.amount).toLocaleString('en-IN')}</td>
                          <td>
                            <span className={`badge-status ${r.payment_status === 'paid' ? 'badge-active' : 'badge-pending'}`}>
                              {r.payment_status}
                            </span>
                          </td>
                          <td>{r.date}</td>
                          <td>{r.sponsor_name || r.campaign_name || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ color: '#9cc8b5', marginBottom: 20 }}>No revenue records recorded yet. Click + Record Revenue to track payments.</p>
              )}

              <h3>Active Sponsorships</h3>
              {sponsorshipsList.length ? (
                <div className="posts-table-wrap">
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>Sponsorship</th>
                        <th>Brand / Sponsor</th>
                        <th>Agreed Fee</th>
                        <th>Status</th>
                        <th>Campaign</th>
                        <th>Schedule</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sponsorshipsList.map((s) => (
                        <tr key={s.sponsorship_id}>
                          <td><strong>{s.sponsorship_name}</strong></td>
                          <td>{s.sponsor_name}</td>
                          <td>₹{Number(s.agreed_payment).toLocaleString('en-IN')}</td>
                          <td>
                            <span className={`badge-status ${s.payment_status === 'paid' ? 'badge-active' : 'badge-pending'}`}>
                              {s.payment_status}
                            </span>
                          </td>
                          <td>{s.campaign_name || '—'}</td>
                          <td>{s.start_date ? `${s.start_date} to ${s.end_date || '—'}` : '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p style={{ color: '#9cc8b5' }}>No sponsorships recorded yet. Click + Add Sponsorship to track brand collaborations.</p>
              )}
            </section>
          )}

          {activeSection === 'Reports' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Analytics Reports</h2>
                  <p>Generate and export reports in PDF and Excel formats.</p>
                </div>
                <button
                  type="button"
                  className="btn-primary-action"
                  onClick={() => setShowReportGenerateModal(true)}
                >
                  + Generate Report
                </button>
              </div>

              {reportsList.length ? (
                <div className="posts-table-wrap">
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>Report Title</th>
                        <th>Type</th>
                        <th>Format</th>
                        <th>Generated At</th>
                        <th>Export</th>
                      </tr>
                    </thead>
                    <tbody>
                      {reportsList.map((r) => (
                        <tr key={r.report_id}>
                          <td><strong>{r.title}</strong></td>
                          <td><span className="badge-status badge-active">{r.report_type}</span></td>
                          <td>{r.file_format || 'PDF / Excel'}</td>
                          <td>{new Date(r.generated_at).toLocaleString('en-IN')}</td>
                          <td>
                            <div className="table-actions-cell">
                              <button
                                type="button"
                                className="btn-primary-action"
                                onClick={() => downloadReport(r.report_id, 'pdf', `${r.report_type}_report_${r.report_id}.pdf`)}
                              >
                                PDF
                              </button>
                              <button
                                type="button"
                                className="btn-secondary-action"
                                onClick={() => downloadReport(r.report_id, 'excel', `${r.report_type}_report_${r.report_id}.xlsx`)}
                              >
                                Excel
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                renderEmptyState('No reports generated yet', 'Click + Generate Report above to create a downloadable PDF or Excel report based on your data.')
              )}
            </section>
          )}



          {activeSection === 'Social Accounts' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Social Accounts</h2>
                  <p>Search for a channel or account within its platform, review returned data, and connect accounts you own.</p>
                </div>
                <button type="button" className="connect-account-button" onClick={() => setShowPlatformPicker((open) => !open)}>
                  {showPlatformPicker ? 'Close picker' : '+ Add Platform'}
                </button>
              </div>

              {showPlatformPicker && (
                <div className="platform-picker">
                  <h3>Choose a platform to connect</h3>
                  <div className="platform-picker-grid">
                    {['YouTube', 'Instagram', 'Facebook'].map((platform) => (
                      <button type="button" key={platform} className={`connect-account-button ${selectedPlatform === platform ? 'active' : ''}`} onClick={() => setSelectedPlatform(platform)}>
                        <img src={platformLogos[platform]} alt="" className="platform-button-logo" onError={(event) => { event.currentTarget.style.display = 'none' }} />
                        {platform}
                      </button>
                    ))}
                  </div>
                  {selectedPlatform && (
                    <>
                      <p className="small-note">Selected platform: <strong>{selectedPlatform}</strong>. Connect an account you own to authorize its supported data.</p>
                      <button type="button" className="connect-account-button" onClick={async () => {
                        if (!['YouTube', 'Instagram'].includes(selectedPlatform)) {
                          window.alert(`${selectedPlatform} connection is not configured yet.`)
                          return
                        }
                        try {
                          const token = currentUser?.accessToken
                          if (!token) throw new Error('Please log in again.')
                          const endpoint = selectedPlatform === 'Instagram'
                            ? '/api/social/instagram/connect'
                            : '/api/social/youtube/connect'
                          const response = await fetch(`${API_URL}${endpoint}`, {
                            headers: { Authorization: `Bearer ${token}` }
                          })
                          const data = await response.json()
                          if (!response.ok) throw new Error(data.detail || `Could not start ${selectedPlatform} connection.`)
                          if (!data.authorization_url) throw new Error('Authorization URL was not returned.')
                          window.location.href = data.authorization_url
                        } catch (error) {
                          window.alert(error.message || 'Connection failed.')
                        }
                      }}>Connect {selectedPlatform} Account</button>
                    </>
                  )}
                </div>
              )}

              <div className="social-platform-search-list">
                {['YouTube', 'Instagram', 'Facebook'].map((platform) => {
                  const platformAccounts = socialAccounts.filter((account) => String(account.platform || '').toLowerCase() === platform.toLowerCase())
                  const results = socialSearchResults[platform] || []
                  const loadingSearch = Boolean(socialSearchLoading[platform])
                  const searchError = socialSearchErrors[platform]
                  return (
                    <article className="dashboard-card social-platform-search-card" key={platform}>
                      <div className="section-heading">
                        <div className="social-platform-heading">
                          <img src={platformLogos[platform]} alt="" className="platform-button-logo" />
                          <div><h2>{platform}</h2><p>{platform === 'YouTube' ? 'Search public channels and inspect their public channel/video data.' : platform === 'Instagram' ? 'Search field for Instagram accounts; live public search requires Meta Graph API access.' : 'Search field for Facebook Pages; live search requires Meta Graph API access.'}</p></div>
                        </div>
                        <span className="connected-label">{platformAccounts.length ? `${platformAccounts.length} connected` : 'No connected account'}</span>
                      </div>

                      <form className="social-channel-search" onSubmit={(event) => handleSocialPlatformSearch(event, platform)}>
                        <input type="search" value={socialSearchTerms[platform] || ''} onChange={(event) => setSocialSearchTerms((current) => ({ ...current, [platform]: event.target.value }))} placeholder={platform === 'YouTube' ? 'Search YouTube channel name (e.g. Prasad Tech in Telugu)' : `Search ${platform} username or Page name`} aria-label={`Search ${platform}`} />
                        <button className="connect-account-button" type="submit" disabled={loadingSearch}>{loadingSearch ? 'Searching…' : 'Search'}</button>
                      </form>

                      {searchError && <p className="small-note" role="status">{searchError}</p>}

                      {results.length > 0 && (
                        <div className="social-search-results">
                          {results.map((item) => (
                            <div className="social-search-result" key={item.channel_id || item.channel_url || item.title}>
                              <div className="social-search-channel-heading">
                                {item.thumbnail_url ? <img className="social-search-avatar" src={item.thumbnail_url} alt="" /> : <span className="social-search-avatar social-search-avatar-fallback">{platform.slice(0, 1)}</span>}
                                <div className="social-search-result-main">
                                  <strong>{item.title}</strong>
                                  <a href={item.channel_url} target="_blank" rel="noreferrer">Open channel ↗</a>
                                </div>
                              </div>
                              <div className="social-search-overview-grid">
                                <div className="social-search-metric"><span>Total subscribers</span><strong>{item.subscriber_count == null ? 'Hidden' : number(item.subscriber_count)}</strong></div>
                                <div className="social-search-metric"><span>Total channel views</span><strong>{item.view_count == null ? 'Unavailable' : number(item.view_count)}</strong></div>
                                {item.videos?.[0] && (
                                  <a className="social-search-featured-video" href={item.videos[0].video_url || `https://www.youtube.com/watch?v=${item.videos[0].video_id}`} target="_blank" rel="noreferrer">
                                    <span className="social-search-featured-label">Latest uploaded video</span>
                                    <img src={`https://i.ytimg.com/vi/${item.videos[0].video_id}/hqdefault.jpg`} alt="Latest video thumbnail" />
                                    <strong>{item.videos[0].title}</strong>
                                    <small>{item.videos[0].published_at ? new Date(item.videos[0].published_at).toLocaleDateString() : 'Date unavailable'}</small>
                                  </a>
                                )}
                              </div>
                              <button
                                type="button"
                                className="connect-account-button"
                                onClick={() => {
                                  setSelectedSearchChannel({ ...item, platform: 'YouTube' })
                                  setActiveSection('Overview')
                                }}
                              >
                                Show this channel in Overview
                              </button>
                              {item.videos?.length > 0 && (
                                <div className="social-search-videos">
                                  <strong>Recent uploads</strong>
                                  {item.videos.map((video) => (
                                    <a className="social-search-video-row" key={video.video_id} href={video.video_url || `https://www.youtube.com/watch?v=${video.video_id}`} target="_blank" rel="noreferrer">
                                      <img src={`https://i.ytimg.com/vi/${video.video_id}/mqdefault.jpg`} alt="" loading="lazy" />
                                      <span className="social-search-video-details"><strong>{video.title}</strong><small>{video.published_at ? new Date(video.published_at).toLocaleDateString() : 'Date unavailable'} · {number(video.view_count)} views · {number(video.like_count)} likes</small></span>
                                    </a>
                                  ))}
                                </div>
                              )}
                              <p className="social-search-footnote">Likes are shown for each recent video; YouTube does not provide a public channel-wide total likes count.</p>
                            </div>
                          ))}
                        </div>
                      )}

                      {platform === 'Instagram' && instagramLoading && (
                        <p className="small-note" role="status">Loading connected Instagram profile and media…</p>
                      )}
                      {platform === 'Instagram' && instagramError && (
                        <p className="small-note" role="alert">Instagram API: {instagramError}</p>
                      )}
                      {platform === 'Instagram' && instagramProfile && (
                        <div className="social-search-overview-grid">
                          <div className="social-search-metric">
                            <span>Instagram username</span>
                            <strong>{instagramProfile.username ? `@${String(instagramProfile.username).replace(/^@/, '')}` : 'Unavailable'}</strong>
                          </div>
                          <div className="social-search-metric">
                            <span>Followers</span>
                            <strong>{number(instagramProfile.followers_count ?? instagramProfile.followers ?? instagramProfile.follower_count)}</strong>
                          </div>
                          <div className="social-search-metric">
                            <span>Media count</span>
                            <strong>{number(instagramProfile.media_count ?? instagramMedia.length)}</strong>
                          </div>
                          <div className="social-search-metric">
                            <span>Recent media loaded</span>
                            <strong>{number(instagramMedia.length)}</strong>
                          </div>
                        </div>
                      )}
                      {platform === 'Facebook' && (
                        <p className="small-note">Facebook Page data is not connected yet. Live metrics will appear here after the Facebook Graph API authorization and backend endpoints are configured.</p>
                      )}

                      {platformAccounts.length > 0 ? (
                        <div className="platform-list">
                          {platformAccounts.map((account, index) => (
                            <div className="platform-row" key={account.social_account_id ?? account.account_id ?? `${platform}-${index}`}>
                              <span className="platform-icon"><img src={platformLogos[platform]} alt="" className="platform-button-logo" /></span>
                              <div className="platform-info"><strong className="revenue-platform-name">{account.username ?? account.account_name ?? `${platform} account`}</strong><span>{platform === 'YouTube' ? `${number(account.followers ?? account.subscribers ?? 0)} subscribers` : `${number(account.followers ?? account.follower_count ?? 0)} followers`}</span></div>
                              <div className="platform-account-actions">
                                <span className="connected-label">Connected</span>
                                <button type="button" className="remove-account-button" onClick={() => handleRemoveSocialAccount(account)} aria-label={`Remove ${account.username ?? platform + ' account'}`}>Remove</button>
                              </div>
                            </div>
                          ))}
                        </div>
                      ) : <p className="small-note">No {platform} accounts connected to this CreatorIQ profile yet.</p>}
                    </article>
                  )
                })}
              </div>
              <p className="small-note">Search results are public platform data, not proof of ownership. To add an account to your Overview, connect and authorize the account. Instagram and Facebook searches need their official Meta API configuration.</p>
            </section>
          )}

          {activeSection === 'Notifications' && (
            <section className="dashboard-card">
              <div className="section-heading">
                <div>
                  <h2>Notifications & Alerts</h2>
                  <p>Live workspace notices, campaign alerts and revenue updates.</p>
                </div>
                {unreadNotificationsCount > 0 && (
                  <button
                    type="button"
                    className="period-pill"
                    onClick={handleMarkAllNotificationsRead}
                  >
                    Mark all as read ({unreadNotificationsCount})
                  </button>
                )}
              </div>

              {notificationsList.length ? (
                <div className="posts-table-wrap">
                  <table className="posts-table">
                    <thead>
                      <tr>
                        <th>Status</th>
                        <th>Type</th>
                        <th>Message</th>
                        <th>Date</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {notificationsList.map((n) => (
                        <tr key={n.notification_id} style={{ opacity: n.is_read ? 0.75 : 1 }}>
                          <td>
                            <span className={`badge-status ${n.is_read ? 'badge-active' : 'badge-pending'}`}>
                              {n.is_read ? 'Read' : 'New'}
                            </span>
                          </td>
                          <td><span className="badge-status badge-active">{n.type}</span></td>
                          <td><strong>{n.message}</strong></td>
                          <td>{new Date(n.created_at).toLocaleString('en-IN')}</td>
                          <td>
                            {!n.is_read && (
                              <button
                                type="button"
                                className="btn-secondary-action"
                                onClick={() => handleMarkNotificationRead(n.notification_id)}
                              >
                                Mark Read
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                renderEmptyState('No notifications yet', 'Alerts for campaign assignments, payments and reports will appear here.')
              )}
            </section>
          )}

          {renderModals()}
        </main>

      </div>

    )

  }



  // Login and signup pages.

  return (

    <div className="login-page">

      <section className="brand-panel">

        <div className="brand-content">

          <div className="brand-logo">

            <div className="logo-mark">CI</div>

            <span>CreatorIQ</span>

          </div>



          <div className="brand-message">

            <p className="eyebrow">CREATOR ANALYTICS PLATFORM</p>

            <h1>

              Turn your <span>creativity</span> into insights.

            </h1>

            <p className="brand-description">

              Track your content performance, understand your audience,

              measure growth, and discover your creator potential — all

              in one place.

            </p>

          </div>



          <div className="analytics-preview">

            <div className="analytics-header">

              <span>Performance Overview</span>

              <span className="growth">CreatorIQ</span>

            </div>



            <div className="chart">

              <div className="chart-line line-one"></div>

              <div className="chart-line line-two"></div>

              <div className="chart-line line-three"></div>

              <div className="chart-point point-one"></div>

              <div className="chart-point point-two"></div>

              <div className="chart-point point-three"></div>

              <div className="chart-point point-four"></div>

              <div className="chart-point point-five"></div>

            </div>



            <div className="chart-labels">

              <span>Jan</span>

              <span>Feb</span>

              <span>Mar</span>

              <span>Apr</span>

              <span>May</span>

            </div>

          </div>



          <div className="feature-tags">

            <span>Content</span>

            <span>Audience</span>

            <span>Growth</span>

            <span>Revenue</span>

          </div>

        </div>

      </section>



      <section className="login-panel">

        <div className="login-card">

          <div className="mobile-logo">

            <div className="logo-mark">CI</div>

            <span>CreatorIQ</span>

          </div>



          <div className="login-heading">

            <p className="welcome-label">

              {page === 'login' ? 'WELCOME BACK' : 'GET STARTED'}

            </p>



            <h2>

              {page === 'login' ? (

                <>Sign in to your <span>CreatorIQ</span> account</>

              ) : (

                <>Create your <span>CreatorIQ</span> account</>

              )}

            </h2>



            <p>

              {page === 'login'

                ? 'Access your creator dashboard and continue growing.'

                : 'Join CreatorIQ to understand and grow your content.'}

            </p>

          </div>



          {message && (

            <div

              role="status"

              aria-live="polite"

              style={{

                padding: '12px',

                marginBottom: '16px',

                borderRadius: '8px',

                background:

                  messageType === 'success' ? '#dcfce7' : '#fee2e2',

                color:

                  messageType === 'success' ? '#166534' : '#991b1b',

                fontSize: '14px',

              }}

            >

              {message}

            </div>

          )}



          {page === 'login' ? (

            <form className="login-form" onSubmit={handleLogin}>

              <div className="input-group">

                <label htmlFor="login-email">Email address</label>

                <div className="input-wrapper">

                  <span className="input-icon">@</span>

                  <input

                    type="email"

                    id="login-email"

                    name="email"

                    placeholder="you\@example.com"

                    value={loginData.email}

                    onChange={updateLogin}

                    autoComplete="email"

                    required

                  />

                </div>

              </div>



              <div className="input-group">

                <div className="password-label">

                  <label htmlFor="login-password">Password</label>

                </div>

                <div className="input-wrapper">

                  <span className="input-icon">•</span>

                  <input

                    type={showLoginPassword ? 'text' : 'password'}

                    id="login-password"

                    name="password"

                    placeholder="Enter your password"

                    value={loginData.password}

                    onChange={updateLogin}

                    autoComplete="current-password"

                    required

                  />

                  <button

                    type="button"

                    onClick={() => setShowLoginPassword(!showLoginPassword)}

                    aria-label={

                      showLoginPassword ? 'Hide password' : 'Show password'

                    }

                    aria-pressed={showLoginPassword}

                    style={passwordToggleStyle}

                  >

                    {showLoginPassword ? 'Hide' : 'Show'}

                  </button>

                </div>

              </div>



              <div className="login-options-row">
                <label className="remember-option">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(event) => setRememberMe(event.target.checked)}
                  />
                  <span>Remember me</span>
                </label>
                <button
                  type="button"
                  className="forgot-password-button"
                  onClick={() => {
                    setMessageType('error')
                    setMessage('Password reset is not configured yet. Please contact your CreatorIQ administrator.')
                  }}
                >
                  Forgot password?
                </button>
              </div>

              <button
                type="submit"
                className="login-button"
                disabled={loading}
              >
                <span>{loading ? 'Signing in...' : 'Sign in'}</span>

                <span className="arrow">→</span>

              </button>

              <div className="login-divider"><span>OR CONTINUE WITH</span></div>
              <div className="social-login-grid">
                <button type="button" onClick={() => setMessage('Google sign-in is not configured yet. Use your CreatorIQ email and password.')}><span className="social-brand google-brand">G</span>Google</button>
                <button type="button" onClick={() => setMessage('Apple sign-in is not configured yet. Use your CreatorIQ email and password.')}><span className="social-brand apple-brand">●</span>Apple</button>
                <button type="button" onClick={() => setMessage('GitHub sign-in is not configured yet. Use your CreatorIQ email and password.')}><span className="social-brand github-brand">⌘</span>GitHub</button>
              </div>
              <p className="login-security-note"><span aria-hidden="true">▣</span> Your data is protected with secure authentication.</p>

            </form>

          ) : (

            <form className="login-form" onSubmit={handleSignup}>

              <div className="input-group">

                <label htmlFor="signup-name">Full name</label>

                <div className="input-wrapper">

                  <input

                    type="text"

                    id="signup-name"

                    name="name"

                    placeholder="Enter your full name"

                    value={signupData.name}

                    onChange={updateSignup}

                    autoComplete="name"

                    minLength={2}

                    maxLength={100}

                    required

                  />

                </div>

              </div>



              <div className="input-group">

                <label htmlFor="signup-email">Email address</label>

                <div className="input-wrapper">

                  <span className="input-icon">@</span>

                  <input

                    type="email"

                    id="signup-email"

                    name="email"

                    placeholder="you\@example.com"

                    value={signupData.email}

                    onChange={updateSignup}

                    autoComplete="email"

                    required

                  />

                </div>

              </div>



              <div className="input-group">

                <label htmlFor="signup-password">Password</label>

                <div className="input-wrapper">

                  <span className="input-icon">•</span>

                  <input

                    type={showSignupPassword ? 'text' : 'password'}

                    id="signup-password"

                    name="password"

                    placeholder="Create a password (8–128 characters)"

                    value={signupData.password}

                    onChange={updateSignup}

                    autoComplete="new-password"

                    minLength={8}

                    maxLength={128}

                    required

                  />

                  <button

                    type="button"

                    onClick={() => setShowSignupPassword(!showSignupPassword)}

                    aria-label={

                      showSignupPassword ? 'Hide password' : 'Show password'

                    }

                    aria-pressed={showSignupPassword}

                    style={passwordToggleStyle}

                  >

                    {showSignupPassword ? 'Hide' : 'Show'}

                  </button>

                </div>

              </div>



              <div className="input-group">

                <label htmlFor="signup-role">I want to join as</label>

                <div className="input-wrapper">

                  <select

                    id="signup-role"

                    name="role"

                    value={signupData.role}

                    onChange={updateSignup}

                    required

                    style={{

                      width: '100%',

                      padding: '12px',

                      border: 'none',

                      outline: 'none',

                      background: '#0b1712',

                      color: '#e8fff5',

                    }}

                  >

                    <option value="creator">Creator</option>

                    <option value="agency">Agency</option>

                    <option value="marketing_team">Marketing Team</option>

                    <option value="admin">Admin</option>

                  </select>

                </div>

              </div>



              <button

                type="submit"

                className="login-button"

                disabled={loading}

              >

                <span>{loading ? 'Creating account...' : 'Create account'}</span>

                <span className="arrow">→</span>

              </button>

            </form>

          )}



          <div className="divider">

            <span>OR</span>

          </div>



          <p className="register-text">

            {page === 'login'

              ? "Don't have a CreatorIQ account? "

              : 'Already have a CreatorIQ account? '}

            <a

              href={page === 'login' ? '#signup' : '#login'}

              onClick={(event) => {

                event.preventDefault()

                changePage(page === 'login' ? 'signup' : 'login')

              }}

            >

              {page === 'login' ? 'Create an account' : 'Sign in'}

            </a>

          </p>



          <p className="security-note">

            Your data is protected with secure authentication.

          </p>

        </div>

      </section>

    </div>

  )

}



const passwordToggleStyle = {

  border: 'none',

  background: 'transparent',

  color: '#34d399',

  cursor: 'pointer',

  padding: '8px',

  fontSize: '13px',

  fontWeight: 600,

  flexShrink: 0,

}



export default App

