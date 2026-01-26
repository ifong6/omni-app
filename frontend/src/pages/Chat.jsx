import { useState, useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import ChatBox from '../components/ChatBox/ChatBox'
import QuotationSheet from '../components/QuotationSheet/QuotationSheet'
import { exportQuotationPDF } from '../utils/reactPdfExport'
import { HiDownload, HiX } from 'react-icons/hi'

const Chat = () => {
  const location = useLocation()
  const initialMessage = location.state?.initialMessage || null

  // Page fade-in state
  const [isPageVisible, setIsPageVisible] = useState(false)

  // Generic form data state - can handle quotation, invoice, receipt
  const [formData, setFormData] = useState(null)

  // Smooth fade-in on mount
  useEffect(() => {
    // Small delay to ensure smooth transition from home page
    const timer = setTimeout(() => {
      setIsPageVisible(true)
    }, 50)
    return () => clearTimeout(timer)
  }, [])

  // New generic form handler
  const handleFormGenerated = (form) => {
    console.log('[Chat] Form generated:', form.type, form)
    setFormData(form)
  }

  const handleFormSave = (data) => {
    if (data && formData) {
      setFormData({
        ...formData,
        data: data,
        timestamp: new Date()
      })
    }
  }

  const handleFormClose = () => {
    setFormData(null)
  }

  const handleDownloadPDF = async () => {
    if (!formData || !formData.data) {
      alert('Please generate a form first!')
      return
    }

    if (formData.type !== 'quotation') {
      alert(`PDF export for ${formData.type} is not yet supported`)
      return
    }

    try {
      const success = await exportQuotationPDF(formData.data)
      if (success && handleFormSave) {
        handleFormSave(formData.data)
      }
    } catch (error) {
      console.error('PDF export failed:', error)
      alert(`PDF export failed: ${error.message}`)
    }
  }

  const getFormTypeName = (type) => {
    const names = {
      'quotation': 'Quotation',
      'invoice': 'Invoice',
      'receipt': 'Receipt'
    }
    return names[type] || type
  }

  return (
    <div
      className={`flex h-screen bg-[#F5F5F7] transition-opacity duration-300 ease-out ${
        isPageVisible ? 'opacity-100' : 'opacity-0'
      }`}
    >
      {/* Left - Chat Area */}
      <div className={`border-r border-gray-200 bg-white transition-all duration-300 ${
        formData ? 'w-2/5' : 'w-full'
      }`}>
        <ChatBox onFormGenerated={handleFormGenerated} initialMessage={initialMessage} />
      </div>

      {/* Right - Preview Area (conditional) */}
      {formData && (
        <div className="w-3/5 flex flex-col animate-slide-in-right">
          {/* Form Header */}
          <div className="h-14 border-b border-gray-200 bg-white flex items-center justify-between px-6 print:hidden">
            <div className="flex items-center space-x-3">
              <span className="text-lg font-semibold text-gray-800">
                {getFormTypeName(formData.type)}
              </span>
              <span className="text-xs text-gray-500 bg-gray-100 px-2 py-1 rounded">
                {new Date(formData.timestamp).toLocaleString('en-US')}
              </span>
            </div>
            <button
              onClick={handleFormClose}
              className="text-gray-400 hover:text-gray-600 transition-colors"
              title="Close preview"
            >
              <HiX className="text-2xl" />
            </button>
          </div>

          {/* Form Content */}
          <div className="flex-1 overflow-auto">
            {formData.type === 'quotation' && (
              <QuotationSheet
                data={formData.data}
                onSave={handleFormSave}
              />
            )}
            {formData.type === 'invoice' && (
              <div className="p-8 text-center text-gray-500">
                Invoice component coming soon...
              </div>
            )}
            {formData.type === 'receipt' && (
              <div className="p-8 text-center text-gray-500">
                Receipt component coming soon...
              </div>
            )}
          </div>

          {/* Download PDF Button */}
          <div className="h-18 border-t border-gray-200 bg-white flex items-center justify-center print:hidden">
            <button
              onClick={handleDownloadPDF}
              disabled={formData.type !== 'quotation'}
              className={`px-10 py-2 rounded-lg transition-colors flex items-center justify-center space-x-2 ${
                formData.type === 'quotation'
                  ? 'bg-black text-white hover:bg-gray-800'
                  : 'bg-gray-300 text-gray-500 cursor-not-allowed'
              }`}
            >
              <HiDownload className="text-1xl" />
              <span>Download PDF</span>
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

export default Chat
