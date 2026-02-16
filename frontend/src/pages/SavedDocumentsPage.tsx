import { useState, useEffect, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  HiDocumentText,
  HiTrash,
  HiEye,
  HiDownload,
  HiSearch,
  HiFilter,
  HiX,
  HiFolder,
} from 'react-icons/hi'
import {
  loadAllDocuments,
  deleteDocument,
} from '../utils/documentStorage'
import type { SavedDocument } from '../utils/documentStorage'
import DocumentFullViewModal from '../components/DocumentFullViewModal/DocumentFullViewModal'

type FilterType = 'all' | 'quotation' | 'invoice' | 'receipt' | 'purchase' | 'contract'

export default function SavedDocumentsPage() {
  console.log('[SavedDocumentsPage] Component rendering')
  const navigate = useNavigate()
  const [documents, setDocuments] = useState<SavedDocument[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [filterType, setFilterType] = useState<FilterType>('all')
  const [selectedDoc, setSelectedDoc] = useState<SavedDocument | null>(null)
  const [fullViewOpen, setFullViewOpen] = useState(false)
  const [deleteConfirm, setDeleteConfirm] = useState<{ open: boolean; docId: string | null; docName: string }>({
    open: false,
    docId: null,
    docName: '',
  })

  useEffect(() => {
    loadDocuments()
  }, [])

  const loadDocuments = async () => {
    try {
      setIsLoading(true)
      setLoadError(null)
      const docs = await loadAllDocuments()
      setDocuments(docs)
    } catch (error) {
      console.error('Failed to load documents:', error)
      setLoadError(error instanceof Error ? error.message : 'Failed to load documents')
    } finally {
      setIsLoading(false)
    }
  }

  const filteredDocuments = useMemo(() => {
    return documents.filter((doc) => {
      // Filter by type
      if (filterType !== 'all' && doc.docType !== filterType) {
        return false
      }

      // Filter by search query
      if (searchQuery) {
        const query = searchQuery.toLowerCase()
        const matchesName = doc.fileName.toLowerCase().includes(query)
        const matchesTemplate = doc.templateName.toLowerCase().includes(query)
        const matchesCompany = doc.fieldValues?.company_name?.toLowerCase().includes(query)
        const matchesCustomer = doc.fieldValues?.customer_name?.toLowerCase().includes(query)
        return matchesName || matchesTemplate || matchesCompany || matchesCustomer
      }

      return true
    })
  }, [documents, filterType, searchQuery])

  const handleViewDocument = (doc: SavedDocument) => {
    setSelectedDoc(doc)
  }

  const handleClosePreview = () => {
    setSelectedDoc(null)
    setFullViewOpen(false)
  }

  const handleDeleteClick = (doc: SavedDocument) => {
    setDeleteConfirm({
      open: true,
      docId: doc.id,
      docName: doc.fileName,
    })
  }

  const handleDeleteConfirm = async () => {
    if (deleteConfirm.docId) {
      try {
        await deleteDocument(deleteConfirm.docId)
        setDocuments((prev) => prev.filter((d) => d.id !== deleteConfirm.docId))
        if (selectedDoc?.id === deleteConfirm.docId) {
          setSelectedDoc(null)
        }
      } catch (error) {
        console.error('Failed to delete document:', error)
      }
    }
    setDeleteConfirm({ open: false, docId: null, docName: '' })
  }

  const handleDeleteCancel = () => {
    setDeleteConfirm({ open: false, docId: null, docName: '' })
  }

  const handleDownloadHtml = (doc: SavedDocument) => {
    if (!doc.html) return

    const blob = new Blob([doc.html], { type: 'text/html' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${doc.fileName.replace(/\.[^/.]+$/, '')}_filled.html`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  }

  const formatDate = (timestamp: number) => {
    return new Date(timestamp).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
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
    { value: 'all', label: 'All Documents' },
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
          <h2 className="text-xl font-semibold text-gray-900 mb-2">Failed to Load Documents</h2>
          <p className="text-gray-500 mb-6">{loadError}</p>
          <button
            onClick={loadDocuments}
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
          <h1 className="text-3xl font-bold text-gray-900 mb-2">Saved Documents</h1>
          <p className="text-gray-500">
            View and manage your autofilled documents
          </p>
        </div>

        {/* Search and Filter Bar */}
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-4 mb-6">
          <div className="flex flex-col sm:flex-row gap-4">
            {/* Search */}
            <div className="flex-1 relative">
              <HiSearch className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 text-lg" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search by file name, template, company, or customer..."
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

            {/* Filter */}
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

        {/* Documents Grid/List */}
        {filteredDocuments.length === 0 ? (
          <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-12 text-center">
            <HiFolder className="text-6xl text-gray-300 mx-auto mb-4" />
            <h3 className="text-xl font-semibold text-gray-900 mb-2">
              {documents.length === 0 ? 'No Saved Documents' : 'No Matching Documents'}
            </h3>
            <p className="text-gray-500 mb-6">
              {documents.length === 0
                ? 'Documents you save from the Use Template page will appear here.'
                : 'Try adjusting your search or filter criteria.'}
            </p>
            {documents.length === 0 && (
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
            {filteredDocuments.map((doc) => (
              <div
                key={doc.id}
                className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden hover:shadow-md transition-shadow"
              >
                {/* Card Header */}
                <div className="p-4 border-b border-gray-100">
                  <div className="flex items-start gap-3">
                    <div className="w-10 h-10 bg-purple-100 rounded-lg flex items-center justify-center flex-shrink-0">
                      <HiDocumentText className="text-xl text-purple-600" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <h3 className="font-semibold text-gray-900 truncate" title={doc.fileName}>
                        {doc.fileName}
                      </h3>
                      <p className="text-sm text-gray-500 truncate" title={doc.templateName}>
                        Template: {doc.templateName}
                      </p>
                    </div>
                  </div>
                </div>

                {/* Card Body - Field Summary */}
                <div className="p-4 space-y-2">
                  <span className={`inline-block px-2.5 py-0.5 rounded-full text-xs font-medium capitalize ${getDocTypeColor(doc.docType)}`}>
                    {doc.docType}
                  </span>

                  {doc.fieldValues?.company_name && (
                    <p className="text-sm text-gray-600">
                      <span className="text-gray-400">Company:</span> {doc.fieldValues.company_name}
                    </p>
                  )}
                  {doc.fieldValues?.customer_name && (
                    <p className="text-sm text-gray-600">
                      <span className="text-gray-400">Customer:</span> {doc.fieldValues.customer_name}
                    </p>
                  )}
                  {(doc.fieldValues?.total_amount_mop || doc.fieldValues?.total_mop) && (
                    <p className="text-sm font-semibold text-purple-600">
                      Total: MOP {parseFloat(doc.fieldValues.total_amount_mop || doc.fieldValues.total_mop).toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </p>
                  )}

                  <p className="text-xs text-gray-400 pt-2">
                    Saved {formatDate(doc.savedAt)}
                  </p>
                </div>

                {/* Card Actions */}
                <div className="p-4 bg-gray-50 border-t border-gray-100 flex items-center gap-2">
                  <button
                    onClick={() => handleViewDocument(doc)}
                    className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 text-sm font-medium text-purple-700 bg-purple-100 rounded-lg hover:bg-purple-200 transition-colors"
                  >
                    <HiEye className="text-lg" />
                    View
                  </button>
                  <button
                    onClick={() => handleDownloadHtml(doc)}
                    disabled={!doc.html}
                    className="flex items-center justify-center gap-1.5 px-3 py-2 text-sm font-medium text-gray-700 bg-gray-100 rounded-lg hover:bg-gray-200 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    <HiDownload className="text-lg" />
                  </button>
                  <button
                    onClick={() => handleDeleteClick(doc)}
                    className="flex items-center justify-center gap-1.5 px-3 py-2 text-sm font-medium text-red-600 bg-red-50 rounded-lg hover:bg-red-100 transition-colors"
                  >
                    <HiTrash className="text-lg" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Document Preview Modal */}
        {selectedDoc && (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center p-4"
            onClick={handleClosePreview}
          >
            {/* Backdrop */}
            <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" />

            {/* Modal */}
            <div
              className="relative max-w-6xl w-full max-h-[90vh] bg-white rounded-3xl shadow-2xl overflow-hidden flex flex-col"
              onClick={(e) => e.stopPropagation()}
            >
              {/* Modal Header */}
              <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
                <div className="flex-1 min-w-0">
                  <h2 className="text-xl font-semibold text-gray-900 truncate">{selectedDoc.fileName}</h2>
                  <p className="text-sm text-gray-500">Template: {selectedDoc.templateName}</p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleDownloadHtml(selectedDoc)}
                    disabled={!selectedDoc.html}
                    className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-gray-700 bg-gray-100 rounded-lg hover:bg-gray-200 transition-colors disabled:opacity-50"
                  >
                    <HiDownload className="text-lg" />
                    Download HTML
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
                {/* Document Summary */}
                <div className="p-6 bg-gradient-to-br from-purple-50 to-indigo-50 border-b border-gray-100">
                  <h3 className="text-lg font-semibold text-gray-900 mb-4">Document Information</h3>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    <div>
                      <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Type</p>
                      <p className="text-sm font-semibold text-gray-900 mt-1 capitalize">{selectedDoc.docType}</p>
                    </div>
                    {selectedDoc.fieldValues?.company_name && (
                      <div>
                        <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Company</p>
                        <p className="text-sm font-semibold text-gray-900 mt-1">{selectedDoc.fieldValues.company_name}</p>
                      </div>
                    )}
                    {selectedDoc.fieldValues?.customer_name && (
                      <div>
                        <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Customer</p>
                        <p className="text-sm font-semibold text-gray-900 mt-1">{selectedDoc.fieldValues.customer_name}</p>
                      </div>
                    )}
                    {selectedDoc.fieldValues?.quotation_date && (
                      <div>
                        <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Date</p>
                        <p className="text-sm font-semibold text-gray-900 mt-1">{selectedDoc.fieldValues.quotation_date}</p>
                      </div>
                    )}
                    {(selectedDoc.fieldValues?.total_amount_mop || selectedDoc.fieldValues?.total_mop) && (
                      <div>
                        <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Total Amount</p>
                        <p className="text-sm font-semibold text-purple-600 mt-1">
                          MOP {parseFloat(selectedDoc.fieldValues.total_amount_mop || selectedDoc.fieldValues.total_mop).toLocaleString(undefined, { minimumFractionDigits: 2 })}
                        </p>
                      </div>
                    )}
                    <div>
                      <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Saved</p>
                      <p className="text-sm font-semibold text-gray-900 mt-1">{formatDate(selectedDoc.savedAt)}</p>
                    </div>
                  </div>
                </div>

                {/* HTML Preview */}
                {selectedDoc.html ? (
                  <div className="p-6">
                    <div className="flex items-center justify-end mb-3">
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
                    <div className="bg-gray-50 rounded-xl p-6">
                      <div className="bg-white shadow-lg rounded-lg border border-gray-200 overflow-hidden max-w-4xl mx-auto">
                        <iframe
                          srcDoc={selectedDoc.html}
                          className="w-full border-0"
                          style={{ minHeight: '700px', height: 'auto', display: 'block' }}
                          title="Document Preview"
                          sandbox="allow-same-origin allow-scripts"
                        />
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="p-12 text-center">
                    <HiDocumentText className="text-6xl text-gray-300 mx-auto mb-4" />
                    <p className="text-gray-500">No HTML preview available for this document</p>
                  </div>
                )}

                {/* Line Items */}
                {selectedDoc.lineItems && selectedDoc.lineItems.length > 0 && (
                  <div className="p-6 border-t border-gray-100">
                    <h3 className="text-lg font-semibold text-gray-900 mb-4">Line Items</h3>
                    <div className="overflow-x-auto">
                      <table className="w-full">
                        <thead className="bg-gray-50">
                          <tr>
                            <th className="px-4 py-3 text-left text-xs font-semibold text-gray-600 uppercase">#</th>
                            <th className="px-4 py-3 text-left text-xs font-semibold text-gray-600 uppercase">Description</th>
                            <th className="px-4 py-3 text-right text-xs font-semibold text-gray-600 uppercase">Qty</th>
                            <th className="px-4 py-3 text-left text-xs font-semibold text-gray-600 uppercase">Unit</th>
                            <th className="px-4 py-3 text-right text-xs font-semibold text-gray-600 uppercase">Unit Price</th>
                            <th className="px-4 py-3 text-right text-xs font-semibold text-gray-600 uppercase">Subtotal</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-200">
                          {selectedDoc.lineItems.map((item: any, index: number) => (
                            <tr key={index} className="hover:bg-gray-50">
                              <td className="px-4 py-3 text-sm text-gray-900">{item.line_no || item.item_no || index + 1}</td>
                              <td className="px-4 py-3 text-sm text-gray-900">{item.description || item.item_description || '-'}</td>
                              <td className="px-4 py-3 text-sm text-gray-900 text-right">{item.quantity || item.item_quantity || '-'}</td>
                              <td className="px-4 py-3 text-sm text-gray-900">{item.unit || item.item_unit || '-'}</td>
                              <td className="px-4 py-3 text-sm text-gray-900 text-right">
                                {item.unit_price_mop || item.item_unit_price
                                  ? parseFloat(item.unit_price_mop || item.item_unit_price).toLocaleString(undefined, { minimumFractionDigits: 2 })
                                  : '-'}
                              </td>
                              <td className="px-4 py-3 text-sm text-gray-900 text-right">
                                {item.subtotal_mop || item.item_subtotal
                                  ? parseFloat(item.subtotal_mop || item.item_subtotal).toLocaleString(undefined, { minimumFractionDigits: 2 })
                                  : '-'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {selectedDoc?.html && (
          <DocumentFullViewModal
            html={selectedDoc.html}
            title={selectedDoc.fileName}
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
              <h3 className="text-lg font-semibold text-gray-900 mb-2">Delete Document</h3>
              <p className="text-sm text-gray-500 mb-6">
                Are you sure you want to delete "{deleteConfirm.docName}"? This action cannot be undone.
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
