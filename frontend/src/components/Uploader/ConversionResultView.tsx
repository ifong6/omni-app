import { useState } from 'react'
import DocumentFullViewModal from '../DocumentFullViewModal/DocumentFullViewModal'
import type { ConversionResultData } from './types'

interface ConversionResultViewProps {
  result: ConversionResultData
  onBack: () => void
  onDownloadPDF: () => void
  onDownloadHTML: () => void
}

export default function ConversionResultView({
  result,
  onBack,
  onDownloadPDF,
  onDownloadHTML,
}: ConversionResultViewProps) {
  const [fullViewOpen, setFullViewOpen] = useState(false)

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      <header className="bg-white border-b border-gray-200 px-4 sm:px-6 py-4 shadow-sm">
        <div className="max-w-7xl mx-auto flex items-center gap-4">
          <button
            onClick={onBack}
            className="flex items-center gap-2 px-4 py-2 text-gray-700 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
            </svg>
            <span className="font-medium">Back</span>
          </button>
          <div className="flex-1">
            <h1 className="text-xl font-semibold text-gray-900">Document Preview</h1>
            <p className="text-sm text-gray-500">{result.fileName}</p>
          </div>
          <div className="flex items-center gap-2">
            {result.fileId && (
              <button
                onClick={onDownloadPDF}
                className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-lg transition-colors"
              >
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                <span>Download PDF</span>
              </button>
            )}
            {result.html && (
              <button
                onClick={onDownloadHTML}
                className="flex items-center gap-2 px-4 py-2 bg-gray-600 hover:bg-gray-700 text-white font-medium rounded-lg transition-colors"
              >
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                <span>Download HTML</span>
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="flex-1 overflow-auto p-4 sm:p-6">
        <div className="max-w-7xl mx-auto">
          <div className="bg-gradient-to-br from-white to-gray-50 rounded-xl shadow-md border border-gray-200 p-6 mb-6">
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-xl font-bold text-gray-900 flex items-center gap-2">
                <svg className="w-6 h-6 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                Document Summary
              </h2>
              <div className="px-3 py-1 bg-blue-100 text-blue-800 rounded-full text-sm font-semibold">
                {result.data.quotation_number || result.data.template_name || 'Document'}
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
              {result.data.company_name && (
                <div className="bg-white rounded-lg p-4 border border-gray-200 shadow-sm">
                  <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Company</p>
                  <p className="text-base font-bold text-gray-900 leading-tight">{result.data.company_name}</p>
                </div>
              )}
              {result.data.client_name && (
                <div className="bg-white rounded-lg p-4 border border-gray-200 shadow-sm">
                  <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Client</p>
                  <p className="text-base font-bold text-gray-900 leading-tight">{result.data.client_name}</p>
                </div>
              )}
              {result.data.quotation_date && (
                <div className="bg-white rounded-lg p-4 border border-gray-200 shadow-sm">
                  <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Date</p>
                  <p className="text-base font-semibold text-gray-900">{result.data.quotation_date}</p>
                </div>
              )}
              {result.data.total_mop && (
                <div className="bg-gradient-to-br from-blue-50 to-blue-100 rounded-lg p-4 border-2 border-blue-200 shadow-sm">
                  <p className="text-xs font-semibold text-blue-700 uppercase tracking-wide mb-2">Total Amount</p>
                  <p className="text-2xl font-bold text-blue-900">{result.data.currency || 'MOP'} {result.data.total_mop.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</p>
                </div>
              )}
            </div>
          </div>

          {result.html ? (
            <div className="bg-white rounded-lg shadow-lg border border-gray-300 overflow-hidden">
              <div className="bg-gradient-to-r from-blue-600 to-blue-700 px-6 py-4 border-b border-blue-800">
                <div className="flex items-center justify-between">
                  <h2 className="text-xl font-bold text-white">Document Preview</h2>
                  <div className="flex items-center gap-3">
                    <button
                      onClick={() => setFullViewOpen(true)}
                      className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-blue-100 bg-white/15 hover:bg-white/25 rounded-lg transition-colors"
                    >
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 8V4m0 0h4M4 4l5 5m11-1V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5m11 5l-5-5m5 5v-4m0 4h-4" />
                      </svg>
                      Full View
                    </button>
                    <div className="flex items-center gap-2 text-blue-100">
                      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                      </svg>
                      <span className="text-sm font-medium">Official Document</span>
                    </div>
                  </div>
                </div>
              </div>
              <div className="bg-gray-50 p-6 sm:p-8">
                <div className="bg-white shadow-xl rounded-lg border-2 border-gray-200 overflow-hidden max-w-5xl mx-auto">
                  <div className="p-8 sm:p-12 bg-white">
                    <iframe
                      srcDoc={result.html}
                      className="w-full border-0"
                      style={{ minHeight: '900px', height: 'auto', display: 'block' }}
                      title="Document Preview"
                      sandbox="allow-same-origin allow-scripts"
                    />
                  </div>
                </div>
              </div>
            </div>
          ) : (
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-12 text-center">
              <p className="text-gray-500">No HTML preview available for this document.</p>
            </div>
          )}
        </div>
      </main>

      {result.html && (
        <DocumentFullViewModal
          html={result.html}
          title={result.fileName}
          isOpen={fullViewOpen}
          onClose={() => setFullViewOpen(false)}
        />
      )}
    </div>
  )
}
