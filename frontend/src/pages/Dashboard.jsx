import { useState, useRef, useEffect } from 'react'
import {
  HiClipboardList,
  HiDocumentText,
  HiCurrencyDollar,
  HiReceiptRefund,
  HiSearch,
  HiFilter,
  HiDotsVertical,
  HiEye,
  HiPencil,
  HiDownload,
  HiChat,
  HiX,
  HiMinus,
  HiShoppingCart,
  HiTruck
} from 'react-icons/hi'

// Tab configuration with custom colors
const tabColors = {
  jobs: { icon: '#7B52AE', underline: '#7B52AE' },
  quotations: { icon: '#143109', underline: '#143109' },
  invoices: { icon: '#AAAE7F', underline: '#AAAE7F' },
  receipts: { icon: '#81559B', underline: '#81559B' },
  purchases: { icon: '#2563EB', underline: '#2563EB' },
  deliveries: { icon: '#059669', underline: '#059669' },
}

const tabs = [
  { id: 'jobs', label: 'Jobs', icon: HiClipboardList },
  { id: 'quotations', label: 'Quotations', icon: HiDocumentText },
  { id: 'invoices', label: 'Invoices', icon: HiCurrencyDollar },
  { id: 'receipts', label: 'Receipts', icon: HiReceiptRefund },
  { id: 'purchases', label: 'Purchases', icon: HiShoppingCart },
  { id: 'deliveries', label: 'Deliveries', icon: HiTruck },
]

// Status configurations (Light theme - Apple style)
const statusConfig = {
  'in_progress': { label: 'In Progress', bg: 'bg-blue-500/10', text: 'text-blue-600', dot: 'bg-blue-500' },
  'completed': { label: 'Completed', bg: 'bg-green-500/10', text: 'text-green-600', dot: 'bg-green-500' },
  'on_hold': { label: 'On Hold', bg: 'bg-amber-500/10', text: 'text-amber-600', dot: 'bg-amber-500' },
  'quoted': { label: 'Quoted', bg: 'bg-purple-500/10', text: 'text-purple-600', dot: 'bg-purple-500' },
  'unquoted': { label: 'Unquoted', bg: 'bg-gray-100', text: 'text-gray-500', dot: 'bg-gray-400' },
  'draft': { label: 'Draft', bg: 'bg-gray-100', text: 'text-gray-500', dot: 'bg-gray-400' },
  'sent': { label: 'Sent', bg: 'bg-blue-500/10', text: 'text-blue-600', dot: 'bg-blue-500' },
  'accepted': { label: 'Accepted', bg: 'bg-green-500/10', text: 'text-green-600', dot: 'bg-green-500' },
  'rejected': { label: 'Rejected', bg: 'bg-red-500/10', text: 'text-red-600', dot: 'bg-red-500' },
  'paid': { label: 'Paid', bg: 'bg-green-500/10', text: 'text-green-600', dot: 'bg-green-500' },
  'overdue': { label: 'Overdue', bg: 'bg-red-500/10', text: 'text-red-600', dot: 'bg-red-500' },
  'pending': { label: 'Pending', bg: 'bg-amber-500/10', text: 'text-amber-600', dot: 'bg-amber-500' },
}

// Placeholder data
const placeholderData = {
  jobs: [
    { id: 'JOB-001', client: 'ABC Construction', project: 'Office Renovation', status: 'in_progress', quoteStatus: 'quoted', created: '2024-01-15' },
    { id: 'JOB-002', client: 'XYZ Holdings', project: 'Warehouse Extension', status: 'completed', quoteStatus: 'quoted', created: '2024-01-10' },
    { id: 'JOB-003', client: 'Tech Corp', project: 'Server Room Setup', status: 'on_hold', quoteStatus: 'unquoted', created: '2024-01-20' },
  ],
  quotations: [
    { id: 'QUO-001', client: 'ABC Construction', project: 'Office Renovation', amount: 'MOP 150,000', status: 'accepted', created: '2024-01-15', expiry: '2024-02-15' },
    { id: 'QUO-002', client: 'XYZ Holdings', project: 'Warehouse Extension', amount: 'MOP 280,000', status: 'sent', created: '2024-01-18', expiry: '2024-02-18' },
    { id: 'QUO-003', client: 'Global Inc', project: 'Lobby Design', amount: 'MOP 95,000', status: 'draft', created: '2024-01-22', expiry: '--' },
  ],
  invoices: [
    { id: 'INV-001', client: 'ABC Construction', amount: 'MOP 150,000', status: 'paid', created: '2024-01-20', due: '2024-02-20' },
    { id: 'INV-002', client: 'XYZ Holdings', amount: 'MOP 140,000', status: 'pending', created: '2024-01-22', due: '2024-02-22' },
    { id: 'INV-003', client: 'Tech Corp', amount: 'MOP 50,000', status: 'overdue', created: '2024-01-05', due: '2024-01-20' },
  ],
  receipts: [
    { id: 'REC-001', client: 'ABC Construction', amount: 'MOP 150,000', method: 'Bank Transfer', date: '2024-01-25' },
    { id: 'REC-002', client: 'Global Inc', amount: 'MOP 45,000', method: 'Cheque', date: '2024-01-20' },
  ],
  purchases: [
    { id: 'PO-001', supplier: 'Steel Supply Co', item: 'Steel Beams (50 units)', amount: 'MOP 85,000', status: 'accepted', ordered: '2024-01-12', expected: '2024-02-01' },
    { id: 'PO-002', supplier: 'Macau Electric Ltd', item: 'Cable & Wiring Kit', amount: 'MOP 32,000', status: 'pending', ordered: '2024-01-18', expected: '2024-02-10' },
    { id: 'PO-003', supplier: 'Concrete Plus', item: 'Ready-Mix Concrete (20m³)', amount: 'MOP 48,000', status: 'sent', ordered: '2024-01-22', expected: '2024-02-15' },
  ],
  deliveries: [
    { id: 'DEL-001', supplier: 'Steel Supply Co', item: 'Steel Beams (50 units)', status: 'completed', dispatched: '2024-01-28', delivered: '2024-01-30' },
    { id: 'DEL-002', supplier: 'Macau Electric Ltd', item: 'Cable & Wiring Kit', status: 'in_progress', dispatched: '2024-02-05', delivered: '--' },
    { id: 'DEL-003', supplier: 'Timber World', item: 'Plywood Sheets (200 pcs)', status: 'pending', dispatched: '--', delivered: '--' },
  ],
}

const summaryStats = {
  jobs: { total: 3, active: 1, completed: 1, pending: 1 },
  quotations: { total: 3, accepted: 1, pending: 2, value: 'MOP 525,000' },
  invoices: { total: 3, paid: 1, pending: 1, overdue: 1 },
  receipts: { total: 2, thisMonth: 2, value: 'MOP 195,000' },
  purchases: { total: 3, accepted: 1, pending: 2, value: 'MOP 165,000' },
  deliveries: { total: 3, delivered: 1, inTransit: 1, pending: 1 },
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

// Table Components
const JobsTable = ({ data }) => (
  <table className="w-full">
    <thead>
      <tr className="border-b border-gray-100">
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Job No.</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Client</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Project</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Status</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Quote</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Created</th>
        <th className="text-right py-2.5 px-3"></th>
      </tr>
    </thead>
    <tbody className="divide-y divide-gray-50">
      {data.map((row) => (
        <tr key={row.id} className="hover:bg-gray-50 transition-colors duration-200">
          <td className="py-2 px-3 text-xs font-medium text-gray-900">{row.id}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.client}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.project}</td>
          <td className="py-2 px-3"><StatusBadge status={row.status} /></td>
          <td className="py-2 px-3"><StatusBadge status={row.quoteStatus} /></td>
          <td className="py-2 px-3 text-gray-400 text-xs">{row.created}</td>
          <td className="py-2.5 px-3 text-right"><ActionMenu /></td>
        </tr>
      ))}
    </tbody>
  </table>
)

const QuotationsTable = ({ data }) => (
  <table className="w-full">
    <thead>
      <tr className="border-b border-gray-100">
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Quote No.</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Client</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Project</th>
        <th className="text-right py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Amount</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Status</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Expiry</th>
        <th className="text-right py-2.5 px-3"></th>
      </tr>
    </thead>
    <tbody className="divide-y divide-gray-50">
      {data.map((row) => (
        <tr key={row.id} className="hover:bg-gray-50 transition-colors duration-200">
          <td className="py-2 px-3 text-xs font-medium text-gray-900">{row.id}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.client}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.project}</td>
          <td className="py-2 px-3 text-right text-xs font-medium text-gray-900">{row.amount}</td>
          <td className="py-2 px-3"><StatusBadge status={row.status} /></td>
          <td className="py-2 px-3 text-gray-400 text-xs">{row.expiry}</td>
          <td className="py-2.5 px-3 text-right"><ActionMenu /></td>
        </tr>
      ))}
    </tbody>
  </table>
)

const InvoicesTable = ({ data }) => (
  <table className="w-full">
    <thead>
      <tr className="border-b border-gray-100">
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Invoice No.</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Client</th>
        <th className="text-right py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Amount</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Status</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Due Date</th>
        <th className="text-right py-2.5 px-3"></th>
      </tr>
    </thead>
    <tbody className="divide-y divide-gray-50">
      {data.map((row) => (
        <tr key={row.id} className="hover:bg-gray-50 transition-colors duration-200">
          <td className="py-2 px-3 text-xs font-medium text-gray-900">{row.id}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.client}</td>
          <td className="py-2 px-3 text-right text-xs font-medium text-gray-900">{row.amount}</td>
          <td className="py-2 px-3"><StatusBadge status={row.status} /></td>
          <td className="py-2 px-3 text-gray-400 text-xs">{row.due}</td>
          <td className="py-2.5 px-3 text-right"><ActionMenu /></td>
        </tr>
      ))}
    </tbody>
  </table>
)

const ReceiptsTable = ({ data }) => (
  <table className="w-full">
    <thead>
      <tr className="border-b border-gray-100">
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Receipt No.</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Client</th>
        <th className="text-right py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Amount</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Method</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Date</th>
        <th className="text-right py-2.5 px-3"></th>
      </tr>
    </thead>
    <tbody className="divide-y divide-gray-50">
      {data.map((row) => (
        <tr key={row.id} className="hover:bg-gray-50 transition-colors duration-200">
          <td className="py-2 px-3 text-xs font-medium text-gray-900">{row.id}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.client}</td>
          <td className="py-2 px-3 text-right text-xs font-medium text-gray-900">{row.amount}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.method}</td>
          <td className="py-2 px-3 text-gray-400 text-xs">{row.date}</td>
          <td className="py-2.5 px-3 text-right"><ActionMenu /></td>
        </tr>
      ))}
    </tbody>
  </table>
)

const PurchasesTable = ({ data }) => (
  <table className="w-full">
    <thead>
      <tr className="border-b border-gray-100">
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">PO No.</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Supplier</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Item</th>
        <th className="text-right py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Amount</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Status</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Expected</th>
        <th className="text-right py-2 px-3"></th>
      </tr>
    </thead>
    <tbody className="divide-y divide-gray-50">
      {data.map((row) => (
        <tr key={row.id} className="hover:bg-gray-50 transition-colors duration-200">
          <td className="py-2 px-3 text-xs font-medium text-gray-900">{row.id}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.supplier}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.item}</td>
          <td className="py-2 px-3 text-right text-xs font-medium text-gray-900">{row.amount}</td>
          <td className="py-2 px-3"><StatusBadge status={row.status} /></td>
          <td className="py-2 px-3 text-gray-400 text-xs">{row.expected}</td>
          <td className="py-2 px-3 text-right"><ActionMenu /></td>
        </tr>
      ))}
    </tbody>
  </table>
)

const DeliveriesTable = ({ data }) => (
  <table className="w-full">
    <thead>
      <tr className="border-b border-gray-100">
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Delivery No.</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Supplier</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Item</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Status</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Dispatched</th>
        <th className="text-left py-2 px-3 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Delivered</th>
        <th className="text-right py-2 px-3"></th>
      </tr>
    </thead>
    <tbody className="divide-y divide-gray-50">
      {data.map((row) => (
        <tr key={row.id} className="hover:bg-gray-50 transition-colors duration-200">
          <td className="py-2 px-3 text-xs font-medium text-gray-900">{row.id}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.supplier}</td>
          <td className="py-2 px-3 text-xs text-gray-600">{row.item}</td>
          <td className="py-2 px-3"><StatusBadge status={row.status} /></td>
          <td className="py-2 px-3 text-gray-400 text-xs">{row.dispatched}</td>
          <td className="py-2 px-3 text-gray-400 text-xs">{row.delivered}</td>
          <td className="py-2 px-3 text-right"><ActionMenu /></td>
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

const Dashboard = () => {
  const [activeTab, setActiveTab] = useState('jobs')
  const [searchQuery, setSearchQuery] = useState('')

  // Chat panel state - lifted up to control layout
  const [isChatOpen, setIsChatOpen] = useState(false)
  const [chatWidth, setChatWidth] = useState(380)

  const renderSummary = () => {
    const stats = summaryStats[activeTab]
    switch (activeTab) {
      case 'jobs':
        return (
          <>
            <SummaryCard label="Total Jobs" value={stats.total} />
            <SummaryCard label="Active" value={stats.active} />
            <SummaryCard label="Completed" value={stats.completed} />
            <SummaryCard label="On Hold" value={stats.pending} />
          </>
        )
      case 'quotations':
        return (
          <>
            <SummaryCard label="Total Quotes" value={stats.total} />
            <SummaryCard label="Accepted" value={stats.accepted} />
            <SummaryCard label="Pending" value={stats.pending} />
            <SummaryCard label="Total Value" value={stats.value} />
          </>
        )
      case 'invoices':
        return (
          <>
            <SummaryCard label="Total Invoices" value={stats.total} />
            <SummaryCard label="Paid" value={stats.paid} />
            <SummaryCard label="Pending" value={stats.pending} />
            <SummaryCard label="Overdue" value={stats.overdue} subtext="Needs attention" />
          </>
        )
      case 'receipts':
        return (
          <>
            <SummaryCard label="Total Receipts" value={stats.total} />
            <SummaryCard label="This Month" value={stats.thisMonth} />
            <SummaryCard label="Total Received" value={stats.value} />
          </>
        )
      case 'purchases':
        return (
          <>
            <SummaryCard label="Total POs" value={stats.total} />
            <SummaryCard label="Accepted" value={stats.accepted} />
            <SummaryCard label="Pending" value={stats.pending} />
            <SummaryCard label="Total Value" value={stats.value} />
          </>
        )
      case 'deliveries':
        return (
          <>
            <SummaryCard label="Total Deliveries" value={stats.total} />
            <SummaryCard label="Delivered" value={stats.delivered} />
            <SummaryCard label="In Transit" value={stats.inTransit} />
            <SummaryCard label="Pending" value={stats.pending} />
          </>
        )
      default:
        return null
    }
  }

  const renderTable = () => {
    const data = placeholderData[activeTab]
    switch (activeTab) {
      case 'jobs': return <JobsTable data={data} />
      case 'quotations': return <QuotationsTable data={data} />
      case 'invoices': return <InvoicesTable data={data} />
      case 'receipts': return <ReceiptsTable data={data} />
      case 'purchases': return <PurchasesTable data={data} />
      case 'deliveries': return <DeliveriesTable data={data} />
      default: return null
    }
  }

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

      {/* Tabs */}
      <div className="bg-white rounded-2xl mb-6 overflow-hidden shadow-sm border border-gray-100 max-w-5xl mx-auto">
        <div className="flex border-b border-gray-100 overflow-x-auto">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-1.5 px-3 py-2.5 text-xs font-medium transition-all duration-300 ease-apple relative whitespace-nowrap ${
                activeTab === tab.id
                  ? 'text-gray-900'
                  : 'text-gray-400 hover:text-gray-600'
              }`}
            >
              <tab.icon
                className="text-lg"
                style={{ color: activeTab === tab.id ? tabColors[tab.id].icon : undefined }}
              />
              {tab.label}
              {activeTab === tab.id && (
                <span
                  className="absolute bottom-0 left-0 right-0 h-0.5 rounded-full"
                  style={{ backgroundColor: tabColors[tab.id].underline }}
                ></span>
              )}
            </button>
          ))}
        </div>

        {/* Search & Filter Bar */}
        <div className="p-3 flex flex-wrap items-center gap-3 border-b border-gray-100">
          <div className="flex-1 min-w-[200px] relative">
            <HiSearch className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="text"
              placeholder={`Search ${activeTab}...`}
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
          {renderSummary()}
        </div>

        {/* Data Table */}
        <div className="overflow-x-auto">
          {renderTable()}
        </div>

        {/* Pagination */}
        <div className="p-3 flex flex-wrap items-center justify-between gap-3 border-t border-gray-100">
          <p className="text-xs text-gray-500 whitespace-nowrap">
            Showing {placeholderData[activeTab].length} of {placeholderData[activeTab].length} results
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
