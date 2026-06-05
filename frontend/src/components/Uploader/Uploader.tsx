import { useState, useCallback, useRef, useEffect } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { saveFile, loadAllFiles, deleteFile, clearAllFiles as clearStorage, saveConversionResult, getConversionResult } from '../../utils/fileStorage'
import { useAuth } from '../../auth/AuthContext'
import { FLASK_API_BASE_URL } from '../../utils/flaskApiBase'

interface UploadedFile {
  id: string
  file: File
  type: 'pdf' | 'word' | 'powerpoint' | 'excel' | 'unknown'
  conversions?: Record<string, { conversionType: string; data: any; html: string | null; convertedAt: number }>
}

type ConversionType = 'invoice' | 'quotation' | 'receipt' | 'purchase-order' | 'contract'

interface UploaderProps {
  mode?: 'upload' | 'create-template' | 'use-template'
  uploadType?: 'template' | 'job'  // Determines dialog text and accepted file types
  docType?: string
  templateId?: string
  onClose?: () => void
  onTemplateCreated?: () => void
  onPipelineStart?: (formData: FormData) => void
}

const ACCEPTED_TYPES: Record<string, UploadedFile['type']> = {
  'application/pdf': 'pdf',
  'application/msword': 'word',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'word',
  'application/vnd.ms-powerpoint': 'powerpoint',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'powerpoint',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'excel',
}

const FILE_ICONS: Record<UploadedFile['type'], string> = {
  pdf: '📄',
  word: '📝',
  powerpoint: '📊',
  excel: '📊',
  unknown: '📎',
}

const FILE_LABELS: Record<UploadedFile['type'], string> = {
  pdf: 'PDF',
  word: 'Word',
  powerpoint: 'PowerPoint',
  excel: 'Excel',
  unknown: 'File',
}

const CONVERSION_OPTIONS: { value: ConversionType; label: string; icon: string }[] = [
  { value: 'invoice', label: 'Invoice', icon: '🧾' },
  { value: 'quotation', label: 'Quotation', icon: '📋' },
  { value: 'receipt', label: 'Receipt', icon: '🧾' },
  { value: 'purchase-order', label: 'Purchase Order', icon: '📝' },
  { value: 'contract', label: 'Contract', icon: '📄' },
]

function formatFileSize(bytes: number): string {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`
}

interface ConversionResult {
  data: any
  html: string | null
  fileName: string
  fileId?: string
}

async function getResponseErrorMessage(response: Response, fallbackMessage: string): Promise<string> {
  const contentType = response.headers.get('content-type') || ''

  if (contentType.includes('application/json')) {
    try {
      const payload = await response.json()
      if (payload && typeof payload.error === 'string' && payload.error.trim()) {
        return payload.error
      }
    } catch {
      // Fall through to text parsing.
    }
  }

  try {
    const text = await response.text()
    if (text.trim()) return text.trim()
  } catch {
    // Use fallback below.
  }

  return fallbackMessage
}

function getNetworkErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    const lower = error.message.toLowerCase()
    if (lower.includes('failed to fetch') || lower.includes('networkerror') || lower.includes('connection reset')) {
      return `Cannot reach template API at ${FLASK_API_BASE_URL}. Ensure backend is running and check backend logs for crashes.`
    }
    return error.message
  }
  return 'Request failed'
}

export default function Uploader(props: UploaderProps) {
  const navigate = useNavigate()
  const location = useLocation()
  const { user } = useAuth()
  const locationState = location.state as
    | { mode?: 'upload' | 'create-template' | 'use-template'; templateId?: string; docType?: string }
    | null

  const mode: 'upload' | 'create-template' | 'use-template' =
    props.mode ?? locationState?.mode ?? 'upload' // 'upload', 'create-template', 'use-template'
  const templateId = props.templateId ?? locationState?.templateId
  const docType = props.docType ?? locationState?.docType ?? 'quotation'
  const isModal = !!props.onClose
  const uploadType = props.uploadType ?? 'template'  // Default to 'template' for backward compatibility

  // Upload type configuration (template vs job)
  const uploadConfig = {
    template: {
      title: 'Create Template',
      subtitle: 'Upload a PDF to extract its structure and create a reusable template',
      actionButton: 'Create Template',
      acceptedFormats: '.pdf,.xlsx',
      formatLabels: [
        { label: 'PDF', color: 'red' },
        { label: 'Excel', color: 'green' },
      ]
    },
    job: {
      title: 'Job Registry',
      subtitle: 'Upload and review job lists for registration',
      actionButton: 'Register Job Info',
      acceptedFormats: '.xlsx,.pdf,.jpg,.jpeg,.png',
      formatLabels: [
        { label: 'Excel', color: 'green' },
        { label: 'PDF', color: 'red' },
        { label: 'Images', color: 'blue' }
      ]
    }
  }

  const config = uploadConfig[uploadType]

  const [files, setFiles] = useState<UploadedFile[]>([])
  const [isDragging, setIsDragging] = useState(false)
  const [openDropdown, setOpenDropdown] = useState<string | null>(null)
  const [converting, setConverting] = useState<string | null>(null)
  const [conversionResult, setConversionResult] = useState<ConversionResult | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [creatingTemplateFor, setCreatingTemplateFor] = useState<string | null>(null)
  const [templateSourceId, setTemplateSourceId] = useState<string | null>(null)
  const [selectedFileIds, setSelectedFileIds] = useState<Set<string>>(new Set())
  const [serviceLine, setServiceLine] = useState<'design' | 'inspection'>('design')
  const dragCounter = useRef(0)
  const dropdownRefs = useRef<Map<string, HTMLDivElement>>(new Map())

  const getFileType = (file: File): UploadedFile['type'] => {
    return ACCEPTED_TYPES[file.type] || 'unknown'
  }

  const isValidFile = (file: File): boolean => {
    return file.type in ACCEPTED_TYPES
  }

  const processFiles = useCallback(async (fileList: FileList | null) => {
    if (!fileList) return

    const validFiles: UploadedFile[] = []
    const invalidFiles: string[] = []

    for (const file of Array.from(fileList)) {
      if (isValidFile(file)) {
        const id = `${file.name}-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`
        const fileType = getFileType(file)
        
        const uploadedFile: UploadedFile = {
          id,
          file,
          type: fileType,
        }
        
        validFiles.push(uploadedFile)
        
        try {
          await saveFile(id, file, fileType)
        } catch (error) {
          console.error('Failed to save file to storage:', error)
        }
      } else {
        invalidFiles.push(file.name)
      }
    }

    if (validFiles.length > 0) {
      setFiles((prev) => [...prev, ...validFiles])
      // Auto-select newly added files
      setSelectedFileIds((prev) => {
        const next = new Set(prev)
        validFiles.forEach((f) => next.add(f.id))
        return next
      })
    }
    
    if (invalidFiles.length > 0) {
      alert(`The following files are not supported: ${invalidFiles.join(', ')}`)
    }
  }, [])

  const handleDragEnter = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    dragCounter.current++
    if (e.dataTransfer.items && e.dataTransfer.items.length > 0) {
      setIsDragging(true)
    }
  }, [])

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    dragCounter.current--
    if (dragCounter.current === 0) {
      setIsDragging(false)
    }
  }, [])

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
  }, [])

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
    dragCounter.current = 0
    processFiles(e.dataTransfer.files)
  }, [processFiles])

  const removeFile = async (id: string) => {
    try {
      await deleteFile(id)
      setFiles((prev) => prev.filter((f) => f.id !== id))
    } catch (error) {
      console.error('Failed to delete file from storage:', error)
      setFiles((prev) => prev.filter((f) => f.id !== id))
    }
    setSelectedFileIds((prev) => {
      const next = new Set(prev)
      next.delete(id)
      return next
    })
  }

  const clearAllFiles = async () => {
    try {
      await clearStorage()
      setFiles([])
      setSelectedFileIds(new Set())
      setOpenDropdown(null)
    } catch (error) {
      console.error('Failed to clear files from storage:', error)
      setFiles([])
      setSelectedFileIds(new Set())
      setOpenDropdown(null)
    }
  }

  const fileInputRef = useRef<HTMLInputElement>(null)

  const handleAnalyzeAndCreate = async () => {
    if (!props.onPipelineStart || !templateSourceId) return

    // Only include selected files (or all if single file)
    const selectedFiles = files.length <= 1
      ? files
      : files.filter((f) => selectedFileIds.has(f.id))

    if (selectedFiles.length === 0) return

    const formData = new FormData()
    selectedFiles.forEach((f) => formData.append('files[]', f.file))
    if (user?.id) formData.append('user_id', user.id)
    formData.append('doc_type', docType)
    formData.append('batch', 'true')
    // Mark which file is the template source among the selected files
    const sourceIndex = Math.max(0, selectedFiles.findIndex(f => f.id === templateSourceId))
    formData.append('template_source_index', String(sourceIndex))
    props.onPipelineStart(formData)
  }

  const handleCreateTemplate = async (fileId: string) => {
    const file = files.find((f) => f.id === fileId)
    if (!file) return

    const formData = new FormData()
    formData.append('file', file.file)
    if (user?.id) formData.append('user_id', user.id)
    formData.append('service_line', serviceLine)
    formData.append('template_name', file.file.name)
    formData.append('doc_type', docType)

    // Delegate to parent (Library) for pipeline overlay
    if (props.onPipelineStart) {
      props.onPipelineStart(formData)
      return
    }

    // Fallback: run inline (legacy)
    setCreatingTemplateFor(fileId)
    try {
      const response = await fetch(
        `${FLASK_API_BASE_URL}/api/extract/template-v3`,
        { method: 'POST', body: formData },
      )
      if (!response.ok) {
        const errorMessage = await getResponseErrorMessage(
          response,
          `Template creation failed (${response.status})`,
        )
        throw new Error(errorMessage)
      }
      await response.json()
      if (props.onTemplateCreated) props.onTemplateCreated()
      if (props.onClose) props.onClose()
      else navigate('/library')
    } catch (error) {
      console.error('Template creation error:', error)
      alert(`Error: ${error instanceof Error ? error.message : 'Template creation failed'}`)
    } finally {
      setCreatingTemplateFor(null)
    }
  }

  const handleUseTemplate = async (fileId: string) => {
    const file = files.find((f) => f.id === fileId)
    if (!file) return

    setConverting(fileId)
    try {
      const formData = new FormData()
      formData.append('file', file.file)
      formData.append('doc_type', docType)
      if (user?.id) formData.append('user_id', user.id)
      formData.append('service_line', serviceLine)
      if (templateId) {
        formData.append('template_id', templateId)
      }

      const response = await fetch(`${FLASK_API_BASE_URL}/api/autofill`, {
        method: 'POST',
        body: formData,
      })

      if (!response.ok) {
        const errorMessage = await getResponseErrorMessage(response, `Autofill failed (${response.status})`)
        throw new Error(errorMessage)
      }

      const result = await response.json()
      
      // Store conversion result
      try {
        await saveConversionResult(fileId, docType, result.template, result.html || null)
        setFiles((prev) => prev.map((f) => 
          f.id === fileId 
            ? { ...f, conversions: { ...f.conversions, [docType]: { conversionType: docType, data: result.template, html: result.html || null, convertedAt: Date.now() } } }
            : f
        ))
      } catch (storageError) {
        console.error('Failed to save conversion result:', storageError)
      }

      setConversionResult({
        data: result.template,
        html: result.html || null,
        fileName: file.file.name,
        fileId: fileId
      })
    } catch (error) {
      console.error('Autofill error:', error)
      alert(`Error: ${error instanceof Error ? error.message : 'Autofill failed'}`)
    } finally {
      setConverting(null)
    }
  }

  const handleConvert = async (fileId: string, conversionType: ConversionType) => {
    const file = files.find((f) => f.id === fileId)
    if (!file) {
      setOpenDropdown(null)
      return
    }

    setOpenDropdown(null)
    setConverting(fileId)

    try {
      if (conversionType === 'quotation') {
        const existingConversion = await getConversionResult(fileId, conversionType)
        
        if (existingConversion) {
          setConversionResult({
            data: existingConversion.data,
            html: existingConversion.html || null,
            fileName: file.file.name,
            fileId: fileId
          })
          setConverting(null)
          return
        }

        const formData = new FormData()
        formData.append('file', file.file)

        const response = await fetch(`${FLASK_API_BASE_URL}/api/convert/quotation`, {
          method: 'POST',
          body: formData,
        })

        if (!response.ok) {
          const errorMessage = await getResponseErrorMessage(response, `Conversion failed (${response.status})`)
          throw new Error(errorMessage)
        }

        const result = await response.json()
        
        try {
          await saveConversionResult(fileId, conversionType, result.data, result.html || null)
          setFiles((prev) => prev.map((f) => 
            f.id === fileId 
              ? { ...f, conversions: { ...f.conversions, [conversionType]: { conversionType, data: result.data, html: result.html || null, convertedAt: Date.now() } } }
              : f
          ))
        } catch (storageError) {
          console.error('Failed to save conversion result:', storageError)
        }
        
        setConversionResult({
          data: result.data,
          html: result.html || null,
          fileName: file.file.name,
          fileId: fileId
        })
      } else {
        console.log(`Converting ${file.file.name} to ${conversionType}`)
        alert(`Conversion to ${CONVERSION_OPTIONS.find((opt) => opt.value === conversionType)?.label} is not yet implemented.`)
      }
    } catch (error) {
      console.error('Conversion error:', error)
      alert(`Error: ${error instanceof Error ? error.message : 'Conversion failed'}`)
    } finally {
      setConverting(null)
    }
  }

  const handleViewHTML = (fileId: string, conversionType: ConversionType) => {
    const file = files.find((f) => f.id === fileId)
    if (!file || !file.conversions || !file.conversions[conversionType]) {
      return
    }

    const conversion = file.conversions[conversionType]
    setConversionResult({
      data: conversion.data,
      html: conversion.html || null,
      fileName: file.file.name,
      fileId: fileId
    })
  }

  const handleDownloadPDF = () => {
    if (!conversionResult?.fileId) return
    
    const file = files.find((f) => f.id === conversionResult.fileId)
    if (!file) return

    const url = URL.createObjectURL(file.file)
    const link = document.createElement('a')
    link.href = url
    link.download = file.file.name
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  }

  const handleDownloadHTML = () => {
    if (!conversionResult?.html) return

    const htmlContent = conversionResult.html
    const blob = new Blob([htmlContent], { type: 'text/html' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${conversionResult.fileName.replace(/\.[^/.]+$/, '')}.html`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  }

  const toggleDropdown = (fileId: string) => {
    setOpenDropdown(openDropdown === fileId ? null : fileId)
  }

  useEffect(() => {
    const loadStoredFiles = async () => {
      try {
        setIsLoading(true)
        const storedFiles = await loadAllFiles()
        setFiles(storedFiles)
        // Auto-select all loaded files
        setSelectedFileIds(new Set(storedFiles.map((f: UploadedFile) => f.id)))
      } catch (error) {
        console.error('Failed to load files from storage:', error)
      } finally {
        setIsLoading(false)
      }
    }

    loadStoredFiles()
  }, [])

  // Auto-select first file as template source when files change
  // If template source gets unchecked, reassign to first checked file
  useEffect(() => {
    if (mode !== 'create-template') return
    if (files.length === 0) {
      setTemplateSourceId(null)
      return
    }
    // If current selection is still valid and still selected, keep it
    if (
      templateSourceId &&
      files.some(f => f.id === templateSourceId) &&
      (files.length <= 1 || selectedFileIds.has(templateSourceId))
    ) return
    // Reassign to first checked file (or first file if single)
    if (files.length <= 1) {
      setTemplateSourceId(files[0].id)
    } else {
      const firstSelected = files.find(f => selectedFileIds.has(f.id))
      setTemplateSourceId(firstSelected?.id ?? files[0].id)
    }
  }, [files, mode, templateSourceId, selectedFileIds])

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (openDropdown) {
        const dropdownElement = dropdownRefs.current.get(openDropdown)
        if (dropdownElement && !dropdownElement.contains(event.target as Node)) {
          setOpenDropdown(null)
        }
      }
    }

    if (openDropdown) {
      document.addEventListener('mousedown', handleClickOutside)
      return () => {
        document.removeEventListener('mousedown', handleClickOutside)
      }
    }
  }, [openDropdown])

  const handleBrowseClick = () => {
    fileInputRef.current?.click()
  }

  const handleFileInput = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    processFiles(e.target.files)
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }, [processFiles])




  const handleBackToUploader = () => {
    setConversionResult(null)
    setConverting(null)
  }

  // Show conversion result view if we have a result
  if (conversionResult) {
    return (
      <div className="min-h-screen bg-gray-50 flex flex-col">
        <header className="bg-white border-b border-gray-200 px-4 sm:px-6 py-4 shadow-sm">
          <div className="max-w-7xl mx-auto flex items-center gap-4">
            <button
              onClick={handleBackToUploader}
              className="flex items-center gap-2 px-4 py-2 text-gray-700 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
              </svg>
              <span className="font-medium">Back</span>
            </button>
            <div className="flex-1">
              <h1 className="text-xl font-semibold text-gray-900">Document Preview</h1>
              <p className="text-sm text-gray-500">{conversionResult.fileName}</p>
            </div>
            <div className="flex items-center gap-2">
              {conversionResult.fileId && (
                <button
                  onClick={handleDownloadPDF}
                  className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-lg transition-colors"
                >
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                  <span>Download PDF</span>
                </button>
              )}
              {conversionResult.html && (
                <button
                  onClick={handleDownloadHTML}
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
                  {conversionResult.data.quotation_number || conversionResult.data.template_name || 'Document'}
                </div>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
                {conversionResult.data.company_name && (
                  <div className="bg-white rounded-lg p-4 border border-gray-200 shadow-sm">
                    <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Company</p>
                    <p className="text-base font-bold text-gray-900 leading-tight">{conversionResult.data.company_name}</p>
                  </div>
                )}
                {conversionResult.data.client_name && (
                  <div className="bg-white rounded-lg p-4 border border-gray-200 shadow-sm">
                    <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Client</p>
                    <p className="text-base font-bold text-gray-900 leading-tight">{conversionResult.data.client_name}</p>
                  </div>
                )}
                {conversionResult.data.quotation_date && (
                  <div className="bg-white rounded-lg p-4 border border-gray-200 shadow-sm">
                    <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Date</p>
                    <p className="text-base font-semibold text-gray-900">{conversionResult.data.quotation_date}</p>
                  </div>
                )}
                {conversionResult.data.total_mop && (
                  <div className="bg-gradient-to-br from-blue-50 to-blue-100 rounded-lg p-4 border-2 border-blue-200 shadow-sm">
                    <p className="text-xs font-semibold text-blue-700 uppercase tracking-wide mb-2">Total Amount</p>
                    <p className="text-2xl font-bold text-blue-900">{conversionResult.data.currency || 'MOP'} {conversionResult.data.total_mop.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</p>
                  </div>
                )}
              </div>
            </div>

            {conversionResult.html ? (
              <div className="bg-white rounded-lg shadow-lg border border-gray-300 overflow-hidden">
                <div className="bg-gradient-to-r from-blue-600 to-blue-700 px-6 py-4 border-b border-blue-800">
                  <div className="flex items-center justify-between">
                    <h2 className="text-xl font-bold text-white">Document Preview</h2>
                    <div className="flex items-center gap-2 text-blue-100">
                      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                      </svg>
                      <span className="text-sm font-medium">Official Document</span>
                    </div>
                  </div>
                </div>
                <div className="bg-gray-50 p-6 sm:p-8">
                  <div className="bg-white shadow-xl rounded-lg border-2 border-gray-200 overflow-hidden max-w-5xl mx-auto">
                    <div className="p-8 sm:p-12 bg-white">
                      <iframe
                        srcDoc={conversionResult.html}
                        className="w-full border-0"
                        style={{ minHeight: '900px', height: 'auto', display: 'block' }}
                        title="Document Preview"
                        sandbox="allow-same-origin"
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
      </div>
    )
  }

  if (isLoading) {
    return (
      <div className={
        isModal
          ? 'flex flex-col items-center justify-center p-4 sm:p-6'
          : 'min-h-screen bg-white flex flex-col items-center justify-center p-4 sm:p-8'
      }>
        <div className="text-center">
          <div className="inline-block animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600 mb-4"></div>
          <p className="text-gray-600">Loading files...</p>
        </div>
      </div>
    )
  }

  return (
    <div
      className={
        isModal
          ? `flex flex-col items-center justify-center w-full ${mode === 'create-template' ? 'p-0' : 'p-4 sm:p-6'}`
          : 'min-h-screen bg-white flex flex-col items-center justify-center p-4 sm:p-8'
      }
    >
      <header className={`text-center w-full ${mode === 'create-template' ? 'mb-8 md:mb-10' : 'mb-6 sm:mb-8 max-w-2xl'}`}>
        <div className="flex items-center justify-between mb-4">
        </div>
        <h1 className={`font-bold text-gray-900 ${mode === 'create-template' ? 'text-3xl md:text-4xl mb-3 md:mb-4' : 'text-2xl sm:text-3xl md:text-4xl mb-2'}`}>
          {mode === 'create-template' ? config.title : mode === 'use-template' ? 'Use Template' : 'Document Uploader'}
        </h1>
        <p className={`text-gray-600 ${mode === 'create-template' ? 'text-base md:text-lg' : 'text-sm sm:text-base'}`}>
          {mode === 'create-template'
            ? config.subtitle
            : mode === 'use-template'
            ? 'Upload a PDF to auto-fill the selected template'
            : 'Upload your documents securely'}
        </p>

      </header>

      <main className={`w-full ${mode === 'create-template' ? 'max-w-4xl' : 'max-w-2xl'}`}>
        <div
          onDragEnter={handleDragEnter}
          onDragLeave={handleDragLeave}
          onDragOver={handleDragOver}
          onDrop={handleDrop}
          className={`border-2 border-dashed rounded-2xl text-center transition-all duration-200 ${
            mode === 'create-template' 
              ? 'p-8 md:p-12 lg:p-16'
              : 'p-6 sm:p-8 md:p-12'
          } ${
            isDragging
              ? 'border-blue-500 bg-blue-50 scale-[1.02]'
              : 'border-gray-300 bg-white'
          }`}
        >
          <div className={`${mode === 'create-template' ? 'text-5xl md:text-6xl lg:text-7xl mb-6' : 'text-4xl sm:text-5xl md:text-6xl mb-4'} transition-transform duration-200 ${isDragging ? 'scale-110' : ''}`}>
            {isDragging ? '📥' : '📁'}
          </div>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept={mode === 'create-template' ? config.acceptedFormats : ".pdf,.doc,.docx,.ppt,.pptx"}
            onChange={handleFileInput}
            className="hidden"
          />
          <h2 className={`font-semibold text-gray-700 ${mode === 'create-template' ? 'text-xl md:text-2xl mb-3' : 'text-lg sm:text-xl mb-2'}`}>
            {isDragging ? 'Release to upload' : 'Drag & drop files here'}
          </h2>
          <p className={`text-gray-500 ${mode === 'create-template' ? 'mb-6' : 'mb-4'}`}>or</p>
          <div className="flex flex-col sm:flex-row gap-3 sm:gap-2 justify-center items-stretch sm:items-center">
            <button
              onClick={handleBrowseClick}
              className={`px-6 py-2.5 bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-lg transition-colors w-full sm:w-auto ${mode === 'create-template' ? 'px-8 py-3 text-base' : ''}`}
            >
              Browse Files
            </button>
          </div>
          <div className={`flex flex-wrap justify-center gap-2 ${mode === 'create-template' ? 'mt-8' : 'mt-6'}`}>
            {mode === 'create-template' ? (
              config.formatLabels.map((format, idx) => (
                <span
                  key={idx}
                  className={`px-3 py-1 text-xs font-medium rounded-full ${
                    format.color === 'red' ? 'bg-red-100 text-red-700' :
                    format.color === 'green' ? 'bg-green-100 text-green-700' :
                    format.color === 'blue' ? 'bg-blue-100 text-blue-700' :
                    'bg-gray-100 text-gray-700'
                  }`}
                >
                  {format.label}
                </span>
              ))
            ) : (
              <>
                <span className="px-3 py-1 text-xs font-medium bg-red-100 text-red-700 rounded-full">PDF</span>
                <span className="px-3 py-1 text-xs font-medium bg-green-100 text-green-700 rounded-full">Excel</span>
              </>
            )}
          </div>
        </div>

        {files.length > 0 && (
          <section className={`bg-white rounded-2xl shadow-sm border border-gray-200 ${mode === 'create-template' ? 'mt-10 md:mt-12 p-6 md:p-8' : 'mt-6 sm:mt-8 p-4 sm:p-6'}`}>
            <div className={`flex flex-col sm:flex-row sm:justify-between sm:items-center gap-2 sm:gap-0 ${mode === 'create-template' ? 'mb-4' : 'mb-4'}`}>
              <h3 className={`font-semibold text-gray-900 ${mode === 'create-template' ? 'text-lg md:text-xl' : 'text-base sm:text-lg'}`}>
                Uploaded Files ({files.length})
              </h3>
              <div className="flex items-center gap-3 self-start sm:self-auto">
                {mode === 'create-template' && files.length > 0 && props.onPipelineStart && (
                  <button
                    onClick={handleAnalyzeAndCreate}
                    disabled={!templateSourceId || !!creatingTemplateFor || (files.length > 1 && selectedFileIds.size === 0)}
                    className="px-5 py-2.5 text-sm font-medium bg-purple-600 hover:bg-purple-700 disabled:bg-purple-400 disabled:cursor-not-allowed text-white rounded-lg transition-colors"
                  >
                    {creatingTemplateFor ? 'Processing...' : 'Analyze & Create'}
                  </button>
                )}
                <button
                  onClick={clearAllFiles}
                  className="text-sm text-red-600 hover:text-red-700 transition-colors"
                >
                  Clear All
                </button>
              </div>
            </div>
            {mode === 'create-template' && files.length > 1 && (
              <p className="text-sm text-gray-500 mb-4">
                Check files to include in the pipeline. Mark one as "Template Source" for layout.
              </p>
            )}
            <ul className={`${mode === 'create-template' ? 'space-y-4' : 'space-y-3'}`}>
              {files.map((uploadedFile) => {
                const isTemplateSource = mode === 'create-template' && templateSourceId === uploadedFile.id
                return (
                <li
                  key={uploadedFile.id}
                  className={`flex items-center bg-gray-50 rounded-xl ${mode === 'create-template' ? 'gap-4 md:gap-6 p-4 md:p-5' : 'gap-3 sm:gap-4 p-3'} ${isTemplateSource ? 'ring-2 ring-purple-200 bg-purple-50/50' : ''} ${mode === 'create-template' && files.length > 1 && !selectedFileIds.has(uploadedFile.id) ? 'opacity-50' : ''}`}
                >
                  {mode === 'create-template' && files.length > 1 && (
                    <input
                      type="checkbox"
                      checked={selectedFileIds.has(uploadedFile.id)}
                      onChange={() => {
                        setSelectedFileIds((prev) => {
                          const next = new Set(prev)
                          if (next.has(uploadedFile.id)) {
                            next.delete(uploadedFile.id)
                          } else {
                            next.add(uploadedFile.id)
                          }
                          return next
                        })
                      }}
                      className="w-4 h-4 text-purple-600 border-gray-300 rounded focus:ring-purple-500 cursor-pointer shrink-0"
                    />
                  )}
                  <div className={`${mode === 'create-template' ? 'text-3xl md:text-4xl' : 'text-2xl sm:text-3xl'}`}>{FILE_ICONS[uploadedFile.type]}</div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <p className={`font-medium text-gray-900 truncate ${mode === 'create-template' ? 'text-base md:text-lg' : 'text-sm sm:text-base'}`}>
                        {uploadedFile.file.name}
                      </p>
                      {mode === 'create-template' && files.length > 1 && selectedFileIds.has(uploadedFile.id) && (
                        <button
                          type="button"
                          onClick={() => setTemplateSourceId(uploadedFile.id)}
                          className={`shrink-0 px-2 py-0.5 text-xs font-medium rounded-full transition-colors ${
                            isTemplateSource
                              ? 'bg-purple-100 text-purple-700 border border-purple-200 cursor-default'
                              : 'text-gray-400 border border-gray-200 hover:text-purple-600 hover:bg-purple-50 hover:border-purple-200'
                          }`}
                        >
                          Template Source
                        </button>
                      )}
                    </div>
                    <p className={`text-gray-500 ${mode === 'create-template' ? 'text-sm md:text-base mt-0.5' : 'text-sm'}`}>
                      {FILE_LABELS[uploadedFile.type]} • {formatFileSize(uploadedFile.file.size)}
                    </p>
                  </div>
                  <div className={`flex items-center ${mode === 'create-template' ? 'gap-3' : 'gap-2'}`}>
                    {mode === 'create-template' ? null : mode === 'use-template' ? (
                      <button
                        onClick={() => handleUseTemplate(uploadedFile.id)}
                        disabled={converting === uploadedFile.id}
                        className="px-4 py-2 bg-purple-600 hover:bg-purple-700 disabled:bg-purple-400 text-white text-sm font-medium rounded-lg transition-colors"
                      >
                        {converting === uploadedFile.id ? 'Processing...' : 'Use Template'}
                      </button>
                    ) : (
                      <>
                        {uploadedFile.conversions?.quotation && (
                          <button
                            onClick={() => handleViewHTML(uploadedFile.id, 'quotation')}
                            className="px-3 py-1.5 bg-green-600 hover:bg-green-700 text-white text-sm font-medium rounded-lg transition-colors flex items-center gap-1.5"
                          >
                            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
                            </svg>
                            <span>View HTML</span>
                          </button>
                        )}
                        <div
                          className="relative"
                          ref={(el) => {
                            if (el) {
                              dropdownRefs.current.set(uploadedFile.id, el)
                            } else {
                              dropdownRefs.current.delete(uploadedFile.id)
                            }
                          }}
                        >
                          <button
                            onClick={() => toggleDropdown(uploadedFile.id)}
                            disabled={converting === uploadedFile.id}
                            className="px-3 py-1.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 disabled:cursor-not-allowed text-white text-sm font-medium rounded-lg transition-colors flex items-center gap-1.5"
                          >
                            {converting === uploadedFile.id ? (
                              <>
                                <svg className="animate-spin h-4 w-4" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                                </svg>
                                <span>Converting...</span>
                              </>
                            ) : (
                              <>
                                <span>{uploadedFile.conversions?.quotation ? 'Re-convert' : 'Convert'}</span>
                                <svg
                                  className={`w-4 h-4 transition-transform ${openDropdown === uploadedFile.id ? 'rotate-180' : ''}`}
                                  fill="none"
                                  stroke="currentColor"
                                  viewBox="0 0 24 24"
                                >
                                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                                </svg>
                              </>
                            )}
                          </button>
                          {openDropdown === uploadedFile.id && (
                            <div className="absolute right-0 mt-2 w-48 bg-white rounded-lg shadow-lg border border-gray-200 py-1 z-10">
                              {CONVERSION_OPTIONS.map((option) => {
                                const hasConversion = uploadedFile.conversions?.[option.value]
                                return (
                                  <button
                                    key={option.value}
                                    onClick={() => handleConvert(uploadedFile.id, option.value)}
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
                      onClick={() => removeFile(uploadedFile.id)}
                      className={`text-gray-400 hover:text-red-500 transition-colors ${mode === 'create-template' ? 'p-2.5' : 'p-2'}`}
                    >
                      <svg className={`${mode === 'create-template' ? 'w-6 h-6' : 'w-5 h-5'}`} viewBox="0 0 24 24" fill="none">
                        <path d="M18 6L6 18M6 6L18 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                      </svg>
                    </button>
                  </div>
                </li>
                )
              })}
            </ul>
          </section>
        )}
      </main>
    </div>
  )
}
