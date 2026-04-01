import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { HiArrowLeft, HiDocumentText } from 'react-icons/hi'
import { FLASK_API_BASE_URL } from '../utils/flaskApiBase'

interface TemplateField {
  id: string
  key: string
  label: string
  field_type: string
  required?: boolean
  section?: string
  order_index?: number
  [key: string]: any
}

interface Template {
  id: string
  name: string
  doc_type: string
  created_at: string
  layout_html: string | null
  layout_html_path?: string | null
  fields?: TemplateField[]
  [key: string]: any
}

export default function HtmlTemplateEditor() {
  const { templateId } = useParams<{ templateId: string }>()
  const navigate = useNavigate()

  const [template, setTemplate] = useState<Template | null>(null)
  const [html, setHtml] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const fetchTemplate = async () => {
      if (!templateId) {
        setError('No template ID provided')
        setIsLoading(false)
        return
      }
      try {
        setIsLoading(true)
        setError(null)
        const response = await fetch(`${FLASK_API_BASE_URL}/api/templates/${templateId}`)
        if (!response.ok) {
          const data = await response.json().catch(() => ({}))
          throw new Error(data.error || 'Failed to load template')
        }
        const data = await response.json()
        const tpl: Template = data.template
        setTemplate(tpl)
        setHtml(tpl.layout_html || null)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load template')
      } finally {
        setIsLoading(false)
      }
    }

    fetchTemplate()
  }, [templateId])

  if (isLoading) {
    return (
      <div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center">
        <div className="text-center">
          <div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4" />
          <p className="text-gray-600">Loading template layout...</p>
        </div>
      </div>
    )
  }

  if (error || !template) {
    return (
      <div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center p-8">
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-8 max-w-md w-full text-center">
          <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <HiDocumentText className="text-3xl text-red-500" />
          </div>
          <h2 className="text-xl font-semibold text-gray-900 mb-2">Template Layout Unavailable</h2>
          <p className="text-gray-500 mb-6">
            {error || 'We could not load this template. Please try again from the Library.'}
          </p>
          <button
            type="button"
            onClick={() => navigate('/library')}
            className="px-6 py-2.5 bg-[#8B5CF6] text-white font-medium rounded-xl hover:bg-[#7C3AED] transition-colors"
          >
            Back to Library
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#F5F5F7] flex flex-col">
      {/* Header */}
      <header className="bg-white border-b border-gray-100 px-6 py-4 sticky top-0 z-10">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-4">
            <button
              type="button"
              onClick={() => navigate('/library')}
              className="flex items-center gap-2 px-3 py-2 text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
            >
              <HiArrowLeft className="text-lg" />
              <span className="font-medium">Back</span>
            </button>
            <div className="h-6 w-px bg-gray-200" />
            <div>
              <h1 className="text-lg font-semibold text-gray-900">Edit Template Layout</h1>
              <p className="text-sm text-gray-500 truncate max-w-md">
                {template.name} • <span className="capitalize">{template.doc_type}</span>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {/* Save actions will be wired in subsequent steps */}
            <button
              type="button"
              disabled
              className="px-4 py-2 rounded-lg border border-gray-200 text-gray-400 text-sm font-medium cursor-not-allowed"
            >
              Save (coming soon)
            </button>
          </div>
        </div>
      </header>

      {/* Main editor area */}
      <main className="flex-1 overflow-auto p-6">
        <div className="max-w-7xl mx-auto grid grid-cols-1 lg:grid-cols-[minmax(0,3fr)_minmax(0,1.3fr)] gap-6">
          {/* Canvas */}
          <section className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between">
              <div>
                <h2 className="text-sm font-medium text-gray-900">Layout canvas</h2>
                <p className="text-xs text-gray-500">
                  This preview shows the current HTML layout for your template.
                </p>
              </div>
            </div>

            <div className="bg-gray-50 p-4 md:p-6">
              {html ? (
                <div className="bg-white shadow-lg rounded-xl border border-gray-200 overflow-hidden max-w-4xl mx-auto">
                  <div className="p-6 md:p-10 bg-white">
                    <iframe
                      srcDoc={html}
                      className="w-full border-0"
                      style={{ minHeight: '800px', height: 'auto', display: 'block' }}
                      title="Template Layout Preview"
                      sandbox="allow-same-origin"
                    />
                  </div>
                </div>
              ) : (
                <div className="h-80 flex flex-col items-center justify-center text-center text-gray-500">
                  <HiDocumentText className="text-5xl text-gray-300 mb-3" />
                  <p className="text-sm mb-1">This template does not have an HTML layout yet.</p>
                  <p className="text-xs text-gray-400">
                    Once a layout is available, you will be able to edit it here.
                  </p>
                </div>
              )}
            </div>
          </section>

          {/* Sidebar summary */}
          <aside className="space-y-4">
            <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-5">
              <h3 className="text-sm font-semibold text-gray-900 mb-3">Template details</h3>
              <dl className="space-y-2 text-sm">
                <div className="flex justify-between gap-3">
                  <dt className="text-gray-500">Name</dt>
                  <dd className="text-gray-900 text-right truncate max-w-[60%]">{template.name}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-gray-500">Type</dt>
                  <dd className="text-gray-900 capitalize">{template.doc_type}</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-gray-500">Fields</dt>
                  <dd className="text-gray-900">
                    {template.fields && template.fields.length > 0
                      ? `${template.fields.length} fields`
                      : 'No fields'}
                  </dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-gray-500">Created</dt>
                  <dd className="text-gray-900">
                    {template.created_at
                      ? new Date(template.created_at).toLocaleDateString()
                      : 'Unknown'}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="bg-indigo-50 border border-indigo-100 rounded-2xl p-4 text-xs text-indigo-900">
              <p className="font-semibold mb-1">Coming next</p>
              <p>
                This page is the foundation for a full in-browser layout editor that will let you
                click into lines and edit text directly, similar to a PDF editor.
              </p>
            </div>
          </aside>
        </div>
      </main>
    </div>
  )
}
