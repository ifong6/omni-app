import { useState, useRef, useEffect } from 'react'
import {
  HiX,
  HiCheckCircle,
  HiInformationCircle,
  HiLightBulb,
  HiRefresh,
  HiChevronDown,
  HiChevronUp,
  HiUpload,
} from 'react-icons/hi'
import { FLASK_API_BASE_URL } from '../utils/flaskApiBase'

/**
 * Modal to confirm auto-detected document numbering pattern and template name.
 *
 * Shows after Stage 1 (quick detection) completes.
 * User can review and edit before Stage 2 (full pipeline) starts.
 * Includes an LLM-powered refinement loop for pattern adjustment via feedback.
 */
export default function NumberingConfirmationModal({
  mode = 'template',  // 'template' | 'job'
  // Template mode props:
  jobId,
  detectedNumbering,
  suggestedName,
  // Job mode props:
  uploadId,
  detectedJobs,
  totalItems,
  // Doc type detection:
  detectedDocType,
  expectedDocType,
  // Batch mode:
  batchJobs,  // Array of { job_id, detected_doc_type, detected_numbering, suggested_template_name }
  // File count:
  totalFiles = 1,
  // Common:
  patternSaved = false,
  onConfirm,
  onCancel,
  onUploadMore,
}) {
  const isBatchMode = Array.isArray(batchJobs) && batchJobs.length > 0
  const [templateName, setTemplateName] = useState(suggestedName || '')
  const [batchNames, setBatchNames] = useState(() =>
    isBatchMode ? batchJobs.map(j => j.suggested_template_name || '') : []
  )
  const [jobs, setJobs] = useState(detectedJobs || [])
  const [pattern, setPattern] = useState(detectedNumbering?.format_pattern || '')
  const [segments, setSegments] = useState(detectedNumbering?.segments || [])
  const [explanation, setExplanation] = useState(detectedNumbering?.explanation || '')
  const [editingPattern, setEditingPattern] = useState(false)

  // Refinement state
  const [feedback, setFeedback] = useState('')
  const [showFeedback, setShowFeedback] = useState(!!detectedNumbering?.explanation)
  const [refining, setRefining] = useState(false)
  const [refinementError, setRefinementError] = useState('')
  const [history, setHistory] = useState([])
  const [showHistory, setShowHistory] = useState(false)

  const feedbackRef = useRef(null)

  // Auto-focus the textarea when the feedback section opens
  useEffect(() => {
    if (showFeedback && feedbackRef.current) {
      feedbackRef.current.focus()
    }
  }, [showFeedback])

  const handleConfirm = () => {
    if (isBatchMode) {
      // Batch mode: pass array of confirmed jobs
      onConfirm({
        jobs: batchJobs.map((j, i) => ({
          job_id: j.job_id,
          templateName: batchNames[i] || j.suggested_template_name,
          numbering: Object.values(j.detected_numbering || {})[0] || null,
        })),
      })
    } else if (mode === 'job') {
      // Job mode: pass jobs array
      onConfirm(jobs)
    } else {
      // Template mode: pass template data
      onConfirm({
        templateName,
        numbering: {
          ...detectedNumbering,
          pattern,
          segments,
        },
      })
    }
  }

  const handleRequestRefinement = async () => {
    if (!feedback.trim() || refining) return

    setRefining(true)
    setRefinementError('')

    try {
      const endpoint = mode === 'job'
        ? `${FLASK_API_BASE_URL}/api/jobs/refine-pattern`
        : `${FLASK_API_BASE_URL}/api/upload/refine`

      const payload = mode === 'job'
        ? { upload_id: uploadId, feedback: feedback.trim() }
        : { job_id: jobId, feedback: feedback.trim() }

      const response = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}))
        throw new Error(errData.error || `Refinement failed (${response.status})`)
      }

      const data = await response.json()

      if (mode === 'job') {
        // Job mode: update pattern, segments, explanation, and jobs
        setPattern(data.refined_pattern)
        if (data.segments) {
          setSegments(data.segments)
        }
        setExplanation(data.explanation || '')
        if (data.jobs) {
          setJobs(data.jobs)  // Update job preview with new job_no values
        }
      } else {
        // Template mode: existing logic
        const refinedNumbering = data.refined_numbering
        setPattern(refinedNumbering.format_pattern)
        if (refinedNumbering.segments) {
          setSegments(refinedNumbering.segments)
        }
        setExplanation(refinedNumbering.explanation || '')
      }

      // Record in history
      const newPattern = mode === 'job' ? data.refined_pattern : data.refined_numbering.format_pattern
      const newExplanation = mode === 'job' ? data.explanation : data.refined_numbering.explanation

      setHistory((prev) => [
        ...prev,
        {
          feedback: feedback.trim(),
          pattern: newPattern,
          explanation: newExplanation || '',
          iteration: data.iteration,
        },
      ])

      // Reset feedback form
      setFeedback('')
      setShowFeedback(false)
    } catch (err) {
      setRefinementError(err.message || 'Refinement request failed. Please try again.')
    } finally {
      setRefining(false)
    }
  }

  const handleFeedbackKeyDown = (e) => {
    // Submit on Ctrl/Cmd + Enter
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault()
      handleRequestRefinement()
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/50 backdrop-blur-sm" onClick={onCancel} />

      {/* Modal */}
      <div className="relative bg-white rounded-2xl shadow-2xl max-w-lg w-full mx-4 max-h-[90vh] flex flex-col">
        {/* Header (sticky top) */}
        <div className="flex items-start justify-between p-6 pb-4 shrink-0">
          <div className="flex items-center gap-2">
            <HiCheckCircle className="text-green-500 text-2xl flex-shrink-0" />
            <h2 className="text-xl font-semibold text-gray-900">
              {mode === 'job' ? 'Jobs Detected & Pattern Confirmed' : 'Document Analysis Complete'}
            </h2>
          </div>
          <button
            onClick={onCancel}
            className="text-gray-400 hover:text-gray-600 transition-colors"
            aria-label="Close"
          >
            <HiX className="text-xl" />
          </button>
        </div>

        {/* Scrollable content */}
        <div className="flex-1 overflow-y-auto px-6">
        {/* Info Banner */}
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 mb-6 flex gap-2">
          <HiInformationCircle className="text-blue-500 text-lg flex-shrink-0 mt-0.5" />
          {mode === 'job' ? (
            <div className="flex-1">
              <p className="text-sm text-blue-900 font-medium">
                Detected <strong>{detectedJobs?.length || 0} parent job{detectedJobs?.length !== 1 ? 's' : ''}</strong> with{' '}
                <strong>{totalItems || 0} total item{totalItems !== 1 ? 's' : ''}</strong>
              </p>
              <p className="text-sm text-blue-700 mt-1.5">
                Numbering pattern:{' '}
                <code className="bg-blue-100 text-blue-800 px-2 py-0.5 rounded font-mono text-xs">
                  {pattern}
                </code>
              </p>
            </div>
          ) : (
            <p className="text-sm text-blue-800">
              Please review the detected pattern and template name. You can edit them before continuing,
              or ask AI to refine the pattern.
            </p>
          )}
        </div>

        {/* Detected doc_type badge */}
        {mode === 'template' && detectedDocType && (
          <div className="mb-4 flex items-center gap-2">
            <span className="text-sm text-gray-500">Document type:</span>
            <span className="px-2.5 py-1 text-xs font-medium rounded-full bg-purple-100 text-purple-700 capitalize">
              {detectedDocType}
            </span>
          </div>
        )}

        {/* Doc type mismatch warning */}
        {mode === 'template' && detectedDocType && expectedDocType && detectedDocType !== expectedDocType && (
          <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 mb-4 flex gap-2">
            <HiInformationCircle className="text-amber-500 text-lg flex-shrink-0 mt-0.5" />
            <p className="text-sm text-amber-800">
              This document looks like <strong className="capitalize">{detectedDocType}</strong>, but you uploaded from the{' '}
              <strong className="capitalize">{expectedDocType}</strong> tab. It will be saved under{' '}
              <strong className="capitalize">{detectedDocType}</strong>.
            </p>
          </div>
        )}

        {/* Batch Files Section */}
        {isBatchMode && (
          <div className="mb-6">
            <label className="block text-sm font-medium text-gray-700 mb-3">
              {batchJobs.length} Templates to Create
            </label>
            <div className="space-y-3">
              {batchJobs.map((bj, idx) => (
                <div key={bj.job_id} className="border border-gray-200 rounded-lg p-3">
                  <div className="flex items-center gap-2 mb-2">
                    <span className="px-2 py-0.5 text-xs font-medium rounded-full bg-purple-100 text-purple-700 capitalize">
                      {bj.detected_doc_type}
                    </span>
                    <span className="text-xs text-gray-400">{bj.original_filename}</span>
                  </div>
                  <input
                    type="text"
                    value={batchNames[idx] || ''}
                    onChange={(e) => {
                      const updated = [...batchNames]
                      updated[idx] = e.target.value
                      setBatchNames(updated)
                    }}
                    className="w-full px-3 py-1.5 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-purple-500 focus:border-transparent text-black"
                    placeholder="Template name"
                  />
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Template Name Section (template mode only, single file) */}
        {mode === 'template' && !isBatchMode && (
          <div className="mb-6">
            <label
              htmlFor="ncm-template-name"
              className="block text-sm font-medium text-gray-700 mb-2"
            >
              Template Name
            </label>
            <input
              id="ncm-template-name"
              type="text"
              value={templateName}
              onChange={(e) => setTemplateName(e.target.value)}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-purple-500 focus:border-transparent transition-shadow text-black"
              placeholder="Enter template name"
            />
            <p className="text-xs text-gray-500 mt-1">
              This name will appear in your template library
            </p>
          </div>
        )}

        {/* Numbering Pattern Section */}
        {detectedNumbering && (
          <div className="mb-6">
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Document Number Pattern
            </label>

            {/* Example Value */}
            <div className="bg-gray-50 rounded-lg p-3 mb-3">
              <div className="text-xs text-gray-500 mb-1">Detected from:</div>
              <div className="font-mono text-sm text-gray-900">
                {mode === 'job'
                  ? (jobs[0]?.job_items?.[0]?.job_no || detectedNumbering?.example_value || 'N/A')
                  : detectedNumbering.example_value
                }
              </div>
            </div>

            {/* Pattern Display/Edit */}
            <div className="border border-gray-300 rounded-lg p-3">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs text-gray-500">Pattern:</span>
                <button
                  onClick={() => setEditingPattern(!editingPattern)}
                  className="text-xs text-purple-600 hover:text-purple-700 font-medium transition-colors"
                >
                  {editingPattern ? 'Done' : 'Edit'}
                </button>
              </div>

              {editingPattern ? (
                <input
                  type="text"
                  value={pattern}
                  onChange={(e) => setPattern(e.target.value)}
                  className="w-full px-3 py-2 font-mono text-sm text-black border border-gray-300 rounded focus:ring-2 focus:ring-purple-500 focus:border-transparent transition-shadow"
                  placeholder="e.g., Q-{job_ref}-{sequence}"
                />
              ) : (
                <div className="font-mono text-sm text-gray-900 bg-white px-3 py-2 rounded border border-gray-200">
                  {pattern}
                </div>
              )}

              {/* Pattern Breakdown */}
              {segments.length > 0 && (
                <div className="mt-3 pt-3 border-t border-gray-200">
                  <div className="text-xs text-gray-500 mb-2">Pattern breakdown:</div>
                  <div className="flex flex-wrap gap-2">
                    {segments.map((seg, idx) => (
                      <div
                        key={idx}
                        className="inline-flex items-center gap-1 px-2 py-1 bg-purple-50 text-purple-700 rounded text-xs font-medium"
                      >
                        {seg.value || `{${seg.role}}`}
                        {seg.separator_after && (
                          <span className="text-purple-400">{seg.separator_after}</span>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* AI Understanding */}
            {explanation && (
              <div className="mt-4 p-3 bg-indigo-50 border border-indigo-200 rounded-lg">
                <div className="flex items-start gap-2">
                  <HiLightBulb className="text-indigo-500 text-lg flex-shrink-0 mt-0.5" />
                  <div>
                    <div className="text-xs font-medium text-indigo-700 mb-1">AI Understanding</div>
                    <p className="text-sm text-indigo-900">{explanation}</p>
                  </div>
                </div>
                {onUploadMore && (
                  <div className="flex justify-end mt-2">
                    <button
                      onClick={onUploadMore}
                      className="text-xs font-medium text-indigo-600 hover:text-indigo-800 hover:bg-indigo-100 px-2.5 py-1 rounded-md transition-colors flex items-center gap-1"
                    >
                      <HiUpload className="text-sm" />
                      Upload More Files
                    </button>
                  </div>
                )}
              </div>
            )}

            {/* AI Refinement Section */}
            <div className="mt-4">
              <button
                type="button"
                onClick={() => setShowFeedback(!showFeedback)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
                  showFeedback
                    ? 'bg-amber-100 text-amber-700 border border-amber-300'
                    : 'bg-amber-50 text-amber-600 border border-amber-200 hover:bg-amber-100'
                }`}
              >
                <HiLightBulb className="text-sm" />
                {showFeedback ? 'Hide Feedback' : 'Request AI Refinement'}
              </button>

              {showFeedback && (
                <div className="mt-3 p-3 bg-amber-50/50 border border-amber-200 rounded-lg">
                  <label
                    htmlFor="ncm-feedback"
                    className="block text-xs font-medium text-gray-700 mb-1.5"
                  >
                    Describe what needs to change:
                  </label>
                  <textarea
                    id="ncm-feedback"
                    ref={feedbackRef}
                    value={feedback}
                    onChange={(e) => setFeedback(e.target.value)}
                    onKeyDown={handleFeedbackKeyDown}
                    placeholder='e.g., "The year and sequence should be separated by a dash"'
                    className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-amber-400 focus:border-transparent resize-none transition-shadow"
                    rows={3}
                    disabled={refining}
                  />

                  {refinementError && (
                    <p className="mt-1.5 text-xs text-red-600">{refinementError}</p>
                  )}

                  <div className="flex items-center justify-between mt-2">
                    <p className="text-xs text-gray-400">
                      Ctrl+Enter to submit
                    </p>
                    <button
                      type="button"
                      onClick={handleRequestRefinement}
                      disabled={!feedback.trim() || refining}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg bg-amber-500 text-white hover:bg-amber-600 disabled:bg-amber-300 disabled:cursor-not-allowed transition-colors"
                    >
                      {refining ? (
                        <>
                          <HiRefresh className="text-sm animate-spin" />
                          Refining...
                        </>
                      ) : (
                        <>
                          <HiRefresh className="text-sm" />
                          Refine Pattern
                        </>
                      )}
                    </button>
                  </div>
                </div>
              )}

              {/* Refinement History */}
              {history.length > 0 && (
                <div className="mt-3">
                  <button
                    type="button"
                    onClick={() => setShowHistory(!showHistory)}
                    className="inline-flex items-center gap-1 text-xs text-gray-500 hover:text-gray-700 transition-colors"
                  >
                    {showHistory ? (
                      <HiChevronUp className="text-sm" />
                    ) : (
                      <HiChevronDown className="text-sm" />
                    )}
                    {history.length} refinement{history.length !== 1 ? 's' : ''} applied
                  </button>

                  {showHistory && (
                    <div className="mt-2 space-y-2">
                      {history.map((entry, idx) => (
                        <div
                          key={idx}
                          className="p-2.5 bg-gray-50 border border-gray-200 rounded-lg text-xs"
                        >
                          <div className="text-gray-500 mb-1">
                            <span className="font-medium text-gray-700">
                              Iteration {idx + 1}:
                            </span>{' '}
                            &ldquo;{entry.feedback}&rdquo;
                          </div>
                          <div className="font-mono text-gray-900 bg-white px-2 py-1 rounded border border-gray-100">
                            {entry.pattern}
                          </div>
                          {entry.explanation && (
                            <p className="text-xs text-gray-600 mt-1 italic">{entry.explanation}</p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Job Preview Section (job mode only) */}
        {mode === 'job' && jobs.length > 0 && (
          <div className="mb-6">
            <label className="block text-sm font-medium text-gray-700 mb-3">
              Detected Jobs
            </label>
            <div className="space-y-3 max-h-96 overflow-y-auto">
              {jobs.map((job, index) => (
                <JobPreviewCard key={index} job={job} index={index} />
              ))}
            </div>
          </div>
        )}

        </div>
        {/* Actions (sticky bottom) */}
        <div className="flex gap-3 p-6 pt-4 shrink-0 border-t border-gray-100">
          {patternSaved && mode === 'job' ? (
            <button
              onClick={onCancel}
              className="flex-1 px-4 py-2.5 bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 font-medium transition-colors"
            >
              Done
            </button>
          ) : (
            <>
              <button
                onClick={onCancel}
                className="flex-1 px-4 py-2.5 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 font-medium transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleConfirm}
                disabled={
                  (mode === 'template' && !isBatchMode && !templateName.trim()) ||
                  (isBatchMode && batchNames.some(n => !n.trim())) ||
                  refining
                }
                className="flex-1 px-4 py-2.5 bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:bg-purple-300 disabled:cursor-not-allowed font-medium transition-colors"
              >
                {isBatchMode ? `Confirm & Start All (${batchJobs.length})` : mode === 'job' ? 'Confirm & Register' : 'Confirm & Continue'}
              </button>
            </>
          )}
        </div>

        {/* Footer Message */}
        {patternSaved && mode === 'job' ? (
          <p className="text-center text-xs text-emerald-600 mt-3 px-6 pb-2">
            Pattern registered successfully
          </p>
        ) : isBatchMode ? (
          <p className="text-center text-xs text-gray-400 mt-3 px-6 pb-2">
            {batchJobs.length} templates will be processed in parallel
          </p>
        ) : mode === 'template' ? (
          <p className="text-center text-xs text-gray-400 mt-3 px-6 pb-2">
            Template generation will take approximately 7-8 minutes
          </p>
        ) : (
          <p className="text-center text-xs text-gray-600 mt-3 px-6 pb-2">
            Review the jobs above and click confirm to register them
          </p>
        )}
      </div>
    </div>
  )
}

/**
 * Expandable card showing job details (copied from JobConfirmationModal)
 */
function JobPreviewCard({ job, index }) {
  const [expanded, setExpanded] = useState(false)

  return (
    <div className="border border-gray-200 rounded-lg overflow-hidden hover:border-purple-300 transition-colors">
      {/* Header (clickable to expand) */}
      <div
        className="px-4 py-3 bg-gray-50 cursor-pointer hover:bg-gray-100 transition-colors"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3 flex-1">
            <button
              className="text-gray-500 hover:text-gray-700 transition-colors"
              onClick={(e) => {
                e.stopPropagation()
                setExpanded(!expanded)
              }}
            >
              {expanded ? (
                <HiChevronUp className="text-lg" />
              ) : (
                <HiChevronDown className="text-lg" />
              )}
            </button>
            <div className="flex-1">
              <p className="font-semibold text-gray-900">
                {job.title || `Job ${index + 1}`}
              </p>
              <p className="text-sm text-gray-500 mt-0.5">
                {job.job_items?.length || 0} item{job.job_items?.length !== 1 ? 's' : ''}
                {job.status && <span className="ml-2 text-xs text-gray-400">• {job.status}</span>}
              </p>
            </div>
          </div>
          <div className="text-sm text-gray-600 flex items-center gap-2">
            <span className="text-xs text-gray-500">Job No:</span>
            <code className="bg-gray-200 text-gray-800 px-2 py-1 rounded font-mono text-xs">
              {job.no}
            </code>
          </div>
        </div>
      </div>

      {/* Expanded Content */}
      {expanded && job.job_items && job.job_items.length > 0 && (
        <div className="px-4 py-4 bg-white border-t border-gray-200">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-gray-600 border-b border-gray-200">
                  <th className="pb-2 pr-4 font-medium">Item No</th>
                  <th className="pb-2 pr-4 font-medium">Title</th>
                  <th className="pb-2 font-medium">Job Number</th>
                </tr>
              </thead>
              <tbody>
                {job.job_items.map((item, i) => (
                  <tr
                    key={i}
                    className="border-b border-gray-100 last:border-0 hover:bg-purple-50/30"
                  >
                    <td className="py-2.5 pr-4 text-gray-700">
                      {item.no}
                    </td>
                    <td className="py-2.5 pr-4 text-gray-900">
                      {item.title}
                    </td>
                    <td className="py-2.5">
                      <code className="bg-purple-100 text-purple-800 px-2 py-1 rounded font-mono text-xs">
                        {item.job_no}
                      </code>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
