import { useState } from 'react'
import {
  HiX,
  HiCheckCircle,
  HiInformationCircle,
  HiChevronDown,
  HiChevronUp,
} from 'react-icons/hi'

/**
 * Modal to review and confirm detected jobs before registration.
 *
 * Adapted from NumberingConfirmationModal for job list confirmation.
 * Shows detected jobs with pattern preview and expandable details.
 */
export default function JobConfirmationModal({
  uploadId,
  detectedJobs,
  totalItems,
  pattern,
  onConfirm,
  onCancel,
}) {
  const [isConfirming, setIsConfirming] = useState(false)

  const handleConfirm = async () => {
    setIsConfirming(true)
    try {
      await onConfirm(detectedJobs)
    } finally {
      setIsConfirming(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/50 backdrop-blur-sm" onClick={onCancel} />

      {/* Modal */}
      <div className="relative bg-white rounded-2xl shadow-2xl max-w-3xl w-full mx-4 max-h-[90vh] overflow-hidden flex flex-col">
        {/* Header */}
        <div className="flex items-start justify-between p-6 pb-4 border-b">
          <div className="flex items-center gap-3">
            <HiCheckCircle className="text-green-500 text-3xl flex-shrink-0" />
            <div>
              <h2 className="text-2xl font-semibold text-gray-900">
                Jobs Detected
              </h2>
              <p className="text-sm text-gray-500 mt-0.5">
                Review the detected jobs before registering
              </p>
            </div>
          </div>
          <button
            onClick={onCancel}
            className="text-gray-400 hover:text-gray-600 transition-colors"
            aria-label="Close"
            disabled={isConfirming}
          >
            <HiX className="text-2xl" />
          </button>
        </div>

        {/* Info Banner */}
        <div className="mx-6 mt-4 bg-blue-50 border border-blue-200 rounded-lg p-4 flex gap-3">
          <HiInformationCircle className="text-blue-500 text-xl flex-shrink-0 mt-0.5" />
          <div className="flex-1">
            <p className="text-sm text-blue-900 font-medium">
              Detected <strong>{detectedJobs.length} parent job{detectedJobs.length !== 1 ? 's' : ''}</strong> with{' '}
              <strong>{totalItems} total item{totalItems !== 1 ? 's' : ''}</strong>
            </p>
            <p className="text-sm text-blue-700 mt-1.5">
              Numbering pattern:{' '}
              <code className="bg-blue-100 text-blue-800 px-2 py-0.5 rounded font-mono text-xs">
                {pattern}
              </code>
            </p>
          </div>
        </div>

        {/* Job List */}
        <div className="flex-1 overflow-y-auto px-6 py-4">
          <div className="space-y-3">
            {detectedJobs.map((job, index) => (
              <JobPreviewCard key={index} job={job} index={index} />
            ))}
          </div>
        </div>

        {/* Actions */}
        <div className="px-6 py-4 border-t bg-gray-50 flex items-center justify-between">
          <p className="text-sm text-gray-600">
            Review the jobs above and click confirm to register them
          </p>
          <div className="flex gap-3">
            <button
              onClick={onCancel}
              className="px-5 py-2.5 text-gray-700 hover:bg-gray-100 rounded-lg font-medium transition-colors"
              disabled={isConfirming}
            >
              Cancel
            </button>
            <button
              onClick={handleConfirm}
              className="px-6 py-2.5 bg-purple-600 hover:bg-purple-700 disabled:bg-purple-400 text-white rounded-lg font-medium transition-colors flex items-center gap-2"
              disabled={isConfirming}
            >
              {isConfirming ? (
                <>
                  <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Confirming...
                </>
              ) : (
                <>
                  <HiCheckCircle className="text-lg" />
                  Confirm & Register
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

/**
 * Expandable card showing job details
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
