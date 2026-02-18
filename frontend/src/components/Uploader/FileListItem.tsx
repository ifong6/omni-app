import type { UploadedFile, ConversionType, UploaderMode } from './types'
import { FILE_ICONS, FILE_LABELS, CONVERSION_OPTIONS, formatFileSize } from './types'

interface FileListItemProps {
  file: UploadedFile
  mode: UploaderMode
  converting: string | null
  creatingTemplateFor: string | null
  openDropdown: string | null
  onCreateTemplate: (fileId: string) => void
  onUseTemplate: (fileId: string) => void
  onConvert: (fileId: string, type: ConversionType) => void
  onViewHTML: (fileId: string, type: ConversionType) => void
  onToggleDropdown: (fileId: string) => void
  onRemove: (fileId: string) => void
  dropdownRef: (el: HTMLDivElement | null) => void
}

export default function FileListItem({
  file,
  mode,
  converting,
  creatingTemplateFor,
  openDropdown,
  onCreateTemplate,
  onUseTemplate,
  onConvert,
  onViewHTML,
  onToggleDropdown,
  onRemove,
  dropdownRef,
}: FileListItemProps) {
  const isCreating = creatingTemplateFor === file.id
  const isConverting = converting === file.id
  const isDropdownOpen = openDropdown === file.id
  const isTemplateMode = mode === 'create-template'

  return (
    <li
      className={`flex items-center bg-gray-50 rounded-xl ${isTemplateMode ? 'gap-4 md:gap-6 p-4 md:p-5' : 'gap-3 sm:gap-4 p-3'}`}
    >
      <div className={`${isTemplateMode ? 'text-3xl md:text-4xl' : 'text-2xl sm:text-3xl'}`}>
        {FILE_ICONS[file.type]}
      </div>

      <div className="flex-1 min-w-0">
        <p className={`font-medium text-gray-900 truncate ${isTemplateMode ? 'text-base md:text-lg mb-1' : 'text-sm sm:text-base'}`}>
          {file.file.name}
        </p>
        <p className={`text-gray-500 ${isTemplateMode ? 'text-sm md:text-base' : 'text-sm'}`}>
          {FILE_LABELS[file.type]} &bull; {formatFileSize(file.file.size)}
        </p>
      </div>

      <div className={`flex items-center ${isTemplateMode ? 'gap-3' : 'gap-2'}`}>
        {mode === 'create-template' ? (
          <button
            onClick={() => onCreateTemplate(file.id)}
            disabled={isCreating}
            className={`relative overflow-hidden bg-purple-600 hover:bg-purple-700 disabled:bg-purple-400 text-white font-medium rounded-lg transition-colors ${isTemplateMode ? 'px-6 py-2.5 text-base whitespace-nowrap' : 'px-4 py-2 text-sm'}`}
          >
            {isCreating ? (
              <>
                <span className="relative z-10 flex items-center gap-2.5">
                  <svg className="w-4 h-4 animate-spin" style={{ animationDuration: '1.2s' }} xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-20" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3"></circle>
                    <path className="opacity-60" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                  Processing...
                </span>
                <div
                  className="absolute bottom-0 left-0 right-0 h-[2px] bg-gradient-to-r from-transparent via-white/40 to-transparent animate-shimmer"
                  style={{
                    backgroundSize: '200% 100%',
                    animation: 'shimmer 2s ease-in-out infinite'
                  }}
                ></div>
              </>
            ) : (
              <span>Create Template</span>
            )}
          </button>
        ) : mode === 'use-template' ? (
          <button
            onClick={() => onUseTemplate(file.id)}
            disabled={isConverting}
            className="px-4 py-2 bg-purple-600 hover:bg-purple-700 disabled:bg-purple-400 text-white text-sm font-medium rounded-lg transition-colors"
          >
            {isConverting ? 'Processing...' : 'Use Template'}
          </button>
        ) : (
          <>
            {file.conversions?.quotation && (
              <button
                onClick={() => onViewHTML(file.id, 'quotation')}
                className="px-3 py-1.5 bg-green-600 hover:bg-green-700 text-white text-sm font-medium rounded-lg transition-colors flex items-center gap-1.5"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
                </svg>
                <span>View HTML</span>
              </button>
            )}
            <div className="relative" ref={dropdownRef}>
              <button
                onClick={() => onToggleDropdown(file.id)}
                disabled={isConverting}
                className="px-3 py-1.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 disabled:cursor-not-allowed text-white text-sm font-medium rounded-lg transition-colors flex items-center gap-1.5"
              >
                {isConverting ? (
                  <>
                    <svg className="animate-spin h-4 w-4" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                    </svg>
                    <span>Converting...</span>
                  </>
                ) : (
                  <>
                    <span>{file.conversions?.quotation ? 'Re-convert' : 'Convert'}</span>
                    <svg
                      className={`w-4 h-4 transition-transform ${isDropdownOpen ? 'rotate-180' : ''}`}
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                    </svg>
                  </>
                )}
              </button>
              {isDropdownOpen && (
                <div className="absolute right-0 mt-2 w-48 bg-white rounded-lg shadow-lg border border-gray-200 py-1 z-10">
                  {CONVERSION_OPTIONS.map((option) => {
                    const hasConversion = file.conversions?.[option.value]
                    return (
                      <button
                        key={option.value}
                        onClick={() => onConvert(file.id, option.value)}
                        className="w-full text-left px-4 py-2 text-sm text-gray-700 hover:bg-blue-50 hover:text-blue-700 transition-colors flex items-center gap-2 justify-between"
                      >
                        <div className="flex items-center gap-2">
                          <span className="text-base">{option.icon}</span>
                          <span>{option.label}</span>
                        </div>
                        {hasConversion && (
                          <span className="text-xs text-green-600 font-medium">✓</span>
                        )}
                      </button>
                    )
                  })}
                </div>
              )}
            </div>
          </>
        )}

        <button
          onClick={() => onRemove(file.id)}
          className={`text-gray-400 hover:text-red-500 transition-colors ${isTemplateMode ? 'p-2.5' : 'p-2'}`}
        >
          <svg className={`${isTemplateMode ? 'w-6 h-6' : 'w-5 h-5'}`} viewBox="0 0 24 24" fill="none">
            <path d="M18 6L6 18M6 6L18 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
          </svg>
        </button>
      </div>
    </li>
  )
}
