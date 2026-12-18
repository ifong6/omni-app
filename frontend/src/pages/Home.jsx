import { useState, useEffect, useRef, useMemo } from 'react'
import { useChatStore } from '../features/chat/state/chatSlice'
import { useActiveTemplateStore } from '../state/activeTemplateStore'
import {
  HiOutlineDocumentText,
  HiOutlineClipboardList,
  HiOutlineLightBulb,
  HiOutlineBriefcase,
  HiOutlineSwitchHorizontal,
  HiOutlineCurrencyDollar,
  HiOutlineTrendingUp,
  HiOutlineQuestionMarkCircle,
  HiArrowUp,
  HiArrowDown
} from 'react-icons/hi'
import { LatestJobCard } from './Dashboard'
import RedirectConfirmationModal from '../components/RedirectConfirmationModal'
import { apiConfig, appConfig } from '../config'
import { useAuth } from '../auth/AuthContext'
import { fetchSummary } from '../features/finance-reconciliation/services/reconcileApi'

const ICON_MAP = {
  HiOutlineBriefcase,
  HiOutlineSwitchHorizontal,
  HiOutlineClipboardList,
  HiOutlineDocumentText,
  HiOutlineCurrencyDollar,
  HiOutlineTrendingUp,
  HiOutlineLightBulb,
}
const DEFAULT_ICON = HiOutlineQuestionMarkCircle

// Fallback when API is unavailable
const FALLBACK_QUICK_ACTIONS = [
  { id: 1, label: 'See active job', icon_key: 'HiOutlineBriefcase', intent: null, placeholder: null, prompt: 'Show my active jobs' },
  { id: 2, label: 'Add new job', icon_key: 'HiOutlineClipboardList', intent: 'job:create', placeholder: 'Describe the new job — e.g. "Company ABC, ELS Modeling"' },
  { id: 3, label: 'Create quotation', icon_key: 'HiOutlineDocumentText', intent: 'quotation:create', placeholder: 'Describe the quotation — e.g. "Quote for steel beams, 500 units"' },
  { id: 4, label: 'Issue invoice', icon_key: 'HiOutlineCurrencyDollar', intent: 'invoice:create', placeholder: 'Describe the invoice — e.g. "Invoice for job #43, milestone 2"' },
  { id: 5, label: 'Reconcile', icon_key: 'HiOutlineSwitchHorizontal', intent: null, placeholder: null, route: '/finance/reconcile/upload' },
]

// Summary card years — current year plus the prior three.
const YEARS = [2026, 2025, 2024, 2023]

// Zeroed shape shown while the real summary is loading or if the fetch fails
// — no fabricated numbers, just an honest "nothing yet" state.
const zeroSummary = (year) => ({
  jobs: { active: 0, pending: 0, completed: 0, total: 0, trend: { value: 0, is_up: true } },
  quotations: { draft: 0, sent: 0, accepted: 0, total: 0, trend: { value: 0, is_up: true } },
  invoices: { pending: 0, paid: 0, overdue: 0, total: 0, trend: { value: 0, is_up: true } },
  revenue: { total: 0, currency: 'MOP', trend: { value: 0, is_up: true } },
  year,
})

const formatRevenue = (amount, currency) => {
  const n = Number(amount) || 0
  if (n >= 1_000_000) return `${currency} ${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${currency} ${(n / 1_000).toFixed(1)}K`
  return `${currency} ${n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

// Shapes a fetched /agent/dashboard/summary response into the props
// SummaryCard expects (title/icon/stats/trend, or title/icon/mainValue/... for Revenue).
const toCardsData = (summary, year, currentYear) => {
  const s = summary || zeroSummary(year)
  const priorYearLabel = `vs ${year - 1}`
  return {
    jobs: {
      title: 'Jobs',
      icon: HiOutlineClipboardList,
      stats: [
        { label: 'Active', value: s.jobs.active },
        { label: 'Pending', value: s.jobs.pending },
        { label: 'Completed', value: s.jobs.completed },
      ],
      trend: { value: s.jobs.trend.value, isUp: s.jobs.trend.is_up, label: priorYearLabel },
    },
    quotations: {
      title: 'Quotations',
      icon: HiOutlineDocumentText,
      stats: [
        { label: 'Draft', value: s.quotations.draft },
        { label: 'Sent', value: s.quotations.sent },
        { label: 'Accepted', value: s.quotations.accepted },
      ],
      trend: { value: s.quotations.trend.value, isUp: s.quotations.trend.is_up, label: priorYearLabel },
    },
    invoices: {
      title: 'Invoices',
      icon: HiOutlineCurrencyDollar,
      stats: [
        { label: 'Pending', value: s.invoices.pending },
        { label: 'Paid', value: s.invoices.paid },
        { label: 'Overdue', value: s.invoices.overdue },
      ],
      trend: {
        value: s.invoices.trend.value,
        isUp: s.invoices.trend.is_up,
        label: s.invoices.overdue === 0 ? 'no overdue' : 'overdue items',
      },
    },
    revenue: {
      title: 'Revenue',
      icon: HiOutlineTrendingUp,
      mainValue: formatRevenue(s.revenue.total, s.revenue.currency),
      subLabel: year === currentYear ? 'Year to date' : 'Annual total',
      trend: { value: s.revenue.trend.value, isUp: s.revenue.trend.is_up, label: priorYearLabel },
    },
  }
}

// Summary Card Component
const SummaryCard = ({ data }) => {
  const Icon = data.icon

  // Revenue card (different layout)
  if (data.mainValue) {
    return (
      <div className="bg-white rounded-2xl p-5 border border-gray-100 shadow-sm transition-all duration-300 ease-apple hover:shadow-md">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-lg bg-green-500/10 flex items-center justify-center">
              <Icon className="text-green-600 text-lg" />
            </div>
            <span className="font-medium text-gray-900">{data.title}</span>
          </div>
        </div>
        <p className="text-2xl font-bold text-gray-900 mb-0.5">{data.mainValue}</p>
        <p className="text-xs text-gray-500 mb-2">{data.subLabel}</p>
        <div className={`flex items-center gap-1 text-sm ${data.trend.isUp ? 'text-green-600' : 'text-red-500'}`}>
          {data.trend.isUp ? <HiArrowUp /> : <HiArrowDown />}
          <span>{data.trend.value}% {data.trend.label}</span>
        </div>
      </div>
    )
  }

  // Standard stats card
  return (
    <div className="bg-white rounded-2xl p-4 border border-gray-100 shadow-sm transition-all duration-300 ease-apple hover:shadow-md">
      <div className="flex items-center justify-between mb-2.5">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-lg bg-purple-500/10 flex items-center justify-center">
            <Icon className="text-purple-600 text-lg" />
          </div>
          <span className="font-medium text-gray-900">{data.title}</span>
        </div>
        <div className={`flex items-center gap-1 text-xs ${data.trend.isUp ? 'text-green-600' : 'text-red-500'}`}>
          {data.trend.isUp ? <HiArrowUp /> : <HiArrowDown />}
          <span>{data.trend.value}%</span>
        </div>
      </div>
      <div className="grid grid-cols-3 gap-2">
        {data.stats.map((stat) => (
          <div key={stat.label} className="text-center">
            <p className="text-lg font-semibold text-gray-900">{stat.value}</p>
            <p className="text-xs text-gray-500">{stat.label}</p>
          </div>
        ))}
      </div>
    </div>
  )
}

// Needs Attention Row Component — fetches real data from backend
const NeedsAttentionRow = () => {
  const [attentionItems, setAttentionItems] = useState([
    { id: 'reconciliation', label: '— reconciliation exceptions · 待覆核', dotColor: 'bg-orange-500', value: null },
    { id: 'quotations', label: '— quotations pending signature · 待簽署', dotColor: 'bg-blue-500', value: null },
    { id: 'invoices', label: '— invoices overdue · 逾期', dotColor: 'bg-red-500', value: null },
  ])

  useEffect(() => {
    // Fetch reconciliation exceptions (real data available)
    const fetchAttentionData = async () => {
      try {
        // Try to fetch reconciliation summary - we'll use a demo run_id for now
        // In production, you'd track the current active run_id
        const demoRunId = sessionStorage.getItem('latestReconcileRunId')
        if (demoRunId) {
          const summary = await fetchSummary(demoRunId)
          setAttentionItems(prev => [
            { ...prev[0], value: summary.open_exceptions || 0 },
            prev[1], // quotations pending signature - backend not yet available
            prev[2], // invoices overdue - backend not yet available
          ])
        }
      } catch (err) {
        console.warn('Failed to fetch reconciliation summary:', err)
      }

      try {
        // Fetch quotations pending signature endpoint (coming soon - placeholder)
        // const quotations = await fetch(`${apiConfig.backend.baseURL}/agent/dashboard/quotations/pending-signature`)
        // const invoices = await fetch(`${apiConfig.backend.baseURL}/agent/dashboard/invoices/overdue`)
      } catch (err) {
        console.warn('Backend data not yet available:', err)
      }
    }

    fetchAttentionData()
  }, [])

  return (
    <div className="w-full">
      <p className="text-xs font-medium text-gray-400 mb-3">
        <span className="uppercase tracking-wide">Needs your attention</span>
        <span className="normal-case font-normal ml-2">· 待處理</span>
      </p>
      <div className="flex flex-wrap items-center gap-2">
        {attentionItems.map((item) => (
          <span
            key={item.id}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium bg-white border border-gray-200 text-gray-700 hover:border-gray-300 transition-colors"
          >
            <span className={`w-1.5 h-1.5 rounded-full ${item.dotColor}`} />
            {item.value !== null ? `${item.value} ${item.label.split('—')[1]}` : item.label}
          </span>
        ))}
      </div>
    </div>
  )
}

const CURRENT_YEAR = new Date().getFullYear()

const Home = () => {
  const [selectedYear, setSelectedYear] = useState(YEARS[0])
  const [quickActions, setQuickActions] = useState(FALLBACK_QUICK_ACTIONS)
  const [summary, setSummary] = useState(null)
  const { user } = useAuth()
  const { setPendingIntent, pendingIntent, pendingUiAction, clearPendingUiAction, messages } = useChatStore()
  const setChatExpanded = useChatStore((s) => s.setExpanded)
  const { isPanelOpen: isTemplatePanelOpen } = useActiveTemplateStore()
  const chatBarRef = useRef(null)
  // Narrow mode when template preview panel is open on home
  const isNarrow = isTemplatePanelOpen

  // Chat panel defaults to open on the home page.
  useEffect(() => {
    setChatExpanded(true)
  }, [setChatExpanded])

  // Grab the last agent message to display as context in the redirect modal
  const lastAgentMessage = useMemo(() => {
    if (!pendingUiAction) return undefined
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === 'agent') return messages[i].content
    }
    return undefined
  }, [pendingUiAction, messages])

  useEffect(() => {
    const fetchQuickActions = async () => {
      try {
        const url = `${apiConfig.backend.baseURL}${apiConfig.backend.endpoints.quickActions}`
        const res = await fetch(url)
        if (res.ok) {
          const data = await res.json()
          setQuickActions(data.actions || [])
        }
      } catch (err) {
        console.warn('Failed to fetch quick actions:', err)
      }
    }
    fetchQuickActions()
  }, [])

  useEffect(() => {
    let cancelled = false
    const fetchSummaryData = async () => {
      try {
        const url = `${apiConfig.backend.baseURL}${apiConfig.backend.endpoints.dashboardSummary}?year=${selectedYear}`
        const res = await fetch(url)
        if (res.ok) {
          const data = await res.json()
          if (!cancelled) setSummary(data)
        } else if (!cancelled) {
          setSummary(null)
        }
      } catch (err) {
        console.warn('Failed to fetch dashboard summary:', err)
        if (!cancelled) setSummary(null)
      }
    }
    fetchSummaryData()
    return () => { cancelled = true }
  }, [selectedYear])

  const cardsData = useMemo(
    () => toCardsData(summary, selectedYear, CURRENT_YEAR),
    [summary, selectedYear]
  )

  const intentPlaceholders = useMemo(() => {
    const map = {}
    for (const action of quickActions) {
      if (action.intent && action.placeholder) {
        map[action.intent] = action.placeholder
      }
    }
    return map
  }, [quickActions])

  const handleQuickAction = (action) => {
    if (action.intent) {
      setPendingIntent(action.intent)
      // Focus the chat bar so the user can type immediately
      requestAnimationFrame(() => chatBarRef.current?.focus())
    }
  }

  return (
    <div className="h-full min-h-0 flex flex-col bg-[#F5F5F7]">
      {/* Main Content */}
      <div className="flex-1 flex flex-col items-center px-6 justify-start py-8 overflow-y-auto">
        {/* Greeting */}
        <div className={`w-full ${isNarrow ? 'max-w-3xl' : 'max-w-5xl'} mb-8 text-left`}>
          <p className="text-xs font-medium text-gray-400 mb-1">{appConfig.quotation.defaultCompany.name}</p>
          <h1 className="text-3xl font-bold text-gray-900 tracking-tight">
            Welcome back, {user?.name || 'Felix Tai'}
          </h1>
        </div>

        {/* Year selector + Summary Cards (FIRST - TOP SECTION) */}
        <div className={`w-full ${isNarrow ? 'max-w-3xl' : 'max-w-5xl'} mb-10`}>
          {/* Year dots - LEFT JUSTIFIED */}
          <div className="flex items-center gap-3 mb-5">
            {YEARS.map((year) => (
              <button
                key={year}
                onClick={() => setSelectedYear(year)}
                className={`flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium transition-all duration-300 ease-apple ${
                  selectedYear === year
                    ? 'bg-blue-100 text-blue-700 border border-blue-200 hover:bg-blue-200'
                    : 'bg-white text-gray-500 hover:text-gray-700 border border-gray-200'
                }`}
              >
                <span className={`w-1.5 h-1.5 rounded-full ${
                  selectedYear === year ? 'bg-blue-500' : 'bg-gray-300'
                }`} />
                {year}
              </button>
            ))}
          </div>

          {/* Cards grid */}
          <div className={`grid gap-4 ${isNarrow ? 'grid-cols-1 sm:grid-cols-2' : 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-4'}`}>
            <SummaryCard data={cardsData.jobs} />
            <SummaryCard data={cardsData.quotations} />
            <SummaryCard data={cardsData.invoices} />
            <SummaryCard data={cardsData.revenue} />
          </div>
        </div>

        {/* Needs Your Attention Section (SECOND - BELOW STATS) */}
        <div className={`w-full ${isNarrow ? 'max-w-3xl' : 'max-w-5xl'} mb-10`}>
          <NeedsAttentionRow />
        </div>

        {/* Latest job */}
        <div className={`w-full ${isNarrow ? 'max-w-3xl' : 'max-w-5xl'}`}>
          <LatestJobCard />
        </div>

      </div>

      {/* Voice-agent / intent redirect confirmation */}
      <RedirectConfirmationModal
        uiAction={pendingUiAction}
        onClose={clearPendingUiAction}
        message={lastAgentMessage}
      />
    </div>
  )
}

export default Home
