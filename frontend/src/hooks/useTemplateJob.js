import { useState, useEffect, useMemo, useRef } from 'react'
import { FLASK_API_BASE_URL } from '../utils/flaskApiBase'

const POLL_INTERVAL = 3000
const MAX_POLLS = 200 // ~10 minutes

/**
 * Maps backend current_step strings → user-facing phase info.
 * Phase 0 = Starting, 1-5 = active phases, 6 = done.
 *
 * @type {Record<string, { phase: number, label: string, detail: string, pct: number }>}
 */
const STEP_PHASE_MAP = {
  '':             { phase: 0, label: 'Starting templatization...', detail: 'Preparing to process your document',           pct: 0 },
  'extract':      { phase: 0, label: 'Starting templatization...', detail: 'Preparing to process your document',           pct: 2 },
  'preprocess':   { phase: 0, label: 'Starting templatization...', detail: 'Preparing to process your document',           pct: 5 },
  'parsing':      { phase: 1, label: 'Analyzing document...',      detail: 'Extracting text and structure from your PDF',  pct: 15 },
  'parsing_layout':{ phase: 1, label: 'Analyzing document...',     detail: 'Text extracted, finishing layout analysis...',  pct: 20 },
  'parsing_text': { phase: 1, label: 'Analyzing document...',      detail: 'Layout ready, finishing text extraction...',    pct: 20 },
  'merge':        { phase: 1, label: 'Analyzing document...',      detail: 'Merging content with layout analysis',         pct: 25 },
  'validate':     { phase: 2, label: 'Converting to template...',  detail: 'Checking visual accuracy of template',         pct: 35 },
  'diagnose':     { phase: 2, label: 'Converting to template...',  detail: 'Diagnosing and improving output',              pct: 40 },
  'refine':       { phase: 2, label: 'Converting to template...',  detail: 'Refining template design and accuracy',        pct: 50 },
  'revalidate':   { phase: 2, label: 'Converting to template...',  detail: 'Re-verifying improvements',                    pct: 55 },
  'templatize':   { phase: 3, label: 'Validating output...',       detail: 'Converting to interactive React template',     pct: 60 },
  'layout_editor':{ phase: 4, label: 'Ready for your review',      detail: 'Adjust signature and stamp positions',         pct: 75 },
  'final_output': { phase: 5, label: 'Finalizing template...',     detail: 'Applying your adjustments and packaging',      pct: 90 },
  'done':         { phase: 6, label: 'Template ready!',            detail: 'Your template is ready to use',                pct: 100 },
}

const TERMINAL_PHASES = {
  completed: { phase: 6, label: 'Template ready!',        detail: 'Your template is ready to use',       pct: 100 },
  failed:    { phase: -1, label: 'Something went wrong',  detail: 'The pipeline encountered an error',   pct: 0 },
}

const DEFAULT_PHASE = STEP_PHASE_MAP['']

/**
 * Resolve the current phase info from backend status + current_step.
 * Terminal statuses take priority over step mapping.
 */
function resolvePhase(status, currentStep) {
  if (TERMINAL_PHASES[status]) return TERMINAL_PHASES[status]
  return STEP_PHASE_MAP[currentStep] || DEFAULT_PHASE
}

/**
 * Map step names to user-friendly phase descriptions for error messages.
 */
const STEP_LABELS = {
  preprocess: 'preparing your document',
  parsing: 'analyzing your document',
  parsing_layout: 'analyzing your document',
  parsing_text: 'analyzing your document',
  merge: 'merging content with layout',
  validate: 'validating the template',
  diagnose: 'diagnosing visual differences',
  refine: 'refining the template',
  revalidate: 're-validating improvements',
  templatize: 'converting to interactive template',
  final_output: 'finalizing the template',
}

/**
 * Normalize backend error to a display string.
 * The backend may return a string or a dict like { detail: "...", step: "..." }.
 */
function normalizeError(err) {
  if (!err) return null
  if (typeof err === 'string') return err
  const detail = err.detail || err.message || JSON.stringify(err)
  const stepLabel = STEP_LABELS[err.step]
  if (stepLabel) return `Error while ${stepLabel}: ${detail}`
  return detail
}

/**
 * Custom hook that polls the template job endpoint and returns
 * reactive phase state for the PipelineStatusBar.
 *
 * Uses recursive setTimeout (not setInterval) to prevent overlapping
 * polls, and an effect-local `cancelled` flag to prevent stale writes
 * when jobId changes.
 *
 * @param {string|null} jobId - The job ID to poll. null = no polling.
 * @returns {{ status, currentStep, error, phaseInfo, progress, layoutEditorReady }}
 */
export function useTemplateJob(jobId) {
  const [status, setStatus] = useState('pending')
  const [currentStep, setCurrentStep] = useState('')
  const [error, setError] = useState(null)
  const [elapsed, setElapsed] = useState(0)
  const stepStartRef = useRef(Date.now())
  const prevStepRef = useRef('')
  const timerRef = useRef(null)

  // Tick elapsed every second while processing
  useEffect(() => {
    const isActive = status === 'pending' || status === 'processing'
    if (isActive && currentStep) {
      // Reset timer when step changes
      if (currentStep !== prevStepRef.current) {
        stepStartRef.current = Date.now()
        prevStepRef.current = currentStep
        setElapsed(0)
      }
      timerRef.current = setInterval(() => {
        setElapsed(Math.floor((Date.now() - stepStartRef.current) / 1000))
      }, 1000)
    }
    return () => { if (timerRef.current) clearInterval(timerRef.current) }
  }, [status, currentStep])

  useEffect(() => {
    if (!jobId) return

    // Reset state for new job
    setStatus('pending')
    setCurrentStep('')
    setError(null)
    setElapsed(0)
    stepStartRef.current = Date.now()
    prevStepRef.current = ''

    let cancelled = false
    const controller = new AbortController()
    let pollCount = 0
    let timeoutId = null

    const poll = async () => {
      if (cancelled) return

      pollCount += 1
      if (pollCount > MAX_POLLS) {
        if (!cancelled) {
          setStatus('failed')
          setError('Pipeline timed out. Please try again.')
        }
        return
      }

      try {
        const res = await fetch(
          `${FLASK_API_BASE_URL}/api/templates/jobs/${encodeURIComponent(jobId)}`,
          { signal: controller.signal },
        )
        if (cancelled) return

        if (!res.ok) {
          // 404 = job not found — non-recoverable, stop polling
          if (res.status === 404) {
            setStatus('failed')
            setError('Job not found. It may have expired.')
            return
          }
          // 5xx etc: schedule retry silently
          if (!cancelled) {
            timeoutId = setTimeout(poll, POLL_INTERVAL)
          }
          return
        }

        const data = await res.json()
        if (cancelled) return

        setStatus(data.status)
        setCurrentStep(data.current_step || '')
        setError(normalizeError(data.error))

        // Stop on terminal states — no more scheduling
        if (data.status === 'completed' || data.status === 'failed') {
          return
        }
      } catch (err) {
        if (err.name === 'AbortError') return
        // Network error: schedule retry silently
      }

      // Schedule next poll
      if (!cancelled) {
        timeoutId = setTimeout(poll, POLL_INTERVAL)
      }
    }

    // Immediate first poll
    poll()

    return () => {
      cancelled = true
      controller.abort()
      if (timeoutId) clearTimeout(timeoutId)
    }
  }, [jobId])

  // Derive phase info from current state
  const phaseInfo = useMemo(
    () => resolvePhase(status, currentStep),
    [status, currentStep],
  )

  // For failed state, keep progress at the last known percentage
  const progress = useMemo(() => {
    if (status === 'failed') {
      return STEP_PHASE_MAP[currentStep]?.pct ?? 0
    }
    return phaseInfo.pct ?? 0
  }, [status, currentStep, phaseInfo])

  return {
    status,
    currentStep,
    error,
    phaseInfo,
    progress,
    elapsed,
    layoutEditorReady: status === 'awaiting_layout',
  }
}

export { STEP_PHASE_MAP, resolvePhase }
