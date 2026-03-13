import { useState, useEffect, useRef, forwardRef, useImperativeHandle } from 'react'
import { HiX } from 'react-icons/hi'

const PIPELINE_STEPS = [
  { label: 'Preparing your document...', duration: 2, cumulative: 2 },
  { label: 'Reading document content...', duration: 12, cumulative: 14 },
  { label: 'Analyzing visual layout — this may take a few minutes...', duration: 286, cumulative: 300 },
  { label: 'Merging content with layout...', duration: 22, cumulative: 322 },
  { label: 'Checking visual accuracy...', duration: 10, cumulative: 332 },
  { label: 'Reviewing and diagnosing improvements...', duration: 34, cumulative: 366 },
  { label: 'Refining template design...', duration: 34, cumulative: 400 },
  { label: 'Verifying refinements...', duration: 10, cumulative: 410 },
  { label: 'Converting to interactive template...', duration: 43, cumulative: 453 },
  { label: 'Finalizing and saving...', duration: 5, cumulative: 458 },
]

const TOTAL_ESTIMATED = PIPELINE_STEPS[PIPELINE_STEPS.length - 1].cumulative

const TemplatePipelineOverlay = forwardRef(function TemplatePipelineOverlay({ onComplete, onClose }, ref) {
  const [elapsed, setElapsed] = useState(0)
  const [status, setStatus] = useState('processing') // 'processing' | 'success' | 'error'
  const [errorMsg, setErrorMsg] = useState('')
  const [showClose, setShowClose] = useState(false)
  const intervalRef = useRef(null)

  useImperativeHandle(ref, () => ({
    setSuccess: () => setStatus('success'),
    setError: (msg) => { setErrorMsg(msg || 'Something went wrong.'); setStatus('error') },
  }))

  useEffect(() => {
    const MAX_ELAPSED = 600 // 10 minutes — treat as timeout
    intervalRef.current = setInterval(() => {
      setElapsed((prev) => {
        if (prev + 1 >= MAX_ELAPSED) {
          clearInterval(intervalRef.current)
          setErrorMsg('Pipeline timed out. Please try again.')
          setStatus('error')
        }
        return prev + 1
      })
    }, 1000)
    return () => clearInterval(intervalRef.current)
  }, [])

  // When status changes to success, show message then reveal close button
  useEffect(() => {
    if (status === 'success') {
      clearInterval(intervalRef.current)
      const timer = setTimeout(() => setShowClose(true), 2000)
      return () => clearTimeout(timer)
    }
  }, [status])

  useEffect(() => {
    if (status === 'error') {
      clearInterval(intervalRef.current)
      setShowClose(true)
    }
  }, [status])

  // Determine current step based on elapsed time
  const currentStepIndex = PIPELINE_STEPS.findIndex((s) => elapsed < s.cumulative)
  const activeStep = currentStepIndex === -1 ? PIPELINE_STEPS.length - 1 : currentStepIndex
  const stepLabel = PIPELINE_STEPS[activeStep].label

  // Progress capped at 95% during processing (actual completion from callback)
  const rawProgress = Math.min(elapsed / TOTAL_ESTIMATED, 0.95)
  const progress = status === 'success' ? 1 : rawProgress

  const percentage = Math.round(progress * 100)

  // Circle SVG params
  const size = 160
  const strokeWidth = 8
  const radius = (size - strokeWidth) / 2
  const circumference = 2 * Math.PI * radius
  const strokeDashoffset = circumference * (1 - progress)

  const formatTime = (s) => {
    const m = Math.floor(s / 60)
    const sec = s % 60
    return m > 0 ? `${m}m ${sec}s` : `${sec}s`
  }

  const handleClose = () => {
    if (status === 'success' && onComplete) onComplete()
    if (onClose) onClose()
  }

  return (
    <div className="absolute inset-0 z-40 flex items-center justify-center rounded-3xl overflow-hidden">
      {/* Dimmed background */}
      <div className="absolute inset-0 bg-black/50 backdrop-blur-sm" />

      {/* Content card */}
      <div className="relative bg-white rounded-2xl shadow-2xl px-10 py-8 flex flex-col items-center max-w-md w-full mx-4">
        {/* Close button — only after success + 2s delay, or on error */}
        {showClose && (
          <button
            type="button"
            onClick={handleClose}
            aria-label="Close overlay"
            className="absolute top-4 right-4 text-gray-400 hover:text-gray-600 transition-colors"
          >
            <HiX className="text-xl" />
          </button>
        )}

        {/* Circular progress */}
        <div className="relative mb-6">
          <svg width={size} height={size} className="-rotate-90">
            {/* Background circle */}
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke="#f3f4f6"
              strokeWidth={strokeWidth}
            />
            {/* Progress arc */}
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke={status === 'error' ? '#ef4444' : status === 'success' ? '#10b981' : '#8B5CF6'}
              strokeWidth={strokeWidth}
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={strokeDashoffset}
              className="transition-all duration-1000 ease-linear"
            />
          </svg>
          {/* Center text */}
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            {status === 'success' ? (
              <svg className="w-12 h-12 text-emerald-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
              </svg>
            ) : status === 'error' ? (
              <svg className="w-12 h-12 text-red-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            ) : (
              <span className="text-3xl font-bold text-gray-900">{percentage}%</span>
            )}
          </div>
        </div>

        {/* Status message */}
        <p className="text-center text-sm font-medium text-gray-700 mb-2 min-h-[40px] flex items-center">
          {status === 'success'
            ? 'Template created successfully!'
            : status === 'error'
              ? errorMsg || 'Something went wrong.'
              : stepLabel}
        </p>

        {/* Step indicator */}
        {status === 'processing' && (
          <div className="flex gap-1.5 mt-2">
            {PIPELINE_STEPS.map((_, i) => (
              <div
                key={i}
                className={`h-1.5 rounded-full transition-all duration-500 ${
                  i < activeStep
                    ? 'w-4 bg-[#8B5CF6]'
                    : i === activeStep
                      ? 'w-6 bg-[#8B5CF6]/70 animate-pulse'
                      : 'w-3 bg-gray-200'
                }`}
              />
            ))}
          </div>
        )}

        {/* Estimated time hint */}
        {status === 'processing' && elapsed < 30 && (
          <p className="text-xs text-gray-400 mt-4">
            Estimated time: ~7–8 minutes
          </p>
        )}
      </div>
    </div>
  )
})

export default TemplatePipelineOverlay
