import { useState, useEffect, useRef, useCallback, useMemo } from 'react'
import SignatureLayoutEditor from './SignatureLayoutEditor'
import JsxPreview from './JsxPreview'
import PipelineStatusBar from './PipelineStatusBar'
import { useTemplateJob } from '../hooks/useTemplateJob'
import { FLASK_API_BASE_URL } from '../utils/flaskApiBase'

const BATCH_POLL_INTERVAL = 3000
const BATCH_MAX_POLLS = 300 // ~15 minutes

/**
 * Hook that polls batch status endpoint.
 * @param {string|null} batchId
 * @returns {{ status, progress, error }}
 */
function useBatchJob(batchId) {
  const [data, setData] = useState({ status: 'running', progress: null, error: null })

  useEffect(() => {
    if (!batchId) return
    setData({ status: 'running', progress: null, error: null })

    let cancelled = false
    const controller = new AbortController()
    let pollCount = 0
    let timeoutId = null

    const poll = async () => {
      if (cancelled) return
      pollCount++
      if (pollCount > BATCH_MAX_POLLS) {
        if (!cancelled) setData(prev => ({ ...prev, status: 'failed', error: 'Batch timed out.' }))
        return
      }

      try {
        const res = await fetch(
          `${FLASK_API_BASE_URL}/api/upload/status/${encodeURIComponent(batchId)}`,
          { signal: controller.signal },
        )
        if (cancelled) return

        if (!res.ok) {
          if (res.status === 404) {
            setData({ status: 'failed', progress: null, error: 'Batch not found.' })
            return
          }
          if (!cancelled) timeoutId = setTimeout(poll, BATCH_POLL_INTERVAL)
          return
        }

        const body = await res.json()
        if (cancelled) return
        setData({ status: body.status, progress: body.progress, error: body.error || null })

        if (body.status === 'completed' || body.status === 'completed_with_errors') return
      } catch (err) {
        if (err.name === 'AbortError') return
      }

      if (!cancelled) timeoutId = setTimeout(poll, BATCH_POLL_INTERVAL)
    }

    poll()
    return () => { cancelled = true; controller.abort(); if (timeoutId) clearTimeout(timeoutId) }
  }, [batchId])

  return data
}

/** Extract default values from a props schema for JsxPreview rendering. */
function extractDefaults(schema) {
  const props = schema?.properties || schema
  if (!props || typeof props !== 'object') return null
  const defaults = {}
  for (const [key, def] of Object.entries(props)) {
    if (def && def['x-static']) continue
    if (def && def.default !== undefined) defaults[key] = def.default
  }
  return Object.keys(defaults).length > 0 ? defaults : null
}

/**
 * TemplatePipelineOverlay — Full-screen overlay that tracks a template pipeline job.
 *
 * Props-driven (no refs). Internally polls the job endpoint via useTemplateJob
 * and transitions between three modes:
 *   - pipeline: shows PipelineStatusBar with real-time progress
 *   - layout:   shows SignatureLayoutEditor (step 7.9)
 *   - review:   shows JsxPreview with Save/Discard
 *
 * @param {string} jobId              - The pipeline job ID to track
 * @param {string} templateName       - User-confirmed template name
 * @param {string} numberingPattern   - User-confirmed numbering pattern
 * @param {function} onComplete       - Called after successful save-to-library
 * @param {function} onClose          - Called to dismiss the overlay
 * @param {function} onCancel         - Called when user cancels during processing
 * @param {function} onRetry          - Called when user clicks retry after failure
 */
export default function TemplatePipelineOverlay({
  jobId,
  templateName = '',
  numberingPattern = '',
  onComplete,
  onClose,
  onCancel,
  onRetry,
}) {
  const isBatchMode = typeof jobId === 'string' && jobId.startsWith('batch:')
  const batchId = isBatchMode ? jobId.slice(6) : null
  const singleJobId = isBatchMode ? null : jobId

  // Single-file polling (inactive when batchId is set)
  const job = useTemplateJob(singleJobId)
  // Batch polling (inactive when batchId is null)
  const batch = useBatchJob(batchId)

  // Internal mode: 'pipeline' | 'layout' | 'review'
  const [mode, setMode] = useState('pipeline')
  const [layoutData, setLayoutData] = useState(null)
  const [reviewData, setReviewData] = useState(null)
  const [isSaving, setIsSaving] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [showDiscardConfirm, setShowDiscardConfirm] = useState(false)
  const [resultFetchError, setResultFetchError] = useState(false)
  const [layoutFetchError, setLayoutFetchError] = useState(false)

  // Layout adjust mode (review)
  const [isAdjusting, setIsAdjusting] = useState(false)
  const [layoutAdjustments, setLayoutAdjustments] = useState({})

  // Guards to prevent duplicate fetches within the same job
  const layoutFetchedRef = useRef(false)
  const resultFetchedRef = useRef(false)
  // Manual retry triggers — incrementing forces the fetch effects to re-run
  const [resultRetryTrigger, setResultRetryTrigger] = useState(0)
  const [layoutRetryTrigger, setLayoutRetryTrigger] = useState(0)

  // Stable refs for props used inside effects (MEDIUM-1, MEDIUM-2)
  const templateNameRef = useRef(templateName)
  const numberingPatternRef = useRef(numberingPattern)
  const onCompleteRef = useRef(onComplete)
  useEffect(() => { templateNameRef.current = templateName }, [templateName])
  useEffect(() => { numberingPatternRef.current = numberingPattern }, [numberingPattern])
  useEffect(() => { onCompleteRef.current = onComplete }, [onComplete])

  // Unmount guard for async handlers (HIGH-3)
  const mountedRef = useRef(true)
  useEffect(() => {
    mountedRef.current = true
    return () => { mountedRef.current = false }
  }, [])

  // Reset everything when jobId changes (new job or retry)
  useEffect(() => {
    layoutFetchedRef.current = false
    resultFetchedRef.current = false
    setMode('pipeline')
    setLayoutData(null)
    setReviewData(null)
    setIsSaving(false)
    setSaveError(null)
    setResultFetchError(false)
    setLayoutFetchError(false)
    setResultRetryTrigger(0)
    setLayoutRetryTrigger(0)
    setIsAdjusting(false)
    setLayoutAdjustments({})
  }, [jobId])

  // ── Transition: awaiting_layout → fetch classification + template JSX → layout mode ──
  // Auto-retries up to 3 times with 3s delay. The hook keeps polling during
  // awaiting_layout, so if all retries fail the guard resets and the user can cancel.
  useEffect(() => {
    if (!job.layoutEditorReady || mode !== 'pipeline' || layoutFetchedRef.current) return
    layoutFetchedRef.current = true
    setLayoutFetchError(false)

    let cancelled = false
    const controller = new AbortController()
    const MAX_ATTEMPTS = 3

    ;(async () => {
      for (let attempt = 0; attempt < MAX_ATTEMPTS; attempt++) {
        if (cancelled) return

        try {
          const [classRes, tplRes] = await Promise.all([
            fetch(
              `${FLASK_API_BASE_URL}/api/templates/jobs/${encodeURIComponent(jobId)}/layout-classification`,
              { signal: controller.signal },
            ),
            fetch(
              `${FLASK_API_BASE_URL}/api/templates/jobs/${encodeURIComponent(jobId)}/layout-template`,
              { signal: controller.signal },
            ).catch(() => null),
          ])
          if (cancelled) return

          if (classRes.ok) {
            const classification = await classRes.json()
            const templateJsx = tplRes?.ok ? await tplRes.text() : null
            setLayoutData({
              classification,
              jobId,
              templateName: templateNameRef.current,
              numberingPattern: numberingPatternRef.current,
              templateJsx,
            })
            setMode('layout')
            return // success — exit loop
          }
          console.warn(`Layout classification fetch failed (attempt ${attempt + 1}):`, classRes.status)
        } catch (err) {
          if (err.name === 'AbortError') return
          console.warn(`Layout classification fetch error (attempt ${attempt + 1}):`, err.message)
        }

        // Wait before next attempt (skip delay after last attempt)
        if (attempt < MAX_ATTEMPTS - 1 && !cancelled) {
          await new Promise((r) => setTimeout(r, 3000))
        }
      }
      // All retries exhausted — show error with manual retry
      if (!cancelled) {
        layoutFetchedRef.current = false
        setLayoutFetchError(true)
      }
    })()

    return () => { cancelled = true; controller.abort() }
  }, [job.layoutEditorReady, mode, jobId, layoutRetryTrigger])

  // ── Transition: completed → fetch result → review mode ──
  // Auto-retries up to 3 times. On final failure, shows an error with manual retry.
  // The manual retry bumps resultRetryTrigger, which is in the deps array so the
  // effect re-fires (solving the "ref reset is a no-op" problem).
  useEffect(() => {
    if (job.status !== 'completed' || mode !== 'pipeline' || resultFetchedRef.current) return
    resultFetchedRef.current = true
    setResultFetchError(false)

    let cancelled = false
    const controller = new AbortController()
    const MAX_ATTEMPTS = 3

    ;(async () => {
      for (let attempt = 0; attempt < MAX_ATTEMPTS; attempt++) {
        if (cancelled) return

        try {
          const res = await fetch(
            `${FLASK_API_BASE_URL}/api/templates/jobs/${encodeURIComponent(jobId)}/result`,
            { signal: controller.signal },
          )
          if (cancelled) return

          if (res.ok) {
            const data = await res.json()
            if (data.jsx) {
              setReviewData({
                jsx: data.jsx,
                schema: data.schema,
                docType: data.doc_type,
                templateName: templateNameRef.current,
              })
              setMode('review')
            } else {
              // No JSX in result — treat as direct success
              if (onCompleteRef.current) onCompleteRef.current()
            }
            return // success — exit loop
          }
          console.warn(`Result fetch failed (attempt ${attempt + 1}):`, res.status)
        } catch (err) {
          if (err.name === 'AbortError') return
          console.warn(`Result fetch error (attempt ${attempt + 1}):`, err.message)
        }

        // Wait before next attempt
        if (attempt < MAX_ATTEMPTS - 1 && !cancelled) {
          await new Promise((r) => setTimeout(r, 3000))
        }
      }
      // All retries exhausted — show error with manual retry button
      if (!cancelled) {
        resultFetchedRef.current = false
        setResultFetchError(true)
      }
    })()

    return () => { cancelled = true; controller.abort() }
  }, [job.status, mode, jobId, resultRetryTrigger])

  // ── Layout editor handlers ──

  const handleLayoutConfirm = () => {
    // Don't reset layoutFetchedRef — prevents re-showing layout editor
    // for this job even if a stale poll still reports awaiting_layout
    // DO reset resultFetchedRef so the result fetch re-triggers once pipeline completes
    resultFetchedRef.current = false
    setLayoutData(null)
    setMode('pipeline')
  }

  const handleLayoutSkip = () => {
    setLayoutData(null)
    setMode('pipeline')
  }

  // Manual retry for result fetch (after auto-retries exhausted)
  const handleRetryResultFetch = () => {
    setResultFetchError(false)
    setResultRetryTrigger((prev) => prev + 1)
  }

  // Manual retry for layout fetch (after auto-retries exhausted)
  const handleRetryLayoutFetch = () => {
    setLayoutFetchError(false)
    setLayoutRetryTrigger((prev) => prev + 1)
  }

  // ── Review handlers ──

  const handleSaveToLibrary = async () => {
    if (!reviewData || isSaving) return
    setIsSaving(true)
    setSaveError(null)

    try {
      const res = await fetch(`${FLASK_API_BASE_URL}/api/extract/template-v3/confirm-save`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          jsx: bakeAdjustmentsIntoJsx(reviewData.jsx, layoutAdjustments),
          schema: reviewData.schema,
          doc_type: reviewData.docType,
          template_name: reviewData.templateName,
        }),
      })

      if (!mountedRef.current) return

      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.error || 'Failed to save template')
      }

      setReviewData(null)
      if (onCompleteRef.current) onCompleteRef.current()
    } catch (err) {
      if (mountedRef.current) setSaveError(err.message)
    } finally {
      if (mountedRef.current) setIsSaving(false)
    }
  }

  const handleBackToEditor = () => {
    // Go back to layout editor — keep layoutData, reset result fetch so we can re-fetch after
    resultFetchedRef.current = false
    setReviewData(null)
    setMode('layout')
  }

  const handleDiscard = () => {
    setShowDiscardConfirm(true)
  }

  const handleDiscardConfirm = () => {
    setShowDiscardConfirm(false)
    setReviewData(null)
    if (onClose) onClose()
  }

  const handleDiscardCancel = () => {
    setShowDiscardConfirm(false)
  }

  // ── Bake layout adjustments into JSX before saving ──

  /**
   * For each data-layout-id with a non-zero adjustment, inject
   * `style={{ ...existing, transform: 'translate(Xpx, Ypx)' }}` into the JSX tag.
   */
  function bakeAdjustmentsIntoJsx(jsx, adjustments) {
    if (!adjustments || Object.keys(adjustments).length === 0) return jsx

    let result = jsx
    for (const [id, { dx, dy }] of Object.entries(adjustments)) {
      if (!dx && !dy) continue
      const transform = `transform: 'translate(${dx}px, ${dy}px)'`

      // Find the tag with this data-layout-id
      // Pattern: data-layout-id="<id>" possibly followed by style={{ ... }} or not
      const tagRe = new RegExp(
        `(data-layout-id="${id.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}")`
      )
      const match = tagRe.exec(result)
      if (!match) continue

      // Check if this tag already has a style={{ ... }} attribute
      // Look forward from the match to find the closing > of this tag
      const afterAttr = result.slice(match.index + match[0].length)
      const styleMatch = afterAttr.match(/^([^>]*?)\bstyle=\{\{([^}]*)\}\}/)

      if (styleMatch) {
        // Merge transform into existing style
        const before = result.slice(0, match.index + match[0].length + styleMatch.index)
        const existingStyles = styleMatch[2].trim().replace(/,\s*$/, '')
        const after = result.slice(match.index + match[0].length + styleMatch.index + styleMatch[0].length)
        result = before + `style={{ ${existingStyles}, ${transform} }}` + after
      } else {
        // No existing style — insert style attribute after data-layout-id
        result = result.slice(0, match.index + match[0].length) +
          ` style={{ ${transform} }}` +
          result.slice(match.index + match[0].length)
      }
    }
    return result
  }

  // ── Layout adjust handlers (review mode) ──

  const handleLayoutAdjust = useCallback((id, dx, dy) => {
    setLayoutAdjustments((prev) => {
      const next = { ...prev }
      if (dx === 0 && dy === 0) {
        delete next[id]
      } else {
        next[id] = { dx, dy }
      }
      return next
    })
  }, [])

  const adjustCount = Object.keys(layoutAdjustments).length

  // ── Render: Batch mode ──

  if (isBatchMode) {
    const p = batch.progress || { completed: 0, running: 0, failed: 0, total: 0 }
    const total = p.total || 1
    const done = p.completed + p.failed
    const pct = Math.round((done / total) * 100)
    const isDone = batch.status === 'completed' || batch.status === 'completed_with_errors'
    const isFailed = batch.status === 'failed'
    const hasErrors = p.failed > 0

    let statusLabel = `Processing ${p.running} of ${total} templates...`
    let detailText = `${p.completed} completed`
    let barColor = 'bg-[#8B5CF6]'

    if (isDone && !hasErrors) {
      statusLabel = `All ${total} templates ready!`
      detailText = 'Templates have been saved to your library'
      barColor = 'bg-emerald-500'
    } else if (isDone && hasErrors) {
      statusLabel = `Completed with ${p.failed} error${p.failed !== 1 ? 's' : ''}`
      detailText = `${p.completed} of ${total} templates saved successfully`
      barColor = 'bg-amber-500'
    } else if (isFailed) {
      statusLabel = 'Batch failed'
      detailText = batch.error || 'An unexpected error occurred'
      barColor = 'bg-red-500'
    }

    return (
      <div className="absolute inset-0 z-40 flex items-center justify-center rounded-3xl overflow-hidden">
        <div
          className="absolute inset-0 bg-black/50 backdrop-blur-sm"
          onClick={isDone || isFailed ? onClose : undefined}
          style={{ cursor: isDone || isFailed ? 'pointer' : 'default' }}
        />
        <div className="relative max-w-md w-full mx-4">
          <div className={`relative rounded-xl border p-5 transition-all duration-500 ease-out w-full ${
            isDone && !hasErrors ? 'border-emerald-300 bg-emerald-50'
            : isDone && hasErrors ? 'border-amber-300 bg-amber-50'
            : isFailed ? 'border-red-300 bg-red-50/30'
            : 'border-gray-200 bg-white'
          }`}>
            <p className="text-xs text-gray-400 mb-1.5">
              Batch Pipeline — {total} template{total !== 1 ? 's' : ''}
            </p>

            <div className="flex items-center gap-2.5 mb-3">
              {isDone && !hasErrors && (
                <div className="flex-shrink-0" role="img" aria-label="Completed">
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
                    <circle cx="12" cy="12" r="12" fill="#059669" />
                    <path d="M7 12.5l3 3 7-7" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </div>
              )}
              {isDone && hasErrors && (
                <div className="flex-shrink-0" role="img" aria-label="Completed with errors">
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
                    <circle cx="12" cy="12" r="12" fill="#D97706" />
                    <path d="M12 8v5M12 15.5v.5" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
                  </svg>
                </div>
              )}
              {isFailed && (
                <div className="flex-shrink-0" role="img" aria-label="Failed">
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
                    <circle cx="12" cy="12" r="12" fill="#EF4444" />
                    <path d="M8 8l8 8M16 8l-8 8" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
                  </svg>
                </div>
              )}
              <p className={`text-sm ${
                isDone && !hasErrors ? 'text-emerald-700 font-medium'
                : isDone && hasErrors ? 'text-amber-700 font-medium'
                : isFailed ? 'text-red-600'
                : 'text-gray-900'
              }`}>
                {statusLabel}
              </p>
            </div>

            {/* Progress bar */}
            <div className="flex items-center gap-2.5 mb-3">
              <div
                className="flex-1 h-2 bg-gray-100 rounded-full overflow-hidden"
                role="progressbar"
                aria-valuenow={pct}
                aria-valuemin="0"
                aria-valuemax="100"
              >
                <div
                  className={`h-full rounded-full transition-all duration-600 ease-out ${barColor} ${
                    !isDone && !isFailed ? 'animate-progress-pulse' : ''
                  }`}
                  style={{ width: `${pct}%` }}
                />
              </div>
              {!isDone && !isFailed && (
                <span className="text-xs font-medium text-gray-400 tabular-nums w-8 text-right shrink-0">
                  {pct}%
                </span>
              )}
            </div>

            {/* Completion counts */}
            <p className={`text-xs ${
              isDone && !hasErrors ? 'text-emerald-600'
              : isDone && hasErrors ? 'text-amber-600'
              : isFailed ? 'text-red-500'
              : 'text-gray-500'
            }`}>
              {detailText}
            </p>
          </div>

          {/* Cancel button during processing */}
          {!isDone && !isFailed && onCancel && (
            <div className="flex justify-center mt-4">
              <button
                type="button"
                onClick={onCancel}
                className="px-6 py-2 text-sm font-medium text-white/70 hover:text-white bg-transparent border border-white/20 hover:border-white/40 rounded-lg transition-colors duration-200"
              >
                Cancel
              </button>
            </div>
          )}

          {/* Close button when done */}
          {(isDone || isFailed) && onClose && (
            <div className="flex justify-center mt-3">
              <button
                type="button"
                onClick={onClose}
                className="px-6 py-2 text-sm font-medium text-white/50 hover:text-white/80 bg-transparent border-none cursor-pointer transition-colors duration-200"
              >
                Close
              </button>
            </div>
          )}
        </div>
      </div>
    )
  }

  // ── Render: Review mode ──

  if (mode === 'review' && reviewData) {
    return (
      <div className="absolute inset-0 z-40 flex flex-col rounded-3xl overflow-hidden bg-white">
        {/* Header bar */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 bg-white shrink-0">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={handleBackToEditor}
              className="px-3 py-2 text-sm font-medium text-gray-500 hover:text-gray-700 transition-all flex items-center gap-1"
            >
              <span className="text-base leading-none">&larr;</span> Back to Editor
            </button>
            <h2 className="text-lg font-semibold text-gray-900">Review Your Template</h2>
          </div>
          <div className="flex items-center gap-3">
            {/* Layout adjustment controls */}
            {adjustCount > 0 && (
              <div className="flex items-center gap-1 mr-1">
                <span className="px-2 py-1 text-xs font-medium rounded-md bg-amber-50 text-amber-700 border border-amber-200">
                  {adjustCount} adjusted
                </span>
                <button
                  type="button"
                  onClick={() => setLayoutAdjustments({})}
                  className="px-2 py-1 text-xs font-medium rounded-md text-gray-500 hover:text-red-600 hover:bg-red-50 transition-colors"
                >
                  Reset
                </button>
              </div>
            )}
            <button
              type="button"
              onClick={() => setIsAdjusting(!isAdjusting)}
              className={`flex items-center gap-1.5 px-4 py-2 text-sm font-medium rounded-lg transition-colors ${
                isAdjusting
                  ? 'bg-blue-500 text-white'
                  : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
              }`}
              title="Drag signature elements to adjust position"
            >
              <svg className="w-4 h-4" viewBox="0 0 16 16" fill="currentColor">
                <path d="M7.646.146a.5.5 0 0 1 .708 0l2 2a.5.5 0 0 1-.708.708L8.5 1.707V5.5a.5.5 0 0 1-1 0V1.707L6.354 2.854a.5.5 0 1 1-.708-.708l2-2zM8 10a.5.5 0 0 1 .5.5v3.793l1.146-1.147a.5.5 0 0 1 .708.708l-2 2a.5.5 0 0 1-.708 0l-2-2a.5.5 0 0 1 .708-.708L7.5 14.293V10.5A.5.5 0 0 1 8 10zM.146 8.354a.5.5 0 0 1 0-.708l2-2a.5.5 0 1 1 .708.708L1.707 7.5H5.5a.5.5 0 0 1 0 1H1.707l1.147 1.146a.5.5 0 0 1-.708.708l-2-2zM10 8a.5.5 0 0 1 .5-.5h3.793l-1.147-1.146a.5.5 0 0 1 .708-.708l2 2a.5.5 0 0 1 0 .708l-2 2a.5.5 0 0 1-.708-.708L14.293 8.5H10.5A.5.5 0 0 1 10 8z"/>
              </svg>
              {isAdjusting ? 'Done' : 'Adjust'}
            </button>
            <button
              type="button"
              onClick={handleDiscard}
              className="px-5 py-2 text-sm font-medium text-gray-600 hover:text-gray-900 border border-gray-300 hover:border-gray-400 rounded-lg transition-all"
            >
              Discard
            </button>
            <button
              type="button"
              onClick={handleSaveToLibrary}
              disabled={isSaving}
              className="px-5 py-2 text-sm font-medium text-white bg-[#8B5CF6] hover:bg-[#7C3AED] rounded-lg transition-all disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isSaving ? 'Saving...' : 'Save to Library'}
            </button>
          </div>
        </div>

        {/* Inline save error */}
        {saveError && (
          <div className="px-6 py-2 bg-red-50 border-b border-red-100">
            <p className="text-sm text-red-600">{saveError}</p>
          </div>
        )}

        {/* Full-height preview */}
        <div className="flex-1 overflow-auto bg-white">
          <JsxPreview
            jsxCode={reviewData.jsx}
            schemaDefaults={reviewData.schema ? extractDefaults(reviewData.schema) : null}
            layoutMode={isAdjusting}
            layoutAdjustments={layoutAdjustments}
            onLayoutAdjust={handleLayoutAdjust}
            onLayoutReset={() => setLayoutAdjustments({})}
          />
        </div>

        {/* Discard confirmation overlay */}
        {showDiscardConfirm && (
          <div className="absolute inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm">
            <div className="bg-white rounded-xl shadow-xl p-6 max-w-sm w-full mx-4">
              <h3 className="text-base font-semibold text-gray-900 mb-2">Discard template?</h3>
              <p className="text-sm text-gray-500 mb-5">
                This will discard all progress from the current pipeline run. This action cannot be undone.
              </p>
              <div className="flex justify-end gap-3">
                <button
                  type="button"
                  onClick={handleDiscardCancel}
                  className="px-4 py-2 text-sm font-medium text-gray-600 hover:text-gray-900 border border-gray-300 hover:border-gray-400 rounded-lg transition-all"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleDiscardConfirm}
                  className="px-4 py-2 text-sm font-medium text-white bg-red-500 hover:bg-red-600 rounded-lg transition-all"
                >
                  Discard
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    )
  }

  // ── Render: Layout editor mode ──

  if (mode === 'layout' && layoutData) {
    return (
      <div className="absolute inset-0 z-40 rounded-3xl overflow-hidden">
        <SignatureLayoutEditor
          classification={layoutData.classification}
          jobId={layoutData.jobId}
          templateName={layoutData.templateName}
          numberingPattern={layoutData.numberingPattern}
          templateJsx={layoutData.templateJsx}
          onConfirm={handleLayoutConfirm}
          onSkip={handleLayoutSkip}
        />
      </div>
    )
  }

  // ── Render: Pipeline mode (progress bar) ──

  const isActive = job.status === 'processing' || job.status === 'pending' || job.status === 'awaiting_layout'

  return (
    <div className="absolute inset-0 z-40 flex items-center justify-center rounded-3xl overflow-hidden">
      {/* Dimmed background — clickable to close on completed/failed */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={(job.status === 'completed' || job.status === 'failed') && onClose ? onClose : undefined}
        style={{ cursor: (job.status === 'completed' || job.status === 'failed') && onClose ? 'pointer' : 'default' }}
      />

      <div className="relative max-w-md w-full mx-4">
        <PipelineStatusBar
          status={job.status}
          currentPhase={job.phaseInfo.phase}
          progress={job.progress}
          statusLabel={job.phaseInfo.label}
          detailText={job.phaseInfo.detail}
          elapsed={job.elapsed}
          onRetry={onRetry}
          errorDetail={job.error}
        />

        {/* Layout fetch error — layout editor ready but classification couldn't be loaded */}
        {layoutFetchError && (
          <div className="mt-3 p-3 bg-white rounded-lg border border-amber-200 text-center">
            <p className="text-sm text-gray-700 mb-2">Layout editor is ready but failed to load the classification data.</p>
            <button
              type="button"
              onClick={handleRetryLayoutFetch}
              className="px-4 py-1.5 text-sm font-medium text-amber-700 bg-amber-50 border border-amber-300 rounded-lg hover:bg-amber-100 transition-colors"
            >
              Retry loading
            </button>
          </div>
        )}

        {/* Result fetch error — pipeline completed but result couldn't be loaded */}
        {resultFetchError && (
          <div className="mt-3 p-3 bg-white rounded-lg border border-amber-200 text-center">
            <p className="text-sm text-gray-700 mb-2">Template is ready but failed to load the preview.</p>
            <button
              type="button"
              onClick={handleRetryResultFetch}
              className="px-4 py-1.5 text-sm font-medium text-amber-700 bg-amber-50 border border-amber-300 rounded-lg hover:bg-amber-100 transition-colors"
            >
              Retry loading
            </button>
          </div>
        )}

        {/* Cancel button — visible during active processing */}
        {isActive && onCancel && (
          <div className="flex justify-center mt-4">
            <button
              type="button"
              onClick={onCancel}
              className="px-6 py-2 text-sm font-medium text-white/70 hover:text-white bg-transparent border border-white/20 hover:border-white/40 rounded-lg transition-colors duration-200"
            >
              Cancel Pipeline
            </button>
          </div>
        )}

        {/* Close button — visible on completed or error so user can dismiss */}
        {(job.status === 'completed' || job.status === 'failed') && onClose && (
          <div className="flex justify-center mt-3">
            <button
              type="button"
              onClick={onClose}
              className="px-6 py-2 text-sm font-medium text-white/50 hover:text-white/80 bg-transparent border-none cursor-pointer transition-colors duration-200"
            >
              Close
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
