import { useMemo, useState, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  HiBookOpen,
  HiClipboardList,
  HiCurrencyDollar,
  HiDocumentText,
  HiReceiptRefund,
  HiX,
} from 'react-icons/hi'
import Uploader from '../components/Uploader/Uploader'
import { useAuth } from '../auth/AuthContext'
import DocumentFullViewModal from '../components/DocumentFullViewModal/DocumentFullViewModal'

// Component to safely render HTML in iframe using blob URL (avoids sandbox security warning)
const TemplatePreviewIframe = ({ html }) => {
  const [blobUrl, setBlobUrl] = useState(null)

  useEffect(() => {
    if (html) {
      const blob = new Blob([html], { type: 'text/html' })
      const url = URL.createObjectURL(blob)
      setBlobUrl(url)
      
      return () => {
        URL.revokeObjectURL(url)
      }
    }
  }, [html])

  if (!blobUrl) return null

  return (
    <iframe
      src={blobUrl}
      className="w-full border-0"
      style={{ minHeight: '800px', height: 'auto', display: 'block' }}
      title="Template Preview"
      sandbox="allow-scripts allow-forms allow-popups"
    />
  )
}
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
  const navigate = useNavigate()
  const { user } = useAuth()
  const [activeTab, setActiveTab] = useState('templates')
  const [activeTemplate, setActiveTemplate] = useState('quotation')
  const [activeOmniTemplate, setActiveOmniTemplate] = useState('quotation')
  const [removeConfirm, setRemoveConfirm] = useState({ open: false, templateId: null, templateName: '' })
  const [previewModal, setPreviewModal] = useState({ open: false, templateName: '', isOmni: false, isSelected: false, templateId: null, category: '' })
  const [previewTemplateData, setPreviewTemplateData] = useState(null)
  const [isLoadingPreview, setIsLoadingPreview] = useState(false)
  const [isUploaderOpen, setIsUploaderOpen] = useState(false)
  const [fullViewOpen, setFullViewOpen] = useState(false)

  
  // Track selected template per category (e.g., { quotation: 1, invoice: 2 })
  const [selectedTemplates, setSelectedTemplates] = useState({})
  
  // Backend integration state
  const [templates, setTemplates] = useState([])
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    if (activeTab === 'templates') {
      loadTemplates()
    }
  }, [activeTab, activeTemplate, user?.id])

  const loadTemplates = async () => {
    try {
      setIsLoading(true)
      if (!user?.id) {
        setTemplates([])
        return
      }
      const response = await fetch(
        `http://localhost:5001/api/templates?user_id=${encodeURIComponent(
          user.id
        )}&doc_type=${encodeURIComponent(activeTemplate)}`
      )
      if (response.ok) {
        const data = await response.json()
        setTemplates(data.templates || [])
      }
    } catch (error) {
      console.error('Failed to load templates:', error)
    } finally {
      setIsLoading(false)
    }
  }

  const handleCreateTemplate = () => {
    setIsUploaderOpen(true)
  }

  const handleUseTemplate = (templateId) => {
    navigate(`/use-template/${templateId}`, { state: { docType: activeTemplate } })
  }

  const handleRemoveTemplate = async (templateId) => {
    if (!confirm('Are you sure you want to remove this template?')) return

    try {
      const response = await fetch(`http://localhost:5001/api/templates/${templateId}`, {
        method: 'DELETE'
      })
      if (response.ok) {
        loadTemplates() // Reload templates
      }
    } catch (error) {
      console.error('Failed to remove template:', error)
      alert('Failed to remove template')
    }
  }

  const handleSelectTemplate = (category, templateId) => {
    setSelectedTemplates(prev => ({
      ...prev,
      [category]: templateId
    }))
  }

  const isTemplateSelected = (category, templateId) => {
    return selectedTemplates[category] === templateId
  }

  const handlePreviewClick = async (templateName, isOmni = false, templateId, category) => {
    const isSelected = isTemplateSelected(category, templateId)
    setPreviewModal({ open: true, templateName, isOmni, isSelected, templateId, category })
    setPreviewTemplateData(null)
    
    // Fetch template data if it's not an Omni template
    if (!isOmni && templateId) {
      setIsLoadingPreview(true)
      try {
        const url = `http://localhost:5001/api/templates/${templateId}`
        console.log('Fetching template from:', url) // Debug log
        const response = await fetch(url)
        if (response.ok) {
          const data = await response.json()
          setPreviewTemplateData(data.template)
        }
      } catch (error) {
        console.error('Failed to load template preview:', error)
      } finally {
        setIsLoadingPreview(false)
      }
    }
  }

  const handlePreviewClose = () => {
    setPreviewModal({ open: false, templateName: '', isOmni: false, isSelected: false, templateId: null, category: '' })
    setPreviewTemplateData(null)
    setFullViewOpen(false)
  }

  const handleRemoveClick = (templateId, templateName) => {
    setRemoveConfirm({ open: true, templateId, templateName })
  }

  const handleRemoveConfirm = async () => {
    if (removeConfirm.templateId) {
      await handleRemoveTemplate(removeConfirm.templateId)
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
    ],
    []
  )

  return (
    <div className="min-h-screen p-8 bg-[#F5F5F7]">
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
                  <div className="mt-6 grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3">
                    {[1, 2, 3].map((i) => {
                      const isSelected = isTemplateSelected(activeTemplate, i)
                      return (
                        <div 
                          key={i} 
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
                            onClick={() => handlePreviewClick(`${templateTabs.find(t => t.id === activeTemplate)?.label} Template #${i}`, false, i, activeTemplate)}
                          >
                            <HiDocumentText className="text-2xl text-gray-300" />
                            {/* Preview text on hover */}
                            <span className="absolute top-2 right-2 px-2 py-1 text-xs font-medium rounded-md bg-black/70 text-white opacity-0 group-hover:opacity-100 transition-opacity duration-200">
                              Preview
                            </span>
                          </div>
                          <div className="p-3">
                            <p className="text-xs font-medium text-gray-900">
                              {templateTabs.find(t => t.id === activeTemplate)?.label} Template #{i}
                            </p>
                            <p className="text-xs text-gray-500 mt-1">
                              Description placeholder • Updated recently
                            </p>
                            <div className="mt-2 flex items-center gap-2">
                            <button
                              type="button"
                              disabled={isSelected}
                              onClick={() => !isSelected && handleSelectTemplate(activeTemplate, i)}
                              className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
                                isSelected
                                  ? 'bg-gray-100 text-gray-400 border border-gray-200 cursor-not-allowed'
                                  : 'bg-[#F5F4F9] text-[#8B5CF6] border border-[#C4B5FD] hover:bg-[#EBE9F5]'
                              }`}
                            >
                              {isSelected ? 'In Use' : 'Use'}
                            </button>
                              <button
                                type="button"
                                disabled={isSelected}
                                onClick={() => !isSelected && handleRemoveClick(i, `${templateTabs.find(t => t.id === activeTemplate)?.label} Template #${i}`)}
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
                ) : (
                  <div className="mt-6 grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3">
                    {templates.map((template) => {
                      const isSelected = isTemplateSelected(activeTemplate, template.id)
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
                            onClick={() => handlePreviewClick(template.name, false, template.id, activeTemplate)}
                          >
                            {/* Always show document icon for thumbnail - full HTML preview is shown in modal */}
                            <div className="flex flex-col items-center gap-2">
                              <HiDocumentText className="text-2xl text-purple-400" />
                              {template.layout_html && (
                                <span className="text-xs text-purple-500 font-medium">HTML Template</span>
                              )}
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
                            <p className="text-xs text-gray-500 mt-1">
                              {template.fields?.length || 0} fields • Updated {new Date(template.created_at).toLocaleDateString()}
                            </p>
                            <div className="mt-2 flex items-center gap-2">
                              <button
                                type="button"
                                disabled={isSelected}
                                onClick={() => !isSelected && handleUseTemplate(template.id)}
                                className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
                                  isSelected
                                    ? 'bg-gray-100 text-gray-400 border border-gray-200 cursor-not-allowed'
                                    : 'bg-[#F5F4F9] text-[#8B5CF6] border border-[#C4B5FD] hover:bg-[#EBE9F5]'
                                }`}
                              >
                                {isSelected ? 'In Use' : 'Use'}
                              </button>
                              <button
                                type="button"
                                disabled={isSelected}
                                onClick={() => !isSelected && handleRemoveTemplate(template.id)}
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
                ) : previewTemplateData?.layout_html && !previewTemplateData.layout_html.includes('LlamaCloud SDK not found') ? (
                  <div className="h-[600px] sm:h-[700px] overflow-auto bg-white">
                    <div className="px-6 sm:px-8 pt-4 flex justify-end">
                      <button
                        onClick={() => setFullViewOpen(true)}
                        className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-lg transition-colors"
                      >
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 8V4m0 0h4M4 4l5 5m11-1V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5m11 5l-5-5m5 5v-4m0 4h-4" />
                        </svg>
                        Full View
                      </button>
                    </div>
                    <div className="px-6 sm:px-8 pb-6 sm:pb-8">
                      <div className="bg-white shadow-xl rounded-lg border-2 border-gray-200 overflow-hidden max-w-4xl mx-auto">
                        <div className="p-6 sm:p-8 md:p-12 bg-white">
                          <TemplatePreviewIframe html={previewTemplateData.layout_html} />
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
                      {previewTemplateData && (
                        <p className="text-xs text-gray-400 mt-2 max-w-sm mx-auto">
                          {previewTemplateData.layout_html?.includes('LlamaCloud SDK not found')
                            ? 'Preview unavailable: this template was created when the LlamaCloud SDK was not installed. Re-create the template after installing the SDK to get a proper preview.'
                            : !previewTemplateData.layout_html
                              ? 'No preview available for this template'
                              : null}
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
                      const isCurrentlySelected = isTemplateSelected(previewModal.category, previewModal.templateId)
                      return (
                        <>
                          <button
                            type="button"
                            disabled={isCurrentlySelected}
                            onClick={() => {
                              if (!isCurrentlySelected) {
                                handleUseTemplate(previewModal.templateId)
                                handlePreviewClose()
                              }
                            }}
                            className={`px-5 py-2.5 text-sm font-medium rounded-xl transition-colors duration-200 ${
                              isCurrentlySelected
                                ? 'bg-gray-200 text-gray-400 cursor-not-allowed'
                                : 'bg-[#8B5CF6] text-white hover:bg-[#7C3AED] shadow-lg shadow-purple-500/25'
                            }`}
                          >
                            {isCurrentlySelected ? 'In Use' : 'Use Template'}
                          </button>
                          <button
                            type="button"
                            disabled={isCurrentlySelected}
                            onClick={() => {
                              if (!isCurrentlySelected) {
                                handlePreviewClose()
                                handleRemoveClick(previewModal.templateName, previewModal.templateName)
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

      {previewTemplateData?.layout_html && !previewTemplateData.layout_html.includes('LlamaCloud SDK not found') && (
        <DocumentFullViewModal
          html={previewTemplateData.layout_html}
          title={previewModal.templateName}
          isOpen={fullViewOpen}
          onClose={() => setFullViewOpen(false)}
        />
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
              />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default Library
