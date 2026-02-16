import { useState, useCallback, useRef, useEffect } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { saveFile, loadAllFiles, deleteFile, clearAllFiles as clearStorage, saveConversionResult, getConversionResult } from '../../utils/fileStorage'
import { useAuth } from '../../auth/AuthContext'
import ConversionResultView from './ConversionResultView'
import FileListItem from './FileListItem'
import type { UploadedFile, ConversionType, UploaderMode, UploaderProps, ConversionResultData } from './types'
import { ACCEPTED_TYPES, CONVERSION_OPTIONS } from './types'

export default function Uploader(props: UploaderProps) {
  const navigate = useNavigate()
  const location = useLocation()
  const { user } = useAuth()
  const locationState = location.state as
    | { mode?: UploaderMode; templateId?: string; docType?: string }
    | null

  const mode: UploaderMode =
    props.mode ?? locationState?.mode ?? 'upload'
  const templateId = props.templateId ?? locationState?.templateId
  const docType = props.docType ?? locationState?.docType ?? 'quotation'
  const isModal = !!props.onClose

  const [files, setFiles] = useState<UploadedFile[]>([])
  const [isDragging, setIsDragging] = useState(false)
  const [openDropdown, setOpenDropdown] = useState<string | null>(null)
  const [converting, setConverting] = useState<string | null>(null)
  const [conversionResult, setConversionResult] = useState<ConversionResultData | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [creatingTemplateFor, setCreatingTemplateFor] = useState<string | null>(null)
  const [serviceLine, setServiceLine] = useState<'design' | 'inspection'>('design')
  const dragCounter = useRef(0)
  const dropdownRefs = useRef<Map<string, HTMLDivElement>>(new Map())
  const fileInputRef = useRef<HTMLInputElement>(null)

  // ── File helpers ──────────────────────────────────────────────────────────

  const getFileType = (file: File): UploadedFile['type'] => {
    return ACCEPTED_TYPES[file.type] || 'unknown'
  }

  const isValidFile = (file: File): boolean => {
    return file.type in ACCEPTED_TYPES
  }

  // ── Drag & drop ──────────────────────────────────────────────────────────

  const processFiles = useCallback(async (fileList: FileList | null) => {
    if (!fileList) return

    const validFiles: UploadedFile[] = []
    const invalidFiles: string[] = []

    for (const file of Array.from(fileList)) {
      if (isValidFile(file)) {
        const id = `${file.name}-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`
        const fileType = getFileType(file)
        validFiles.push({ id, file, type: fileType })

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

  const handleBrowseClick = () => {
    fileInputRef.current?.click()
  }

  const handleFileInput = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    processFiles(e.target.files)
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }, [processFiles])

  // ── File management ──────────────────────────────────────────────────────

  const removeFile = async (id: string) => {
    try {
      await deleteFile(id)
    } catch (error) {
      console.error('Failed to delete file from storage:', error)
    }
    setFiles((prev) => prev.filter((f) => f.id !== id))
  }

  const clearAllFiles = async () => {
    try {
      await clearStorage()
    } catch (error) {
      console.error('Failed to clear files from storage:', error)
    }
    setFiles([])
    setOpenDropdown(null)
  }

  // ── Template actions ─────────────────────────────────────────────────────

  const handleCreateTemplate = async (fileId: string) => {
    const file = files.find((f) => f.id === fileId)
    if (!file) return

    setCreatingTemplateFor(fileId)
    try {
      const formData = new FormData()
      formData.append('file', file.file)
      formData.append('doc_type', docType)
      if (user?.id) formData.append('user_id', user.id)
      formData.append('service_line', serviceLine)
      formData.append('template_name', `${docType} Template - ${file.file.name}`)

      const response = await fetch('http://localhost:5001/api/extract/template', {
        method: 'POST',
        body: formData,
      })

      if (!response.ok) {
        const error = await response.json()
        const errorMessage = error.details
          ? `${error.error || 'Template creation failed'}: ${Array.isArray(error.details) ? error.details.join(', ') : error.details}`
          : error.error || 'Template creation failed'
        throw new Error(errorMessage)
      }

      await response.json()

      if (props.onTemplateCreated) {
        props.onTemplateCreated()
      }

      if (props.onClose) {
        props.onClose()
      } else {
        navigate('/library')
      }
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

      const response = await fetch('http://localhost:5001/api/autofill', {
        method: 'POST',
        body: formData,
      })

      if (!response.ok) {
        const error = await response.json()
        throw new Error(error.error || 'Autofill failed')
      }

      const result = await response.json()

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
        fileId: fileId,
      })
    } catch (error) {
      console.error('Autofill error:', error)
      alert(`Error: ${error instanceof Error ? error.message : 'Autofill failed'}`)
    } finally {
      setConverting(null)
    }
  }

  // ── Conversion actions ───────────────────────────────────────────────────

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
            fileId: fileId,
          })
          setConverting(null)
          return
        }

        const formData = new FormData()
        formData.append('file', file.file)

        const response = await fetch('http://localhost:5001/api/convert/quotation', {
          method: 'POST',
          body: formData,
        })

        if (!response.ok) {
          const error = await response.json()
          throw new Error(error.error || 'Conversion failed')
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
          fileId: fileId,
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
      fileId: fileId,
    })
  }

  // ── Download actions ─────────────────────────────────────────────────────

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

  // ── Dropdown ─────────────────────────────────────────────────────────────

  const toggleDropdown = (fileId: string) => {
    setOpenDropdown(openDropdown === fileId ? null : fileId)
  }

  // ── Effects ──────────────────────────────────────────────────────────────

  useEffect(() => {
    const loadStoredFiles = async () => {
      try {
        setIsLoading(true)
        const storedFiles = await loadAllFiles()
        setFiles(storedFiles)
      } catch (error) {
        console.error('Failed to load files from storage:', error)
      } finally {
        setIsLoading(false)
      }
    }

    loadStoredFiles()
  }, [])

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

  // ── Render ───────────────────────────────────────────────────────────────

  if (conversionResult) {
    return (
      <ConversionResultView
        result={conversionResult}
        onBack={() => {
          setConversionResult(null)
          setConverting(null)
        }}
        onDownloadPDF={handleDownloadPDF}
        onDownloadHTML={handleDownloadHTML}
      />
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
          {mode === 'create-template' ? 'Create Template' : mode === 'use-template' ? 'Use Template' : 'Document Uploader'}
        </h1>
        <p className={`text-gray-600 ${mode === 'create-template' ? 'text-base md:text-lg' : 'text-sm sm:text-base'}`}>
          {mode === 'create-template'
            ? 'Upload a PDF or image to extract its structure and create a reusable template'
            : mode === 'use-template'
            ? 'Upload a PDF or image to auto-fill the selected template'
            : 'Upload your documents securely'}
        </p>

        {(mode === 'create-template' || mode === 'use-template') && (
          <div className="mt-5 flex items-center justify-center gap-3">
            <label className="text-sm font-medium text-gray-700">Service line</label>
            <select
              value={serviceLine}
              onChange={(e) => setServiceLine(e.target.value as 'design' | 'inspection')}
              className="px-3 py-2 rounded-xl border border-gray-200 bg-white text-sm text-gray-900 placeholder:text-gray-400 selection:bg-purple-200 selection:text-gray-900 focus:outline-none focus:ring-2 focus:ring-purple-500/30 focus:border-purple-400"
            >
              <option value="design">Design</option>
              <option value="inspection">Inspection</option>
            </select>
          </div>
        )}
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
            accept=".pdf,.doc,.docx,.ppt,.pptx,.png,.jpg,.jpeg,.gif,.webp,.svg"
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
            <span className="px-3 py-1 text-xs font-medium bg-red-100 text-red-700 rounded-full">PDF</span>
            <span className="px-3 py-1 text-xs font-medium bg-blue-100 text-blue-700 rounded-full">Word</span>
            <span className="px-3 py-1 text-xs font-medium bg-orange-100 text-orange-700 rounded-full">PowerPoint</span>
            <span className="px-3 py-1 text-xs font-medium bg-green-100 text-green-700 rounded-full">PNG</span>
            <span className="px-3 py-1 text-xs font-medium bg-purple-100 text-purple-700 rounded-full">JPEG</span>
            <span className="px-3 py-1 text-xs font-medium bg-teal-100 text-teal-700 rounded-full">GIF</span>
            <span className="px-3 py-1 text-xs font-medium bg-cyan-100 text-cyan-700 rounded-full">WebP</span>
          </div>
        </div>

        {files.length > 0 && (
          <section className={`bg-white rounded-2xl shadow-sm border border-gray-200 ${mode === 'create-template' ? 'mt-10 md:mt-12 p-6 md:p-8' : 'mt-6 sm:mt-8 p-4 sm:p-6'}`}>
            <div className={`flex flex-col sm:flex-row sm:justify-between sm:items-center gap-2 sm:gap-0 ${mode === 'create-template' ? 'mb-6' : 'mb-4'}`}>
              <h3 className={`font-semibold text-gray-900 ${mode === 'create-template' ? 'text-lg md:text-xl' : 'text-base sm:text-lg'}`}>
                Uploaded Files ({files.length})
              </h3>
              <button
                onClick={clearAllFiles}
                className="text-sm text-red-600 hover:text-red-700 transition-colors self-start sm:self-auto"
              >
                Clear All
              </button>
            </div>
            <ul className={`${mode === 'create-template' ? 'space-y-4' : 'space-y-3'}`}>
              {files.map((uploadedFile) => (
                <FileListItem
                  key={uploadedFile.id}
                  file={uploadedFile}
                  mode={mode}
                  converting={converting}
                  creatingTemplateFor={creatingTemplateFor}
                  openDropdown={openDropdown}
                  onCreateTemplate={handleCreateTemplate}
                  onUseTemplate={handleUseTemplate}
                  onConvert={handleConvert}
                  onViewHTML={handleViewHTML}
                  onToggleDropdown={toggleDropdown}
                  onRemove={removeFile}
                  dropdownRef={(el) => {
                    if (el) {
                      dropdownRefs.current.set(uploadedFile.id, el)
                    } else {
                      dropdownRefs.current.delete(uploadedFile.id)
                    }
                  }}
                />
              ))}
            </ul>
          </section>
        )}
      </main>
    </div>
  )
}
