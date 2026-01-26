import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  HiOutlineDocumentText,
  HiOutlineClipboardList,
  HiOutlineLightBulb,
  HiPaperAirplane,
  HiOutlinePaperClip,
  HiOutlineGlobe,
  HiOutlineCurrencyDollar,
  HiOutlineTrendingUp,
  HiArrowUp,
  HiArrowDown
} from 'react-icons/hi'

// Quick action suggestions
const quickActions = [
  { label: 'Add new job', icon: HiOutlineClipboardList },
  { label: 'Create quotation', icon: HiOutlineDocumentText },
  { label: 'Issue invoice', icon: HiOutlineCurrencyDollar },
  { label: 'View insights', icon: HiOutlineTrendingUp },
  { label: 'Brainstorm', icon: HiOutlineLightBulb },
]

// Summary card data (placeholder - will be fetched from API)
const summaryData = {
  jobs: {
    title: 'Jobs',
    icon: HiOutlineClipboardList,
    stats: [
      { label: 'Active', value: 12 },
      { label: 'Pending', value: 5 },
      { label: 'Completed', value: 48 },
    ],
    trend: { value: 8, isUp: true, label: 'vs last month' }
  },
  quotations: {
    title: 'Quotations',
    icon: HiOutlineDocumentText,
    stats: [
      { label: 'Draft', value: 3 },
      { label: 'Sent', value: 8 },
      { label: 'Accepted', value: 15 },
    ],
    trend: { value: 12, isUp: true, label: 'vs last month' }
  },
  invoices: {
    title: 'Invoices',
    icon: HiOutlineCurrencyDollar,
    stats: [
      { label: 'Pending', value: 6 },
      { label: 'Paid', value: 22 },
      { label: 'Overdue', value: 2 },
    ],
    trend: { value: 3, isUp: false, label: 'overdue items' }
  },
  revenue: {
    title: 'Revenue',
    icon: HiOutlineTrendingUp,
    mainValue: 'MOP 1.2M',
    subLabel: 'This month',
    trend: { value: 15, isUp: true, label: 'vs last month' }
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
  const [inputValue, setInputValue] = useState('')
  const [greeting, setGreeting] = useState('Good morning')
  const [isTransitioning, setIsTransitioning] = useState(false)
  const [pendingMessage, setPendingMessage] = useState(null)
  const navigate = useNavigate()

  // Handle transition to chat page
  useEffect(() => {
    if (isTransitioning && pendingMessage) {
      const timer = setTimeout(() => {
        navigate('/chat', { state: { initialMessage: pendingMessage } })
      }, 400)
      return () => clearTimeout(timer)
    }
  }, [isTransitioning, pendingMessage, navigate])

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

  const handleSubmit = (e) => {
    e.preventDefault()
    if (!inputValue.trim()) return
    setPendingMessage(inputValue)
    setIsTransitioning(true)
  }

  const handleQuickAction = (actionLabel) => {
    setPendingMessage(actionLabel)
    setIsTransitioning(true)
  }

  return (
    <div className="min-h-screen flex flex-col bg-[#F5F5F7]">
      {/* Main Content - Centered */}
      <div
        className={`flex-1 flex flex-col items-center justify-center px-6 py-12 -mt-16 transition-all duration-400 ease-apple ${
          isTransitioning
            ? 'opacity-0 scale-[0.98] -translate-y-2'
            : 'opacity-100 scale-100 translate-y-0'
        }`}
      >
        {/* Greeting */}
        <div className="text-center mb-8">
          <h1 className="text-4xl font-bold text-gray-900 mb-2 tracking-tight">{greeting}, User</h1>
          <p className="text-lg text-gray-500">How can I help you?</p>
        </div>

        {/* Chat Input Box */}
        <form onSubmit={handleSubmit} className="w-full max-w-3xl mb-6">
          <div className="bg-white rounded-2xl transition-all duration-350 ease-apple shadow-sm border border-gray-200">
            <div className="p-4">
              <input
                type="text"
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                placeholder="Ask Omnigence AI..."
                className="w-full text-lg bg-transparent border-0 text-gray-800 placeholder-gray-500 focus:outline-none"
              />
            </div>
            <div className="flex items-center justify-end px-4 pb-4">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  className="p-2 rounded-lg text-gray-500 hover:text-gray-700 hover:bg-black/5 transition-all duration-200"
                  title="Attach file"
                >
                  <HiOutlinePaperClip className="text-xl" />
                </button>
                <button
                  type="button"
                  className="p-2 rounded-lg text-gray-500 hover:text-gray-700 hover:bg-black/5 transition-all duration-200"
                  title="Web search"
                >
                  <HiOutlineGlobe className="text-xl" />
                </button>
                <button
                  type="submit"
                  disabled={!inputValue.trim()}
                  className={`p-2.5 rounded-xl transition-all duration-300 ease-apple ${
                    inputValue.trim()
                      ? 'bg-[#E3E8F8] hover:bg-[#D4DBF0] text-gray-700'
                      : 'bg-gray-100 text-gray-300 cursor-not-allowed'
                  }`}
                >
                  <HiPaperAirplane className="text-lg rotate-90" />
                </button>
              </div>
            </div>
          </div>
        </form>

        {/* Quick Actions */}
        <div className="flex flex-wrap justify-center gap-3 mb-10 max-w-3xl">
          {quickActions.map((action) => (
            <button
              key={action.label}
              onClick={() => handleQuickAction(action.label)}
              className="flex items-center gap-2 px-5 py-2.5 rounded-full text-sm bg-white hover:bg-gray-50 text-gray-700 border border-gray-200 shadow-sm transition-all duration-300 ease-apple hover:shadow"
            >
              <action.icon className="text-lg text-[#C5D82E]" />
              <span>{action.label}</span>
            </button>
          ))}
        </div>

        {/* Summary Cards Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-10 w-full max-w-5xl">
          <SummaryCard data={summaryData.jobs} />
          <SummaryCard data={summaryData.quotations} />
          <SummaryCard data={summaryData.invoices} />
          <SummaryCard data={summaryData.revenue} />
        </div>

      </div>
    </div>
  )
}

export default Home
