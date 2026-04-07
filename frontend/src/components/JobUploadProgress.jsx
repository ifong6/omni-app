/**
 * Loading animation displayed during job upload and detection
 */
export default function JobUploadProgress({ stage }) {
  const messages = {
    uploading: {
      icon: '📤',
      text: 'Uploading file...',
      subtext: 'Sending your job list to the server',
      color: 'blue'
    },
    detecting: {
      icon: '🔍',
      text: 'Detecting jobs and patterns...',
      subtext: 'This may take 10-30 seconds',
      color: 'purple'
    },
    complete: {
      icon: '✅',
      text: 'Jobs detected!',
      subtext: 'Review the results below',
      color: 'green'
    }
  }

  const config = messages[stage] || messages.uploading

  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center">
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" />

      {/* Loading Card */}
      <div className="relative bg-white rounded-2xl shadow-2xl p-8 max-w-md mx-4">
        <div className="flex flex-col items-center gap-4">
          {/* Icon */}
          <div className="text-7xl animate-bounce">
            {config.icon}
          </div>

          {/* Spinner */}
          {stage !== 'complete' && (
            <div className="w-16 h-16">
              <div
                className={`animate-spin rounded-full h-16 w-16 border-4 border-gray-200 ${
                  config.color === 'purple' ? 'border-t-purple-600' : 'border-t-blue-600'
                }`}
              />
            </div>
          )}

          {/* Text */}
          <div className="text-center">
            <p className="text-xl font-semibold text-gray-900 mb-1">
              {config.text}
            </p>
            <p className="text-sm text-gray-500">
              {config.subtext}
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
