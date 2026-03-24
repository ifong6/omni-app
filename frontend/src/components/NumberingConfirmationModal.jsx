import { useState, useRef, useEffect } from 'react'
import {
  HiX,
  HiCheckCircle,
  HiInformationCircle,
  HiLightBulb,
  HiRefresh,
  HiChevronDown,
  HiChevronUp,
} from 'react-icons/hi'

const FLASK_API_BASE_URL = import.meta.env.VITE_FLASK_API_BASE_URL || 'http://localhost:5001'

/**
 * Modal to confirm auto-detected document numbering pattern and template name.
 *
 * Shows after Stage 1 (quick detection) completes.
 * User can review and edit before Stage 2 (full pipeline) starts.
 * Includes an LLM-powered refinement loop for pattern adjustment via feedback.
 */
export default function NumberingConfirmationModal({
  jobId,
  detectedNumbering,
  suggestedName,
  onConfirm,
  onCancel,
}) {
  const [templateName, setTemplateName] = useState(suggestedName || '')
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
    onConfirm({
      templateName,
      numbering: {
        ...detectedNumbering,
        pattern,
        segments,
      },
    })
  }

  const handleRequestRefinement = async () => {
    if (!feedback.trim() || refining) return

    setRefining(true)
    setRefinementError('')

    try {
      const response = await fetch(
        `${FLASK_API_BASE_URL}/api/extract/template-v3/refine-numbering`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ job_id: jobId, feedback: feedback.trim() }),
        }
      )

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}))
        throw new Error(errData.error || `Refinement failed (${response.status})`)
      }

      const data = await response.json()
      const refinedNumbering = data.refined_numbering

      // Update pattern and segments with refined version
      setPattern(refinedNumbering.format_pattern)
      if (refinedNumbering.segments) {
        setSegments(refinedNumbering.segments)
      }
      setExplanation(refinedNumbering.explanation || '')

      // Record in history
      setHistory((prev) => [
        ...prev,
        {
          feedback: feedback.trim(),
          pattern: refinedNumbering.format_pattern,
          explanation: refinedNumbering.explanation || '',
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
      <div className="relative bg-white rounded-2xl shadow-2xl max-w-lg w-full mx-4 p-6 max-h-[90vh] overflow-y-auto">
        {/* Header */}
        <div className="flex items-start justify-between mb-4">
          <div className="flex items-center gap-2">
            <HiCheckCircle className="text-green-500 text-2xl flex-shrink-0" />
            <h2 className="text-xl font-semibold text-gray-900">
              Document Analysis Complete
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

        {/* Info Banner */}
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 mb-6 flex gap-2">
          <HiInformationCircle className="text-blue-500 text-lg flex-shrink-0 mt-0.5" />
          <p className="text-sm text-blue-800">
            Please review the detected pattern and template name. You can edit them before continuing,
            or ask AI to refine the pattern.
          </p>
        </div>

        {/* Template Name Section */}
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
                {detectedNumbering.example_value}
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

        {/* Actions */}
        <div className="flex gap-3">
          <button
            onClick={onCancel}
            className="flex-1 px-4 py-2.5 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 font-medium transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={handleConfirm}
            disabled={!templateName.trim() || refining}
            className="flex-1 px-4 py-2.5 bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:bg-purple-300 disabled:cursor-not-allowed font-medium transition-colors"
          >
            Confirm & Continue
          </button>
        </div>

        {/* Estimated Time */}
        <p className="text-center text-xs text-gray-400 mt-4">
          Template generation will take approximately 7-8 minutes
        </p>
      </div>
    </div>
  )
}
