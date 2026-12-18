import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'

type HtmlEditorSplitProps = {
  value: string | null | undefined
  onChange?: (next: string) => void
  title?: string
  heightClassName?: string
  actions?: ReactNode
  readOnly?: boolean
  apiRef?: React.MutableRefObject<HtmlEditorSplitApi | null>
}

export type HtmlEditorSplitApi = {
  printPreview: () => void
  getHtml: () => string | null
}

type EditorMode = 'friendly' | 'html'

const EDITABLE_TAGS = new Set(['p', 'span', 'div', 'td', 'th', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'])

export default function HtmlEditorSplit({
  value,
  onChange,
  title = 'Edit HTML',
  heightClassName = 'h-[700px]',
  actions = null,
  readOnly = false,
  apiRef,
}: HtmlEditorSplitProps) {
  const safeValue = value ?? ''

  const [mode, setMode] = useState<EditorMode>('friendly')
  const iframeRef = useRef<HTMLIFrameElement | null>(null)

  const internalUpdateRef = useRef(false)
  const lastLoadedRef = useRef<string>('')
  const [iframeSrcDoc, setIframeSrcDoc] = useState(safeValue)

  const selectedElRef = useRef<HTMLElement | null>(null)
  const selectedPrevStyleRef = useRef<{ outline: string; outlineOffset: string }>({ outline: '', outlineOffset: '' })
  const selectedWasEditableRef = useRef<string | null>(null)
  const [selectedMeta, setSelectedMeta] = useState<{ tag: string; fieldKey?: string } | null>(null)
  const [selectedText, setSelectedText] = useState('')
  const [selectionHint, setSelectionHint] = useState<string | null>(null)
  const commitTimerRef = useRef<number | null>(null)

  const modeSubtitle = useMemo(() => {
    if (mode === 'friendly') {
      return 'Click text in the preview to edit it. Use simple controls — no HTML required.'
    }
    return 'Edit raw HTML and preview the result live.'
  }, [mode])

  const clearSelectedOutline = useCallback(() => {
    const prev = selectedElRef.current
    if (!prev) return
    try {
      prev.style.outline = selectedPrevStyleRef.current.outline || ''
      prev.style.outlineOffset = selectedPrevStyleRef.current.outlineOffset || ''

      if (selectedWasEditableRef.current === null) {
        prev.removeAttribute('contenteditable')
      } else {
        prev.setAttribute('contenteditable', selectedWasEditableRef.current)
      }
    } catch {
      // ignore
    }
  }, [])

  const focusEditableEl = useCallback((el: HTMLElement) => {
    try {
      el.focus({ preventScroll: true } as any)
      const doc = el.ownerDocument
      const range = doc.createRange()
      range.selectNodeContents(el)
      range.collapse(false)
      const sel = doc.getSelection()
      sel?.removeAllRanges()
      sel?.addRange(range)
    } catch {
      // ignore
    }
  }, [])

  const printPreview = useCallback(() => {
    const iframe = iframeRef.current
    const win = iframe?.contentWindow
    if (!win) return

    // Ensure any in-progress selection UI is not printed/saved.
    clearSelectedOutline()
    try {
      win.focus()
      win.print()
    } catch {
      // ignore
    }
  }, [clearSelectedOutline])

  const serializeIframeHtml = useCallback((): string | null => {
    const iframe = iframeRef.current
    const doc = iframe?.contentDocument
    if (!doc?.documentElement) return null

    const outer = doc.documentElement.outerHTML
    if (!outer) return null

    // Preserve a doctype for better browser rendering when downloaded/saved.
    return `<!DOCTYPE html>\n${outer}`
  }, [])

  const getHtml = useCallback(() => serializeIframeHtml(), [serializeIframeHtml])

  useEffect(() => {
    if (!apiRef) return
    apiRef.current = { printPreview, getHtml }
    return () => {
      apiRef.current = null
    }
  }, [apiRef, getHtml, printPreview])

  const commitToParent = useCallback(
    (opts?: { debounced?: boolean }) => {
      if (!onChange) return

      const run = () => {
        // Temporarily remove selection UI / editability from the DOM before serializing,
        // so we never persist `contenteditable` or selection outlines.
        const el = selectedElRef.current
        let restore: null | (() => void) = null
        if (el) {
          const prevOutline = el.style.outline
          const prevOutlineOffset = el.style.outlineOffset
          const prevEditable = el.getAttribute('contenteditable')
          restore = () => {
            el.style.outline = prevOutline
            el.style.outlineOffset = prevOutlineOffset
            if (prevEditable === null) el.removeAttribute('contenteditable')
            else el.setAttribute('contenteditable', prevEditable)
          }
          el.style.outline = selectedPrevStyleRef.current.outline || ''
          el.style.outlineOffset = selectedPrevStyleRef.current.outlineOffset || ''
          el.removeAttribute('contenteditable')
        }

        const next = serializeIframeHtml()

        if (restore) restore()
        if (next == null) return
        internalUpdateRef.current = true
        onChange(next)
      }

      if (opts?.debounced) {
        if (commitTimerRef.current) {
          window.clearTimeout(commitTimerRef.current)
        }
        commitTimerRef.current = window.setTimeout(run, 250)
        return
      }

      run()
    },
    [onChange, serializeIframeHtml]
  )

  const setSelectedElement = useCallback(
    (el: HTMLElement) => {
      clearSelectedOutline()

      selectedElRef.current = el
      try {
        selectedPrevStyleRef.current = {
          outline: el.style.outline || '',
          outlineOffset: el.style.outlineOffset || '',
        }
        selectedWasEditableRef.current = el.getAttribute('contenteditable')
        el.style.outline = '2px solid rgba(139, 92, 246, 0.95)'
        el.style.outlineOffset = '2px'
        if (!readOnly) {
          el.setAttribute('contenteditable', 'true')
          el.setAttribute('spellcheck', 'false')
          focusEditableEl(el)
        }
      } catch {
        // ignore
      }

      const tag = el.tagName.toLowerCase()
      const fieldKey = (el.getAttribute('data-field-key') || '').trim() || undefined
      setSelectedMeta({ tag, fieldKey })
      setSelectedText(el.textContent ?? '')

      if (fieldKey) {
        setSelectionHint(`This is an autofill field (${fieldKey}). Editing text here is safe.`)
      } else {
        setSelectionHint(null)
      }
    },
    [clearSelectedOutline, focusEditableEl, readOnly]
  )

  const pickEditableElement = useCallback((target: HTMLElement, rootBody: HTMLElement) => {
    let el: HTMLElement | null = target

    while (el && el !== rootBody) {
      const tag = el.tagName.toLowerCase()

      if (EDITABLE_TAGS.has(tag)) {
        const hasFieldKey = el.hasAttribute('data-field-key')
        const containsOtherFieldKeys = !hasFieldKey && !!el.querySelector?.('[data-field-key]')

        if (containsOtherFieldKeys) {
          // Don't allow editing a container that would wipe out anchors.
          return { el: null, reason: 'This section contains autofill fields. Click directly on the specific field text you want to edit.' }
        }

        const text = (el.textContent || '').trim()
        if (text.length === 0) {
          // Skip empty elements, keep walking up.
          el = el.parentElement
          continue
        }

        return { el, reason: null }
      }

      el = el.parentElement
    }

    return { el: null, reason: 'Click on a text area (like a title, label, or table cell) to edit it.' }
  }, [])

  const attachFriendlyListeners = useCallback(() => {
    const iframe = iframeRef.current
    const doc = iframe?.contentDocument
    const body = doc?.body
    if (!doc || !body) return () => {}

    const onInput = (e: Event) => {
      const t = e.target
      if (!(t instanceof HTMLElement)) return
      if (t !== selectedElRef.current) return
      setSelectedText(t.textContent ?? '')
      commitToParent({ debounced: true })
    }

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        const el = selectedElRef.current
        if (el) {
          el.blur()
        }
        clearSelectedOutline()
        selectedElRef.current = null
        setSelectedMeta(null)
        setSelectedText('')
        setSelectionHint(null)
      }
    }

    const onClick = (e: MouseEvent) => {
      if (readOnly) return
      const t = e.target
      if (!(t instanceof HTMLElement)) return
      if (t.tagName.toLowerCase() === 'a') {
        // Avoid navigation while editing.
        e.preventDefault()
      }

      const picked = pickEditableElement(t, body)
      if (!picked.el) {
        setSelectionHint(picked.reason)
        return
      }

      setSelectionHint(null)
      setSelectedElement(picked.el)
    }

    doc.addEventListener('click', onClick, true)
    doc.addEventListener('input', onInput, true)
    doc.addEventListener('keydown', onKeyDown, true)
    return () => {
      doc.removeEventListener('click', onClick, true)
      doc.removeEventListener('input', onInput, true)
      doc.removeEventListener('keydown', onKeyDown, true)
    }
  }, [clearSelectedOutline, commitToParent, pickEditableElement, readOnly, setSelectedElement])

  // Keep iframeSrcDoc stable in friendly mode to avoid losing selection.
  useEffect(() => {
    if (mode === 'html') {
      setIframeSrcDoc(safeValue)
      lastLoadedRef.current = safeValue
      return
    }

    if (internalUpdateRef.current) {
      internalUpdateRef.current = false
      lastLoadedRef.current = safeValue
      return
    }

    if (safeValue !== lastLoadedRef.current) {
      setIframeSrcDoc(safeValue)
      lastLoadedRef.current = safeValue
      clearSelectedOutline()
      selectedElRef.current = null
      setSelectedMeta(null)
      setSelectedText('')
      setSelectionHint(null)
    }
  }, [clearSelectedOutline, mode, safeValue])

  useEffect(() => {
    if (mode !== 'friendly') return

    const iframe = iframeRef.current
    const doc = iframe?.contentDocument
    if (!doc) return

    const cleanup = attachFriendlyListeners()
    return () => cleanup()
  }, [attachFriendlyListeners, mode, iframeSrcDoc])

  const applySelectedText = useCallback(
    (nextText: string) => {
      if (readOnly) return
      const el = selectedElRef.current
      if (!el) return

      // If this element contains nested anchors, do not allow wiping them out.
      const hasFieldKey = el.hasAttribute('data-field-key')
      const containsOtherFieldKeys = !hasFieldKey && !!el.querySelector?.('[data-field-key]')
      if (containsOtherFieldKeys) {
        setSelectionHint('This section contains autofill fields. Click directly on a specific field text to edit it.')
        return
      }

      el.textContent = nextText
      setSelectedText(nextText)
      commitToParent({ debounced: true })
    },
    [commitToParent, readOnly]
  )

  const applyStyle = useCallback(
    (mutate: (el: HTMLElement) => void) => {
      if (readOnly) return
      const el = selectedElRef.current
      if (!el) return
      mutate(el)
      commitToParent({ debounced: true })
    },
    [commitToParent, readOnly]
  )

  const addTextBlock = useCallback(() => {
    if (readOnly) return
    const iframe = iframeRef.current
    const doc = iframe?.contentDocument
    if (!doc?.body) return

    const p = doc.createElement('p')
    p.textContent = 'New text'
    p.style.marginTop = '12px'
    doc.body.appendChild(p)

    setSelectedElement(p)
    commitToParent()
  }, [commitToParent, readOnly, setSelectedElement])

  return (
    <div className="bg-white rounded-2xl border border-gray-200 overflow-hidden shadow-sm">
      <div className="flex items-center justify-between px-4 sm:px-6 py-4 border-b border-gray-100 bg-gray-50">
        <div>
          <h3 className="text-sm font-semibold text-gray-900">{title}</h3>
          <p className="text-xs text-gray-500 mt-0.5">{modeSubtitle}</p>
        </div>
        <div className="flex items-center gap-2">
          <div className="hidden sm:flex items-center rounded-xl bg-white border border-gray-200 p-1">
            <button
              type="button"
              onClick={() => setMode('friendly')}
              className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors ${
                mode === 'friendly' ? 'bg-purple-600 text-white' : 'text-gray-700 hover:bg-gray-50'
              }`}
            >
              Friendly
            </button>
            <button
              type="button"
              onClick={() => setMode('html')}
              className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors ${
                mode === 'html' ? 'bg-gray-900 text-white' : 'text-gray-700 hover:bg-gray-50'
              }`}
            >
              HTML
            </button>
          </div>
          {actions}
        </div>
      </div>

      {mode === 'html' ? (
        <div className={`grid grid-cols-1 lg:grid-cols-2 ${heightClassName}`}>
          <div className="border-b lg:border-b-0 lg:border-r border-gray-200 bg-white">
            <textarea
              value={safeValue}
              onChange={(e) => onChange?.(e.target.value)}
              readOnly={readOnly}
              spellCheck={false}
              className="w-full h-full p-4 font-mono text-xs sm:text-sm text-gray-900 bg-white outline-none resize-none"
              placeholder="<html>...</html>"
            />
          </div>

          <div className="bg-gray-50 p-4 overflow-auto">
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
              <iframe
                ref={iframeRef}
                srcDoc={iframeSrcDoc}
                className="w-full border-0"
                style={{ minHeight: '900px', height: '100%', display: 'block' }}
                title="HTML Preview"
                sandbox="allow-same-origin allow-modals"
              />
            </div>
          </div>
        </div>
      ) : (
        <div className={`grid grid-cols-1 lg:grid-cols-2 ${heightClassName}`}>
          <div className="border-b lg:border-b-0 lg:border-r border-gray-200 bg-white p-4">
            {readOnly && (
              <div className="mb-3 p-3 rounded-xl bg-yellow-50 border border-yellow-200 text-yellow-800 text-sm">
                This document is read-only.
              </div>
            )}

            <div className="flex items-center justify-between">
              <div className="text-sm font-semibold text-gray-900">Click-to-edit</div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={addTextBlock}
                  disabled={readOnly}
                  className="px-3 py-2 text-xs font-semibold rounded-lg bg-gray-100 text-gray-700 hover:bg-gray-200 disabled:opacity-50"
                >
                  Add text
                </button>
                <button
                  type="button"
                  onClick={() => {
                    clearSelectedOutline()
                    selectedElRef.current = null
                    setSelectedMeta(null)
                    setSelectedText('')
                    setSelectionHint(null)
                  }}
                  className="px-3 py-2 text-xs font-semibold rounded-lg bg-white text-gray-700 border border-gray-200 hover:bg-gray-50"
                >
                  Clear
                </button>
              </div>
            </div>

            {selectionHint && (
              <div className="mt-3 p-3 rounded-xl bg-gray-50 border border-gray-200 text-gray-700 text-sm">
                {selectionHint}
              </div>
            )}

            <div className="mt-4 space-y-4">
              <div className="p-4 rounded-2xl border border-gray-200 bg-white">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Selected</p>
                    <p className="text-sm font-semibold text-gray-900 mt-0.5">
                      {selectedMeta ? `${selectedMeta.tag}${selectedMeta.fieldKey ? ` (field: ${selectedMeta.fieldKey})` : ''}` : 'Nothing selected'}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => commitToParent()}
                    disabled={readOnly || !onChange}
                    className="px-3 py-2 text-xs font-semibold rounded-lg bg-gray-900 text-white hover:bg-black disabled:opacity-50"
                  >
                    Apply
                  </button>
                </div>

                <label className="block text-xs font-semibold text-gray-600 mt-4 mb-2">Text</label>
                <textarea
                  value={selectedText}
                  onChange={(e) => applySelectedText(e.target.value)}
                  disabled={!selectedMeta || readOnly}
                  rows={4}
                  className="w-full px-3 py-2 text-sm border border-gray-300 rounded-xl focus:ring-2 focus:ring-purple-500/30 focus:border-purple-400 outline-none resize-none disabled:bg-gray-50 disabled:text-gray-400"
                  placeholder="Click text in the preview, then edit here…"
                />

                <div className="mt-4 grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-gray-600 mb-2">Font size</label>
                    <select
                      disabled={!selectedMeta || readOnly}
                      onChange={(e) => {
                        const px = e.target.value
                        if (!px) return
                        applyStyle((el) => {
                          el.style.fontSize = `${px}px`
                        })
                      }}
                      className="w-full px-3 py-2 text-sm rounded-xl border border-gray-200 bg-white text-gray-900 disabled:bg-gray-50 disabled:text-gray-400"
                      defaultValue=""
                    >
                      <option value="" disabled>
                        Select…
                      </option>
                      {[12, 14, 16, 18, 20, 24, 28, 32].map((n) => (
                        <option key={n} value={n}>
                          {n}px
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-gray-600 mb-2">Text color</label>
                    <input
                      type="color"
                      disabled={!selectedMeta || readOnly}
                      onChange={(e) => applyStyle((el) => (el.style.color = e.target.value))}
                      className="w-full h-10 px-2 py-1 rounded-xl border border-gray-200 bg-white disabled:bg-gray-50"
                      defaultValue="#111827"
                    />
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={!selectedMeta || readOnly}
                    onClick={() =>
                      applyStyle((el) => {
                        const w = (el.style.fontWeight || '').toLowerCase()
                        el.style.fontWeight = w === '700' || w === 'bold' ? '' : '700'
                      })
                    }
                    className="px-3 py-2 text-xs font-semibold rounded-lg bg-gray-100 text-gray-700 hover:bg-gray-200 disabled:opacity-50"
                  >
                    Bold
                  </button>
                  <button
                    type="button"
                    disabled={!selectedMeta || readOnly}
                    onClick={() =>
                      applyStyle((el) => {
                        el.style.fontStyle = el.style.fontStyle === 'italic' ? '' : 'italic'
                      })
                    }
                    className="px-3 py-2 text-xs font-semibold rounded-lg bg-gray-100 text-gray-700 hover:bg-gray-200 disabled:opacity-50"
                  >
                    Italic
                  </button>
                  <button
                    type="button"
                    disabled={!selectedMeta || readOnly}
                    onClick={() =>
                      applyStyle((el) => {
                        const td = (el.style.textDecoration || '').toLowerCase()
                        el.style.textDecoration = td.includes('underline') ? '' : 'underline'
                      })
                    }
                    className="px-3 py-2 text-xs font-semibold rounded-lg bg-gray-100 text-gray-700 hover:bg-gray-200 disabled:opacity-50"
                  >
                    Underline
                  </button>

                  <div className="ml-auto flex items-center gap-2">
                    <button
                      type="button"
                      disabled={!selectedMeta || readOnly}
                      onClick={() => applyStyle((el) => (el.style.textAlign = 'left'))}
                      className="px-3 py-2 text-xs font-semibold rounded-lg bg-white text-gray-700 border border-gray-200 hover:bg-gray-50 disabled:opacity-50"
                    >
                      Left
                    </button>
                    <button
                      type="button"
                      disabled={!selectedMeta || readOnly}
                      onClick={() => applyStyle((el) => (el.style.textAlign = 'center'))}
                      className="px-3 py-2 text-xs font-semibold rounded-lg bg-white text-gray-700 border border-gray-200 hover:bg-gray-50 disabled:opacity-50"
                    >
                      Center
                    </button>
                    <button
                      type="button"
                      disabled={!selectedMeta || readOnly}
                      onClick={() => applyStyle((el) => (el.style.textAlign = 'right'))}
                      className="px-3 py-2 text-xs font-semibold rounded-lg bg-white text-gray-700 border border-gray-200 hover:bg-gray-50 disabled:opacity-50"
                    >
                      Right
                    </button>
                  </div>
                </div>

                <div className="mt-3">
                  <button
                    type="button"
                    disabled={!selectedMeta || readOnly}
                    onClick={() =>
                      applyStyle((el) => {
                        el.style.fontWeight = ''
                        el.style.fontStyle = ''
                        el.style.textDecoration = ''
                        el.style.fontSize = ''
                        el.style.color = ''
                        el.style.textAlign = ''
                      })
                    }
                    className="text-xs font-semibold text-gray-500 hover:text-gray-700 disabled:opacity-50"
                  >
                    Clear formatting
                  </button>
                </div>
              </div>

              <div className="text-xs text-gray-500">
                Tip: autofill areas are anchored by <span className="font-mono">data-field-key</span>. Friendly mode only edits text/styles and won’t remove those anchors.
              </div>
            </div>
          </div>

          <div className="bg-gray-50 p-4 overflow-auto">
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
              <iframe
                ref={iframeRef}
                srcDoc={iframeSrcDoc}
                className="w-full border-0"
                style={{ minHeight: '900px', height: '100%', display: 'block' }}
                title="HTML Preview"
                sandbox="allow-same-origin allow-modals"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export { HtmlEditorSplit as HtmlEditorSplit }


