import { Component, useState, useEffect, useRef, useCallback } from 'react'
import { HiX, HiCog, HiCheck, HiExclamationCircle } from 'react-icons/hi'
import { message } from 'antd'

const FLASK_API_BASE_URL = import.meta.env.VITE_FLASK_API_BASE_URL || 'http://localhost:5001'

const SOURCE_OPTIONS = [
  { value: 'user', label: 'User Input', color: 'bg-blue-100 text-blue-700' },
  { value: 'backend', label: 'System', color: 'bg-green-100 text-green-700' },
  { value: 'preview', label: 'Preview', color: 'bg-amber-100 text-amber-700' },
  { value: 'default', label: 'Default', color: 'bg-gray-100 text-gray-600' },
]

const HIDDEN_FIELDS = new Set(['signature_map', 'logo_map', 'interactive'])

const FIELD_LABELS = {}

const FIELD_SOURCES = {
  customer_name: ['user', 'backend'],
  customer_address: ['user', 'backend'],
  quotation_number: ['user', 'backend'],
  date: ['user', 'backend'],
  project_name: ['user', 'backend'],
  signatory_name: ['user', 'preview'],
  signatory_date: ['user', 'preview'],
  items: ['user'],
  remarks: ['user', 'default'],
}

const prettifyKey = (key) =>
  FIELD_LABELS[key] || key.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())

const getSourceOptions = (key) => {
  const allowed = FIELD_SOURCES[key]
  return allowed ? SOURCE_OPTIONS.filter(o => allowed.includes(o.value)) : SOURCE_OPTIONS
}

class FieldConfigErrorBoundary extends Component {
  state = { hasError: false }

  static getDerivedStateFromError() {
    return { hasError: true }
  }

  componentDidCatch(error, info) {
    console.error('TemplateFieldConfig error:', error, info)
  }

  handleReset = () => {
    this.setState({ hasError: false })
    if (this.props.onReset) this.props.onReset()
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="text-center py-12">
          <HiExclamationCircle className="mx-auto text-4xl text-red-400 mb-3" />
          <p className="text-sm text-red-600 font-medium">Something went wrong</p>
          <p className="text-xs text-gray-500 mt-1">The field configuration could not be displayed.</p>
          <button
            type="button"
            onClick={this.handleReset}
            className="mt-3 text-sm text-purple-600 hover:text-purple-800"
          >
            Try again
          </button>
        </div>
      )
    }
    return this.props.children
  }
}

const TemplateFieldConfig = ({ docType, templateName, onClose }) => {
  const [fields, setFields] = useState(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState(null)
  const [saved, setSaved] = useState(false)
  const originalFieldsRef = useRef(null)

  const hasChanges = fields && originalFieldsRef.current &&
    JSON.stringify(fields) !== JSON.stringify(originalFieldsRef.current)

  const loadFields = useCallback(async () => {
    try {
      setIsLoading(true)
      setError(null)
      const res = await fetch(
        `${FLASK_API_BASE_URL}/api/templates/${encodeURIComponent(docType)}/fields`
      )
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.error || `Failed (${res.status})`)
      }
      const data = await res.json()
      const loaded = data.fields || {}
      setFields(loaded)
      originalFieldsRef.current = JSON.parse(JSON.stringify(loaded))
    } catch (err) {
      setError(err.message)
      message.error(err.message || 'Failed to load field configuration')
    } finally {
      setIsLoading(false)
    }
  }, [docType])

  useEffect(() => {
    loadFields()
  }, [loadFields])

  const handleSourceChange = (fieldKey, newSource) => {
    setFields(prev => ({
      ...prev,
      [fieldKey]: { ...prev[fieldKey], source: newSource },
    }))
    setSaved(false)
  }

  const handleSave = async () => {
    try {
      setIsSaving(true)
      setError(null)

      const payload = {}
      for (const [key, config] of Object.entries(fields)) {
        payload[key] = { source: config.source }
        if (config.rules) payload[key].rules = config.rules
      }

      const res = await fetch(
        `${FLASK_API_BASE_URL}/api/templates/${encodeURIComponent(docType)}/fields`,
        {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ fields: payload }),
        }
      )
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.error || `Failed (${res.status})`)
      }
      const data = await res.json()
      const updated = data.fields || {}
      setFields(updated)
      originalFieldsRef.current = JSON.parse(JSON.stringify(updated))
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
      message.success('Field configuration saved')
    } catch (err) {
      setError(err.message)
      message.error(err.message || 'Failed to save field configuration')
    } finally {
      setIsSaving(false)
    }
  }

  const sourceOption = (value) => SOURCE_OPTIONS.find(o => o.value === value) || SOURCE_OPTIONS[0]

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" onClick={onClose}>
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" />
      <div
        className="relative max-w-md w-full bg-white rounded-2xl shadow-2xl overflow-hidden animate-in fade-in zoom-in-95 duration-300"
        onClick={e => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
          <div>
            <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
              <HiCog className="text-gray-400" />
              Configure Template Fields
            </h2>
            <p className="text-sm text-gray-500 mt-0.5">
              {templateName || docType} — set how each field is populated
            </p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="text-gray-400 hover:text-gray-600 p-1">
            <HiX className="text-xl" />
          </button>
        </div>

        {/* Body */}
        <div className="px-6 py-4 max-h-[60vh] overflow-y-auto">
          <FieldConfigErrorBoundary onReset={loadFields}>
          {isLoading ? (
            <div className="text-center py-12">
              <div className="inline-block animate-spin rounded-full h-8 w-8 border-b-2 border-purple-600 mb-4" />
              <p className="text-gray-500 text-sm">Loading fields...</p>
            </div>
          ) : error ? (
            <div className="text-center py-12">
              <p className="text-red-500 text-sm">{error}</p>
              <button
                type="button"
                onClick={loadFields}
                className="mt-3 text-sm text-purple-600 hover:text-purple-800"
              >
                Retry
              </button>
            </div>
          ) : fields && Object.keys(fields).length > 0 ? (
            <table className="w-full">
              <thead>
                <tr className="text-left text-xs font-medium text-gray-400 uppercase tracking-wider">
                  <th className="pb-3 pr-4 w-full">Field</th>
                  <th className="pb-3 whitespace-nowrap">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {Object.entries(fields).filter(([key]) => !HIDDEN_FIELDS.has(key)).map(([key, config]) => (
                  <tr key={key} className="group hover:bg-gray-50/50">
                    <td className="py-3 pr-4">
                      <span className="text-sm font-medium text-gray-900">{prettifyKey(key)}</span>
                    </td>
                    <td className="py-3">
                      {(() => {
                        const options = getSourceOptions(key)
                        return options.length <= 1 ? (
                          <span className={`inline-block w-28 text-xs font-medium rounded-lg px-3 py-1.5 ${sourceOption(config.source).color}`}>
                            {sourceOption(config.source).label}
                          </span>
                        ) : (
                          <select
                            value={config.source || 'user'}
                            onChange={e => handleSourceChange(key, e.target.value)}
                            className={`w-28 text-xs font-medium rounded-lg px-3 py-1.5 border border-gray-200 focus:outline-none focus:ring-2 focus:ring-purple-500/20 focus:border-purple-400 cursor-pointer ${sourceOption(config.source).color}`}
                          >
                            {options.map(opt => (
                              <option key={opt.value} value={opt.value}>{opt.label}</option>
                            ))}
                          </select>
                        )
                      })()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="text-center py-12 text-sm text-gray-400">No fields found in schema.</p>
          )}
          </FieldConfigErrorBoundary>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-center gap-3 px-6 py-4 border-t border-gray-100 bg-gray-50/50">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium rounded-xl bg-white text-gray-700 border border-gray-200 hover:bg-gray-50 transition-colors"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleSave}
            disabled={isSaving || !fields || !hasChanges}
            className={`px-5 py-2 text-sm font-medium rounded-xl transition-colors flex items-center gap-2 ${
              saved
                ? 'bg-green-500 text-white'
                : 'bg-[#8B5CF6] text-white hover:bg-[#7C3AED] shadow-sm'
            } disabled:opacity-50 disabled:cursor-not-allowed`}
          >
            {saved ? (
              <>
                <HiCheck className="text-base" />
                Saved
              </>
            ) : isSaving ? (
              <>
                <span className="inline-block animate-spin rounded-full h-3.5 w-3.5 border-2 border-white/30 border-t-white" />
                Saving...
              </>
            ) : (
              'Save Config'
            )}
          </button>
        </div>
      </div>
    </div>
  )
}

export default TemplateFieldConfig
