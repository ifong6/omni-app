import { useEffect } from 'react'
import { HiCheckCircle, HiX } from 'react-icons/hi'

/**
 * Success toast notification with auto-dismiss
 *
 * @param {Object} props
 * @param {string} props.message - Success message to display
 * @param {Function} props.onClose - Callback when toast is dismissed
 * @param {number} props.duration - Auto-dismiss duration in ms (default: 3000)
 */
export default function Toast({ message, onClose, duration = 3000 }) {
  useEffect(() => {
    const timer = setTimeout(() => {
      onClose()
    }, duration)

    return () => clearTimeout(timer)
  }, [duration, onClose])

  return (
    <div className="fixed top-6 right-6 z-[10000] animate-slide-in-right">
      <div className="relative bg-white rounded-xl shadow-2xl border-2 border-green-400 p-4 pr-12 max-w-md">
        <div className="flex items-start gap-3">
          {/* Success Icon */}
          <div className="flex-shrink-0">
            <div className="w-10 h-10 rounded-full bg-green-100 flex items-center justify-center">
              <HiCheckCircle className="text-green-600 text-2xl" />
            </div>
          </div>

          {/* Message */}
          <div className="flex-1 pt-0.5">
            <p className="text-sm font-semibold text-gray-900 mb-0.5">
              Success!
            </p>
            <p className="text-sm text-gray-700">
              {message}
            </p>
          </div>

          {/* Close Button */}
          <button
            onClick={onClose}
            className="absolute top-3 right-3 text-gray-400 hover:text-gray-600 transition-colors"
            aria-label="Close notification"
          >
            <HiX className="text-lg" />
          </button>
        </div>

        {/* Progress Bar */}
        <div className="absolute bottom-0 left-0 right-0 h-1 bg-gray-100 rounded-b-xl overflow-hidden">
          <div
            className="h-full bg-green-500 animate-progress"
            style={{ animationDuration: `${duration}ms` }}
          />
        </div>
      </div>
    </div>
  )
}
