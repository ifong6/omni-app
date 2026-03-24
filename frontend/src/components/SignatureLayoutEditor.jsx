import { useState, useRef, useCallback, useEffect } from 'react'
import JsxPreview from './JsxPreview'

const FLASK_API_BASE_URL = import.meta.env.VITE_FLASK_API_BASE_URL || 'http://localhost:5001'

// ── Editable text kinds (used across components) ─────────────────────
const EDITABLE_KINDS = new Set(['label', 'name_line', 'date_line', 'contact_bar'])

// ── Build draggable elements from classification ───────────────────────
function buildElementsFromClassification(classification) {
  const fields = classification.fields || []
  const count = fields.length

  const FOOTER_W = 780
  const colWidth = Math.floor(FOOTER_W / Math.max(count, 1))

  // Extract contact bar text from footer_extras
  const contactText = classification.footer_extras
    ? classification.footer_extras.replace(/<[^>]*>/g, '').replace(/\{[^}]*\}/g, '').replace(/\s+/g, ' ').trim()
    : null

  const elements = []
  fields.forEach((f, i) => {
    const baseX = i * colWidth
    const blockId = f.field_key.replace('_signature', '')

    // Label
    elements.push({
      id: `${blockId}_label`,
      parentField: f.field_key,
      kind: 'label',
      text: f.label,
      x: baseX,
      y: 0,
      w: colWidth - 20,
      h: 24,
    })

    // Signature pad
    elements.push({
      id: f.field_key,
      parentField: f.field_key,
      kind: 'signature_pad',
      text: 'Signature Pad',
      x: baseX,
      y: 30,
      w: Math.min(colWidth - 20, 220),
      h: 80,
    })

    // Underline
    elements.push({
      id: `${blockId}_line`,
      parentField: f.field_key,
      kind: 'underline',
      text: '',
      x: baseX,
      y: 116,
      w: Math.min(colWidth - 20, 200),
      h: 2,
    })

    // Name line
    if (f.has_name_line) {
      elements.push({
        id: `${blockId}_name`,
        parentField: f.field_key,
        kind: 'name_line',
        text: f.role === 'prepared' ? `姓名：{props.prepared_by}` : '姓名：',
        x: baseX,
        y: 126,
        w: colWidth - 20,
        h: 22,
      })
    }

    // Date line
    if (f.has_date_line) {
      elements.push({
        id: `${blockId}_date`,
        parentField: f.field_key,
        kind: 'date_line',
        text: f.role === 'prepared' ? `日期：{props.prepared_date}` : '日期：',
        x: baseX,
        y: 152,
        w: colWidth - 20,
        h: 22,
      })
    }
  })

  // Footer contact bar — only include if there's actual content
  if (contactText) {
    elements.push({
      id: 'footer_contact',
      parentField: '__footer__',
      kind: 'contact_bar',
      text: contactText,
      x: 0,
      y: 210,
      w: FOOTER_W,
      h: 24,
    })
  }

  return elements
}

// ── Kind -> visual style mapping ────────────────────────────────────────
const KIND_STYLE = {
  label:         { bg: 'transparent', border: '#8B5CF6', textColor: '#1e293b', fontWeight: 600, fontSize: 13 },
  signature_pad: { bg: '#fafafa',     border: '#e2e8f0', textColor: '#94a3b8', fontWeight: 400, fontSize: 10 },
  underline:     { bg: '#1e293b',     border: '#1e293b', textColor: 'transparent', fontWeight: 400, fontSize: 0 },
  name_line:     { bg: 'transparent', border: '#94a3b8', textColor: '#374151', fontWeight: 400, fontSize: 12 },
  date_line:     { bg: 'transparent', border: '#94a3b8', textColor: '#374151', fontWeight: 400, fontSize: 12 },
  contact_bar:   { bg: '#f8fafc',     border: '#e2e8f0', textColor: '#64748b', fontWeight: 400, fontSize: 10 },
}

// ── Snap-to-grid helper ────────────────────────────────────────────────
const GRID = 4
const snap = (v) => Math.round(v / GRID) * GRID

// ── Draggable Element ──────────────────────────────────────────────────
function DragElement({ el, selected, editing, onSelect, onMove, onTextChange, onStartEdit, zoom }) {
  const ref = useRef(null)
  const startRef = useRef({ mx: 0, my: 0, ex: 0, ey: 0 })
  const style = KIND_STYLE[el.kind] || KIND_STYLE.name_line

  const onPointerDown = useCallback((e) => {
    // If we are editing text, don't start a drag
    if (editing) return
    e.stopPropagation()
    onSelect(el.id)
    startRef.current = { mx: e.clientX, my: e.clientY, ex: el.x, ey: el.y }
    ref.current.setPointerCapture(e.pointerId)

    const move = (ev) => {
      const dx = (ev.clientX - startRef.current.mx) / zoom
      const dy = (ev.clientY - startRef.current.my) / zoom
      onMove(el.id, snap(startRef.current.ex + dx), snap(startRef.current.ey + dy))
    }
    const up = () => {
      ref.current.removeEventListener('pointermove', move)
      ref.current.removeEventListener('pointerup', up)
      ref.current.removeEventListener('pointercancel', up)
    }
    ref.current.addEventListener('pointermove', move)
    ref.current.addEventListener('pointerup', up)
    ref.current.addEventListener('pointercancel', up)
  }, [el, selected, editing, onSelect, onMove, zoom])

  const handleDoubleClick = useCallback((e) => {
    e.stopPropagation()
    if (EDITABLE_KINDS.has(el.kind)) {
      onStartEdit(el.id)
    }
  }, [el.id, el.kind, onStartEdit])

  const isUnderline = el.kind === 'underline'
  const isSigPad = el.kind === 'signature_pad'
  const isEditable = EDITABLE_KINDS.has(el.kind)

  const renderContent = () => {
    if (isSigPad) {
      return (
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2, color: '#94a3b8' }}>
          <span style={{ fontSize: 18, lineHeight: 1 }}>&#9998;</span>
          <span style={{ fontSize: 9 }}>Signature Pad</span>
        </div>
      )
    }
    if (isUnderline) return null

    // Editable inline input when in edit mode
    if (isEditable && editing) {
      return (
        <input
          type="text"
          value={el.text}
          autoFocus
          onChange={(e) => onTextChange(el.id, e.target.value)}
          onBlur={() => onStartEdit(null)}
          onPointerDown={(e) => e.stopPropagation()}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === 'Escape') {
              e.stopPropagation()
              onStartEdit(null)
            }
          }}
          style={{
            width: '100%',
            border: 'none',
            outline: 'none',
            background: 'rgba(255,255,255,0.8)',
            fontSize: style.fontSize,
            fontWeight: style.fontWeight,
            color: style.textColor,
            fontFamily: 'inherit',
            padding: 0,
            borderBottom: '1.5px solid #8B5CF6',
          }}
        />
      )
    }

    return <span style={{ whiteSpace: 'pre' }}>{el.text}</span>
  }

  return (
    <div
      ref={ref}
      onPointerDown={onPointerDown}
      onDoubleClick={handleDoubleClick}
      style={{
        position: 'absolute',
        left: el.x,
        top: el.y,
        width: el.w,
        height: el.h,
        border: selected
          ? '2px solid #8B5CF6'
          : `1px ${isSigPad ? 'dashed' : isUnderline ? 'solid' : 'dashed'} ${selected ? '#8B5CF6' : style.border}40`,
        borderRadius: isUnderline ? 0 : 4,
        background: isSigPad ? style.bg : selected ? '#f5f3ff' : 'transparent',
        cursor: editing ? 'text' : 'grab',
        userSelect: editing ? 'text' : 'none',
        display: 'flex',
        alignItems: 'center',
        justifyContent: isSigPad ? 'center' : 'flex-start',
        paddingLeft: isUnderline || isSigPad ? 0 : 4,
        fontSize: style.fontSize,
        fontWeight: style.fontWeight,
        color: style.textColor,
        boxShadow: selected ? '0 0 0 3px rgba(139, 92, 246, 0.2)' : 'none',
        transition: 'box-shadow 0.1s, border-color 0.1s',
        zIndex: selected ? 20 : 10,
        overflow: 'hidden',
        whiteSpace: 'nowrap',
      }}
    >
      {renderContent()}
    </div>
  )
}

// ── Alignment Guides ───────────────────────────────────────────────────
function AlignmentGuides({ elements, selectedId }) {
  if (!selectedId) return null
  const sel = elements.find((e) => e.id === selectedId)
  if (!sel) return null

  const guides = []
  const THRESHOLD = 3

  elements.forEach((e) => {
    if (e.id === selectedId) return
    if (Math.abs(e.y - sel.y) < THRESHOLD) {
      guides.push({ type: 'h', y: sel.y, x1: Math.min(e.x, sel.x), x2: Math.max(e.x + e.w, sel.x + sel.w) })
    }
    if (Math.abs(e.x - sel.x) < THRESHOLD) {
      guides.push({ type: 'v', x: sel.x, y1: Math.min(e.y, sel.y), y2: Math.max(e.y + e.h, sel.y + sel.h) })
    }
  })

  return (
    <>
      {guides.map((g, i) =>
        g.type === 'h' ? (
          <div key={i} style={{ position: 'absolute', left: g.x1, top: g.y, width: g.x2 - g.x1, height: 1, background: '#8B5CF6', opacity: 0.5, zIndex: 5, pointerEvents: 'none' }} />
        ) : (
          <div key={i} style={{ position: 'absolute', left: g.x, top: g.y1, width: 1, height: g.y2 - g.y1, background: '#8B5CF6', opacity: 0.5, zIndex: 5, pointerEvents: 'none' }} />
        )
      )}
    </>
  )
}

// ── Helper: get human-readable display name for an element ─────────────
function getElementDisplayName(id, elements, classification) {
  const el = elements.find((e) => e.id === id)
  if (!el) return id

  // Find parent field label from classification
  const fields = classification?.fields || []
  const parentField = fields.find((f) => f.field_key === el.parentField)
  const parentLabel = parentField?.label || ''

  const kindLabels = {
    label: 'Label',
    signature_pad: 'Signature',
    underline: 'Line',
    name_line: 'Name',
    date_line: 'Date',
    contact_bar: 'Contact Bar',
  }

  const kindLabel = kindLabels[el.kind] || el.kind

  if (el.parentField === '__footer__') return kindLabel
  if (parentLabel) return `${parentLabel} ${kindLabel}`
  return kindLabel
}

// ── Editable Header Fields (for template preview area) ──────────────────
function EditableHeaderFields({ fields, onChange }) {
  return (
    <div style={{
      display: 'grid',
      gridTemplateColumns: '1fr 1fr',
      gap: '6px 12px',
      padding: '10px 12px',
      background: '#fefce8',
      border: '1px solid #fde68a',
      borderRadius: 6,
      marginBottom: 12,
    }}>
      <div style={{ gridColumn: '1 / -1', fontSize: 10, fontWeight: 600, color: '#92400e', textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: 2 }}>
        Header Fields (editable)
      </div>
      {Object.entries(fields).map(([key, value]) => (
        <label key={key} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          <span style={{ fontSize: 10, fontWeight: 600, color: '#64748b' }}>{key}</span>
          <input
            type="text"
            value={value}
            onChange={(e) => onChange(key, e.target.value)}
            style={{
              padding: '4px 6px',
              borderRadius: 4,
              border: '1px solid #e2e8f0',
              fontSize: 11,
              fontFamily: 'inherit',
              color: '#374151',
              background: 'white',
            }}
          />
        </label>
      ))}
    </div>
  )
}

// ── Export logic: compute deltas and text changes ────────────────────────
function computeAdjustments(elements, originals) {
  const adj = {}
  elements.forEach((el) => {
    const orig = originals.find((o) => o.id === el.id)
    if (!orig) return
    const dx = Math.round(el.x - orig.x)
    const dy = Math.round(el.y - orig.y)
    const textChanged = el.text !== orig.text

    if (dx !== 0 || dy !== 0 || textChanged) {
      const entry = {}
      if (dx !== 0 || dy !== 0) {
        entry.dx = dx
        entry.dy = dy
      }
      if (textChanged) {
        entry.text = el.text
      }
      adj[el.id] = entry
    }
  })
  return adj
}

// ── Main Editor ────────────────────────────────────────────────────────
export default function SignatureLayoutEditor({ classification, jobId, templateName, numberingPattern, templateJsx, onConfirm, onSkip }) {
  const initElements = buildElementsFromClassification(classification)
  const [elements, setElements] = useState(initElements)
  const [originals] = useState(() => initElements.map((e) => ({ ...e })))
  const [selectedId, setSelectedId] = useState(null)
  const [editingId, setEditingId] = useState(null)
  const [zoom, setZoom] = useState(1)
  const [isSaving, setIsSaving] = useState(false)
  const canvasRef = useRef(null)
  const cleanupDragRef = useRef(null)

  // Header fields state for the template preview area
  const [headerFields, setHeaderFields] = useState(() => ({
    'Document Title': templateName || 'Document Template',
    'Customer': '{{customer_name}}',
    'Document No': numberingPattern || '{{document_number}}',
  }))

  const selected = elements.find((e) => e.id === selectedId) || null

  const handleMove = useCallback((id, x, y) => {
    setElements((prev) => prev.map((e) => (e.id === id ? { ...e, x, y } : e)))
  }, [])

  const handleUpdate = useCallback((id, axis, val) => {
    setElements((prev) => prev.map((e) => (e.id === id ? { ...e, [axis]: val } : e)))
  }, [])

  const handleTextChange = useCallback((id, text) => {
    setElements((prev) => prev.map((e) => (e.id === id ? { ...e, text } : e)))
  }, [])

  const handleReset = useCallback((id) => {
    const orig = originals.find((o) => o.id === id)
    if (orig) {
      setElements((prev) => prev.map((e) => (e.id === id ? { ...e, x: orig.x, y: orig.y } : e)))
    }
  }, [originals])

  const handleResetAll = useCallback(() => {
    setElements(originals.map((e) => ({ ...e })))
    setSelectedId(null)
    setEditingId(null)
  }, [originals])

  const handleStartEdit = useCallback((id) => {
    setEditingId(id)
    if (id) setSelectedId(id)
  }, [])

  const handleHeaderFieldChange = useCallback((key, value) => {
    setHeaderFields((prev) => ({ ...prev, [key]: value }))
  }, [])

  // ── Group drag for signature area container ────────────────────────
  const groupDragRef = useRef(null)
  const groupStartRef = useRef({ mx: 0, my: 0, positions: [] })

  const onGroupPointerDown = useCallback((e) => {
    // Only start group drag if the click target is the container itself (not a child element)
    if (e.target !== e.currentTarget) return
    e.preventDefault()
    setSelectedId(null)
    setEditingId(null)
    groupStartRef.current = {
      mx: e.clientX,
      my: e.clientY,
      positions: elements.map((el) => ({ id: el.id, x: el.x, y: el.y })),
    }
    e.currentTarget.setPointerCapture(e.pointerId)

    const target = e.currentTarget
    const move = (ev) => {
      const dx = (ev.clientX - groupStartRef.current.mx) / zoom
      const dy = (ev.clientY - groupStartRef.current.my) / zoom
      setElements((prev) => prev.map((el) => {
        const orig = groupStartRef.current.positions.find((p) => p.id === el.id)
        if (!orig) return el
        return { ...el, x: snap(orig.x + dx), y: snap(orig.y + dy) }
      }))
    }
    const up = () => {
      target.removeEventListener('pointermove', move)
      target.removeEventListener('pointerup', up)
      target.removeEventListener('pointercancel', up)
      cleanupDragRef.current = null
    }
    cleanupDragRef.current = () => {
      target.removeEventListener('pointermove', move)
      target.removeEventListener('pointerup', up)
      target.removeEventListener('pointercancel', up)
    }
    target.addEventListener('pointermove', move)
    target.addEventListener('pointerup', up)
    target.addEventListener('pointercancel', up)
  }, [elements, zoom])

  // Keyboard nudge
  useEffect(() => {
    const handler = (e) => {
      if (!selectedId) return
      // Don't nudge while editing text
      if (editingId) return
      const el = elements.find((el) => el.id === selectedId)
      if (!el) return
      const map = { ArrowUp: ['y', -GRID], ArrowDown: ['y', GRID], ArrowLeft: ['x', -GRID], ArrowRight: ['x', GRID] }
      const action = map[e.key]
      if (action) {
        e.preventDefault()
        handleUpdate(el.id, action[0], el[action[0]] + action[1])
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [selectedId, editingId, elements, handleUpdate])

  // Clean up any active drag listeners on unmount
  useEffect(() => {
    return () => { cleanupDragRef.current?.() }
  }, [])

  const adjustments = computeAdjustments(elements, originals)
  const hasChanges = Object.keys(adjustments).length > 0

  // Build header field changes for export
  const headerFieldChanges = {}
  const defaultHeaders = {
    'Document Title': templateName || 'Document Template',
    'Customer': '{{customer_name}}',
    'Document No': numberingPattern || '{{document_number}}',
  }
  Object.entries(headerFields).forEach(([key, value]) => {
    if (value !== defaultHeaders[key]) {
      headerFieldChanges[key] = value
    }
  })
  const hasHeaderChanges = Object.keys(headerFieldChanges).length > 0

  const [draftSaved, setDraftSaved] = useState(false)

  const handleSaveDraft = async () => {
    setIsSaving(true)
    try {
      const payload = {
        ...adjustments,
        ...(hasHeaderChanges ? { __header_fields__: headerFieldChanges } : {}),
      }
      const response = await fetch(
        `${FLASK_API_BASE_URL}/api/templates/jobs/${jobId}/layout-adjustments`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ ...payload, __draft__: true }),
        },
      )
      if (!response.ok) {
        const errData = await response.json().catch(() => ({}))
        throw new Error(errData.detail || `Failed to save draft (${response.status})`)
      }
      setDraftSaved(true)
      setTimeout(() => setDraftSaved(false), 2000)
    } catch (err) {
      console.error('Failed to save draft:', err)
    } finally {
      setIsSaving(false)
    }
  }

  const handleSaveAndContinue = async () => {
    setIsSaving(true)
    try {
      const payload = {
        ...adjustments,
        ...(hasHeaderChanges ? { __header_fields__: headerFieldChanges } : {}),
      }
      const response = await fetch(
        `${FLASK_API_BASE_URL}/api/templates/jobs/${jobId}/layout-adjustments`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        },
      )
      if (!response.ok) {
        const errData = await response.json().catch(() => ({}))
        throw new Error(errData.detail || `Failed to save adjustments (${response.status})`)
      }
      onConfirm(payload)
    } catch (err) {
      console.error('Failed to save layout adjustments:', err)
    } finally {
      setIsSaving(false)
    }
  }

  // Count total pending changes
  const totalChanges = Object.keys(adjustments).length + (hasHeaderChanges ? 1 : 0)

  return (
    <div className="relative flex h-full bg-gray-100 overflow-hidden" style={{ fontFamily: "'Segoe UI', system-ui, sans-serif" }}>
      {/* Canvas */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Top bar */}
        <div className="flex items-center justify-between px-4 py-2.5 bg-white border-b border-gray-200">
          <div className="flex items-center gap-2">
            <span className="font-bold text-sm text-gray-900">Adjust Signature Layout</span>
            {templateName && (
              <span className="text-xs text-gray-400 truncate max-w-[200px]">{templateName}</span>
            )}
          </div>
          <div className="flex items-center gap-2">
            {/* Zoom control */}
            <div className="flex items-center gap-1 bg-gray-100 rounded-md p-0.5">
              {[0.75, 1, 1.25, 1.5].map((z) => (
                <button key={z} onClick={() => setZoom(z)} className={`px-2 py-0.5 rounded text-[11px] transition-all ${
                  zoom === z
                    ? 'bg-white shadow-sm font-semibold text-gray-900'
                    : 'text-gray-500 hover:text-gray-700'
                }`}>{Math.round(z * 100)}%</button>
              ))}
            </div>

            <button onClick={handleResetAll} className="px-3 py-1.5 rounded-md border border-gray-200 bg-white text-[11px] text-gray-500 hover:text-gray-700 hover:border-gray-300 transition-colors">
              Reset All
            </button>

            <button
              onClick={handleSaveDraft}
              disabled={isSaving || !hasChanges && !hasHeaderChanges}
              className="px-3.5 py-1.5 rounded-md border border-gray-200 bg-white text-[11px] font-medium text-gray-600 hover:text-gray-900 hover:border-gray-300 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {isSaving ? 'Saving...' : draftSaved ? 'Saved!' : 'Save Draft'}
            </button>

            <button
              onClick={handleSaveAndContinue}
              disabled={isSaving}
              className="px-3.5 py-1.5 rounded-md border-none bg-[#8B5CF6] text-white text-[11px] font-semibold hover:bg-[#7C3AED] transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isSaving ? 'Saving...' : 'Confirm Layout'}
            </button>
          </div>
        </div>

        {/* Canvas area */}
        <div className="flex-1 overflow-auto flex justify-center px-8 py-4">
          {/* Outer wrapper sized to the scaled canvas so scrolling works correctly */}
          <div style={{ width: 820 * zoom + 120, minHeight: 0, position: 'relative', margin: '16px 0' }}>
            {/* Page mock — transform: scale for cross-browser zoom */}
            <div
              ref={canvasRef}
              onClick={() => { setSelectedId(null); setEditingId(null) }}
              style={{
                width: 820,
                background: 'white',
                borderRadius: 6,
                boxShadow: '0 2px 12px rgba(0,0,0,0.08)',
                padding: '40px 20px',
                position: 'relative',
                transform: `scale(${zoom})`,
                transformOrigin: 'top left',
              }}
            >
              {/* Context: real template preview (faded) or fallback mock */}
              {templateJsx ? (
                <>
                  {/* Editable header fields above the JSX preview */}
                  <EditableHeaderFields fields={headerFields} onChange={handleHeaderFieldChange} />
                  <div style={{ opacity: 0.25, marginBottom: 16, pointerEvents: 'none', overflow: 'hidden', maxHeight: 500, borderRadius: 4 }}>
                    <JsxPreview jsxCode={templateJsx} />
                  </div>
                </>
              ) : (
                <div style={{ marginBottom: 16 }}>
                  {/* Editable fallback mock header */}
                  <div style={{ textAlign: 'center', marginBottom: 12 }}>
                    <input
                      type="text"
                      value={headerFields['Document Title']}
                      onChange={(e) => handleHeaderFieldChange('Document Title', e.target.value)}
                      style={{
                        fontWeight: 700,
                        fontSize: 18,
                        letterSpacing: 3,
                        border: 'none',
                        outline: 'none',
                        textAlign: 'center',
                        background: 'transparent',
                        color: '#1e293b',
                        width: '100%',
                        borderBottom: '1px dashed #e2e8f0',
                        padding: '2px 0',
                      }}
                    />
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginBottom: 10, gap: 12 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 4, flex: 1 }}>
                      <span style={{ color: '#64748b', flexShrink: 0 }}>Customer:</span>
                      <input
                        type="text"
                        value={headerFields['Customer']}
                        onChange={(e) => handleHeaderFieldChange('Customer', e.target.value)}
                        style={{
                          border: 'none',
                          outline: 'none',
                          background: 'transparent',
                          fontSize: 11,
                          color: '#374151',
                          flex: 1,
                          borderBottom: '1px dashed #e2e8f0',
                          padding: '1px 0',
                        }}
                      />
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 4, flex: 1 }}>
                      <span style={{ color: '#64748b', flexShrink: 0 }}>No:</span>
                      <input
                        type="text"
                        value={headerFields['Document No']}
                        onChange={(e) => handleHeaderFieldChange('Document No', e.target.value)}
                        style={{
                          border: 'none',
                          outline: 'none',
                          background: 'transparent',
                          fontSize: 11,
                          color: '#374151',
                          flex: 1,
                          borderBottom: '1px dashed #e2e8f0',
                          padding: '1px 0',
                          textAlign: 'right',
                        }}
                      />
                    </div>
                  </div>
                  <div style={{ background: '#f1f5f9', height: 80, borderRadius: 4, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 10, color: '#94a3b8' }}>
                    [ Table Content ]
                  </div>
                </div>
              )}

              {/* Editable signature footer area — group-draggable */}
              <div
                ref={groupDragRef}
                onPointerDown={onGroupPointerDown}
                style={{
                  position: 'relative',
                  border: '2px dashed rgba(139, 92, 246, 0.2)',
                  borderRadius: 8,
                  minHeight: 260,
                  background: '#faf8ff',
                  backgroundImage: 'radial-gradient(circle, rgba(139, 92, 246, 0.08) 1px, transparent 1px)',
                  backgroundSize: '16px 16px',
                  padding: 16,
                  cursor: 'grab',
                }}>
                <div style={{
                  position: 'absolute', top: -10, left: 16,
                  background: '#f5f3ff', color: '#8B5CF6',
                  fontSize: 10, fontWeight: 600, padding: '2px 8px',
                  borderRadius: 4, letterSpacing: '0.04em',
                  pointerEvents: 'none',
                }}>
                  Signature Area — Drag background to move all, double-click text to edit
                </div>

                <div style={{ position: 'relative', marginTop: 8 }}>
                  <AlignmentGuides elements={elements} selectedId={selectedId} />
                  {elements.map((el) => (
                    <DragElement
                      key={el.id}
                      el={el}
                      selected={selectedId === el.id}
                      editing={editingId === el.id}
                      onSelect={setSelectedId}
                      onMove={handleMove}
                      onTextChange={handleTextChange}
                      onStartEdit={handleStartEdit}
                      zoom={zoom}
                    />
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Changes summary badge (bottom-right floating) */}
      {(hasChanges || hasHeaderChanges) && (
        <div className="absolute bottom-4 right-4 bg-white border border-gray-200 rounded-lg shadow-lg px-3.5 py-2.5 max-w-[240px] z-30">
          <div className="text-[10px] font-semibold text-gray-500 uppercase mb-1.5">
            Pending Changes ({totalChanges})
          </div>
          <div className="max-h-[100px] overflow-auto">
            {Object.entries(adjustments).map(([id, d]) => (
              <div key={id} className="text-[10px] text-gray-600 py-0.5 flex justify-between">
                <span className="truncate mr-2">{getElementDisplayName(id, elements, classification)}</span>
                <span className="font-mono text-gray-500 flex-shrink-0">
                  {(d.dx != null || d.dy != null) && `${(d.dx || 0) > 0 ? '+' : ''}${d.dx || 0}, ${(d.dy || 0) > 0 ? '+' : ''}${d.dy || 0}`}
                  {d.text != null && (d.dx != null || d.dy != null ? ' +txt' : 'txt')}
                </span>
              </div>
            ))}
            {hasHeaderChanges && (
              <div className="text-[10px] text-amber-600 py-0.5 flex justify-between">
                <span>Header Fields</span>
                <span className="font-mono">{Object.keys(headerFieldChanges).length} edited</span>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
