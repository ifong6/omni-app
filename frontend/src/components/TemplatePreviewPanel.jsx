import { useCallback, useRef, useState } from 'react'
import { HiX, HiPencil, HiPrinter, HiEye } from 'react-icons/hi'
import { useActiveTemplateStore } from '../state/activeTemplateStore'
import JsxPreview from './JsxPreview'

export default function TemplatePreviewPanel() {
  const {
    template,
    jsxCode,
    panelWidth,
    setPanelWidth,
    closePanel,
  } = useActiveTemplateStore()

  const [isEditing, setIsEditing] = useState(false)
  const [isDragging, setIsDragging] = useState(false)
  const previewRef = useRef(null)
  const dragging = useRef(false)

  const onMouseDown = useCallback(
    (e) => {
      e.preventDefault()
      dragging.current = true
      setIsDragging(true)

      const startX = e.clientX
      const startW = panelWidth

      const onMove = (ev) => {
        if (!dragging.current) return
        const delta = startX - ev.clientX
        setPanelWidth(startW + delta)
      }

      const onUp = () => {
        dragging.current = false
        setIsDragging(false)
        document.removeEventListener('mousemove', onMove)
        document.removeEventListener('mouseup', onUp)
      }

      document.addEventListener('mousemove', onMove)
      document.addEventListener('mouseup', onUp)
    },
    [panelWidth, setPanelWidth]
  )

  const handlePrint = () => {
    previewRef.current?.print()
  }

  return (
    <div className="flex flex-col h-full bg-white">
      {/* Drag handle (left edge) */}
      <div
        className="absolute left-0 top-0 bottom-0 w-1.5 cursor-col-resize hover:bg-[#8B5CF6]/20 active:bg-[#8B5CF6]/30 transition-colors z-10"
        onMouseDown={onMouseDown}
      />

      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-gray-100 shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-2 h-2 rounded-full bg-[#8B5CF6] shrink-0" />
          <h3 className="text-sm font-semibold text-gray-900 truncate">
            {template?.name || 'Template Preview'}
          </h3>
        </div>
        <button
          type="button"
          onClick={closePanel}
          className="p-1 rounded-md text-gray-400 hover:text-gray-600 hover:bg-gray-100 transition-colors"
        >
          <HiX className="text-lg" />
        </button>
      </div>

      {/* Toolbar */}
      <div className="flex items-center gap-1 px-3 py-2 border-b border-gray-50 shrink-0">
        {template && (
          <span className="px-2 py-0.5 text-xs font-medium rounded-md bg-[#8B5CF6]/10 text-[#8B5CF6] capitalize mr-auto">
            {template.doc_type}
          </span>
        )}
        <button
          type="button"
          onClick={() => setIsEditing(!isEditing)}
          className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
            isEditing
              ? 'bg-[#8B5CF6] text-white'
              : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
          }`}
        >
          {isEditing ? <HiEye className="text-sm" /> : <HiPencil className="text-sm" />}
          {isEditing ? 'Preview' : 'Edit'}
        </button>
        <button
          type="button"
          onClick={handlePrint}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 transition-colors"
        >
          <HiPrinter className="text-sm" />
          Print
        </button>
      </div>

      {/* Preview content — scrollable */}
      <div className={`flex-1 overflow-y-auto ${isDragging ? 'pointer-events-none' : ''}`}>
        {jsxCode ? (
          <JsxPreview ref={previewRef} jsxCode={jsxCode} interactive={isEditing} />
        ) : (
          <div className="flex flex-col items-center justify-center h-full text-center px-6">
            <div className="w-16 h-16 rounded-2xl bg-gray-100 flex items-center justify-center mb-4">
              <svg className="w-8 h-8 text-gray-300" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m2.25 0H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" />
              </svg>
            </div>
            <p className="text-sm text-gray-500 mb-1">No preview available</p>
            <p className="text-xs text-gray-400">Select a template from the Library to see a preview</p>
          </div>
        )}
      </div>
    </div>
  )
}
