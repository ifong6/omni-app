import { useMemo, useRef, useEffect, useState, forwardRef, useImperativeHandle } from 'react'
import { transform } from 'sucrase'

/**
 * Compile JSX source → plain JS (React.createElement calls).
 */
function compileToJs(jsxCode) {
  try {
    return transform(jsxCode, {
      transforms: ['jsx'],
      jsxRuntime: 'classic',
      production: true,
    }).code
  } catch (err) {
    console.warn('[JsxPreview] Compilation failed:', err.message)
    return null
  }
}

/**
 * Scan for `props.xxx` references and build a placeholder props object.
 */
function buildPlaceholderProps(jsxCode) {
  const props = { interactive: false }
  const seen = new Set()

  for (const match of jsxCode.matchAll(/props\.(\w+)/g)) {
    const key = match[1]
    if (seen.has(key) || key === 'interactive') continue
    seen.add(key)

    if (key === 'items') {
      props.items = [
        { description: '{{item_description}}', quantity: 1, unit: '{{unit}}', unit_price: 0, amount: 0 },
      ]
    } else {
      props[key] = `{{${key}}}`
    }
  }

  return props
}

/**
 * Build a self-contained HTML document with Tailwind CDN + React.
 * Includes a postMessage listener for print commands from parent.
 */
function buildPreviewHtml(jsxCode, interactive = false) {
  const compiled = compileToJs(jsxCode)
  if (!compiled) return null

  const placeholderProps = buildPlaceholderProps(jsxCode)
  if (interactive) placeholderProps.interactive = true

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <script src="https://cdn.tailwindcss.com"><\/script>
  <script src="https://unpkg.com/react@18/umd/react.production.min.js"><\/script>
  <script src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js"><\/script>
  <style>
    body { margin: 0; padding: 24px; background: white; font-family: system-ui, -apple-system, sans-serif; }
    @media print {
      body { padding: 0; }
      @page { margin: 12mm; }
    }
  </style>
</head>
<body>
  <div id="root"></div>
  <script>
    // Listen for print command from parent
    window.addEventListener('message', function(e) {
      if (e.data === 'print') window.print();
    });

    // Mock SignatureField
    var SignatureField = function(p) {
      return React.createElement('div', {
        className: 'border border-dashed border-gray-300 rounded h-20 flex items-center justify-center text-sm text-gray-400'
      }, p.label || 'Signature');
    };

    // Compiled template
    ${compiled}

    // Stateful wrapper so editing works
    function App() {
      var ref = React.useState(${JSON.stringify(placeholderProps)});
      var props = ref[0];
      var setProps = ref[1];
      return React.createElement(Template, { props: props, setProps: setProps });
    }

    var root = ReactDOM.createRoot(document.getElementById('root'));
    root.render(React.createElement(App));
  <\/script>
</body>
</html>`
}

/**
 * JsxPreview — Renders template JSX inside an iframe with Tailwind CDN.
 *
 * Props:
 *   jsxCode: string — raw JSX source
 *   interactive: boolean — enable editing mode
 *
 * Ref methods:
 *   print() — trigger print on the iframe content
 */
const JsxPreview = forwardRef(function JsxPreview({ jsxCode, interactive = false }, ref) {
  const iframeRef = useRef(null)
  const [iframeHeight, setIframeHeight] = useState(800)

  useImperativeHandle(ref, () => ({
    print: () => {
      iframeRef.current?.contentWindow?.postMessage('print', '*')
    },
  }))

  const html = useMemo(() => {
    if (!jsxCode) return null
    return buildPreviewHtml(jsxCode, interactive)
  }, [jsxCode, interactive])

  // Auto-resize iframe to fit content
  useEffect(() => {
    if (!iframeRef.current) return
    const iframe = iframeRef.current

    const onLoad = () => {
      try {
        const body = iframe.contentDocument?.body
        if (body) {
          setIframeHeight(body.scrollHeight + 48)
        }
      } catch {
        // cross-origin — keep default
      }
    }

    iframe.addEventListener('load', onLoad)
    return () => iframe.removeEventListener('load', onLoad)
  }, [html])

  if (!html) {
    return (
      <div className="p-6 text-center">
        <p className="text-sm text-red-500 mb-2">Failed to compile JSX</p>
        <pre className="text-left text-xs bg-gray-50 p-4 rounded-lg overflow-auto max-h-[500px] border border-gray-200 text-gray-700 whitespace-pre-wrap">
          {jsxCode}
        </pre>
      </div>
    )
  }

  return (
    <iframe
      ref={iframeRef}
      srcDoc={html}
      className="w-full border-0 bg-white"
      style={{ minHeight: `${iframeHeight}px`, display: 'block' }}
      title="Template Preview"
      sandbox="allow-scripts allow-popups"
    />
  )
})

export default JsxPreview
