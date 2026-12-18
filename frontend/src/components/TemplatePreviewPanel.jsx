import { useCallback, useEffect, useRef, useState } from 'react'
import { HiX, HiPencil, HiPrinter, HiEye } from 'react-icons/hi'
import { useActiveTemplateStore } from '../state/activeTemplateStore'
import JsxPreview from './JsxPreview'
import { FLASK_API_BASE_URL } from '../utils/flaskApiBase'

export default function TemplatePreviewPanel() {
  const {
    template,
    jsxCode,
    layoutHtml,
    panelWidth,
    setPanelWidth,
    closePanel,
    layoutAdjustments,
    setLayoutAdjustment,
    resetLayoutAdjustments,
    chatDocuments,
    activeChatDocId,
    activeSource,
    setActiveSource,
    setActiveChatDoc,
    removeChatDocument,
    updateChatDocumentData,
  } = useActiveTemplateStore()

  // Determine which JSX to render based on active source
  const activeChatDoc = chatDocuments.find((d) => d.id === activeChatDocId)
  const activeJsxCode = activeSource === 'chat' ? activeChatDoc?.jsxCode : jsxCode
  const activeLayoutHtml = activeSource === 'chat' ? null : layoutHtml
  
  const activeDocType = activeSource === 'chat' ? activeChatDoc?.docType : template?.doc_type
  const activeTitle = activeSource === 'chat'
    ? activeChatDoc?.name || 'Document Preview'
    : template?.name || 'Template Preview'
  const showLibraryTab = template !== null
  const showChatTabs = chatDocuments.length > 0

  const [isEditing, setIsEditing] = useState(false)
  const [isAdjusting, setIsAdjusting] = useState(false)
  const [isDragging, setIsDragging] = useState(false)
  // In-session signature/logo/edits for the library template (chat docs persist
  // to the store instead). Reset when the active library template changes.
  const [librarySignedData, setLibrarySignedData] = useState(null)
  const previewRef = useRef(null)
  const dragging = useRef(false)

  useEffect(() => {
    setLibrarySignedData(null)
  }, [template?.id])

  const adjustCount = Object.keys(layoutAdjustments).length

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

  // Pull the current props (incl. drawn signature_map / logo_map / edited fields)
  // out of the live edit iframe and persist them, so leaving edit mode — which
  // reloads the iframe — doesn't discard them. Must run BEFORE flipping edit off.
  const captureSignedProps = useCallback(async () => {
    const props = await previewRef.current?.getProps?.()
    if (!props) return
    const patch = { ...props }
    delete patch.interactive
    if (activeSource === 'chat' && activeChatDocId) {
      updateChatDocumentData(activeChatDocId, patch)
    } else {
      setLibrarySignedData((prev) => ({ ...(prev || {}), ...patch }))
    }
  }, [activeSource, activeChatDocId, updateChatDocumentData])

  const handleToggleEdit = async () => {
    if (isAdjusting) setIsAdjusting(false)
    if (isEditing) await captureSignedProps()
    setIsEditing(!isEditing)
  }

  const handleToggleAdjust = async () => {
    if (isAdjusting && adjustCount > 0 && template) {
      // Exiting adjust mode → persist adjustments to backend
      try {
        const docType = template.doc_type || 'others'
        await fetch(
          `${FLASK_API_BASE_URL}/api/templates/${encodeURIComponent(template.id)}/layout-adjustments?doc_type=${encodeURIComponent(docType)}`,
          {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ adjustments: layoutAdjustments }),
          }
        )
      } catch (err) {
        console.error('Failed to save layout adjustments:', err)
      }
    }
    if (isEditing) {
      await captureSignedProps()
      setIsEditing(false)
    }
    setIsAdjusting(!isAdjusting)
  }

  const handleLayoutAdjust = useCallback((id, dx, dy) => {
    setLayoutAdjustment(id, dx, dy)
  }, [setLayoutAdjustment])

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
            {activeTitle}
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

      {/* Tab Bar — visible when multiple sources exist */}
      {((showLibraryTab && showChatTabs) || chatDocuments.length > 1) && (
        <div className="flex items-center gap-0.5 px-3 py-1 border-b border-gray-100 shrink-0 overflow-x-auto">
          {showLibraryTab && (
            <button
              type="button"
              onClick={() => setActiveSource('library')}
              className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap ${
                activeSource === 'library'
                  ? 'bg-[#8B5CF6]/10 text-[#8B5CF6] border-b-2 border-[#8B5CF6]'
                  : 'text-gray-500 hover:text-gray-700 hover:bg-gray-50'
              }`}
            >
              Library
            </button>
          )}
          {chatDocuments.map((doc) => (
            <div key={doc.id} className="flex items-center">
              <button
                type="button"
                onClick={() => setActiveChatDoc(doc.id)}
                className={`flex items-center gap-1.5 pl-3 pr-1.5 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap max-w-[160px] ${
                  activeSource === 'chat' && activeChatDocId === doc.id
                    ? 'bg-[#8B5CF6]/10 text-[#8B5CF6] border-b-2 border-[#8B5CF6]'
                    : 'text-gray-500 hover:text-gray-700 hover:bg-gray-50'
                }`}
                title={doc.name}
              >
                <span className="truncate">{doc.name}</span>
              </button>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  removeChatDocument(doc.id)
                }}
                className="p-0.5 ml-0.5 rounded text-gray-400 hover:text-gray-600 hover:bg-gray-100 transition-colors"
                title="Close document"
              >
                <HiX className="text-xs" />
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Toolbar */}
      <div className="flex items-center gap-1 px-3 py-2 border-b border-gray-50 shrink-0">
        {activeDocType && (
          <span className="px-2 py-0.5 text-xs font-medium rounded-md bg-[#8B5CF6]/10 text-[#8B5CF6] capitalize mr-auto">
            {activeDocType}
          </span>
        )}

        {activeSource === 'library' && (
          <>
            {/* Adjustment count badge + reset */}
            {adjustCount > 0 && (
              <div className="flex items-center gap-1 mr-1">
                <span className="px-2 py-0.5 text-xs font-medium rounded-md bg-amber-50 text-amber-700 border border-amber-200">
                  {adjustCount} adjusted
                </span>
                <button
                  type="button"
                  onClick={resetLayoutAdjustments}
                  className="px-2 py-0.5 text-xs font-medium rounded-md text-gray-500 hover:text-red-600 hover:bg-red-50 transition-colors"
                  title="Reset all layout adjustments"
                >
                  Reset
                </button>
              </div>
            )}

            {/* Adjust toggle */}
            <button
              type="button"
              onClick={handleToggleAdjust}
              className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
                isAdjusting
                  ? 'bg-blue-500 text-white'
                  : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
              }`}
              title="Drag signature elements to adjust position"
            >
              <svg className="w-3.5 h-3.5" viewBox="0 0 16 16" fill="currentColor">
                <path d="M7.646.146a.5.5 0 0 1 .708 0l2 2a.5.5 0 0 1-.708.708L8.5 1.707V5.5a.5.5 0 0 1-1 0V1.707L6.354 2.854a.5.5 0 1 1-.708-.708l2-2zM8 10a.5.5 0 0 1 .5.5v3.793l1.146-1.147a.5.5 0 0 1 .708.708l-2 2a.5.5 0 0 1-.708 0l-2-2a.5.5 0 0 1 .708-.708L7.5 14.293V10.5A.5.5 0 0 1 8 10zM.146 8.354a.5.5 0 0 1 0-.708l2-2a.5.5 0 1 1 .708.708L1.707 7.5H5.5a.5.5 0 0 1 0 1H1.707l1.147 1.146a.5.5 0 0 1-.708.708l-2-2zM10 8a.5.5 0 0 1 .5-.5h3.793l-1.147-1.146a.5.5 0 0 1 .708-.708l2 2a.5.5 0 0 1 0 .708l-2 2a.5.5 0 0 1-.708-.708L14.293 8.5H10.5A.5.5 0 0 1 10 8z"/>
              </svg>
              {isAdjusting ? 'Done' : 'Adjust'}
            </button>
          </>
        )}

        {/* Edit/Preview toggle */}
        <button
          type="button"
          onClick={handleToggleEdit}
          className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
            isEditing
              ? 'bg-[#8B5CF6] text-white'
              : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
          }`}
        >
          {isEditing ? <HiEye className="text-sm" /> : <HiPencil className="text-sm" />}
          {isEditing ? 'Preview' : 'Edit'}
        </button>

        {/* Print */}
        <button
          type="button"
          onClick={handlePrint}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 transition-colors"
        >
          <HiPrinter className="text-sm" />
          Print
        </button>
      </div>

      {/* Preview content — fit to available height */}
      <div className={`flex-1 min-h-0 ${isDragging ? 'pointer-events-none' : ''}`}>
        {activeJsxCode ? (
          <JsxPreview
            ref={previewRef}
            jsxCode={activeJsxCode}
            schemaDefaults={activeSource === 'chat' ? activeChatDoc?.data || null : librarySignedData}
            interactive={isEditing}
            fitToHeight
            layoutMode={activeSource === 'library' && isAdjusting}
            layoutAdjustments={activeSource === 'library' ? layoutAdjustments : {}}
            onLayoutAdjust={activeSource === 'library' ? handleLayoutAdjust : undefined}
            onLayoutReset={activeSource === 'library' ? resetLayoutAdjustments : undefined}
          />
        ) : activeLayoutHtml ? (
          <div className="w-full h-full p-6 bg-gray-50 overflow-auto">
            <div className="bg-white shadow-xl rounded-lg border-2 border-gray-200 overflow-hidden max-w-4xl mx-auto">
              <div className="p-6 sm:p-8 md:p-12 bg-white">
                <iframe
                  srcDoc={activeLayoutHtml}
                  className="w-full border-0"
                  style={{ minHeight: '800px', height: 'auto', display: 'block' }}
                  title="Template Preview"
                  sandbox="allow-same-origin allow-scripts allow-modals"
                />
              </div>
            </div>
          </div>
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
