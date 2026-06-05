import { useMemo, useState, useEffect, useRef, useCallback } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import {
  HiBookOpen,
  HiClipboardList,
  HiCurrencyDollar,
  HiDocumentText,
  HiReceiptRefund,
  HiX,
} from 'react-icons/hi'
import Uploader from '../components/Uploader/Uploader'
import TemplatePipelineOverlay from '../components/TemplatePipelineOverlay'
import JsxPreview from '../components/JsxPreview'
import NumberingConfirmationModal from '../components/NumberingConfirmationModal'
import { useAuth } from '../auth/AuthContext'
import { useActiveTemplateStore } from '../state/activeTemplateStore'
import { FLASK_API_BASE_URL } from '../utils/flaskApiBase'

const colorStyles = {
  blue: { icon: 'text-[#7B52AE]', underline: 'bg-[#7B52AE]' },
  purple: { icon: 'text-[#143109]', underline: 'bg-[#143109]' },
  teal: { icon: 'text-[#653496]', underline: 'bg-[#653496]' },
  green: { icon: 'text-green-500', underline: 'bg-green-500' },
  orange: { icon: 'text-[#C5D82E]', underline: 'bg-[#C5D82E]' },
  gray: { icon: 'text-gray-400', underline: 'bg-gray-400' },
}

const TabButton = ({ tab, isActive, onClick, size = 'md' }) => {
  const styles = colorStyles[tab.color] ?? colorStyles.gray
  const padding = size === 'sm' ? 'px-5 py-3' : 'px-6 py-4'
  const textSize = size === 'sm' ? 'text-sm' : 'text-sm'
  const iconSize = size === 'sm' ? 'text-base' : 'text-lg'

  return (
    <button
      type="button"
      onClick={onClick}
      className={`flex items-center gap-2 ${padding} ${textSize} font-medium transition-all duration-300 ease-apple relative whitespace-nowrap ${
        isActive ? 'text-gray-900' : 'text-gray-400 hover:text-gray-600'
      }`}
    >
      <tab.icon className={`${iconSize} ${isActive ? styles.icon : ''}`} />
      {tab.label}
      {isActive && (
        <span className={`absolute bottom-0 left-0 right-0 h-0.5 ${styles.underline} rounded-full`} />
      )}
    </button>
  )
}

const Library = () => {
  const { user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [activeTab, setActiveTab] = useState('templates')
  const [activeTemplate, setActiveTemplate] = useState('quotation')
  const [activeOmniTemplate, setActiveOmniTemplate] = useState('quotation')
  const [removeConfirm, setRemoveConfirm] = useState({ open: false, templateId: null, templateName: '' })
  const [previewModal, setPreviewModal] = useState({ open: false, templateName: '', isOmni: false, isSelected: false, templateId: null, category: '' })
  const [previewTemplateData, setPreviewTemplateData] = useState(null)
  const [isLoadingPreview, setIsLoadingPreview] = useState(false)
  const [isUploaderOpen, setIsUploaderOpen] = useState(false)
  const [pipelineRunning, setPipelineRunning] = useState(null) // null = off, string = jobId
  const [confirmationData, setConfirmationData] = useState(null)
  const [showConfirmation, setShowConfirmation] = useState(false)
  const [isLoadingDetection, setIsLoadingDetection] = useState(false)
  const [detectionError, setDetectionError] = useState('')
  const [pipelineDocType, setPipelineDocType] = useState(null)
  const lastConfirmedRef = useRef(null)
  const previewAbortRef = useRef(null)
  const isSubmittingRef = useRef(false)

  
  // Only one template can be "in use" at a time (globally, via Zustand store)
  const {
    template: globalActiveTemplate,
    clearTemplate,
  } = useActiveTemplateStore()
  
  // Backend integration state
  const [templates, setTemplates] = useState([])
  const [isLoading, setIsLoading] = useState(true)
  const [schemaStatus, setSchemaStatus] = useState({}) // { [docType]: { hasSchema, fieldCount } }

  const loadTemplates = useCallback(async () => {
    try {
      setIsLoading(true)
      const response = await fetch(
        `${FLASK_API_BASE_URL}/api/templates?doc_type=${encodeURIComponent(activeTemplate)}`
      )
      if (response.ok) {
        const data = await response.json()
        setTemplates(data.templates || [])
      }
      // Fetch schema status for this docType (fire-and-forget, don't block loading)
      if (!schemaStatus[activeTemplate]) {
        fetch(`${FLASK_API_BASE_URL}/api/templates/${encodeURIComponent(activeTemplate)}/fields`)
          .then(res => res.ok ? res.json() : null)
          .then(data => {
            if (data?.fields) {
              const fieldCount = Object.keys(data.fields).length
              setSchemaStatus(prev => ({ ...prev, [activeTemplate]: { hasSchema: true, fieldCount } }))
            } else {
              setSchemaStatus(prev => ({ ...prev, [activeTemplate]: { hasSchema: false, fieldCount: 0 } }))
            }
          })
          .catch(() => {
            setSchemaStatus(prev => ({ ...prev, [activeTemplate]: { hasSchema: false, fieldCount: 0 } }))
          })
      }
    } catch (error) {
      console.error('Failed to load templates:', error)
    } finally {
      setIsLoading(false)
    }
  }, [activeTemplate, schemaStatus])

  useEffect(() => {
    if (activeTab === 'templates') {
      loadTemplates()
    }
  }, [activeTab, activeTemplate, user?.id, loadTemplates])

  // Resume template creation flow when coming from chat.
  useEffect(() => {
    if (location.state?.templateCreateDetection) {
      setConfirmationData(location.state.templateCreateDetection)
      setShowConfirmation(true)
      navigate(location.pathname, { replace: true, state: {} })
      return
    }

    // Legacy path: open uploader directly
    if (location.state?.openCreateTemplate) {
      setIsUploaderOpen(true)
      // Clear the state so refreshing doesn't re-trigger
      navigate(location.pathname, { replace: true, state: {} })
    }
  }, [location.state, navigate, location.pathname])

  const handleCreateTemplate = () => {
    setIsUploaderOpen(true)
  }

  /**
   * Stage 1: Quick detection. Uploads PDF, extracts numbering pattern and
   * suggested template name, then shows a confirmation modal for the user.
   */
  const handlePipelineStart = async (formData) => {
    setIsUploaderOpen(false)
    setIsLoadingDetection(true)
    setDetectionError('')

    // Extract template source index before sending (Uploader marks which file is the template)
    const templateSourceIndex = parseInt(formData.get('template_source_index') || '0', 10) || 0

    try {
      const response = await fetch(
        `${FLASK_API_BASE_URL}/api/upload/detect`,
        { method: 'POST', body: formData },
      )

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}))
        throw new Error(errData.error || `Detection failed (${response.status})`)
      }

      // Unified response: always { batch_id, jobs: [...], errors?: [...] }
      const data = await response.json()

      const docTypes = [...new Set(data.jobs.map(j => j.detected_doc_type))]
      if (docTypes.length === 1) setPipelineDocType(docTypes[0])
      setConfirmationData({ ...data, isBatch: data.jobs.length > 1, templateSourceIndex })
      setShowConfirmation(true)
    } catch (err) {
      console.error('Detection error:', err)
      setDetectionError(err.message || 'Failed to analyze document. Please try again.')
    } finally {
      setIsLoadingDetection(false)
    }
  }

  /**
   * Stage 2: User confirmed the pattern and template name. Kick off the full
   * pipeline (returns immediately with job_id). Polling is handled by the
   * overlay's useTemplateJob hook.
   */
  /**
   * Stage 2 (unified): Confirm and start pipeline(s) via /api/upload/complete.
   * Works for both single-file (1 job) and batch (N jobs).
   */
  const runStage2 = async ({ batchId, jobs }) => {
    if (isSubmittingRef.current) return
    isSubmittingRef.current = true

    try {
      const response = await fetch(
        `${FLASK_API_BASE_URL}/api/upload/complete`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ batch_id: batchId, jobs }),
        },
      )

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}))
        throw new Error(errData.error || `Pipeline failed (${response.status})`)
      }

      const data = await response.json()

      if (jobs.length === 1) {
        // Single file: poll by job_id via the overlay's useTemplateJob hook
        setPipelineRunning(jobs[0].job_id)
      } else {
        // Batch: poll by batch_id
        setPipelineRunning(`batch:${data.batch_id}`)
      }
    } catch (err) {
      setDetectionError(err.message || 'Failed to start pipeline')
      setPipelineRunning(null)
    } finally {
      isSubmittingRef.current = false
      setConfirmationData(null)
    }
  }

  const handleConfirmPattern = async (confirmed) => {
    setShowConfirmation(false)

    const batchId = confirmationData.batch_id
    const sourceIdx = confirmationData.templateSourceIndex ?? 0
    const allJobs = confirmationData.jobs || []

    // Send all jobs to Stage 2; apply user-confirmed name/numbering to the template source
    const jobs = allJobs.map((job, idx) => ({
      job_id: job.job_id,
      template_name: idx === sourceIdx
        ? (confirmed.templateName ?? job.suggested_template_name)
        : job.suggested_template_name,
      numbering: idx === sourceIdx
        ? (confirmed.numbering ?? Object.values(job.detected_numbering || {})[0])
        : Object.values(job.detected_numbering || {})[0],
    }))

    lastConfirmedRef.current = { batchId, jobs }
    await runStage2({ batchId, jobs })
  }

  const handleRetryPipeline = () => {
    if (lastConfirmedRef.current) {
      setDetectionError('')
      runStage2(lastConfirmedRef.current)
    }
  }

  const handleConfirmationCancel = () => {
    setShowConfirmation(false)
    setConfirmationData(null)
  }

  const handlePipelineCancel = () => {
    // Unmounting the overlay causes the hook to abort its poll automatically
    setPipelineRunning(null)
  }

  const handlePipelineClose = () => {
    setPipelineRunning(null)
    if (pipelineDocType && pipelineDocType !== activeTemplate) {
      setActiveTemplate(pipelineDocType)
      // loadTemplates fires via useEffect when activeTemplate changes
    } else {
      loadTemplates()
    }
    setPipelineDocType(null)
  }

  const handleUseTemplate = (templateId) => {
    if (globalActiveTemplate?.id === templateId) {
      // Toggle off
      clearTemplate()
    } else {
      const tpl = templates.find(t => t.id === templateId)
      if (tpl) {
        const docType = tpl.doc_type || activeTemplate
        navigate(`/preview?template_id=${encodeURIComponent(tpl.id)}&doc_type=${encodeURIComponent(docType)}`)
      }
    }
  }

  const handleRemoveTemplate = async (templateId) => {
    try {
      const tpl = templates.find(t => t.id === templateId)
      const docType = tpl?.doc_type || activeTemplate

      // Build URL with user_id if available
      let url = `${FLASK_API_BASE_URL}/api/templates/${encodeURIComponent(templateId)}?doc_type=${encodeURIComponent(docType)}`
      if (user?.id) {
        url += `&user_id=${encodeURIComponent(user.id)}`
      }

      const response = await fetch(url, { method: 'DELETE' })

      if (response.ok) {
        loadTemplates()
        return true
      }
      const error = await response.json().catch(() => ({}))
      console.error('Failed to remove template:', error)
      return false
    } catch (error) {
      console.error('Failed to remove template:', error)
      return false
    }
  }

  const isTemplateSelected = (templateId) => {
    return globalActiveTemplate?.id === templateId
  }

  const handlePreviewClick = async (templateName, isOmni = false, templateId, category) => {
    // Abort any in-flight preview request
    if (previewAbortRef.current) previewAbortRef.current.abort()
    const controller = new AbortController()
    previewAbortRef.current = controller

    const tpl = templates.find(t => t.id === templateId)
    const isSelected = isTemplateSelected(templateId)
    const docType = tpl?.doc_type || activeTemplate

    setPreviewModal({ open: true, templateName, isOmni, isSelected, templateId, category })
    setIsLoadingPreview(true)

    try {
      if (!isOmni) {
        const url = `${FLASK_API_BASE_URL}/api/templates/${encodeURIComponent(templateId)}/preview?doc_type=${encodeURIComponent(docType)}`
        const res = await fetch(url, { signal: controller.signal })
        if (res.ok) {
          const data = await res.json()
          setPreviewTemplateData({ ...tpl, jsx_code: data.jsx, layout_html: data.layout_html, schema: data.schema, layout_adjustments: data.layout_adjustments })
        } else {
          setPreviewTemplateData(tpl || null)
        }
      } else {
        setPreviewTemplateData(tpl || null)
      }
    } catch (err) {
      if (err.name === 'AbortError') return
      setPreviewTemplateData(tpl || null)
    } finally {
      setIsLoadingPreview(false)
    }
  }

  const handlePreviewClose = () => {
    setPreviewModal({ open: false, templateName: '', isOmni: false, isSelected: false, templateId: null, category: '' })
    setPreviewTemplateData(null)
  }

  const handleRemoveClick = (templateId, templateName) => {
    setRemoveConfirm({ open: true, templateId, templateName })
  }

  const handleRemoveConfirm = async () => {
    if (!removeConfirm.templateId) return
    const removed = await handleRemoveTemplate(removeConfirm.templateId)
    if (removed) {
      setRemoveConfirm({ open: false, templateId: null, templateName: '' })
    }
  }

  const handleRemoveCancel = () => {
    setRemoveConfirm({ open: false, templateId: null, templateName: '' })
  }

  const tabs = useMemo(
    () => [
      { id: 'templates', label: 'Your templates', icon: HiBookOpen, color: 'blue' },
      { id: 'omni-template', label: 'Omni template', icon: HiBookOpen, color: 'teal' },
    ],
    []
  )

  const templateTabs = useMemo(
    () => [
      { id: 'quotation', label: 'Quotation', icon: HiDocumentText, color: 'purple' },
      { id: 'invoice', label: 'Invoice', icon: HiCurrencyDollar, color: 'green' },
      { id: 'receipt', label: 'Receipt', icon: HiReceiptRefund, color: 'orange' },
      { id: 'purchase', label: 'Purchase', icon: HiClipboardList, color: 'blue' },
      { id: 'others', label: 'Others', icon: HiDocumentText, color: 'gray' },
    ],
    []
  )

  return (
    <div className="relative min-h-screen p-8 bg-[#F5F5F7]">
      {pipelineRunning && (
        <TemplatePipelineOverlay
          jobId={pipelineRunning}
          templateName={lastConfirmedRef.current?.jobs?.[0]?.template_name || ''}
          numberingPattern={lastConfirmedRef.current?.jobs?.[0]?.numbering?.pattern || ''}
          onClose={handlePipelineClose}
          onComplete={handlePipelineClose}
          onCancel={handlePipelineCancel}
          onRetry={handleRetryPipeline}
        />
      )}
      <h1 className="text-3xl font-bold text-gray-900 mb-4 tracking-tight">Library</h1>
      <p className="text-gray-500 mb-8">
        Access your saved documents, templates, and resources
      </p>

      {/* Tabs container */}
      <div className="bg-white rounded-2xl overflow-hidden shadow-sm border border-gray-100">
        {/* Top-level tabs */}
        <div className="flex border-b border-gray-100 overflow-x-auto">
          {tabs.map((tab) => (
            <TabButton
              key={tab.id}
              tab={tab}
              isActive={activeTab === tab.id}
              onClick={() => setActiveTab(tab.id)}
            />
          ))}
        </div>

        {/* Tab content */}
        <div className="p-6">
          {activeTab === 'templates' && (
            <>
              {/* Template sub-tabs */}
              <div className="-mx-6 -mt-6 mb-6">
                <div className="flex border-b border-gray-100 overflow-x-auto">
                  {templateTabs.map((tab) => (
                    <TabButton
                      key={tab.id}
                      tab={tab}
                      isActive={activeTemplate === tab.id}
                      onClick={() => setActiveTemplate(tab.id)}
                      size="sm"
                    />
                  ))}
                </div>
              </div>

              {/* Template placeholder content */}
              <div className="rounded-xl bg-gray-50 p-8">
                <div className="flex items-start justify-between">
                  <div>
                    <h2 className="text-lg font-semibold text-gray-900">
                      {templateTabs.find(t => t.id === activeTemplate)?.label} Templates
                    </h2>
                    <p className="text-sm text-gray-500 mt-1">
                      This section will list your saved templates. For now, it's a placeholder.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={handleCreateTemplate}
                    className="flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-xl bg-[#8B5CF6] text-white hover:bg-[#7C3AED] transition-colors duration-200 shadow-sm"
                  >
                    <span className="text-lg leading-none">+</span>
                    Create Template
                  </button>
                </div>

                {isLoading ? (
                  <div className="text-center py-12">
                    <div className="inline-block animate-spin rounded-full h-8 w-8 border-b-2 border-purple-600 mb-4"></div>
                    <p className="text-gray-600">Loading templates...</p>
                  </div>
                ) : templates.length === 0 ? (
                  <div className="mt-6 text-center py-12">
                    <HiDocumentText className="mx-auto text-4xl text-gray-300 mb-3" />
                    <p className="text-sm text-gray-500">No templates yet. Click "Create Template" to get started.</p>
                  </div>
                ) : (
                  <div className="mt-6 grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3">
                    {templates.map((template) => {
                      const isSelected = isTemplateSelected(template.id)
                      return (
                        <div 
                          key={template.id} 
                          className={`group relative bg-white rounded-xl shadow-sm hover:shadow-md transition-all duration-300 overflow-hidden ${
                            isSelected 
                              ? 'border-2 border-[#8B5CF6] ring-2 ring-[#8B5CF6]/20' 
                              : 'border border-gray-100'
                          }`}
                        >
                          {/* Selected badge */}
                          {isSelected && (
                            <div className="absolute top-2 left-2 z-10 px-2 py-0.5 text-xs font-medium rounded-md bg-[#8B5CF6] text-white">
                              In Use
                            </div>
                          )}
                          {/* Thumbnail placeholder with hover preview */}
                          <div
                            className="relative h-20 bg-gradient-to-br from-gray-100 to-gray-50 flex items-center justify-center cursor-pointer"
                            onClick={() => {
                              const docType = template.doc_type || activeTemplate
                              navigate(`/preview?template_id=${encodeURIComponent(template.id)}&doc_type=${encodeURIComponent(docType)}`)
                            }}
                          >
                            <div className="flex flex-col items-center gap-2">
                              <HiDocumentText className="text-2xl text-purple-400" />
                            </div>
                            {/* Preview text on hover */}
                            <span className="absolute top-2 right-2 px-2 py-1 text-xs font-medium rounded-md bg-black/70 text-white opacity-0 group-hover:opacity-100 transition-opacity duration-200">
                              Preview
                            </span>
                          </div>
                          <div className="p-3">
                            <p className="text-xs font-medium text-gray-900">
                              {template.name}
                            </p>
                            <p className="text-xs text-gray-500 mt-1 flex items-center gap-1.5">
                              <span>Your custom template{template.doc_type ? ` • ${template.doc_type}` : ''}</span>
                              {schemaStatus[template.doc_type || activeTemplate]?.hasSchema && (
                                <span className="inline-flex items-center px-1.5 py-0.5 text-[10px] font-medium rounded bg-emerald-50 text-emerald-600 border border-emerald-200">
                                  Schema
                                </span>
                              )}
                            </p>
                            <div className="mt-2 flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => handleUseTemplate(template.id)}
                                className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
                                  isSelected
                                    ? 'bg-green-100 text-green-700 border border-green-300 hover:bg-red-50 hover:text-red-600 hover:border-red-300'
                                    : 'bg-[#F5F4F9] text-[#8B5CF6] border border-[#C4B5FD] hover:bg-[#EBE9F5]'
                                }`}
                              >
                                {isSelected ? 'In Use' : 'Use'}
                              </button>
                              <button
                                type="button"
                                disabled={isSelected}
                                onClick={() => handleRemoveClick(template.id, template.name)}
                                className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
                                  isSelected
                                    ? 'bg-gray-100 text-gray-300 border border-gray-200 cursor-not-allowed'
                                    : 'bg-gray-100 text-[#6E6B9E] border border-[#D4D3E0] hover:bg-gray-200'
                                }`}
                              >
                                Remove
                              </button>
                            </div>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                )}
              </div>
            </>
          )}

          {activeTab === 'omni-template' && (
            <>
              {/* Omni Template sub-tabs */}
              <div className="-mx-6 -mt-6 mb-6">
                <div className="flex border-b border-gray-100 overflow-x-auto">
                  {templateTabs.map((tab) => (
                    <TabButton
                      key={tab.id}
                      tab={tab}
                      isActive={activeOmniTemplate === tab.id}
                      onClick={() => setActiveOmniTemplate(tab.id)}
                      size="sm"
                    />
                  ))}
                </div>
              </div>

              {/* Omni Template placeholder content */}
              <div className="rounded-xl bg-gray-50 p-8">
                <h2 className="text-lg font-semibold text-gray-900">
                  {templateTabs.find(t => t.id === activeOmniTemplate)?.label} Templates (Omni)
                </h2>
                <p className="text-sm text-gray-500 mt-1">
                  Pre-built templates from Omnigence AI will be available here.
                </p>

                <div className="mt-6 grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3">
                  {[1, 2, 3].map((i) => (
                    <div 
                      key={i} 
                      className="group bg-white rounded-xl border border-gray-100 shadow-sm hover:shadow-md transition-all duration-300 overflow-hidden"
                    >
                      {/* Thumbnail placeholder with hover preview */}
                      <div 
                        className="relative h-20 bg-gradient-to-br from-purple-50 to-indigo-50 flex items-center justify-center cursor-pointer"
                        onClick={() => handlePreviewClick(`Omni ${templateTabs.find(t => t.id === activeOmniTemplate)?.label} Template #${i}`, true, i, `omni-${activeOmniTemplate}`)}
                      >
                        <HiDocumentText className="text-2xl text-purple-200" />
                        {/* Preview text on hover */}
                        <span className="absolute top-2 right-2 px-2 py-1 text-xs font-medium rounded-md bg-black/70 text-white opacity-0 group-hover:opacity-100 transition-opacity duration-200">
                          Preview
                        </span>
                      </div>
                      <div className="p-3">
                        <p className="text-xs font-medium text-gray-900">
                          Omni {templateTabs.find(t => t.id === activeOmniTemplate)?.label} Template #{i}
                        </p>
                        <p className="text-xs text-gray-500 mt-1">
                          Official template • Recommended by Omnigence AI
                        </p>
                        <div className="mt-2 flex items-center gap-2">
                          <button
                            type="button"
                            className="px-3 py-1.5 text-xs font-medium rounded-lg bg-[#F5F4F9] text-[#8B5CF6] border border-[#C4B5FD] hover:bg-[#EBE9F5] transition-colors"
                          >
                            Use
                          </button>
                          <button
                            type="button"
                            onClick={() => handleRemoveClick(`omni-${i}`, `Omni ${templateTabs.find(t => t.id === activeOmniTemplate)?.label} Template #${i}`)}
                            className="px-3 py-1.5 text-xs font-medium rounded-lg bg-gray-100 text-[#6E6B9E] border border-[#D4D3E0] hover:bg-gray-200 transition-colors"
                          >
                            Remove
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}

          {activeTab !== 'templates' && activeTab !== 'omni-template' && (
            <div className="flex flex-col items-center justify-center py-16">
              <HiBookOpen className="text-6xl text-gray-300 mb-4" />
              <h2 className="text-xl font-semibold text-gray-500">Coming Soon</h2>
              <p className="text-gray-400 mt-2">This section will be available here</p>
            </div>
          )}
        </div>
      </div>

      {/* Preview Modal - Floating Image Style */}
      {previewModal.open && (
        <div 
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          onClick={handlePreviewClose}
        >
          {/* Backdrop with blur */}
          <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" />
          
          {/* Floating Preview Container */}
          <div 
            className="relative max-w-6xl w-full animate-in fade-in zoom-in-95 duration-300"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Close button */}
            <button
              type="button"
              onClick={handlePreviewClose}
              aria-label="Close preview"
              className="absolute -top-12 right-0 p-2 rounded-full bg-white/10 hover:bg-white/20 text-white transition-colors duration-200"
            >
              <HiX className="text-xl" />
            </button>
            
            {/* Preview Card with floating effect */}
            <div className="bg-white rounded-3xl overflow-hidden shadow-2xl ring-1 ring-white/10">
              {/* Preview Content Area */}
              <div className={`${
                previewModal.isOmni 
                  ? 'bg-gradient-to-br from-purple-100 via-indigo-50 to-purple-50' 
                  : 'bg-gradient-to-br from-gray-100 via-gray-50 to-white'
              }`}>
                {isLoadingPreview ? (
                  <div className="h-80 sm:h-96 flex items-center justify-center">
                    <div className="text-center">
                      <div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div>
                      <p className="text-sm text-gray-500">Loading preview...</p>
                    </div>
                  </div>
                ) : previewTemplateData?.jsx_code ? (
                  <div className="h-[600px] sm:h-[700px] overflow-auto bg-white">
                    <JsxPreview jsxCode={previewTemplateData.jsx_code} />
                  </div>
                ) : previewTemplateData?.layout_html ? (
                  <div className="h-[600px] sm:h-[700px] overflow-auto bg-white">
                    <div className="p-6 sm:p-8">
                      <div className="bg-white shadow-xl rounded-lg border-2 border-gray-200 overflow-hidden max-w-4xl mx-auto">
                        <div className="p-6 sm:p-8 md:p-12 bg-white">
                          <iframe
                            srcDoc={previewTemplateData.layout_html}
                            className="w-full border-0"
                            style={{ minHeight: '800px', height: 'auto', display: 'block' }}
                            title="Template Preview"
                            sandbox="allow-same-origin allow-scripts"
                          />
                        </div>
                      </div>
                    </div>
                  </div>
                ) : previewTemplateData?.fields && previewTemplateData.fields.length > 0 ? (
                  <div className="h-[600px] sm:h-[700px] overflow-auto bg-white p-6 sm:p-8">
                    <div className="max-w-4xl mx-auto">
                      <div className="bg-white shadow-xl rounded-lg border-2 border-gray-200 overflow-hidden">
                        <div className="bg-gradient-to-r from-blue-600 to-blue-700 px-6 py-4 border-b border-blue-800">
                          <h2 className="text-xl font-bold text-white">Template Structure</h2>
                          <p className="text-sm text-blue-100 mt-1">Fields and sections in this template</p>
                        </div>
                        <div className="p-6 sm:p-8">
                          {(() => {
                            const sections = {}
                            previewTemplateData.fields.forEach(field => {
                              const section = field.section || 'Other'
                              if (!sections[section]) {
                                sections[section] = []
                              }
                              sections[section].push(field)
                            })
                            
                            return (
                              <div className="space-y-6">
                                {Object.entries(sections).map(([sectionName, fields]) => (
                                  <div key={sectionName} className="border border-gray-200 rounded-lg overflow-hidden">
                                    <div className="bg-gray-50 px-4 py-3 border-b border-gray-200">
                                      <h3 className="font-semibold text-gray-900">{sectionName}</h3>
                                    </div>
                                    <div className="divide-y divide-gray-100">
                                      {fields.map((field, idx) => (
                                        <div key={field.id || idx} className="px-4 py-3 hover:bg-gray-50 transition-colors">
                                          <div className="flex items-start justify-between">
                                            <div className="flex-1">
                                              <div className="flex items-center gap-2">
                                                <span className="font-medium text-gray-900">{field.label}</span>
                                                {field.required && (
                                                  <span className="px-2 py-0.5 text-xs font-medium bg-red-100 text-red-700 rounded">Required</span>
                                                )}
                                              </div>
                                              {field.source_header && (
                                                <p className="text-sm text-gray-500 mt-1">Source: {field.source_header}</p>
                                              )}
                                            </div>
                                            <span className="px-2 py-1 text-xs font-medium bg-blue-100 text-blue-700 rounded capitalize">
                                              {field.field_type || 'text'}
                                            </span>
                                          </div>
                                        </div>
                                      ))}
                                    </div>
                                  </div>
                                ))}
                              </div>
                            )
                          })()}
                        </div>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="h-80 sm:h-96 flex items-center justify-center">
                    <div className="text-center">
                      <HiDocumentText className={`text-8xl mx-auto mb-4 ${
                        previewModal.isOmni ? 'text-purple-300' : 'text-gray-300'
                      }`} />
                      <p className="text-sm text-gray-400 mb-2">Template Preview</p>
                      {previewTemplateData && !previewTemplateData.jsx_code && !previewTemplateData.layout_html && (
                        <p className="text-xs text-gray-400 mt-2">
                          No preview available for this template
                        </p>
                      )}
                    </div>
                  </div>
                )}
              </div>
              
              {/* Footer Info */}
              <div className="px-6 py-5 bg-white border-t border-gray-100">
                <div className="flex items-center justify-between">
                  <div className="flex-1">
                    <h3 className="text-lg font-semibold text-gray-900">{previewModal.templateName}</h3>
                    <div className="flex items-center gap-4 mt-1">
                      <p className="text-sm text-gray-500">
                        {previewModal.isOmni ? 'Official Omnigence AI Template' : 'Your custom template'}
                      </p>
                      {previewTemplateData?.fields && (
                        <>
                          <span className="text-gray-300">•</span>
                          <p className="text-sm text-gray-500">
                            {previewTemplateData.fields.length} {previewTemplateData.fields.length === 1 ? 'field' : 'fields'}
                          </p>
                        </>
                      )}
                      {previewTemplateData?.doc_type && (
                        <>
                          <span className="text-gray-300">•</span>
                          <p className="text-sm text-gray-500 capitalize">
                            {previewTemplateData.doc_type}
                          </p>
                        </>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    {(() => {
                      const isCurrentlySelected = isTemplateSelected(previewModal.templateId)
                      return (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              handleUseTemplate(previewModal.templateId)
                              handlePreviewClose()
                            }}
                            className={`px-5 py-2.5 text-sm font-medium rounded-xl transition-colors duration-200 ${
                              isCurrentlySelected
                                ? 'bg-green-100 text-green-700 border border-green-300 hover:bg-red-50 hover:text-red-600 hover:border-red-300'
                                : 'bg-[#8B5CF6] text-white hover:bg-[#7C3AED] shadow-lg shadow-purple-500/25'
                            }`}
                          >
                            {isCurrentlySelected ? 'In Use — Click to Deselect' : 'Use Template'}
                          </button>
                          <button
                            type="button"
                            disabled={isCurrentlySelected}
                            onClick={() => {
                              if (!isCurrentlySelected) {
                                handlePreviewClose()
                                handleRemoveClick(previewModal.templateId, previewModal.templateName)
                              }
                            }}
                            className={`px-5 py-2.5 text-sm font-medium rounded-xl border transition-colors duration-200 ${
                              isCurrentlySelected
                                ? 'bg-gray-100 text-gray-400 border-gray-200 cursor-not-allowed'
                                : 'bg-gray-100 text-gray-700 border-gray-200 hover:bg-gray-200'
                            }`}
                          >
                            Remove
                          </button>
                        </>
                      )
                    })()}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Remove Confirmation Modal */}
      {removeConfirm.open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          {/* Backdrop */}
          <div 
            className="absolute inset-0 bg-black/50 transition-opacity"
            onClick={handleRemoveCancel}
          />
          {/* Modal */}
          <div className="relative bg-white rounded-2xl p-6 shadow-xl max-w-sm w-full mx-4 animate-in fade-in zoom-in-95 duration-200">
            <h3 className="text-lg font-semibold text-gray-900 mb-2">Remove Template</h3>
            <p className="text-sm text-gray-500 mb-6">
              Are you sure you want to remove "{removeConfirm.templateName}"? This action cannot be undone.
            </p>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={handleRemoveConfirm}
                className="flex-1 px-4 py-2.5 text-sm font-medium rounded-xl bg-red-500 text-white hover:bg-red-600 transition-colors"
              >
                Remove
              </button>
              <button
                type="button"
                onClick={handleRemoveCancel}
                className="flex-1 px-4 py-2.5 text-sm font-medium rounded-xl bg-gray-100 text-gray-700 hover:bg-gray-200 transition-colors"
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}


      {/* Uploader Modal for creating templates */}
      {isUploaderOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          {/* Backdrop */}
          <div
            className="absolute inset-0 bg-black/60 backdrop-blur-sm"
            onClick={() => setIsUploaderOpen(false)}
          />
          {/* Modal container */}
          <div
            className="relative max-w-6xl w-full max-h-[90vh] bg-white rounded-3xl shadow-2xl overflow-hidden flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Modal header */}
            <div className="flex items-center justify-between px-6 md:px-8 py-4 md:py-5 border-b border-gray-100">
              <h2 className="text-xl md:text-2xl font-semibold text-gray-900">Create Template</h2>
              <button
                type="button"
                onClick={() => setIsUploaderOpen(false)}
                aria-label="Close uploader"
                className="text-gray-400 hover:text-gray-600 p-1"
              >
                <HiX className="text-2xl" />
              </button>
            </div>

            {/* Modal body with Uploader */}
            <div className="flex-1 overflow-auto p-6 md:p-8 bg-gray-50 flex items-center justify-center">
              <Uploader
                mode="create-template"
                docType={activeTemplate}
                onClose={() => setIsUploaderOpen(false)}
                onTemplateCreated={loadTemplates}
                onPipelineStart={handlePipelineStart}
              />
            </div>
          </div>
        </div>
      )}

      {/* Stage 1 Detection Loading Overlay */}
      {isLoadingDetection && (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          <div className="absolute inset-0 bg-black/50 backdrop-blur-sm" />
          <div className="relative bg-white rounded-2xl shadow-2xl p-8 max-w-sm w-full mx-4 text-center">
            <div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4" />
            <h3 className="text-lg font-semibold text-gray-900 mb-1">Analyzing Document...</h3>
            <p className="text-sm text-gray-500">
              Detecting numbering pattern and extracting key fields. This takes about 5-10 seconds.
            </p>
          </div>
        </div>
      )}

      {/* Detection Error Modal */}
      {detectionError && !isLoadingDetection && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 backdrop-blur-sm">
          <div className="bg-white rounded-xl p-6 shadow-xl max-w-md w-full mx-4 flex flex-col items-center gap-4">
            <div className="w-10 h-10 rounded-full bg-red-100 flex items-center justify-center">
              <HiX className="text-red-500 text-lg" />
            </div>
            <div className="text-center">
              <p className="text-base font-semibold text-red-800">Detection Failed</p>
              <p className="text-sm text-red-600 mt-1">{detectionError}</p>
            </div>
            <button
              type="button"
              onClick={() => setDetectionError('')}
              className="mt-2 px-5 py-2 bg-red-600 text-white text-sm font-medium rounded-lg hover:bg-red-700 transition-colors"
            >
              Close
            </button>
          </div>
        </div>
      )}

      {/* Numbering Confirmation Modal */}
      {showConfirmation && confirmationData && (() => {
        const sourceIdx = confirmationData.templateSourceIndex ?? 0
        const sourceJob = confirmationData.jobs?.[sourceIdx] || confirmationData.jobs?.[0]
        return (
          <NumberingConfirmationModal
            jobId={sourceJob?.job_id}
            detectedNumbering={Object.values(sourceJob?.detected_numbering || {})[0] || null}
            suggestedName={sourceJob?.suggested_template_name}
            detectedDocType={sourceJob?.detected_doc_type}
            expectedDocType={activeTemplate}
            totalFiles={confirmationData.jobs?.length || 1}
            onConfirm={handleConfirmPattern}
            onCancel={handleConfirmationCancel}
            onUploadMore={() => {
              setShowConfirmation(false)
              setConfirmationData(null)
              setIsUploaderOpen(true)
            }}
          />
        )
      })()}
    </div>
  )
}

export default Library
