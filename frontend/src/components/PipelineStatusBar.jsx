import { useState, memo } from 'react'

/**
 * 5 user-facing phases displayed as pips below the progress bar.
 */
const PHASES = [
  { id: 1, label: 'Analyze' },
  { id: 2, label: 'Convert' },
  { id: 3, label: 'Validate' },
  { id: 4, label: 'Review' },
  { id: 5, label: 'Finalize' },
]

/**
 * 14 confetti particles with deterministic positions (index-based, no Math.random).
 * Ensures consistent rendering for snapshot tests and SSR.
 */
const CONFETTI_PARTICLES = Array.from({ length: 14 }, (_, i) => {
  const angle = (i / 14) * 2 * Math.PI
  const spread = 40 + (i % 3) * 20
  return {
    id: i,
    tx: `${Math.cos(angle) * spread}px`,
    ty: `${-Math.abs(Math.sin(angle)) * spread - 20}px`,
    color: ['#059669', '#2563EB', '#D97706', '#0F6E56'][i % 4],
    size: 4 + (i % 3) * 2,
    delay: (i % 5) * 0.04,
  }
})

const ConfettiBurst = memo(function ConfettiBurst({ show }) {
  if (!show) return null
  return (
    <div style={{ position: 'absolute', left: 20, top: 16, pointerEvents: 'none' }}>
      {CONFETTI_PARTICLES.map((p) => (
        <div
          key={p.id}
          className="confetti-dot"
          style={{
            position: 'absolute',
            width: p.size,
            height: p.size,
            borderRadius: '50%',
            background: p.color,
            '--tx': p.tx,
            '--ty': p.ty,
            animationDelay: `${p.delay}s`,
          }}
        />
      ))}
    </div>
  )
})

function ErrorDetailToggle({ detail }) {
  const [expanded, setExpanded] = useState(false)
  if (!detail) return null
  return (
    <div className="mt-2">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        aria-expanded={expanded}
        className="text-xs text-red-500 underline cursor-pointer bg-transparent border-none p-0"
      >
        {expanded ? 'Hide details' : 'View details'}
      </button>
      {expanded && (
        <pre className="mt-2 p-3 bg-gray-50 rounded-lg text-[11px] font-mono text-gray-500 whitespace-pre-wrap break-words max-h-[120px] overflow-auto">
          {detail}
        </pre>
      )}
    </div>
  )
}

/**
 * Checkmark SVG icon — 24px green circle with white check.
 */
function CheckmarkIcon() {
  return (
    <div className="animate-checkmark flex-shrink-0" role="img" aria-label="Completed successfully">
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
        <circle cx="12" cy="12" r="12" fill="#059669" />
        <path d="M7 12.5l3 3 7-7" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </div>
  )
}

/**
 * Error X SVG icon — 24px red circle with white X.
 */
function ErrorIcon() {
  return (
    <div className="animate-error-icon flex-shrink-0" role="img" aria-label="Pipeline failed">
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
        <circle cx="12" cy="12" r="12" fill="#EF4444" />
        <path d="M8 8l8 8M16 8l-8 8" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
      </svg>
    </div>
  )
}

/**
 * PipelineStatusBar — real-time progress feedback for the template pipeline.
 *
 * Pure presentational component. Receives resolved phase data as props
 * and renders a horizontal progress bar with 5 phase pips.
 *
 * @param {object} props
 * @param {'pending'|'processing'|'awaiting_layout'|'completed'|'failed'} props.status
 * @param {number} props.currentPhase - 0 (starting), 1-5 (active phases), 6 (done), -1 (error)
 * @param {number} props.progress - 0-100 percentage
 * @param {string} props.statusLabel - Primary user-facing message
 * @param {string} props.detailText - Secondary description
 * @param {function} [props.onRetry] - Callback for retry button in failed state
 * @param {string} [props.errorDetail] - Technical error for expandable detail
 * @param {string} [props.className] - Optional CSS class for outer container
 */
export default function PipelineStatusBar({
  status = 'processing',
  currentPhase = 0,
  progress = 0,
  statusLabel = '',
  detailText = '',
  elapsed = 0,
  onRetry,
  errorDetail,
  className = '',
}) {
  const isDone = status === 'completed'
  const isError = status === 'failed'
  const isWaiting = status === 'awaiting_layout'
  const isProcessing = status === 'processing' || status === 'pending'

  // Phase counter text
  let phaseCounterText = ''
  if (isDone) phaseCounterText = 'Complete'
  else if (isError) phaseCounterText = 'Error'
  else if (isWaiting) phaseCounterText = 'Waiting for your input'
  else if (currentPhase === 0) phaseCounterText = 'Starting...'
  else if (currentPhase >= 1 && currentPhase <= 5) phaseCounterText = `Phase ${currentPhase} of 5`

  // Bar color
  let barColorClass = 'bg-[#8B5CF6]'
  if (isDone) barColorClass = 'bg-emerald-500'
  else if (isError) barColorClass = 'bg-red-500'
  else if (isWaiting) barColorClass = 'bg-amber-500'

  // Card classes for terminal states
  let cardClasses = 'relative rounded-xl border p-5 transition-all duration-500 ease-out w-full'
  if (isDone) cardClasses += ' border-emerald-300 bg-emerald-50'
  else if (isError) cardClasses += ' border-red-300 bg-red-50/30 animate-shake'
  else cardClasses += ' border-gray-200 bg-white'

  // Label color
  let labelColorClass = 'text-gray-900'
  if (isDone) labelColorClass = 'text-emerald-700 font-medium'
  else if (isError) labelColorClass = 'text-red-600'

  // Detail text color
  let detailColorClass = 'text-gray-500'
  if (isDone) detailColorClass = 'text-emerald-600'
  else if (isError) detailColorClass = 'text-red-500'

  // Bar width — enforce minimum 5% for error so the red bar is visible
  const barWidth = isError ? Math.max(Math.round(progress), 5) : Math.round(progress)

  // Progress bar animation classes
  let barAnimClass = ''
  if (isDone) barAnimClass = 'animate-bar-pulse-glow'
  else if (isProcessing || isWaiting) barAnimClass = 'animate-progress-pulse'

  // Success bar gets a 200ms transition delay per design doc sequence
  const barStyle = {
    width: `${barWidth}%`,
    ...((isDone || isError) ? { transitionDelay: '200ms' } : {}),
  }

  return (
    <div className={className}>
      <div className={cardClasses}>
        {/* Confetti burst — positioned relative to card */}
        <ConfettiBurst show={isDone} />

        {/* Phase counter */}
        <p className="text-xs text-gray-400 mb-1.5">{phaseCounterText}</p>

        {/* Main status label with optional icon */}
        <div className="flex items-center gap-2.5 mb-3">
          {isDone && <CheckmarkIcon />}
          {isError && <ErrorIcon />}
          <p className={`text-sm ${labelColorClass}`}>
            {statusLabel}
          </p>
        </div>

        {/* Progress track */}
        <div className="flex items-center gap-2.5 mb-3">
          <div
            className="flex-1 h-2 bg-gray-100 rounded-full overflow-hidden"
            role="progressbar"
            aria-valuenow={Math.round(progress)}
            aria-valuemin="0"
            aria-valuemax="100"
            aria-label="Template creation progress"
          >
            <div
              className={`h-full rounded-full transition-all duration-600 ease-out ${barColorClass} ${barAnimClass}`}
              style={barStyle}
            />
          </div>
          {!isDone && !isError && (
            <span className="text-xs font-medium text-gray-400 tabular-nums w-8 text-right shrink-0">
              {Math.round(progress)}%
            </span>
          )}
        </div>

        {/* Phase pips */}
        <div className="flex items-center justify-between mb-3">
          {PHASES.map((phase) => {
            const isCompleted = isDone || currentPhase > phase.id
            const isActive = !isDone && !isError && currentPhase === phase.id
            const isErrorPip = isError && currentPhase === phase.id
            const pipIndex = phase.id

            let dotClass = 'w-2.5 h-2.5 rounded-full transition-all duration-300'
            if (isDone) {
              dotClass += ` bg-emerald-500 pip-done-${pipIndex}`
            } else if (isCompleted) {
              dotClass += ' bg-emerald-500'
            } else if (isErrorPip) {
              dotClass += ' bg-red-500'
            } else if (isActive) {
              dotClass += ` ${isWaiting ? 'bg-amber-500' : 'bg-[#8B5CF6]'} scale-125`
            } else {
              dotClass += ' bg-gray-200'
            }

            let labelClass = 'text-[10px] mt-1 leading-none'
            if (isDone || isCompleted) {
              labelClass += ' text-emerald-600'
            } else if (isActive || isErrorPip) {
              labelClass += ` font-medium ${isErrorPip ? 'text-red-500' : isWaiting ? 'text-amber-600' : 'text-gray-700'}`
            } else {
              labelClass += ' text-gray-400'
            }

            return (
              <div key={phase.id} className="flex flex-col items-center" style={{ minWidth: 48 }}>
                <div className={dotClass} />
                <span className={labelClass}>{phase.label}</span>
              </div>
            )
          })}
        </div>

        {/* Detail text with elapsed timer */}
        <p className={`text-xs ${detailColorClass}`} aria-live="polite">
          {detailText}
          {isProcessing && elapsed > 0 && (
            <span className="text-gray-400 ml-1.5">
              ({elapsed < 60 ? `${elapsed}s` : `${Math.floor(elapsed / 60)}m ${elapsed % 60}s`})
            </span>
          )}
        </p>

        {/* Error detail toggle */}
        {isError && <ErrorDetailToggle detail={errorDetail} />}

        {/* Retry button */}
        {isError && onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="animate-retry-btn mt-3 px-5 py-2 text-sm font-medium text-red-500 bg-transparent border border-red-300 rounded-lg cursor-pointer hover:bg-red-50 transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-red-300 focus:ring-offset-2"
          >
            Try again
          </button>
        )}
      </div>
    </div>
  )
}
