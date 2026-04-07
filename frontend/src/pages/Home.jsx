import { useState, useEffect, useRef, useMemo } from 'react'
import { useReconcileChatStore } from '../features/finance-reconciliation/state/reconcileChatSlice'
import { useActiveTemplateStore } from '../state/activeTemplateStore'
import {
  HiOutlineDocumentText,
  HiOutlineClipboardList,
  HiOutlineLightBulb,
  HiOutlineCurrencyDollar,
  HiOutlineTrendingUp,
  HiOutlineQuestionMarkCircle,
  HiArrowUp,
  HiArrowDown
} from 'react-icons/hi'
import { ReconcileChatBar } from '../features/finance-reconciliation/components/reconcile-chat/ReconcileChatBar'
import RedirectConfirmationModal from '../components/RedirectConfirmationModal'
import { apiConfig } from '../config'

const ICON_MAP = {
  HiOutlineClipboardList,
  HiOutlineDocumentText,
  HiOutlineCurrencyDollar,
  HiOutlineTrendingUp,
  HiOutlineLightBulb,
}
const DEFAULT_ICON = HiOutlineQuestionMarkCircle

// Fallback when API is unavailable
const FALLBACK_QUICK_ACTIONS = [
  { id: 1, label: 'Add new job', icon_key: 'HiOutlineClipboardList', intent: 'job:create', placeholder: 'Describe the new job — e.g. "Company ABC, ELS Modeling"' },
  { id: 2, label: 'Create quotation', icon_key: 'HiOutlineDocumentText', intent: 'quotation:create', placeholder: 'Describe the quotation — e.g. "Quote for steel beams, 500 units"' },
  { id: 3, label: 'Issue invoice', icon_key: 'HiOutlineCurrencyDollar', intent: 'invoice:create', placeholder: 'Describe the invoice — e.g. "Invoice for job #43, milestone 2"' },
  { id: 4, label: 'View insights', icon_key: 'HiOutlineTrendingUp', intent: null, placeholder: null },
  { id: 5, label: 'Brainstorm', icon_key: 'HiOutlineLightBulb', intent: null, placeholder: null },
]

// Summary card data by year (mock)
const YEARS = [2026, 2025, 2024, 2023]

const summaryDataByYear = {
  2026: {
    jobs:       { title: 'Jobs',       icon: HiOutlineClipboardList, stats: [{ label: 'Active', value: 12 }, { label: 'Pending', value: 5 },  { label: 'Completed', value: 48 }],  trend: { value: 8,  isUp: true,  label: 'vs last year' } },
    quotations: { title: 'Quotations', icon: HiOutlineDocumentText,  stats: [{ label: 'Draft', value: 3 },  { label: 'Sent', value: 8 },     { label: 'Accepted', value: 15 }],   trend: { value: 12, isUp: true,  label: 'vs last year' } },
    invoices:   { title: 'Invoices',   icon: HiOutlineCurrencyDollar, stats: [{ label: 'Pending', value: 6 }, { label: 'Paid', value: 22 },   { label: 'Overdue', value: 2 }],     trend: { value: 3,  isUp: false, label: 'overdue items' } },
    revenue:    { title: 'Revenue',    icon: HiOutlineTrendingUp, mainValue: 'MOP 1.2M', subLabel: 'Year to date', trend: { value: 15, isUp: true, label: 'vs last year' } },
  },
  2025: {
    jobs:       { title: 'Jobs',       icon: HiOutlineClipboardList, stats: [{ label: 'Active', value: 0 },  { label: 'Pending', value: 0 },  { label: 'Completed', value: 58 }],  trend: { value: 14, isUp: true,  label: 'vs 2024' } },
    quotations: { title: 'Quotations', icon: HiOutlineDocumentText,  stats: [{ label: 'Draft', value: 0 },  { label: 'Sent', value: 2 },     { label: 'Accepted', value: 30 }],   trend: { value: 20, isUp: true,  label: 'vs 2024' } },
    invoices:   { title: 'Invoices',   icon: HiOutlineCurrencyDollar, stats: [{ label: 'Pending', value: 1 }, { label: 'Paid', value: 45 },   { label: 'Overdue', value: 0 }],     trend: { value: 5,  isUp: true,  label: 'vs 2024' } },
    revenue:    { title: 'Revenue',    icon: HiOutlineTrendingUp, mainValue: 'MOP 9.8M', subLabel: 'Annual total', trend: { value: 22, isUp: true, label: 'vs 2024' } },
  },
  2024: {
    jobs:       { title: 'Jobs',       icon: HiOutlineClipboardList, stats: [{ label: 'Active', value: 0 },  { label: 'Pending', value: 0 },  { label: 'Completed', value: 42 }],  trend: { value: 10, isUp: true,  label: 'vs 2023' } },
    quotations: { title: 'Quotations', icon: HiOutlineDocumentText,  stats: [{ label: 'Draft', value: 0 },  { label: 'Sent', value: 1 },     { label: 'Accepted', value: 25 }],   trend: { value: 8,  isUp: true,  label: 'vs 2023' } },
    invoices:   { title: 'Invoices',   icon: HiOutlineCurrencyDollar, stats: [{ label: 'Pending', value: 0 }, { label: 'Paid', value: 38 },   { label: 'Overdue', value: 1 }],     trend: { value: 2,  isUp: false, label: 'overdue items' } },
    revenue:    { title: 'Revenue',    icon: HiOutlineTrendingUp, mainValue: 'MOP 8.0M', subLabel: 'Annual total', trend: { value: 18, isUp: true, label: 'vs 2023' } },
  },
  2023: {
    jobs:       { title: 'Jobs',       icon: HiOutlineClipboardList, stats: [{ label: 'Active', value: 0 },  { label: 'Pending', value: 0 },  { label: 'Completed', value: 35 }],  trend: { value: 5,  isUp: true,  label: 'vs 2022' } },
    quotations: { title: 'Quotations', icon: HiOutlineDocumentText,  stats: [{ label: 'Draft', value: 0 },  { label: 'Sent', value: 0 },     { label: 'Accepted', value: 20 }],   trend: { value: 6,  isUp: true,  label: 'vs 2022' } },
    invoices:   { title: 'Invoices',   icon: HiOutlineCurrencyDollar, stats: [{ label: 'Pending', value: 0 }, { label: 'Paid', value: 30 },   { label: 'Overdue', value: 0 }],     trend: { value: 0,  isUp: true,  label: 'no overdue' } },
    revenue:    { title: 'Revenue',    icon: HiOutlineTrendingUp, mainValue: 'MOP 6.8M', subLabel: 'Annual total', trend: { value: 12, isUp: true, label: 'vs 2022' } },
  },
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
        <p className="text-3xl font-bold text-gray-900 mb-1">{data.mainValue}</p>
        <p className="text-sm text-gray-500 mb-3">{data.subLabel}</p>
        <div className={`flex items-center gap-1 text-sm ${data.trend.isUp ? 'text-green-600' : 'text-red-500'}`}>
          {data.trend.isUp ? <HiArrowUp /> : <HiArrowDown />}
          <span>{data.trend.value}% {data.trend.label}</span>
        </div>
      </div>
    )
  }

  // Standard stats card
  return (
    <div className="bg-white rounded-2xl p-5 border border-gray-100 shadow-sm transition-all duration-300 ease-apple hover:shadow-md">
      <div className="flex items-center justify-between mb-4">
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
            <p className="text-xl font-semibold text-gray-900">{stat.value}</p>
            <p className="text-xs text-gray-500">{stat.label}</p>
          </div>
        ))}
      </div>
    </div>
  )
}

const Home = () => {
  const [greeting, setGreeting] = useState('Good morning')
  const [selectedYear, setSelectedYear] = useState(YEARS[0])
  const [quickActions, setQuickActions] = useState(FALLBACK_QUICK_ACTIONS)
  const { isExpanded, messages, setPendingIntent, pendingIntent, loading, pendingUiAction, clearPendingUiAction } = useReconcileChatStore()
  const { isPanelOpen: isTemplatePanelOpen } = useActiveTemplateStore()
  const chatBarRef = useRef(null)
  const isChatMode = isExpanded && messages.length > 0
  const showHomeChatBar = !isChatMode // hide home bar once copilot is active
  // Compact mode when side panels eat up viewport width
  const isCompact = isTemplatePanelOpen && isChatMode
  const isNarrow = isTemplatePanelOpen || isChatMode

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

  const intentPlaceholders = useMemo(() => {
    const map = {}
    for (const action of quickActions) {
      if (action.intent && action.placeholder) {
        map[action.intent] = action.placeholder
      }
    }
    return map
  }, [quickActions])

  useEffect(() => {
    const hour = new Date().getHours()
    if (hour >= 5 && hour < 12) {
      setGreeting('Good morning')
    } else if (hour >= 12 && hour < 18) {
      setGreeting('Good afternoon')
    } else {
      setGreeting('Good evening')
    }
  }, [])

  const handleQuickAction = (action) => {
    if (action.intent) {
      setPendingIntent(action.intent)
      // Focus the chat bar so the user can type immediately
      requestAnimationFrame(() => chatBarRef.current?.focus())
    }
  }

  return (
    <div className="h-full min-h-0 flex flex-col bg-[#F5F5F7]">
      {/* Main Content - Centered */}
      <div
        className={`flex-1 flex flex-col items-center px-6 ${
          isChatMode ? 'justify-start pt-4 pb-6' : 'justify-center py-8'
        }`}
      >
        {/* Greeting */}
        <div className={`text-center ${isCompact ? 'mb-3' : isChatMode ? 'mb-5' : 'mb-8'}`}>
          <h1 className={`font-bold text-gray-900 mb-1 tracking-tight ${isCompact ? 'text-2xl' : 'text-4xl mb-2'}`}>{greeting}, User</h1>
          {!isCompact && <p className="text-lg text-gray-500">How can I help you?</p>}
        </div>

        {/* Year selector + Summary Cards */}
        <div className={`w-full ${isCompact ? 'max-w-2xl' : isNarrow ? 'max-w-3xl' : 'max-w-5xl'} ${isCompact ? 'mb-4' : isChatMode ? 'mb-6' : 'mb-10'}`}>
          {/* Year dots */}
          <div className={`flex items-center justify-center gap-3 ${isCompact ? 'mb-3' : 'mb-5'}`}>
            {YEARS.map((year) => (
              <button
                key={year}
                onClick={() => setSelectedYear(year)}
                className={`flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium transition-all duration-300 ease-apple ${
                  selectedYear === year
                    ? 'bg-gray-900 text-white shadow-sm'
                    : 'bg-white text-gray-500 hover:text-gray-700 border border-gray-200'
                }`}
              >
                <span className={`w-1.5 h-1.5 rounded-full ${
                  selectedYear === year ? 'bg-white' : 'bg-gray-300'
                }`} />
                {year}
              </button>
            ))}
          </div>

          {/* Cards grid */}
          <div className={`grid gap-3 ${isCompact ? 'grid-cols-2' : 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4'}`}>
            <SummaryCard data={summaryDataByYear[selectedYear].jobs} />
            <SummaryCard data={summaryDataByYear[selectedYear].quotations} />
            <SummaryCard data={summaryDataByYear[selectedYear].invoices} />
            <SummaryCard data={summaryDataByYear[selectedYear].revenue} />
          </div>
        </div>

        {/* Chat Input */}
        {showHomeChatBar && (
          <div className={`w-full ${isCompact ? 'max-w-xl' : 'max-w-3xl'} mb-5`}>
            <ReconcileChatBar
              ref={chatBarRef}
              placeholder={intentPlaceholders[pendingIntent] || "How can I help you today?"}
              variant="home"
            />
          </div>
        )}

        {/* Quick Actions */}
        <div className={`flex flex-wrap justify-center gap-2 ${isCompact ? 'max-w-xl' : 'max-w-3xl'} ${isCompact ? 'mb-2' : isChatMode ? 'mb-3' : 'mb-10'}`}>
          {quickActions.map((action) => {
            const Icon = ICON_MAP[action.icon_key] || DEFAULT_ICON
            return (
              <button
                key={action.id}
                onClick={() => handleQuickAction(action)}
                className="flex items-center gap-1.5 px-3.5 py-2 rounded-full text-xs bg-white hover:bg-gray-50 text-gray-700 border border-gray-200 shadow-sm transition-all duration-300 ease-apple hover:shadow"
              >
                <Icon className="text-sm text-[#C5D82E]" />
                <span>{action.label}</span>
              </button>
            )
          })}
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
