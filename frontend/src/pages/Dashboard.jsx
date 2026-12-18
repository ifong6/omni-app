import { useState, useRef, useEffect, useMemo, useCallback, Fragment } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import {
  HiSearch,
  HiFilter,
  HiDotsVertical,
  HiEye,
  HiPencil,
  HiDownload,
  HiTrash,
  HiCheck,
  HiOutlineDocumentText,
  HiOutlineCurrencyDollar,
} from 'react-icons/hi'
import { apiConfig } from '../config'
import { useChatStore } from '../features/chat/state/chatSlice'
import QuotationDetailsDialog from '../components/QuotationDetailsDialog'
import ConfirmationModal from '../components/ConfirmationModal'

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

const MENU_WIDTH_PX = 160 // matches Tailwind w-40
const MENU_HEIGHT_PX = 282 // sized for max 6 items × ~47px each (View/Edit/Export + up to 2 gated + Delete)
const MENU_GAP_PX = 4

const ActionMenu = ({ jobId, jobNo, client, project, progress, navigate, onDelete }) => {
  const [open, setOpen] = useState(false)
  const [coords, setCoords] = useState({ top: 0, left: 0 })
  const [busy, setBusy] = useState(false)
  const [quotationDialogOpen, setQuotationDialogOpen] = useState(false)
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false)
  const triggerRef = useRef(null)
  const menuRef = useRef(null)
  const setPendingIntent = useChatStore((s) => s.setPendingIntent)
  const setChatExpanded = useChatStore((s) => s.setExpanded)

  const p = progress || {}
  const quotationCount = p.quotation_count || 0
  const invoiceCount = p.invoice_count || 0
  const canCreateQuotation = quotationCount === 0
  const canCreateInvoice = quotationCount > 0 && invoiceCount === 0

  useEffect(() => {
    if (!open) return
    const onDocClick = (event) => {
      if (
        triggerRef.current && !triggerRef.current.contains(event.target) &&
        menuRef.current && !menuRef.current.contains(event.target)
      ) {
        setOpen(false)
      }
    }
    const onScrollOrResize = () => setOpen(false)
    document.addEventListener('mousedown', onDocClick)
    window.addEventListener('scroll', onScrollOrResize, true)
    window.addEventListener('resize', onScrollOrResize)
    return () => {
      document.removeEventListener('mousedown', onDocClick)
      window.removeEventListener('scroll', onScrollOrResize, true)
      window.removeEventListener('resize', onScrollOrResize)
    }
  }, [open])

  const toggleOpen = (e) => {
    e.stopPropagation()
    if (!open && triggerRef.current) {
      const rect = triggerRef.current.getBoundingClientRect()
      const spaceBelow = window.innerHeight - rect.bottom
      const top = spaceBelow >= MENU_HEIGHT_PX + MENU_GAP_PX
        ? rect.bottom + MENU_GAP_PX
        : rect.top - MENU_HEIGHT_PX - MENU_GAP_PX
      const left = Math.max(8, rect.right - MENU_WIDTH_PX)
      setCoords({ top, left })
    }
    setOpen((prev) => !prev)
  }

  const closeMenu = () => setOpen(false)

  const handleView = (e) => {
    e.stopPropagation()
    closeMenu()
    if (jobId) navigate(`/dashboard/jobs/${jobId}`)
  }

  const handleCreateQuotation = (e) => {
    e.stopPropagation()
    closeMenu()
    setQuotationDialogOpen(true)
  }

  const handleCreateInvoice = (e) => {
    e.stopPropagation()
    closeMenu()
    setPendingIntent('invoice:create')
    setChatExpanded(true)
  }

  const requestDelete = (e) => {
    e.stopPropagation()
    if (!jobId || busy) return
    closeMenu()
    setConfirmDeleteOpen(true)
  }

  const handleDelete = async () => {
    if (!jobId || busy) return
    setBusy(true)
    try {
      const url = `${apiConfig.backend.baseURL}${apiConfig.backend.endpoints.dashboardJobs}/${jobId}`
      const res = await fetch(url, { method: 'DELETE' })
      if (!res.ok) {
        const body = await res.json().catch(() => ({}))
        window.alert(body.detail || `Failed to delete job (HTTP ${res.status}).`)
        return
      }
      onDelete?.(jobId)
    } catch (err) {
      window.alert(`Failed to delete job: ${err.message || err}`)
    } finally {
      setBusy(false)
      setConfirmDeleteOpen(false)
    }
  }

  return (
    <>
      <button
        ref={triggerRef}
        onClick={toggleOpen}
        aria-label="Open job actions menu"
        aria-haspopup="menu"
        aria-expanded={open}
        className="p-2 hover:bg-gray-100 rounded-lg transition-all duration-300 ease-apple"
      >
        <HiDotsVertical className="text-gray-400" />
      </button>
      {open && createPortal(
        <div
          ref={menuRef}
          role="menu"
          style={{ position: 'fixed', top: coords.top, left: coords.left, width: MENU_WIDTH_PX }}
          className="bg-white rounded-xl shadow-lg border border-gray-100 z-[9999]"
        >
          <button
            onClick={handleView}
            className="w-full flex items-center gap-2 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 hover:text-gray-900 rounded-t-xl transition-colors"
            role="menuitem"
          >
            <HiEye className="text-gray-400" /> View
          </button>
          <button
            onClick={(e) => { e.stopPropagation(); closeMenu() }}
            className="w-full flex items-center gap-2 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 hover:text-gray-900 transition-colors"
            role="menuitem"
          >
            <HiPencil className="text-gray-400" /> Edit
          </button>
          <button
            onClick={(e) => { e.stopPropagation(); closeMenu() }}
            className="w-full flex items-center gap-2 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 hover:text-gray-900 transition-colors"
            role="menuitem"
          >
            <HiDownload className="text-gray-400" /> Export
          </button>
          {canCreateQuotation && (
            <button
              onClick={handleCreateQuotation}
              className="w-full flex items-center gap-2 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 hover:text-gray-900 transition-colors border-t border-gray-100"
              role="menuitem"
            >
              <HiOutlineDocumentText className="text-gray-400" /> Create Quotation
            </button>
          )}
          {canCreateInvoice && (
            <button
              onClick={handleCreateInvoice}
              className={`w-full flex items-center gap-2 px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-50 hover:text-gray-900 transition-colors ${canCreateQuotation ? '' : 'border-t border-gray-100'}`}
              role="menuitem"
            >
              <HiOutlineCurrencyDollar className="text-gray-400" /> Create Invoice
            </button>
          )}
          <button
            onClick={requestDelete}
            disabled={busy}
            aria-label="Delete job"
            role="menuitem"
            className="w-full flex items-center gap-2 px-4 py-2.5 text-sm font-medium text-red-600 hover:bg-red-100 rounded-b-xl transition-colors disabled:opacity-50 disabled:cursor-not-allowed border-t border-gray-200"
          >
            <HiTrash className="text-red-500" /> {busy ? 'Deleting…' : 'Delete'}
          </button>
        </div>,
        document.body
      )}
      <QuotationDetailsDialog
        open={quotationDialogOpen}
        onClose={() => setQuotationDialogOpen(false)}
        jobContext={{
          jobNo: jobNo || '',
          client: client || '',
          project: project || '',
        }}
      />
      <ConfirmationModal
        open={confirmDeleteOpen}
        title="Delete job?"
        message={`Delete job ${jobNo || `#${jobId}`}? This cannot be undone.`}
        confirmLabel="Delete"
        danger
        busy={busy}
        onConfirm={handleDelete}
        onCancel={() => setConfirmDeleteOpen(false)}
      />
    </>
  )
}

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

// Quotation lifecycle -> stepper color: not created = gray, created/sent = amber
// (waiting on the client), signed = green.
const QUOTED_STATE = { NOT_CREATED: 'gray', CREATED: 'amber', ISSUED: 'amber', ACCEPTED: 'green' }

const JobProgressBar = ({ progress, jobId, navigate }) => {
  const p = progress || {}

  const invoiced = parseFloat(p.invoiced_amount) || 0
  const paid = parseFloat(p.paid_amount) || 0
  const invoiceCount = p.invoice_count || 0

  // Determine tri-state for each step
  const states = [
    // Quoted: gray until created, amber while awaiting signature, green once signed
    QUOTED_STATE[p.quotation_status] || 'gray',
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
                  className={`w-2 h-[2px] ${
                    state !== 'gray' && prevState !== 'gray' ? colors.line : 'bg-gray-200'
                  }`}
                />
              </div>
            )}
            <div className="flex flex-col items-center w-12">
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
const JobsTable = ({ data, navigate, onDeleteJob }) => (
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
            <ActionMenu
              jobId={row.rowId}
              jobNo={row.jobNo}
              client={row.client}
              project={row.project}
              progress={row.progress}
              navigate={navigate}
              onDelete={onDeleteJob}
            />
          </td>
        </tr>
      ))}
    </tbody>
  </table>
)

// Map backend job status to statusConfig keys. Jobs are always created with
// status 'NEW' and it's never updated afterward, so a plain lookup would show
// every job as "Pending" forever — derive Pending vs In Progress from the
// quotation's lifecycle instead: no quotation yet = Pending, any quotation
// activity (even just a generated draft) = In Progress. Explicit statuses
// (COMPLETED/ON_HOLD/ACTIVE), if ever set, still take priority.
const mapJobStatus = (status, quotationStatus) => {
  const explicit = { 'ACTIVE': 'in_progress', 'COMPLETED': 'completed', 'ON_HOLD': 'on_hold' }
  const raw = (status || '').toUpperCase()
  if (explicit[raw]) return explicit[raw]
  return quotationStatus && quotationStatus !== 'NOT_CREATED' ? 'in_progress' : 'pending'
}

// Compact highlight of the most-recently-created job for the minimal Home view.
// Full list lives on the Dashboard ("View all →").
export const LatestJobCard = () => {
  const [job, setJob] = useState(null)
  const [error, setError] = useState(null)
  const [loaded, setLoaded] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    let cancelled = false
    const run = async () => {
      try {
        const url = `${apiConfig.backend.baseURL}${apiConfig.backend.endpoints.dashboardJobs}`
        const res = await fetch(url, { signal: AbortSignal.timeout(8000) })
        if (!res.ok) {
          if (!cancelled) setError(`Backend responded with ${res.status}`)
          return
        }
        const data = await res.json()
        // Jobs come back newest-first from the backend, so [0] is the latest.
        if (!cancelled) { setJob((data.jobs || [])[0] || null); setError(null) }
      } catch (err) {
        if (!cancelled) {
          setError(err.name === 'TimeoutError' ? 'Backend is not responding' : 'Cannot reach the backend')
        }
      } finally {
        if (!cancelled) setLoaded(true)
      }
    }
    run()
    return () => { cancelled = true }
  }, [])

  const mapped = useMemo(() => {
    if (!job) return null
    return {
      id: job.id,
      jobNo: job.job_no || `JOB-${job.id}`,
      client: job.client || 'Unknown',
      project: job.project || job.title || '',
      status: mapJobStatus(job.status, job.progress?.quotation_status ?? (job.quoted ? 'ACCEPTED' : 'NOT_CREATED')),
      progress: job.progress || {
        quotation_count: job.quoted ? 1 : 0,
        quotation_status: job.quoted ? 'ACCEPTED' : 'NOT_CREATED',
        invoice_count: job.invoice_status !== 'Not Created' ? 1 : 0,
        invoiced_amount: 0,
        total_quoted: 0,
        paid_amount: 0,
        settled: job.receipt_status !== 'Not Created',
      },
      created: job.date_created ? job.date_created.split('T')[0] : '',
    }
  }, [job])

  return (
    <div className="max-w-5xl mx-auto">
      <div className="flex items-center justify-between mb-2 px-1">
        <span className="text-xs font-medium text-gray-500 uppercase tracking-wider">Latest job</span>
        <button
          onClick={() => navigate('/dashboard')}
          className="text-xs font-medium text-[#7B52AE] hover:text-[#4A2C7A]"
        >
          View all →
        </button>
      </div>

      {!loaded ? (
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5 text-xs text-gray-400">
          Loading…
        </div>
      ) : error ? (
        <div className="bg-white rounded-2xl border border-amber-200 bg-amber-50 shadow-sm p-4 text-xs text-amber-800">
          {error} — open the Dashboard to retry.
        </div>
      ) : !mapped ? (
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-8 text-center">
          <p className="text-sm text-gray-400">No jobs yet</p>
        </div>
      ) : (
        <div
          onClick={() => navigate(`/dashboard/jobs/${mapped.id}`)}
          className="bg-white rounded-2xl border border-gray-100 shadow-sm px-7 py-6 min-h-[180px] flex flex-col justify-between cursor-pointer transition-all duration-300 ease-apple hover:shadow-md hover:bg-[#F6F1FC]"
        >
          {/* Top: identity */}
          <div>
            <div className="flex items-center gap-3 mb-3">
              <span className="text-lg font-semibold text-gray-900">{mapped.jobNo}</span>
              <StatusBadge status={mapped.status} />
            </div>
            <p className="text-base text-gray-800 mb-1.5">{mapped.client}</p>
            {mapped.project && <p className="text-sm text-gray-500">{mapped.project}</p>}
          </div>

          {/* Bottom: quick links + created, on its own row with breathing room */}
          <div className="flex items-center justify-between gap-6 flex-wrap mt-8 pt-5 border-t border-gray-200">
            <div className="flex items-center gap-3 text-xs flex-wrap">
              {[
                { label: 'see quotation', tab: 'quotations' },
                { label: 'see invoice', tab: 'invoices' },
                { label: 'see receipt', tab: 'receipts' },
                { label: 'see payment', tab: 'payments' },
              ].map((link, i) => (
                <Fragment key={link.tab}>
                  {i > 0 && <span className="text-gray-300">|</span>}
                  <button
                    onClick={(e) => { e.stopPropagation(); navigate(`/dashboard/jobs/${mapped.id}?tab=${link.tab}`) }}
                    className="font-medium text-[#7B52AE] hover:text-[#4A2C7A]"
                  >
                    {link.label}
                  </button>
                </Fragment>
              ))}
            </div>
            <p className="text-xs text-gray-400 whitespace-nowrap">Created {mapped.created || '—'}</p>
          </div>
        </div>
      )}
    </div>
  )
}

// Reusable jobs list card (search + summary + table + pagination). Fetches its
// own data so it can be dropped into the Dashboard and the Home page alike.
export const JobsListCard = () => {
  const [searchQuery, setSearchQuery] = useState('')
  const [jobsData, setJobsData] = useState([])
  // Distinguish "backend unreachable" from "no jobs yet" — a hung/down server
  // otherwise renders as an empty list, which looks like data loss.
  const [backendError, setBackendError] = useState(null)
  const navigate = useNavigate()

  const fetchJobs = useCallback(async () => {
    try {
      const url = `${apiConfig.backend.baseURL}${apiConfig.backend.endpoints.dashboardJobs}`
      const res = await fetch(url, { signal: AbortSignal.timeout(8000) })
      if (!res.ok) {
        setBackendError(`Backend responded with ${res.status} ${res.statusText}`)
        return
      }
      const data = await res.json()
      setJobsData(data.jobs || [])
      setBackendError(null)
    } catch (err) {
      console.warn('Failed to fetch jobs:', err)
      setBackendError(
        err.name === 'TimeoutError'
          ? 'Backend is not responding (request timed out)'
          : 'Cannot reach the backend'
      )
    }
  }, [])

  useEffect(() => {
    fetchJobs()
  }, [fetchJobs])

  const jobsSummary = useMemo(() => {
    const total = jobsData.length
    const active = jobsData.filter(j => (j.status || '').toUpperCase() === 'ACTIVE').length
    const completed = jobsData.filter(j => (j.status || '').toUpperCase() === 'COMPLETED').length
    const onHold = jobsData.filter(j => (j.status || '').toUpperCase() === 'ON_HOLD').length
    return { total, active, completed, onHold }
  }, [jobsData])

  const mappedJobs = useMemo(() => jobsData.map(j => ({
    rowId: j.id,
    jobNo: j.job_no || `JOB-${j.id}`,
    client: j.client || 'Unknown',
    project: j.project || j.title || '',
    status: mapJobStatus(j.status, j.progress?.quotation_status ?? (j.quoted ? 'ACCEPTED' : 'NOT_CREATED')),
    progress: j.progress || {
      quotation_count: j.quoted ? 1 : 0,
      quotation_status: j.quoted ? 'ACCEPTED' : 'NOT_CREATED',
      invoice_count: j.invoice_status !== 'Not Created' ? 1 : 0,
      invoiced_amount: 0,
      total_quoted: 0,
      paid_amount: 0,
      settled: j.receipt_status !== 'Not Created',
    },
    created: j.date_created ? j.date_created.split('T')[0] : '',
  })), [jobsData])

  return (
    <>
      {/* Backend unreachable banner — data may exist but can't be loaded */}
      {backendError && (
        <div className="mb-4 max-w-5xl mx-auto flex items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
          <div className="flex items-center gap-2 text-xs text-amber-800">
            <span className="w-2 h-2 rounded-full bg-amber-500 flex-shrink-0" />
            <span>
              <span className="font-medium">Backend unreachable.</span>{' '}
              {backendError} — the jobs below may be incomplete, not deleted.
            </span>
          </div>
          <button
            onClick={fetchJobs}
            className="btn-light px-2.5 py-1 text-xs rounded-lg flex-shrink-0"
          >
            Retry
          </button>
        </div>
      )}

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
          <JobsTable
            data={mappedJobs}
            navigate={navigate}
            onDeleteJob={(jobId) => setJobsData((prev) => prev.filter((j) => j.id !== jobId))}
          />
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
    </>
  )
}

const Dashboard = () => {
  // Chat panel defaults to open on the dashboard.
  const setChatExpanded = useChatStore((s) => s.setExpanded)
  useEffect(() => {
    setChatExpanded(true)
  }, [setChatExpanded])

  return (
    <div className="min-h-screen flex bg-[#F5F5F7]">
      <div className="flex-1 p-8 transition-all duration-350 ease-apple overflow-hidden">
        {/* Header */}
        <div className="mb-6 max-w-5xl mx-auto">
          <h1 className="text-xl font-semibold text-gray-900 tracking-tight">Dashboard</h1>
          <p className="text-gray-500 mt-1 text-xs">Manage and track your business data</p>
        </div>

        <JobsListCard />
      </div>
    </div>
  )
}

export default Dashboard
