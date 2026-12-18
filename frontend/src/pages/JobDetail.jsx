import { useState, useEffect, useMemo, useCallback, Fragment } from 'react'
import { useParams, useSearchParams, Link, useNavigate } from 'react-router-dom'
import { HiCheck, HiChevronRight, HiArrowLeft } from 'react-icons/hi'
import { apiConfig } from '../config'
import { useActiveTemplateStore } from '../state/activeTemplateStore'
import { useFinanceContextStore } from '../state/financeContextStore'

// ---------- Status badge (mirrors Dashboard) ----------
const statusConfig = {
  active: { label: 'Active', bg: 'bg-blue-500/10', text: 'text-blue-600', dot: 'bg-blue-500' },
  in_progress: { label: 'In Progress', bg: 'bg-blue-500/10', text: 'text-blue-600', dot: 'bg-blue-500' },
  completed: { label: 'Completed', bg: 'bg-green-500/10', text: 'text-green-600', dot: 'bg-green-500' },
  on_hold: { label: 'On Hold', bg: 'bg-amber-500/10', text: 'text-amber-600', dot: 'bg-amber-500' },
  pending: { label: 'Pending', bg: 'bg-amber-500/10', text: 'text-amber-600', dot: 'bg-amber-500' },
  draft: { label: 'Draft', bg: 'bg-gray-100', text: 'text-gray-500', dot: 'bg-gray-400' },
  DRAFTED: { label: 'Drafted', bg: 'bg-gray-100', text: 'text-gray-500', dot: 'bg-gray-400' },
  CREATED: { label: 'Created', bg: 'bg-gray-100', text: 'text-gray-500', dot: 'bg-gray-400' },
  SENT: { label: 'Sent', bg: 'bg-blue-500/10', text: 'text-blue-600', dot: 'bg-blue-500' },
  ISSUED: { label: 'Sent', bg: 'bg-blue-500/10', text: 'text-blue-600', dot: 'bg-blue-500' },
  ACCEPTED: { label: 'Signed', bg: 'bg-green-500/10', text: 'text-green-600', dot: 'bg-green-500' },
  Paid: { label: 'Paid', bg: 'bg-green-500/10', text: 'text-green-600', dot: 'bg-green-500' },
  Unpaid: { label: 'Unpaid', bg: 'bg-red-500/10', text: 'text-red-600', dot: 'bg-red-500' },
  Overdue: { label: 'Overdue', bg: 'bg-red-500/10', text: 'text-red-600', dot: 'bg-red-500' },
  'Partially Paid': { label: 'Partially Paid', bg: 'bg-amber-500/10', text: 'text-amber-600', dot: 'bg-amber-500' },
}

const StatusBadge = ({ status }) => {
  const config = statusConfig[status] || statusConfig['draft']
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium ${config.bg} ${config.text}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${config.dot}`} />
      {config.label}
    </span>
  )
}

// ---------- Progress stepper (large version) ----------
const progressSteps = ['Quoted', 'Invoiced', 'Paid', 'Settled']

// Step-to-tab mapping (mirrors the Dashboard table stepper)
const stepTabMap = ['quotations', 'invoices', 'payments', 'overview']

const stepColors = {
  gray:  { circle: 'bg-gray-200', text: 'text-gray-400', line: 'bg-gray-200' },
  amber: { circle: 'bg-amber-400', text: 'text-amber-600', line: 'bg-amber-300' },
  green: { circle: 'bg-green-500', text: 'text-green-600', line: 'bg-green-400' },
}

// Quotation lifecycle -> stepper color (mirrors Dashboard.jsx's QUOTED_STATE):
// created/sent = amber (waiting on the client), signed = green.
const QUOTED_STATE = { CREATED: 'amber', ISSUED: 'amber', ACCEPTED: 'green' }

// Jobs are always created with status 'NEW' and it's never updated afterward
// (mirrors Dashboard.jsx's mapJobStatus) — derive Pending vs In Progress from
// the newest quotation's lifecycle instead of the static field.
const deriveJobStatus = (job) => {
  const raw = (job.status || '').toUpperCase()
  const explicit = { ACTIVE: 'in_progress', COMPLETED: 'completed', ON_HOLD: 'on_hold' }
  if (explicit[raw]) return explicit[raw]
  return job.quotations?.[0]?.status ? 'in_progress' : 'pending'
}

const LargeProgressStepper = ({ job, onStepClick }) => {
  const quotations = job.quotations || []
  const invoices = job.invoices || []
  const totalInvoiced = invoices.reduce((s, inv) => s + (parseFloat(inv.total_amount) || 0), 0)
  const totalPaid = invoices.reduce((s, inv) =>
    s + (inv.payments || []).reduce((ps, p) => ps + (parseFloat(p.amount) || 0), 0), 0)

  const states = [
    // Quoted: gray until created, amber while awaiting signature, green once signed
    // (quotations are returned newest-first, so [0] is the current one)
    quotations.length ? (QUOTED_STATE[quotations[0].status] || 'gray') : 'gray',
    // Invoiced: green if any invoices exist
    invoices.length > 0 ? 'green' : 'gray',
    // Paid: gray if nothing invoiced, amber if partial, green if fully paid
    totalInvoiced === 0 ? 'gray' : totalPaid >= totalInvoiced ? 'green' : totalPaid > 0 ? 'amber' : 'gray',
    // Settled: green only if invoiced > 0 and fully paid
    totalInvoiced > 0 && totalPaid >= totalInvoiced ? 'green' : 'gray',
  ]

  return (
    <div className="flex items-start">
      {progressSteps.map((label, i) => {
        const state = states[i]
        const colors = stepColors[state]
        const prevState = i > 0 ? states[i - 1] : 'gray'
        const isClickable = state !== 'gray' && onStepClick
        return (
          <div key={label} className="flex items-start">
            {i > 0 && (
              <div className="flex items-center h-8">
                <div className={`w-4 h-[2px] ${
                  state !== 'gray' && prevState !== 'gray' ? colors.line : 'bg-gray-200'
                }`} />
              </div>
            )}
            <div className="flex flex-col items-center w-14">
              <div
                onClick={isClickable ? () => onStepClick(stepTabMap[i]) : undefined}
                className={`w-8 h-8 rounded-full flex items-center justify-center transition-all ${colors.circle} ${
                  isClickable ? 'cursor-pointer hover:ring-2 hover:ring-green-200 hover:scale-110' : ''
                }`}
              >
                {state !== 'gray' && <HiCheck className="text-white text-sm" />}
              </div>
              <span className={`text-[10px] mt-1.5 font-medium ${colors.text}`}>
                {label}
              </span>
            </div>
          </div>
        )
      })}
    </div>
  )
}

// ---------- Summary card ----------
const SummaryCard = ({ label, value, accent }) => (
  <div className="bg-gray-50/80 rounded-xl p-4">
    <p className="text-xs text-gray-500">{label}</p>
    <p className={`text-xl font-semibold mt-1 ${accent || 'text-gray-900'}`}>{value}</p>
  </div>
)

// ---------- Tabs ----------
const TABS = [
  { key: 'overview', label: 'Overview' },
  { key: 'quotations', label: 'Quotations' },
  { key: 'invoices', label: 'Invoices' },
  { key: 'payments', label: 'Receipts' },
]

const TabBar = ({ active, onChange }) => (
  <div className="flex gap-1 border-b border-gray-100">
    {TABS.map(({ key, label }) => (
      <button
        key={key}
        onClick={() => onChange(key)}
        className={`px-4 py-2.5 text-sm font-medium transition-colors relative ${
          active === key
            ? 'text-[#7B52AE]'
            : 'text-gray-500 hover:text-gray-700'
        }`}
      >
        {label}
        {active === key && (
          <span className="absolute bottom-0 left-0 right-0 h-[2px] bg-[#7B52AE] rounded-t" />
        )}
      </button>
    ))}
  </div>
)

// ---------- Helpers ----------
const formatCurrency = (amount, currency = 'MOP') => {
  const num = parseFloat(amount) || 0
  return `${currency} ${num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

const formatDate = (dateStr) => {
  if (!dateStr) return '-'
  return dateStr.split('T')[0]
}

// ---------- Tab content: Overview ----------
const OverviewTab = ({ job }) => {
  const quotations = job.quotations || []
  const invoices = job.invoices || []

  const totalQuoted = quotations.reduce((sum, q) => sum + (parseFloat(q.total_amount) || 0), 0)
  const totalInvoiced = invoices.reduce((sum, inv) => sum + (parseFloat(inv.total_amount) || 0), 0)
  const totalPaid = invoices.reduce((sum, inv) => {
    const payments = inv.payments || []
    return sum + payments.reduce((ps, p) => ps + (parseFloat(p.amount) || 0), 0)
  }, 0)
  const outstanding = totalInvoiced - totalPaid

  const company = job.company || {}

  return (
    <div className="space-y-6">
      {/* Financial summary */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <SummaryCard label="Total Quoted" value={formatCurrency(totalQuoted)} />
        <SummaryCard label="Total Invoiced" value={formatCurrency(totalInvoiced)} />
        <SummaryCard label="Total Paid" value={formatCurrency(totalPaid)} accent="text-green-600" />
        <SummaryCard
          label="Outstanding"
          value={formatCurrency(outstanding)}
          accent={outstanding > 0 ? 'text-red-600' : 'text-gray-900'}
        />
      </div>

      {/* Two-column layout: metadata + company */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Job metadata */}
        <div className="bg-white rounded-xl border border-gray-100 p-5">
          <h3 className="text-sm font-semibold text-gray-900 mb-3">Job Details</h3>
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between">
              <dt className="text-gray-500">Status</dt>
              <dd><StatusBadge status={deriveJobStatus(job)} /></dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-gray-500">Start Date</dt>
              <dd className="text-gray-900">{formatDate(job.start_date)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-gray-500">Created</dt>
              <dd className="text-gray-900">{formatDate(job.created_at)}</dd>
            </div>
            {job.notes && (
              <div className="pt-2 border-t border-gray-50">
                <dt className="text-gray-500 mb-1">Notes</dt>
                <dd className="text-gray-700 text-xs">{job.notes}</dd>
              </div>
            )}
          </dl>
        </div>

        {/* Company info */}
        <div className="bg-white rounded-xl border border-gray-100 p-5">
          <h3 className="text-sm font-semibold text-gray-900 mb-3">Company</h3>
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between">
              <dt className="text-gray-500">Name</dt>
              <dd className="text-gray-900 font-medium">{company.name || '-'}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-gray-500">Contact</dt>
              <dd className="text-gray-900">{company.contact_name || '-'}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-gray-500">Phone</dt>
              <dd className="text-gray-900">{company.phone || '-'}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-gray-500">Email</dt>
              <dd className="text-gray-900">{company.email || '-'}</dd>
            </div>
            <div className="pt-2 border-t border-gray-50">
              <dt className="text-gray-500 mb-1">Address</dt>
              <dd className="text-gray-700 text-xs">{company.address || '-'}</dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  )
}

// ---------- Tab content: Quotations ----------
// Line items shown when a quotation row is expanded (mirrors the template table)
const QuotationLineItems = ({ items, currency }) => {
  return (
    <div className="px-4 py-3 space-y-2">
      <span className="text-[11px] font-medium text-gray-500 uppercase tracking-wider">Line Items</span>
      {!items?.length ? (
        <p className="py-3 text-xs text-gray-400">No line items</p>
      ) : (
        <table className="w-full border border-gray-100 rounded-lg overflow-hidden">
          <thead>
            <tr className="bg-gray-50/70 text-[10px] uppercase tracking-wider text-gray-500">
              <th className="text-left py-2 px-3 font-medium">序號 No.</th>
              <th className="text-left py-2 px-3 font-medium">內容 Content</th>
              <th className="text-center py-2 px-3 font-medium">數量 Qty</th>
              <th className="text-left py-2 px-3 font-medium">單位 Unit</th>
              <th className="text-right py-2 px-3 font-medium">單價 Unit Price</th>
              <th className="text-center py-2 px-3 font-medium">折扣 Disc.</th>
              <th className="text-right py-2 px-3 font-medium">小計 Subtotal</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {items.map((it) => (
              <tr key={it.no} className="text-xs text-gray-700">
                <td className="py-2 px-3 text-gray-500">{it.no}</td>
                <td className="py-2 px-3">{it.content}</td>
                <td className="py-2 px-3 text-center">{it.quantity}</td>
                <td className="py-2 px-3">{it.unit}</td>
                <td className="py-2 px-3 text-right">{formatCurrency(it.unit_price, currency)}</td>
                <td className="py-2 px-3 text-center">{it.discount ?? 0}</td>
                <td className="py-2 px-3 text-right font-medium text-gray-900">{formatCurrency(it.subtotal, currency)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

const QuotationsTab = ({ quotations, onStatusChanged }) => {
  const addChatDocument = useActiveTemplateStore((s) => s.addChatDocument)
  const setFinanceContext = useFinanceContextStore((s) => s.setContext)
  const [loadingQuoNo, setLoadingQuoNo] = useState(null)
  const [renderError, setRenderError] = useState(null)
  const [expandedQuoNo, setExpandedQuoNo] = useState(null)
  const [statusBusyQuoNo, setStatusBusyQuoNo] = useState(null)

  const toggleExpand = (quo) => {
    setExpandedQuoNo((cur) => (cur === quo.quo_no ? null : quo.quo_no))
    // Make this the active quotation so the chat agent targets it
    setFinanceContext({ activeQuoNo: quo.quo_no })
  }

  const handleStatusChange = async (quo, status) => {
    if (statusBusyQuoNo) return
    setStatusBusyQuoNo(quo.quo_no)
    try {
      const url = `${apiConfig.backend.baseURL}/agent/dashboard/quotations/${encodeURIComponent(quo.quo_no)}/status`
      const res = await fetch(url, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status }),
      })
      if (!res.ok) {
        const body = await res.json().catch(() => ({}))
        window.alert(body.detail || `Failed to update status (HTTP ${res.status}).`)
        return
      }
      onStatusChanged?.()
    } catch (err) {
      window.alert(`Failed to update status: ${err.message || err}`)
    } finally {
      setStatusBusyQuoNo(null)
    }
  }

  const handleRender = async (quo) => {
    if (loadingQuoNo) return
    // Make this the active quotation so the chat agent targets it
    setFinanceContext({ activeQuoNo: quo.quo_no })
    setLoadingQuoNo(quo.quo_no)
    setRenderError(null)
    try {
      const url = `${apiConfig.backend.baseURL}/agent/dashboard/quotations/${encodeURIComponent(quo.quo_no)}/render`
      const res = await fetch(url)
      if (!res.ok) throw new Error(`Failed to render quotation (${res.status})`)
      const { document: doc } = await res.json()
      if (!doc?.jsx_code) {
        setRenderError('No quotation template found in the library for this client.')
        return
      }
      // Opens the global right-side preview panel (store sets isPanelOpen)
      addChatDocument({
        id: quo.quo_no,
        name: `${quo.quo_no} Quotation`,
        jsxCode: doc.jsx_code,
        docType: doc.doc_type || 'quotation',
        data: doc.data || null,
        timestamp: Date.now(),
      })
    } catch (err) {
      setRenderError(err.message)
    } finally {
      setLoadingQuoNo(null)
    }
  }

  if (!quotations?.length) {
    return (
      <div className="text-center py-16">
        <p className="text-gray-400 text-sm">No quotations yet</p>
      </div>
    )
  }

  return (
    <div className="overflow-x-auto">
      {renderError && (
        <p className="px-4 pb-2 text-xs text-red-500">{renderError}</p>
      )}
      <table className="w-full">
        <thead>
          <tr className="border-b border-gray-100">
            <th className="w-8 py-2.5 px-2"></th>
            <th className="text-left py-2.5 px-4 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Quo No.</th>
            <th className="text-left py-2.5 px-4 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Date Issued</th>
            <th className="text-left py-2.5 px-4 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Status</th>
            <th className="text-left py-2.5 px-4 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Currency</th>
            <th className="text-right py-2.5 px-4 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Total Amount</th>
            <th className="text-center py-2.5 px-4 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Revision</th>
            <th className="py-2.5 px-4"></th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-50">
          {quotations.map((q) => (
            <Fragment key={q.id}>
              <tr
                onClick={() => toggleExpand(q)}
                className="hover:bg-gray-50/50 transition-colors cursor-pointer"
                title="Click to show line items"
              >
                <td className="w-8 py-2.5 px-2 text-center">
                  <HiChevronRight
                    className={`text-sm text-[#A98BD0] transition-transform ${expandedQuoNo === q.quo_no ? 'rotate-90' : ''}`}
                  />
                </td>
                <td className="py-2.5 px-4 text-xs font-medium text-gray-900">{q.quo_no}</td>
                <td className="py-2.5 px-4 text-xs text-gray-600">{formatDate(q.date_issued)}</td>
                <td className="py-2.5 px-4"><StatusBadge status={q.status} /></td>
                <td className="py-2.5 px-4 text-xs text-gray-600">{q.currency}</td>
                <td className="py-2.5 px-4 text-xs text-gray-900 text-right font-medium">
                  {formatCurrency(q.total_amount, q.currency)}
                </td>
                <td className="py-2.5 px-4 text-xs text-gray-500 text-center">{q.revision_no ?? 0}</td>
                <td className="py-2.5 px-4 text-right">
                  <div className="flex items-center justify-end gap-2">
                    {q.status === 'CREATED' && (
                      <button
                        onClick={(e) => { e.stopPropagation(); handleStatusChange(q, 'ISSUED') }}
                        disabled={statusBusyQuoNo === q.quo_no}
                        className="whitespace-nowrap text-xs font-medium text-amber-700 hover:bg-amber-100 disabled:opacity-50 bg-amber-50 border border-amber-200 px-3 py-1.5 rounded-lg transition-colors"
                      >
                        {statusBusyQuoNo === q.quo_no ? 'Updating…' : 'Mark as Sent'}
                      </button>
                    )}
                    {(q.status === 'CREATED' || q.status === 'ISSUED') && (
                      <button
                        onClick={(e) => { e.stopPropagation(); handleStatusChange(q, 'ACCEPTED') }}
                        disabled={statusBusyQuoNo === q.quo_no}
                        className="whitespace-nowrap text-xs font-medium text-green-700 hover:bg-green-100 disabled:opacity-50 bg-green-50 border border-green-200 px-3 py-1.5 rounded-lg transition-colors"
                      >
                        {statusBusyQuoNo === q.quo_no ? 'Updating…' : 'Mark as Signed'}
                      </button>
                    )}
                    <button
                      onClick={(e) => { e.stopPropagation(); handleRender(q) }}
                      disabled={loadingQuoNo === q.quo_no}
                      className="whitespace-nowrap text-xs font-medium text-[#7B52AE] hover:bg-[#EDE9F7] disabled:opacity-50 bg-[#F5F4F9] border border-[#C4B5FD] px-3 py-1.5 rounded-lg transition-colors"
                    >
                      {loadingQuoNo === q.quo_no ? 'Opening…' : 'Open PDF Preview'}
                    </button>
                  </div>
                </td>
              </tr>
              {expandedQuoNo === q.quo_no && (
                <tr className="bg-gray-50/30">
                  <td colSpan={8}>
                    <QuotationLineItems items={q.items} currency={q.currency} />
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ---------- Tab content: Invoices ----------
const InvoiceCard = ({ invoice }) => {
  const items = invoice.items || []
  const payments = invoice.payments || []
  const totalPaid = payments.reduce((sum, p) => sum + (parseFloat(p.amount) || 0), 0)
  const balance = (parseFloat(invoice.total_amount) || 0) - totalPaid

  return (
    <div className="bg-white rounded-xl border border-gray-100 overflow-hidden">
      {/* Invoice header */}
      <div className="p-4 flex flex-wrap items-center justify-between gap-3 border-b border-gray-50">
        <div className="flex items-center gap-3">
          <h4 className="text-sm font-semibold text-gray-900">{invoice.invoice_no}</h4>
          <StatusBadge status={invoice.status} />
        </div>
        <div className="flex items-center gap-4 text-xs text-gray-500">
          <span>Issued: {formatDate(invoice.date_issued)}</span>
          <span>Due: {formatDate(invoice.date_due)}</span>
          <span className="text-sm font-semibold text-gray-900">
            {formatCurrency(invoice.total_amount, invoice.currency)}
          </span>
        </div>
      </div>

      {/* Line items */}
      {items.length > 0 && (
        <div className="px-4 py-3 border-b border-gray-50">
          <p className="text-[11px] font-medium text-gray-500 uppercase tracking-wider mb-2">Line Items</p>
          <table className="w-full">
            <thead>
              <tr className="text-[11px] text-gray-400">
                <th className="text-left py-1 font-medium">Description</th>
                <th className="text-center py-1 font-medium w-16">Qty</th>
                <th className="text-right py-1 font-medium w-24">Unit Price</th>
                <th className="text-right py-1 font-medium w-24">Amount</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.id} className="text-xs">
                  <td className="py-1 text-gray-700">{item.description}</td>
                  <td className="py-1 text-gray-600 text-center">{item.quantity}</td>
                  <td className="py-1 text-gray-600 text-right">{formatCurrency(item.unit_price, invoice.currency)}</td>
                  <td className="py-1 text-gray-900 text-right font-medium">{formatCurrency(item.amount, invoice.currency)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Payments + balance */}
      <div className="px-4 py-3 bg-gray-50/50">
        {payments.length > 0 ? (
          <>
            <p className="text-[11px] font-medium text-gray-500 uppercase tracking-wider mb-2">Payments</p>
            <div className="space-y-1.5">
              {payments.map((p) => (
                <div key={p.id} className="flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2">
                    <span className="text-gray-900 font-medium">{p.payment_no}</span>
                    <span className="text-gray-400">{formatDate(p.payment_date)}</span>
                    <span className="text-gray-400 capitalize">{(p.payment_method || '').replace('_', ' ')}</span>
                  </div>
                  <span className="text-green-600 font-medium">{formatCurrency(p.amount, invoice.currency)}</span>
                </div>
              ))}
            </div>
          </>
        ) : (
          <p className="text-xs text-gray-400">No payments recorded</p>
        )}

        <div className="flex items-center justify-between mt-3 pt-2 border-t border-gray-200">
          <span className="text-xs text-gray-500 font-medium">Balance Remaining</span>
          <span className={`text-sm font-semibold ${balance > 0 ? 'text-red-600' : 'text-green-600'}`}>
            {formatCurrency(balance, invoice.currency)}
          </span>
        </div>
      </div>
    </div>
  )
}

const InvoicesTab = ({ invoices }) => {
  if (!invoices?.length) {
    return (
      <div className="text-center py-16">
        <p className="text-gray-400 text-sm">No invoices yet</p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {invoices.map((inv) => (
        <InvoiceCard key={inv.id} invoice={inv} />
      ))}
    </div>
  )
}

// ---------- Tab content: Payments ----------
const PaymentsTab = ({ invoices }) => {
  const allPayments = useMemo(() => {
    return (invoices || []).flatMap((inv) =>
      (inv.payments || []).map((p) => ({
        ...p,
        invoice_no: inv.invoice_no,
        currency: inv.currency,
      }))
    )
  }, [invoices])

  if (!allPayments.length) {
    return (
      <div className="text-center py-16">
        <p className="text-gray-400 text-sm">No payments yet</p>
      </div>
    )
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead>
          <tr className="border-b border-gray-100">
            <th className="text-left py-2.5 px-4 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Payment No.</th>
            <th className="text-left py-2.5 px-4 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Date</th>
            <th className="text-right py-2.5 px-4 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Amount</th>
            <th className="text-left py-2.5 px-4 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Method</th>
            <th className="text-left py-2.5 px-4 text-[11px] font-medium text-gray-500 uppercase tracking-wider">Linked Invoice</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-50">
          {allPayments.map((p) => (
            <tr key={p.id} className="hover:bg-gray-50/50 transition-colors">
              <td className="py-2.5 px-4 text-xs font-medium text-gray-900">{p.payment_no}</td>
              <td className="py-2.5 px-4 text-xs text-gray-600">{formatDate(p.payment_date)}</td>
              <td className="py-2.5 px-4 text-xs text-green-600 font-medium text-right">
                {formatCurrency(p.amount, p.currency)}
              </td>
              <td className="py-2.5 px-4 text-xs text-gray-600 capitalize">{(p.payment_method || '').replace('_', ' ')}</td>
              <td className="py-2.5 px-4 text-xs text-gray-600">{p.invoice_no}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ---------- Loading skeleton ----------
const LoadingSkeleton = () => (
  <div className="animate-pulse space-y-6 p-6">
    <div className="h-4 bg-gray-200 rounded w-48" />
    <div className="h-8 bg-gray-200 rounded w-72" />
    <div className="flex gap-4">
      {[1, 2, 3, 4].map((i) => (
        <div key={i} className="h-8 w-8 bg-gray-200 rounded-full" />
      ))}
    </div>
    <div className="grid grid-cols-4 gap-4">
      {[1, 2, 3, 4].map((i) => (
        <div key={i} className="h-20 bg-gray-200 rounded-xl" />
      ))}
    </div>
  </div>
)

// ---------- Main page ----------
const JobDetail = () => {
  const { jobId } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const navigate = useNavigate()
  const activeTab = searchParams.get('tab') || 'overview'

  const [job, setJob] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const setFinanceContext = useFinanceContextStore((s) => s.setContext)
  const clearFinanceContext = useFinanceContextStore((s) => s.clearContext)

  const fetchJob = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const url = `${apiConfig.backend.baseURL}${apiConfig.backend.endpoints.dashboardJobDetail}/${jobId}`
      const res = await fetch(url)
      if (!res.ok) throw new Error(`Failed to load job (${res.status})`)
      const data = await res.json()
      setJob(data.job)
      // Expose the active job + its latest quotation to the chat agent, so
      // "add this address/phone" targets the right quotation without the user
      // typing a number (quotations are returned newest-first).
      setFinanceContext({
        activeJobNo: data.job?.job_no || null,
        activeQuoNo: data.job?.quotations?.[0]?.quo_no || null,
      })
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [jobId, setFinanceContext])

  useEffect(() => {
    fetchJob()
    return () => clearFinanceContext()
  }, [fetchJob, clearFinanceContext])

  const handleTabChange = (tab) => {
    setSearchParams({ tab })
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-[#F5F5F7]">
        <div className="max-w-5xl mx-auto p-8">
          <LoadingSkeleton />
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-500 text-sm mb-2">{error}</p>
          <Link to="/dashboard" className="text-sm text-[#7B52AE] hover:underline">
            Back to Dashboard
          </Link>
        </div>
      </div>
    )
  }

  if (!job) return null

  return (
    <div className="min-h-screen bg-[#F5F5F7]">
      <div className="max-w-5xl mx-auto p-8">
        {/* Breadcrumb */}
        <nav className="flex items-center gap-1.5 text-xs text-gray-500 mb-4">
          <button
            onClick={() => navigate('/dashboard')}
            className="p-1.5 -ml-1.5 rounded-lg hover:bg-gray-200/60 transition-colors"
          >
            <HiArrowLeft className="text-gray-500 text-sm" />
          </button>
          <Link to="/dashboard" className="hover:text-[#7B52AE] transition-colors">
            Dashboard
          </Link>
          <HiChevronRight className="text-gray-300" />
          <span className="text-gray-900 font-medium">{job.job_no}</span>
        </nav>

        {/* Header card */}
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6 mb-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-3 mb-1">
                <h1 className="text-xl font-semibold text-gray-900">{job.title || job.job_no}</h1>
                <StatusBadge status={deriveJobStatus(job)} />
              </div>
              {job.company?.name && (
                <p className="text-sm text-gray-500">{job.company.name}</p>
              )}
            </div>
            <LargeProgressStepper job={job} onStepClick={handleTabChange} />
          </div>
        </div>

        {/* Tabs + content card */}
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden">
          <TabBar active={activeTab} onChange={handleTabChange} />

          <div className="p-5">
            {activeTab === 'overview' && <OverviewTab job={job} />}
            {activeTab === 'quotations' && <QuotationsTab quotations={job.quotations} onStatusChanged={fetchJob} />}
            {activeTab === 'invoices' && <InvoicesTab invoices={job.invoices} />}
            {activeTab === 'payments' && <PaymentsTab invoices={job.invoices} />}
          </div>
        </div>
      </div>
    </div>
  )
}

export default JobDetail
