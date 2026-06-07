import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { HiArrowLeft, HiAdjustments, HiPencil, HiEye } from 'react-icons/hi'
import { useActiveTemplateStore } from '../state/activeTemplateStore'
import JsxPreview from '../components/JsxPreview'
import { FLASK_API_BASE_URL } from '../utils/flaskApiBase'

/** Extract default values from a props schema for JsxPreview rendering. */
function extractDefaults(schema) {
  const props = schema?.properties || schema
  if (!props || typeof props !== 'object') return null
  const defaults = {}
  for (const [key, def] of Object.entries(props)) {
    if (def && def['x-static']) continue
    if (def && def['x-ui-state']) continue
    if (def && def.default !== undefined) defaults[key] = def.default
  }
  return Object.keys(defaults).length > 0 ? defaults : null
}

export default function TemplatePreview() {
  const [searchParams] = useSearchParams()
  const templateId = searchParams.get('template_id')
  const jobId = searchParams.get('job_id')
  const docType = searchParams.get('doc_type') || 'others'

  // template_id means saved template (supports layout adjust); job_id means pipeline output
  const isSavedTemplate = !!templateId
  const sourceId = templateId || jobId

  const {
    jsxCode,
    layoutHtml,
    layoutAdjustments,
    setTemplate,
    setJsxCode,
    setLayoutHtml,
    setLayoutAdjustment,
    resetLayoutAdjustments,
  } = useActiveTemplateStore()

  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState('')
  const [schema, setSchema] = useState(null)
  const [isEditing, setIsEditing] = useState(false)
  const [isAdjusting, setIsAdjusting] = useState(false)
  const previewRef = useRef(null)

  const adjustCount = Object.keys(layoutAdjustments).length

  useEffect(() => {
    if (!sourceId) {
      setIsLoading(false)
      return
    }

    let cancelled = false

    async function load() {
      setIsLoading(true)
      setError('')
      try {
        const url = isSavedTemplate
          ? `${FLASK_API_BASE_URL}/api/templates/${encodeURIComponent(templateId)}/preview?doc_type=${encodeURIComponent(docType)}`
          : `${FLASK_API_BASE_URL}/api/templates/jobs/${encodeURIComponent(jobId)}/result`

        const res = await fetch(url)
        if (!res.ok) {
          const data = await res.json().catch(() => ({}))
          throw new Error(data.error || `Failed to load preview (${res.status})`)
        }
        const data = await res.json()
        if (cancelled) return

        if (isSavedTemplate) {
          setTemplate({ id: templateId, name: templateId, doc_type: docType })
        }
        setJsxCode(data.jsx)
        setLayoutHtml(data.layout_html || null)
        setSchema(data.schema || null)
        resetLayoutAdjustments()
        if (isSavedTemplate) {
          for (const [id, delta] of Object.entries(data.layout_adjustments || {})) {
            setLayoutAdjustment(id, delta.dx, delta.dy)
          }
        }
      } catch (err) {
        if (!cancelled) setError(err.message)
      } finally {
        if (!cancelled) setIsLoading(false)
      }
    }

    load()
    return () => { cancelled = true }
  }, [templateId, jobId, docType]) // eslint-disable-line react-hooks/exhaustive-deps

  const handleToggleAdjust = useCallback(async () => {
    const wasAdjusting = isAdjusting
    setIsAdjusting(!isAdjusting)
    if (!wasAdjusting) setIsEditing(false) // exit edit mode when entering adjust
    // Directly toggle layout mode in the iframe
    if (wasAdjusting) {
      previewRef.current?.disableLayout()
    } else {
      previewRef.current?.enableLayout()
    }
    // When exiting adjust mode, persist adjustments
    if (wasAdjusting && adjustCount > 0 && templateId) {
      try {
        await fetch(
          `${FLASK_API_BASE_URL}/api/templates/${encodeURIComponent(templateId)}/layout-adjustments?doc_type=${encodeURIComponent(docType)}`,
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
  }, [isAdjusting, adjustCount, templateId, docType, layoutAdjustments])

  const handleLayoutAdjust = useCallback((id, dx, dy) => {
    setLayoutAdjustment(id, dx, dy)
  }, [setLayoutAdjustment])

  const schemaDefaults = schema ? extractDefaults(schema) : null
  const label = isSavedTemplate ? templateId : 'Pipeline Result'

  if (!sourceId) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh] text-center px-6">
        <p className="text-sm text-gray-500 mb-1">No template or job specified</p>
        <Link to="/library" className="text-sm text-[#8B5CF6] hover:underline mt-2">
          Go to Library
        </Link>
      </div>
    )
  }

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="text-center">
          <div className="inline-block animate-spin rounded-full h-10 w-10 border-b-2 border-purple-600 mb-3" />
          <p className="text-gray-500 text-sm">Loading preview...</p>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="bg-white rounded-xl p-6 shadow-sm max-w-md text-center">
          <p className="text-red-600 font-medium mb-2">Failed to load</p>
          <p className="text-sm text-gray-500">{error}</p>
          <Link to="/library" className="text-sm text-[#8B5CF6] hover:underline mt-3 inline-block">
            Back to Library
          </Link>
        </div>
      </div>
    )
  }

  return (
    <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
      {/* Preview area — centered card like old DevPipelinePreview */}
      <div className="flex-1 flex justify-center min-h-0 p-4">
        <div className="flex flex-col min-h-0" style={{ width: 850, flexShrink: 0 }}>
          {/* Card header strip */}
          <div className="flex-shrink-0 px-4 py-2 bg-white border border-gray-200 rounded-t-xl flex items-center gap-2">
            <Link
              to="/library"
              className="flex items-center gap-1 px-2 py-1 text-xs font-medium rounded-md bg-gray-100 text-gray-600 hover:bg-gray-200 transition-colors"
            >
              <HiArrowLeft className="text-xs" />
              Library
            </Link>

            <div className="w-2 h-2 rounded-full bg-[#8B5CF6] shrink-0" />
            <span className="text-xs font-medium text-gray-600 truncate">
              {label}
            </span>
            <span className="px-2 py-0.5 text-xs font-medium rounded-md bg-[#8B5CF6]/10 text-[#8B5CF6] capitalize">
              {docType}
            </span>

            {!isSavedTemplate && jobId && (
              <span className="px-2 py-0.5 text-xs font-mono rounded-md bg-gray-100 text-gray-500 truncate max-w-[140px]">
                {jobId}
              </span>
            )}

            <div className="flex-1" />

            {isSavedTemplate && (
              <>
                {/* Edit/Preview toggle */}
                <button
                  type="button"
                  onClick={() => { setIsEditing(!isEditing); if (!isEditing) setIsAdjusting(false); }}
                  className={`flex items-center gap-1 px-2 py-1 text-xs font-medium rounded-md transition-colors ${
                    isEditing
                      ? 'bg-[#8B5CF6] text-white hover:bg-[#7C3AED]'
                      : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                  }`}
                >
                  {isEditing ? <HiEye className="text-xs" /> : <HiPencil className="text-xs" />}
                  {isEditing ? 'Preview' : 'Edit'}
                </button>


                <button
                  type="button"
                  onClick={handleToggleAdjust}
                  className={`flex items-center gap-1 px-2 py-1 text-xs font-medium rounded-md transition-colors ${
                    isAdjusting
                      ? 'bg-blue-500 text-white'
                      : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                  }`}
                >
                  <HiAdjustments className="text-xs" />
                  {isAdjusting ? 'Done' : 'Adjust'}
                  {adjustCount > 0 && !isAdjusting && (
                    <span className="ml-0.5 px-1.5 py-0.5 text-[10px] leading-none rounded-full bg-amber-100 text-amber-700">
                      {adjustCount}
                    </span>
                  )}
                </button>

                {adjustCount > 0 && (
                  <button
                    type="button"
                    onClick={resetLayoutAdjustments}
                    className="px-2 py-1 text-[11px] font-medium text-amber-700 hover:text-amber-900 hover:underline transition-colors"
                  >
                    Reset
                  </button>
                )}
              </>
            )}

          </div>

          {/* Card body — preview */}
          <div className="flex-1 bg-white border border-t-0 border-gray-200 rounded-b-xl overflow-hidden">
            {jsxCode ? (
              <JsxPreview
                ref={previewRef}
                jsxCode={jsxCode}
                fitToHeight
                schemaDefaults={schemaDefaults}
                interactive={isEditing}
                layoutMode={isSavedTemplate && isAdjusting}
                layoutAdjustments={isSavedTemplate ? layoutAdjustments : undefined}
                onLayoutAdjust={isSavedTemplate ? handleLayoutAdjust : undefined}
                onLayoutReset={isSavedTemplate ? resetLayoutAdjustments : undefined}
              />
            ) : layoutHtml ? (
              <div className="w-full h-full p-6 sm:p-8 overflow-auto bg-gray-50">
                <div className="bg-white shadow-xl rounded-lg border-2 border-gray-200 overflow-hidden max-w-4xl mx-auto">
                  <div className="p-6 sm:p-8 md:p-12 bg-white">
                  <iframe
                    srcDoc={layoutHtml}
                    className="w-full border-0"
                    style={{ minHeight: '800px', height: 'auto', display: 'block' }}
                    title="Template Preview"
                    sandbox="allow-same-origin allow-scripts"
                  />
                  </div>
                </div>
              </div>
            ) : (
              <div className="flex items-center justify-center h-full text-gray-400 text-sm">
                No preview available
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
