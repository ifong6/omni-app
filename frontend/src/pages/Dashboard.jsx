import { useState, useRef, useEffect, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  HiSearch,
  HiFilter,
  HiDotsVertical,
  HiEye,
  HiPencil,
  HiDownload,
  HiChat,
  HiX,
  HiCheck,
} from 'react-icons/hi'
import { apiConfig } from '../config'

// Status configurations (Light theme - Apple style)
const statusConfig = {
  'in_progress': { label: 'In Progress', bg: 'bg-blue-500/10', text: 'text-blue-600', dot: 'bg-blue-500' },
  'completed': { label: 'Completed', bg: 'bg-green-500/10', text: 'text-green-600', dot: 'bg-green-500' },
  'on_hold': { label: 'On Hold', bg: 'bg-amber-500/10', text: 'text-amber-600', dot: 'bg-amber-500' },
  'pending': { label: 'Pending', bg: 'bg-amber-500/10', text: 'text-amber-600', dot: 'bg-amber-500' },
  'draft': { label: 'Draft', bg: 'bg-gray-100', text: 'text-gray-500', dot: 'bg-gray-400' },
}

// Components
const StatusBadge = ({ status }) => {
  const config = statusConfig[status] || statusConfig['draft']
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium ${config.bg} ${config.text}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${config.dot}`}></span>
      {config.label}
    </span>
  )
}

const ActionMenu = () => (
  <div className="relative group">
    <button className="p-2 hover:bg-gray-100 rounded-lg transition-all duration-300 ease-apple">
      <HiDotsVertical className="text-gray-400" />
    </button>
    <div className="absolute right-0 top-full mt-1 w-40 bg-white rounded-xl shadow-lg border border-gray-100 opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all duration-300 ease-apple z-10">
      <button className="w-full flex items-center gap-2 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 hover:text-gray-900 rounded-t-xl transition-colors">
        <HiEye className="text-gray-400" /> View
      </button>
      <button className="w-full flex items-center gap-2 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 hover:text-gray-900 transition-colors">
        <HiPencil className="text-gray-400" /> Edit
      </button>
      <button className="w-full flex items-center gap-2 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 hover:text-gray-900 rounded-b-xl transition-colors">
        <HiDownload className="text-gray-400" /> Export
      </button>
    </div>
  </div>
)

const SummaryCard = ({ label, value, subtext }) => (
  <div className="bg-gray-50/80 rounded-lg p-3">
    <p className="text-xs text-gray-500">{label}</p>
    <p className="text-lg font-semibold text-gray-900 mt-0.5">{value}</p>
    {subtext && <p className="text-xs text-red-500 mt-0.5">{subtext}</p>}
  </div>
)

// Progress bar for job lifecycle: Quoted → Invoiced → Paid → Received
const progressSteps = ['Quoted', 'Invoiced', 'Paid', 'Received']

// Step-to-tab mapping for navigation
const stepTabMap = ['quotations', 'invoices', 'payments', 'overview']

// state: 'gray' | 'amber' | 'green'
const stepColors = {
  gray:  { circle: 'bg-gray-200', text: 'text-gray-400', line: 'bg-gray-200' },
  amber: { circle: 'bg-amber-400', text: 'text-amber-600', line: 'bg-amber-300' },
  green: { circle: 'bg-green-500', text: 'text-green-600', line: 'bg-green-400' },
}

const JobProgressBar = ({ progress, jobId, navigate }) => {
  const p = progress || {}

  const invoiced = parseFloat(p.invoiced_amount) || 0
  const paid = parseFloat(p.paid_amount) || 0
  const invoiceCount = p.invoice_count || 0
  const quotationCount = p.quotation_count || 0

  // Determine tri-state for each step
  const states = [
    // Quoted: gray if 0, green if >0
    quotationCount > 0 ? 'green' : 'gray',
    // Invoiced: gray if 0, green if any invoices exist
    invoiceCount === 0 ? 'gray' : 'green',
    // Paid: gray if no invoices, amber if partial, green if fully paid
    invoiced === 0 ? 'gray' : paid >= invoiced ? 'green' : paid > 0 ? 'amber' : 'gray',
    // Settled
    p.settled ? 'green' : 'gray',
  ]

  return (
    <div className="flex items-start">
      {progressSteps.map((label, i) => {
        const state = states[i]
        const colors = stepColors[state]
        const prevState = i > 0 ? states[i - 1] : 'gray'
        const prevColors = stepColors[prevState]
        const isClickable = state !== 'gray' && navigate && jobId

        const handleClick = (e) => {
          if (!isClickable) return
          e.stopPropagation()
          navigate(`/dashboard/jobs/${jobId}?tab=${stepTabMap[i]}`)
        }

        return (
          <div key={label} className="flex items-start">
            {i > 0 && (
              <div className="flex items-center h-5">
                <div
                  className={`w-3 h-[2px] ${
                    state !== 'gray' && prevState !== 'gray' ? colors.line : 'bg-gray-200'
                  }`}
                />
              </div>
            )}
            <div className="flex flex-col items-center w-10">
              <div
                onClick={handleClick}
                className={`w-5 h-5 rounded-full flex items-center justify-center flex-shrink-0 transition-all ${colors.circle} ${
                  isClickable ? 'cursor-pointer hover:ring-2 hover:ring-green-200 hover:scale-110' : ''
                }`}
              >
                {state !== 'gray' && <HiCheck className="text-white text-[10px]" />}
              </div>
              <span className={`text-[9px] leading-none mt-1 ${colors.text} ${state !== 'gray' ? 'font-medium' : ''}`}>
                {label}
              </span>
            </div>
          </div>
        )
      })}
    </div>
  )
}

// Jobs Table with progress bar
const JobsTable = ({ data, navigate }) => (
  <table className="w-full">
    <thead>
      <tr className="border-b border-gray-100">
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Job No.</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Client</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Project</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Status</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Progress</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Created</th>
        <th className="text-right py-2.5 px-3"></th>
      </tr>
    </thead>
    <tbody className="divide-y divide-gray-50">
      {data.map((row) => (
        <tr
          key={row.rowId}
          onClick={() => navigate(`/dashboard/jobs/${row.rowId}`)}
          className="hover:bg-gray-50 transition-colors duration-200 cursor-pointer"
        >
          <td className="py-2 px-3 text-xs font-medium text-gray-900">{row.jobNo}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.client}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.project}</td>
          <td className="py-2 px-3"><StatusBadge status={row.status} /></td>
          <td className="py-2 px-3">
            <JobProgressBar
              progress={row.progress}
              jobId={row.rowId}
              navigate={navigate}
            />
          </td>
          <td className="py-2 px-3 text-gray-400 text-xs">{row.created}</td>
          <td className="py-2.5 px-3 text-right" onClick={(e) => e.stopPropagation()}>
            <ActionMenu />
          </td>
        </tr>
      ))}
    </tbody>
  </table>
)

// Floating Chat Widget - Full Height Panel
const FloatingChat = ({ isOpen, setIsOpen, width, setWidth }) => {
  const [messages, setMessages] = useState([
    { id: 1, role: 'assistant', content: 'Hello! How can I help you today?' }
  ])
  const [inputValue, setInputValue] = useState('')
  const isResizing = useRef(false)

  const minWidth = 320
  const maxWidth = typeof window !== 'undefined' ? window.innerWidth * 0.25 : 480

  const handleMouseDown = () => {
    isResizing.current = true
    document.addEventListener('mousemove', handleMouseMove)
    document.addEventListener('mouseup', handleMouseUp)
  }

  const handleMouseMove = (e) => {
    if (!isResizing.current) return
    const newWidth = window.innerWidth - e.clientX
    if (newWidth >= minWidth && newWidth <= maxWidth) {
      setWidth(newWidth)
    }
  }

  const handleMouseUp = () => {
    isResizing.current = false
    document.removeEventListener('mousemove', handleMouseMove)
    document.removeEventListener('mouseup', handleMouseUp)
  }

  const handleSend = () => {
    if (!inputValue.trim()) return

    setMessages(prev => [...prev,
      { id: Date.now(), role: 'user', content: inputValue }
    ])
    setInputValue('')

    setTimeout(() => {
      setMessages(prev => [...prev,
        { id: Date.now() + 1, role: 'assistant', content: 'I received your message. This is a placeholder response from the agentic workflow.' }
      ])
    }, 1000)
  }

  // Floating button when closed
  if (!isOpen) {
    return (
      <button
        onClick={() => setIsOpen(true)}
        className="fixed bottom-6 right-6 w-14 h-14 bg-[#7B52AE] hover:bg-[#6B4599] rounded-2xl shadow-lg transition-all duration-350 ease-apple hover:scale-105 flex items-center justify-center z-50"
        title="Chat with Omnigence AI"
      >
        <div className="relative">
          <HiChat className="text-white text-2xl" />
          <span className="absolute -top-1 -right-1 w-3 h-3 bg-green-400 rounded-full border-2 border-white"></span>
        </div>
      </button>
    )
  }

  // Full-height panel when open
  return (
    <div
      className="fixed top-0 right-0 h-full bg-white shadow-xl flex flex-col z-50 transition-all duration-350 ease-apple animate-slide-in-right"
      style={{ width: `${width}px` }}
    >
      {/* Resize Handle */}
      <div
        onMouseDown={handleMouseDown}
        className="absolute left-0 top-0 bottom-0 w-1.5 cursor-ew-resize hover:bg-[#7B52AE] bg-gray-200 transition-colors duration-200"
      />

      {/* Header */}
      <div className="flex items-center justify-between px-4 py-4 border-b border-gray-100 bg-white">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 bg-[#7B52AE] rounded-xl flex items-center justify-center">
            <span className="text-white font-bold text-xl">O</span>
          </div>
          <div>
            <h3 className="text-gray-900 font-semibold">Omnigence AI</h3>
            <p className="text-gray-500 text-xs">Agentic Workflow Assistant</p>
          </div>
        </div>
        <button
          onClick={() => setIsOpen(false)}
          className="p-2 hover:bg-gray-100 rounded-lg transition-all duration-200"
          title="Close"
        >
          <HiX className="text-gray-500 text-xl" />
        </button>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4 bg-gray-50/50">
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            {msg.role === 'assistant' && (
              <div className="w-8 h-8 bg-[#7B52AE] rounded-lg flex items-center justify-center mr-2 flex-shrink-0">
                <span className="text-white font-bold text-sm">O</span>
              </div>
            )}
            <div
              className={`max-w-[80%] px-4 py-3 rounded-2xl text-sm ${
                msg.role === 'user'
                  ? 'bg-[#7B52AE] text-white rounded-br-md'
                  : 'bg-white border border-gray-100 text-gray-800 rounded-bl-md'
              }`}
            >
              {msg.content}
            </div>
          </div>
        ))}
      </div>

      {/* Input */}
      <div className="p-4 border-t border-gray-100 bg-white">
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyPress={(e) => e.key === 'Enter' && handleSend()}
            placeholder="Type a message..."
            className="flex-1 px-4 py-3 rounded-xl text-sm bg-gray-100 text-gray-800 placeholder-gray-400 border-0 focus:outline-none focus:ring-2 focus:ring-[#7B52AE]/20"
          />
          <button
            onClick={handleSend}
            className={`p-3 rounded-xl transition-all duration-300 ${
              inputValue.trim()
                ? 'bg-[#E3E8F8] hover:bg-[#D4DBF0] text-gray-700'
                : 'bg-gray-100 text-gray-300 cursor-not-allowed'
            }`}
            disabled={!inputValue.trim()}
          >
            <HiChat className="text-lg" />
          </button>
        </div>
        <p className="text-xs text-gray-400 mt-2 text-center">
          Drag left edge to resize
        </p>
      </div>
    </div>
  )
}

// Map backend job status to statusConfig keys
const mapJobStatus = (status) => {
  const mapping = {
    'NEW': 'pending',
    'ACTIVE': 'in_progress',
    'COMPLETED': 'completed',
    'ON_HOLD': 'on_hold',
  }
  return mapping[(status || '').toUpperCase()] || 'pending'
}

const Dashboard = () => {
  const [searchQuery, setSearchQuery] = useState('')

  // Chat panel state - lifted up to control layout
  const [isChatOpen, setIsChatOpen] = useState(false)
  const [chatWidth, setChatWidth] = useState(380)

  // Dynamic data from backend
  const [jobsData, setJobsData] = useState([])

  useEffect(() => {
    const fetchJobs = async () => {
      try {
        const url = `${apiConfig.backend.baseURL}${apiConfig.backend.endpoints.dashboardJobs}`
        const res = await fetch(url)
        if (res.ok) {
          const data = await res.json()
          setJobsData(data.jobs || [])
        }
      } catch (err) {
        console.warn('Failed to fetch jobs:', err)
      }
    }

    fetchJobs()
  }, [])

  // Compute summary stats for jobs from live data
  const jobsSummary = useMemo(() => {
    const total = jobsData.length
    const active = jobsData.filter(j => (j.status || '').toUpperCase() === 'ACTIVE').length
    const completed = jobsData.filter(j => (j.status || '').toUpperCase() === 'COMPLETED').length
    const onHold = jobsData.filter(j => (j.status || '').toUpperCase() === 'ON_HOLD').length
    return { total, active, completed, onHold }
  }, [jobsData])

  const navigate = useNavigate()

  // Map jobs API response to table format with progress object
  const mappedJobs = useMemo(() => jobsData.map(j => ({
    rowId: j.id,
    jobNo: j.job_no || `JOB-${j.id}`,
    client: j.client || 'Unknown',
    project: j.project || j.title || '',
    status: mapJobStatus(j.status),
    progress: j.progress || {
      quotation_count: j.quoted ? 1 : 0,
      invoice_count: j.invoice_status !== 'Not Created' ? 1 : 0,
      invoiced_amount: 0,
      total_quoted: 0,
      paid_amount: 0,
      settled: j.receipt_status !== 'Not Created',
    },
    created: j.date_created ? j.date_created.split('T')[0] : '',
  })), [jobsData])

  return (
    <div className="min-h-screen flex bg-[#F5F5F7]">
      {/* Main Content - shrinks when chat is open */}
      <div
        className="flex-1 p-8 transition-all duration-350 ease-apple overflow-hidden"
        style={{ marginRight: isChatOpen ? `${chatWidth}px` : 0 }}
      >
        {/* Header */}
        <div className="mb-6 max-w-5xl mx-auto">
          <h1 className="text-xl font-semibold text-gray-900 tracking-tight">Dashboard</h1>
          <p className="text-gray-500 mt-1 text-xs">Manage and track your business data</p>
        </div>

      {/* Content Card */}
      <div className="bg-white rounded-2xl mb-6 overflow-hidden shadow-sm border border-gray-100 max-w-5xl mx-auto">
        {/* Search & Filter Bar */}
        <div className="p-3 flex flex-wrap items-center gap-3 border-b border-gray-100">
          <div className="flex-1 min-w-[200px] relative">
            <HiSearch className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="text"
              placeholder="Search jobs..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="input-light w-full pl-9 pr-3 py-1.5 rounded-lg text-xs"
            />
          </div>
          <button className="btn-light flex items-center gap-1.5 px-2.5 py-1.5 text-xs rounded-lg flex-shrink-0">
            <HiFilter />
            Filters
          </button>
        </div>

        {/* Summary Stats */}
        <div className="p-3 grid grid-cols-2 lg:grid-cols-4 gap-3 border-b border-gray-100">
          <SummaryCard label="Total Jobs" value={jobsSummary.total} />
          <SummaryCard label="Active" value={jobsSummary.active} />
          <SummaryCard label="Completed" value={jobsSummary.completed} />
          <SummaryCard label="On Hold" value={jobsSummary.onHold} />
        </div>

        {/* Data Table */}
        <div className="overflow-x-auto">
          <JobsTable data={mappedJobs} navigate={navigate} />
        </div>

        {/* Pagination */}
        <div className="p-3 flex flex-wrap items-center justify-between gap-3 border-t border-gray-100">
          <p className="text-xs text-gray-500 whitespace-nowrap">
            Showing {mappedJobs.length} of {mappedJobs.length} results
          </p>
          <div className="flex items-center gap-2">
            <button className="btn-light px-2.5 py-1 text-xs rounded-lg disabled:opacity-50" disabled>
              Previous
            </button>
            <button className="px-2.5 py-1 text-xs rounded-lg bg-[#F5F4F9] text-[#8B5CF6] border border-[#C4B5FD]">
              1
            </button>
            <button className="btn-light px-2.5 py-1 text-xs rounded-lg disabled:opacity-50" disabled>
              Next
            </button>
          </div>
        </div>
        </div>
      </div>

    </div>
  )
}

export default Dashboard
