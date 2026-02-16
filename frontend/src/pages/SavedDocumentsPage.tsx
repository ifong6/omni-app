import { useState, useEffect, useMemo, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  HiDocumentText,
  HiTrash,
  HiEye,
  HiSearch,
  HiFilter,
  HiX,
  HiFolder,
} from 'react-icons/hi'
import { useAuth } from '../auth/AuthContext'
import DocumentFullViewModal from '../components/DocumentFullViewModal/DocumentFullViewModal'

const API_BASE = 'http://localhost:5001/api'

interface TemplateField {
  id: string
  key: string
  label: string
  field_type: string
  section: string
  order_index: number
}

interface Template {
  id: string
  user_id: string
  name: string
  doc_type: string
  domain: string
  layout_html: string | null
  fields: TemplateField[]
  created_at: string
  updated_at: string
}

type FilterType = 'all' | 'quotation' | 'invoice' | 'receipt' | 'purchase' | 'contract'

export default function SavedDocumentsPage() {
  const navigate = useNavigate()
  const { user } = useAuth()
  const [templates, setTemplates] = useState<Template[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [filterType, setFilterType] = useState<FilterType>('all')
  const [selectedTemplate, setSelectedTemplate] = useState<Template | null>(null)
  const [fullViewOpen, setFullViewOpen] = useState(false)
  const [deleteConfirm, setDeleteConfirm] = useState<{ open: boolean; id: string | null; name: string }>({
    open: false,
    id: null,
    name: '',
  })

  const loadTemplates = useCallback(async () => {
    if (!user?.id) return
    try {
      setIsLoading(true)
      setLoadError(null)
      const res = await fetch(`${API_BASE}/templates?user_id=${encodeURIComponent(user.id)}`)
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.error || 'Failed to load templates')
      }
      const data = await res.json()
      setTemplates(data.templates || [])
    } catch (error) {
      console.error('Failed to load templates:', error)
      setLoadError(error instanceof Error ? error.message : 'Failed to load templates')
    } finally {
      setIsLoading(false)
    }
  }, [user?.id])

  useEffect(() => {
    loadTemplates()
  }, [loadTemplates])

  const filteredTemplates = useMemo(() => {
    return templates.filter((t) => {
      if (filterType !== 'all' && t.doc_type !== filterType) {
        return false
      }

      if (searchQuery) {
        const query = searchQuery.toLowerCase()
        return t.name.toLowerCase().includes(query) || t.doc_type.toLowerCase().includes(query)
      }

      return true
    })
  }, [templates, filterType, searchQuery])

  const handleView = (t: Template) => {
    setSelectedTemplate(t)
  }

  const handleClosePreview = () => {
    setSelectedTemplate(null)
    setFullViewOpen(false)
  }

  const handleDeleteClick = (t: Template) => {
    setDeleteConfirm({ open: true, id: t.id, name: t.name })
  }

  const handleDeleteConfirm = async () => {
    if (deleteConfirm.id) {
      try {
        const res = await fetch(`${API_BASE}/templates/${deleteConfirm.id}`, { method: 'DELETE' })
        if (!res.ok) throw new Error('Failed to delete')
        setTemplates((prev) => prev.filter((t) => t.id !== deleteConfirm.id))
        if (selectedTemplate?.id === deleteConfirm.id) {
          setSelectedTemplate(null)
        }
      } catch (error) {
        console.error('Failed to delete template:', error)
      }
    }
    setDeleteConfirm({ open: false, id: null, name: '' })
  }

  const handleDeleteCancel = () => {
    setDeleteConfirm({ open: false, id: null, name: '' })
  }

  const formatDate = (dateStr: string) => {
    return new Date(dateStr).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    })
  }

  const getDocTypeColor = (docType: string) => {
    switch (docType) {
      case 'quotation':
        return 'bg-purple-100 text-purple-700'
      case 'invoice':
        return 'bg-green-100 text-green-700'
      case 'receipt':
        return 'bg-orange-100 text-orange-700'
      case 'purchase':
        return 'bg-blue-100 text-blue-700'
      case 'contract':
        return 'bg-gray-100 text-gray-700'
      default:
        return 'bg-gray-100 text-gray-700'
    }
  }

  const filterOptions: { value: FilterType; label: string }[] = [
    { value: 'all', label: 'All Types' },
    { value: 'quotation', label: 'Quotations' },
    { value: 'invoice', label: 'Invoices' },
    { value: 'receipt', label: 'Receipts' },
    { value: 'purchase', label: 'Purchase Orders' },
    { value: 'contract', label: 'Contracts' },
  ]

  if (isLoading) {
    return (
      <div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center">
        <div className="text-center">
          <div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div>
          <p className="text-gray-600">Loading documents...</p>
        </div>
      </div>
    )
  }

  if (loadError) {
    return (
      <div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center p-8">
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-8 max-w-md w-full text-center">
          <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <HiFolder className="text-3xl text-red-500" />
          </div>
          <h2 className="text-xl font-semibold text-gray-900 mb-2">Failed to Load</h2>
          <p className="text-gray-500 mb-6">{loadError}</p>
          <button
            onClick={loadTemplates}
            className="px-6 py-2.5 bg-[#8B5CF6] text-white font-medium rounded-xl hover:bg-[#7C3AED] transition-colors"
          >
            Try Again
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#F5F5F7] p-8">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-gray-900 mb-2">Documents</h1>
          <p className="text-gray-500">
            Your available templates
          </p>
        </div>

        {/* Search and Filter Bar */}
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-4 mb-6">
          <div className="flex flex-col sm:flex-row gap-4">
            <div className="flex-1 relative">
              <HiSearch className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 text-lg" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search templates..."
                className="w-full pl-10 pr-4 py-2.5 border border-gray-200 rounded-xl focus:ring-2 focus:ring-purple-500 focus:border-transparent transition-shadow text-gray-900"
              />
              {searchQuery && (
                <button
                  onClick={() => setSearchQuery('')}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                >
                  <HiX className="text-lg" />
                </button>
              )}
            </div>

            <div className="relative">
              <HiFilter className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 text-lg pointer-events-none" />
              <select
                value={filterType}
                onChange={(e) => setFilterType(e.target.value as FilterType)}
                className="pl-10 pr-8 py-2.5 border border-gray-200 rounded-xl focus:ring-2 focus:ring-purple-500 focus:border-transparent appearance-none bg-white cursor-pointer text-gray-900"
              >
                {filterOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* Templates Grid */}
        {filteredTemplates.length === 0 ? (
          <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-12 text-center">
            <HiFolder className="text-6xl text-gray-300 mx-auto mb-4" />
            <h3 className="text-xl font-semibold text-gray-900 mb-2">
              {templates.length === 0 ? 'No Templates Yet' : 'No Matching Templates'}
            </h3>
            <p className="text-gray-500 mb-6">
              {templates.length === 0
                ? 'Create a template from the Library to get started.'
                : 'Try adjusting your search or filter criteria.'}
            </p>
            {templates.length === 0 && (
              <button
                onClick={() => navigate('/library')}
                className="px-6 py-2.5 bg-[#8B5CF6] text-white font-medium rounded-xl hover:bg-[#7C3AED] transition-colors"
              >
                Go to Library
              </button>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {filteredTemplates.map((t) => (
              <div
                key={t.id}
                className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden hover:shadow-md transition-shadow"
              >
                {/* Card Header */}
                <div className="p-4 border-b border-gray-100">
                  <div className="flex items-start gap-3">
                    <div className="w-10 h-10 bg-purple-100 rounded-lg flex items-center justify-center flex-shrink-0">
                      <HiDocumentText className="text-xl text-purple-600" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <h3 className="font-semibold text-gray-900 truncate" title={t.name}>
                        {t.name}
                      </h3>
                      <p className="text-sm text-gray-500">
                        {t.fields?.length || 0} fields
                      </p>
                    </div>
                  </div>
                </div>

                {/* Card Body */}
                <div className="p-4 space-y-2">
                  <span className={`inline-block px-2.5 py-0.5 rounded-full text-xs font-medium capitalize ${getDocTypeColor(t.doc_type)}`}>
                    {t.doc_type}
                  </span>

                  {t.fields && t.fields.length > 0 && (
                    <div className="flex flex-wrap gap-1 pt-1">
                      {t.fields.slice(0, 4).map((f) => (
                        <span key={f.id} className="px-2 py-0.5 bg-gray-50 text-gray-500 rounded text-xs">
                          {f.label}
                        </span>
                      ))}
                      {t.fields.length > 4 && (
                        <span className="px-2 py-0.5 text-gray-400 text-xs">
                          +{t.fields.length - 4} more
                        </span>
                      )}
                    </div>
                  )}

                  <p className="text-xs text-gray-400 pt-2">
                    Created {formatDate(t.created_at)}
                  </p>
                </div>

                {/* Card Actions */}
                <div className="p-4 bg-gray-50 border-t border-gray-100 flex items-center gap-2">
                  <button
                    onClick={() => handleView(t)}
                    disabled={!t.layout_html}
                    className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 text-sm font-medium text-purple-700 bg-purple-100 rounded-lg hover:bg-purple-200 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    <HiEye className="text-lg" />
                    Preview
                  </button>
                  <button
                    onClick={() => navigate(`/use-template/${t.id}`, { state: { docType: t.doc_type } })}
                    className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 text-sm font-medium text-white bg-[#8B5CF6] rounded-lg hover:bg-[#7C3AED] transition-colors"
                  >
                    Use
                  </button>
                  <button
                    onClick={() => handleDeleteClick(t)}
                    className="flex items-center justify-center gap-1.5 px-3 py-2 text-sm font-medium text-red-600 bg-red-50 rounded-lg hover:bg-red-100 transition-colors"
                  >
                    <HiTrash className="text-lg" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Template Preview Modal */}
        {selectedTemplate && selectedTemplate.layout_html && (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center p-4"
            onClick={handleClosePreview}
          >
            <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" />

            <div
              className="relative max-w-6xl w-full max-h-[90vh] bg-white rounded-3xl shadow-2xl overflow-hidden flex flex-col"
              onClick={(e) => e.stopPropagation()}
            >
              {/* Modal Header */}
              <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
                <div className="flex-1 min-w-0">
                  <h2 className="text-xl font-semibold text-gray-900 truncate">{selectedTemplate.name}</h2>
                  <p className="text-sm text-gray-500 capitalize">{selectedTemplate.doc_type} &middot; {selectedTemplate.fields?.length || 0} fields</p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setFullViewOpen(true)}
                    className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-gray-700 bg-gray-100 rounded-lg hover:bg-gray-200 transition-colors"
                  >
                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 8V4m0 0h4M4 4l5 5m11-1V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5m11 5l-5-5m5 5v-4m0 4h-4" />
                    </svg>
                    Full View
                  </button>
                  <button
                    onClick={handleClosePreview}
                    className="p-2 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-lg transition-colors"
                  >
                    <HiX className="text-xl" />
                  </button>
                </div>
              </div>

              {/* Modal Body */}
              <div className="flex-1 overflow-auto">
                <div className="p-6">
                  <div className="bg-gray-50 rounded-xl p-6">
                    <div className="bg-white shadow-lg rounded-lg border border-gray-200 overflow-hidden max-w-4xl mx-auto">
                      <iframe
                        srcDoc={selectedTemplate.layout_html}
                        className="w-full border-0"
                        style={{ minHeight: '700px', height: 'auto', display: 'block' }}
                        title="Template Preview"
                        sandbox="allow-same-origin allow-scripts"
                      />
                    </div>
                  </div>
                </div>

                {/* Fields List */}
                {selectedTemplate.fields && selectedTemplate.fields.length > 0 && (
                  <div className="p-6 border-t border-gray-100">
                    <h3 className="text-lg font-semibold text-gray-900 mb-4">Template Fields</h3>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                      {selectedTemplate.fields.map((f) => (
                        <div key={f.id} className="flex items-center gap-3 px-3 py-2 bg-gray-50 rounded-lg">
                          <span className="px-2 py-0.5 text-xs font-medium bg-blue-100 text-blue-700 rounded capitalize">{f.field_type}</span>
                          <span className="text-sm text-gray-900 truncate">{f.label}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {selectedTemplate?.layout_html && (
          <DocumentFullViewModal
            html={selectedTemplate.layout_html}
            title={selectedTemplate.name}
            isOpen={fullViewOpen}
            onClose={() => setFullViewOpen(false)}
          />
        )}

        {/* Delete Confirmation Modal */}
        {deleteConfirm.open && (
          <div className="fixed inset-0 z-50 flex items-center justify-center">
            <div
              className="absolute inset-0 bg-black/50"
              onClick={handleDeleteCancel}
            />
            <div className="relative bg-white rounded-2xl p-6 shadow-xl max-w-sm w-full mx-4">
              <h3 className="text-lg font-semibold text-gray-900 mb-2">Delete Template</h3>
              <p className="text-sm text-gray-500 mb-6">
                Are you sure you want to delete "{deleteConfirm.name}"? This action cannot be undone.
              </p>
              <div className="flex items-center gap-3">
                <button
                  onClick={handleDeleteConfirm}
                  className="flex-1 px-4 py-2.5 text-sm font-medium rounded-xl bg-red-500 text-white hover:bg-red-600 transition-colors"
                >
                  Delete
                </button>
                <button
                  onClick={handleDeleteCancel}
                  className="flex-1 px-4 py-2.5 text-sm font-medium rounded-xl bg-gray-100 text-gray-700 hover:bg-gray-200 transition-colors"
                >
                  Cancel
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
