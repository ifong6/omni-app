import { useCallback, useEffect, useMemo, useRef, forwardRef, useImperativeHandle } from 'react'
import { transform } from 'sucrase'

/**
 * Compile JSX source → plain JS (React.createElement calls).
 */
function compileToJs(jsxCode) {
  try {
    // Convert {{placeholder}} in JSX text children to {"{{placeholder}}"} so
    // Sucrase doesn't parse the double-braces as a JSX expression + object literal.
    // Negative lookbehind/lookahead for quotes avoids breaking string literals like '{{content}}'.
    const sanitized = jsxCode
      .replace(/(?<!')(?<!")\{\{(\w+)\}\}(?!')(?!")/g, '{"{{$1}}"}')
      .replace(/^export\s+default\s+function\s+Template/m, 'function Template')
      .replace(/^export\s+const\s+Template/m, 'const Template')
      .replace(/^export\s+default\s+Template\b.*$/m, '');
    const result = transform(sanitized, {
      transforms: ['jsx'],
      jsxRuntime: 'classic',
      production: true,
    }).code
    return result;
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
    } else if (key === 'signature_map') {
      props.signature_map = {}
    } else if (key === 'logo_map') {
      props.logo_map = {}
    } else {
      props[key] = `{{${key}}}`
    }
  }

  return props
}

/**
 * Build a self-contained HTML document with Tailwind CDN + React.
 * Includes a postMessage listener for print commands and layout adjustments.
 */
function buildPreviewHtml(jsxCode, interactive = false, fitToHeight = false, schemaDefaults = null) {
  const compiled = compileToJs(jsxCode)
  if (!compiled) return null

  const placeholderProps = buildPlaceholderProps(jsxCode)

  // Merge schema defaults — apply real values from the schema over the
  // generic {{placeholder}} markers from buildPlaceholderProps.
  if (schemaDefaults && typeof schemaDefaults === 'object') {
    for (const [key, val] of Object.entries(schemaDefaults)) {
      if (val === undefined || val === null) continue
      // Never let schema defaults override the interactive flag — it's
      // controlled exclusively by the parent component's prop.
      if (key === 'interactive') continue
      // Always apply non-string types (arrays, objects, booleans)
      if (typeof val !== 'string') { placeholderProps[key] = val; continue }
      // For strings: apply if not a {{placeholder}} marker (real values like
      // "TAI WAI KIT", remarks text, numbering patterns, etc.)
      if (!val.startsWith('{{')) placeholderProps[key] = val
    }
  }

  // Set interactive AFTER schema merge so it can never be overridden
  if (interactive) placeholderProps.interactive = true

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <script>
    window.onerror = function(msg, url, lineNo, columnNo, error) {
      window.parent.postMessage({ type: 'iframe-error', message: msg, stack: error ? error.stack : '' }, '*');
      return false;
    };
  </script>
  <script src="https://cdn.tailwindcss.com"><\/script>
  <script src="https://unpkg.com/react@18/umd/react.production.min.js"><\/script>
  <script src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js"><\/script>
  <script src="https://cdn.jsdelivr.net/npm/signature_pad@4.1.7/dist/signature_pad.umd.min.js"><\/script>
  <style>
    body { margin: 0; padding: 24px 0; background: #e8e8e8; }
    /* Templates use Tailwind's \`font-sans\`, whose default stack has NO CJK font.
       On screen Chrome falls back per-glyph to a CJK font, but the print/PDF
       pipeline does not — so Chinese prints blank. Force a stack that keeps the
       Latin fonts first (unchanged look) and APPENDS real CJK fonts, so every
       glyph has an explicit font in both screen and print. !important + #root
       beats Tailwind's runtime-injected \`.font-sans\`. */
    #root, #root * {
      font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto,
                   "Helvetica Neue", Arial, "Noto Sans",
                   "PingFang SC", "PingFang TC", "Microsoft JhengHei",
                   "Microsoft YaHei", "Hiragino Sans GB", "Heiti TC",
                   "Noto Sans TC", "Noto Sans SC", "Noto Sans CJK TC",
                   sans-serif !important;
    }
    /* A4 paper — enforced globally so every template renders at the same size/scale */
    #root {
      width: 210mm;
      min-height: 297mm;
      margin: 0 auto;
      background: white;
      padding: 15mm;
      box-shadow: 0 2px 8px rgba(0,0,0,0.15);
      box-sizing: border-box;
    }
    input, textarea {
      background: transparent;
      border: none;
      outline: none;
      font: inherit;
      color: inherit;
      width: 100%;
      padding: 0;
    }
    input:focus, textarea:focus {
      border-bottom: 1px dashed #3b82f6;
      background: rgba(59, 130, 246, 0.03);
    }
    input[data-ghost="true"] {
      pointer-events: none;
      background: transparent;
      border: none;
      outline: none;
      box-shadow: none;
    }
    /* Layout-mode visual indicators (applied via JS) */
    [data-layout-id].__layout-active {
      outline: 2px dashed rgba(59,130,246,0.45) !important;
      outline-offset: 3px !important;
      cursor: grab !important;
      border-radius: 3px;
    }
    [data-layout-id].__layout-active:active {
      cursor: grabbing !important;
      outline-color: #3b82f6 !important;
      z-index: 100 !important;
      position: relative;
    }
    .__layout-badge {
      position: fixed; top: 10px; left: 50%; transform: translateX(-50%);
      background: #3b82f6; color: white; font-size: 11px; padding: 5px 16px;
      border-radius: 20px; font-family: system-ui; z-index: 9999;
      pointer-events: none; font-weight: 500;
      box-shadow: 0 2px 8px rgba(59,130,246,0.3);
    }
    @media print {
      /* Neutralize the fitToHeight inline transform (screen-only) so print
         renders at true A4 size instead of the shrunk/clipped on-screen scale. */
      body {
        padding: 0 !important;
        margin: 0 !important;
        background: white !important;
        transform: none !important;
        transform-origin: top left !important;
        width: auto !important;
        overflow: visible !important;
        -webkit-print-color-adjust: exact;
        print-color-adjust: exact;
      }
      /* Print the sheet at its true A4 design size (210mm wide, 15mm inner
         margins) so the layout matches the on-screen page and fits one page.
         Reflowing to a narrower column (width:auto) is what pushed it to 2 pages. */
      #root {
        width: 210mm;
        min-height: 0;
        margin: 0 auto;
        padding: 15mm;
        box-shadow: none;
      }
      @page { size: A4; margin: 0; }
      input, textarea { border: none !important; background: none !important; }
      [data-layout-id].__layout-active { outline: none !important; }
      .__layout-badge { display: none !important; }
    }
  </style>
</head>
<body>
  <div id="root"></div>
  <script>
    // ── Layout Adjustment System ──────────────────────────────────────
    var __adj = {};
    var __layoutMode = false;
    var __layoutCleanup = null;
    var GRID = 4;

    function __snap(v) { return Math.round(v / GRID) * GRID; }

    function __applyAdj() {
      var els = document.querySelectorAll('[data-layout-id]');
      els.forEach(function(el) {
        var id = el.getAttribute('data-layout-id');
        var d = __adj[id];
        if (d && (d.dx || d.dy)) {
          el.style.transform = 'translate(' + (d.dx||0) + 'px, ' + (d.dy||0) + 'px)';
        } else {
          el.style.transform = '';
        }
      });
    }

    function __enableLayout() {
      if (__layoutMode) return;
      __layoutMode = true;

      // Disable inputs so dragging doesn't trigger focus
      var inputs = document.querySelectorAll('input, textarea, button, canvas');
      inputs.forEach(function(el) { el.style.pointerEvents = 'none'; });

      var draggables = document.querySelectorAll('[data-layout-id]');
      var handlers = [];

      draggables.forEach(function(el) {
        var id = el.getAttribute('data-layout-id');
        var curr = __adj[id] || { dx: 0, dy: 0 };
        var dx = curr.dx || 0;
        var dy = curr.dy || 0;

        el.classList.add('__layout-active');
        el.title = id;

        var handler = function(e) {
          e.preventDefault();
          e.stopPropagation();
          el.setPointerCapture(e.pointerId);

          var startMx = e.clientX, startMy = e.clientY;
          var startDx = dx, startDy = dy;

          var onMove = function(ev) {
            dx = __snap(startDx + (ev.clientX - startMx));
            dy = __snap(startDy + (ev.clientY - startMy));
            el.style.transform = 'translate(' + dx + 'px, ' + dy + 'px)';
          };

          var onUp = function() {
            el.removeEventListener('pointermove', onMove);
            el.removeEventListener('pointerup', onUp);

            // Persist locally
            if (!__adj[id]) __adj[id] = {};
            __adj[id].dx = dx;
            __adj[id].dy = dy;

            // Notify parent
            window.parent.postMessage({
              type: 'layout-adjustment',
              id: id,
              dx: dx,
              dy: dy
            }, '*');
          };

          el.addEventListener('pointermove', onMove);
          el.addEventListener('pointerup', onUp);
        };

        el.addEventListener('pointerdown', handler);
        handlers.push({ el: el, handler: handler });
      });

      // Floating badge
      var badge = document.createElement('div');
      badge.id = '__layout_badge';
      badge.className = '__layout-badge';
      badge.textContent = '\\u2726 Drag elements to adjust position';
      document.body.appendChild(badge);

      __layoutCleanup = function() {
        handlers.forEach(function(h) {
          h.el.removeEventListener('pointerdown', h.handler);
          h.el.classList.remove('__layout-active');
          h.el.title = '';
        });
        inputs.forEach(function(el) { el.style.pointerEvents = ''; });
        var b = document.getElementById('__layout_badge');
        if (b) b.remove();
      };
    }

    function __disableLayout() {
      if (!__layoutMode) return;
      __layoutMode = false;
      if (__layoutCleanup) { __layoutCleanup(); __layoutCleanup = null; }
    }

    // ── Shrink-to-fit one page ───────────────────────────────────────
    // #root is a fixed 210mm-wide sheet, so scrollHeight is the true content
    // height. If it exceeds one A4 page, shrink it just enough for print/PDF to
    // stay a single page. Uses CSS \`zoom\` (not \`transform: scale\`, which only
    // scales visually and leaves the layout box — and page count — unchanged).
    function __fitOnePage() {
      var root = document.getElementById('root');
      if (!root) return;
      root.style.zoom = '';
      // Target height slightly under one A4 page so sub-pixel rounding can't
      // tip a full-height sheet onto a 2nd page.
      var target = 297 * (96 / 25.4) - 8; // ~2mm safety
      if (root.scrollHeight > target) {
        root.style.zoom = String(target / root.scrollHeight);
      }
    }
    function __resetFit() {
      var root = document.getElementById('root');
      if (root) root.style.zoom = '';
    }
    window.addEventListener('beforeprint', __fitOnePage);
    window.addEventListener('afterprint', __resetFit);

    // ── Message listener ─────────────────────────────────────────────
    window.addEventListener('message', function(e) {
      if (e.data === 'print') { __fitOnePage(); window.print(); setTimeout(__resetFit, 500); return; }
      if (e.data === 'enable-layout') { __enableLayout(); return; }
      if (e.data === 'disable-layout') { __disableLayout(); return; }
      if (e.data && e.data.type === 'set-adjustments') {
        __adj = e.data.adjustments || {};
        __applyAdj();
        // Re-sync drag state if layout mode is on
        if (__layoutMode) { __disableLayout(); __enableLayout(); }
        return;
      }
      if (e.data && e.data.type === 'get-props') {
        // Send current props back to parent
        window.parent.postMessage({
          type: 'props-response',
          requestId: e.data.requestId,
          props: currentProps
        }, '*');
        return;
      }
    });

    // SignatureField — real canvas-based signing pad using signature_pad library
    var SignatureField = function(p) {
      var fieldKey = p.fieldKey;
      var label = p.label || "";
      var props = p.props;
      var setProps = p.setProps;
      var height = p.height || 96;
      var className = p.className || "";

      var canvasRef = React.useRef(null);
      var padRef = React.useRef(null);
      var savedValue = ((props.signature_map || {})[fieldKey]) || "";

      React.useEffect(function() {
        if (!props.interactive || !canvasRef.current || typeof SignaturePad === "undefined") {
          return undefined;
        }

        var canvas = canvasRef.current;

        var resizeCanvas = function() {
          var ratio = Math.max(window.devicePixelRatio || 1, 1);
          var width = canvas.offsetWidth || (canvas.parentElement ? canvas.parentElement.offsetWidth : 300) || 300;
          var existingValue = padRef.current && !padRef.current.isEmpty()
            ? padRef.current.toDataURL("image/png")
            : savedValue;

          canvas.width = width * ratio;
          canvas.height = height * ratio;
          canvas.style.width = width + "px";
          canvas.style.height = height + "px";

          var context = canvas.getContext("2d");
          if (context) { context.setTransform(ratio, 0, 0, ratio, 0, 0); }

          if (padRef.current) { padRef.current.off(); }

          var pad = new SignaturePad(canvas, {
            minWidth: 0.8, maxWidth: 2.2,
            penColor: "black",
            backgroundColor: "rgba(255,255,255,0)"
          });

          // Fix: signature_pad v4.1.7 mouseup handler checks event.buttons === 1
          // which is always false during mouseup (buttons is 0 after release).
          // On macOS Safari/trackpad the library detects "iOS" and falls back to
          // mouse events, so strokes never end.  Patch with a working handler.
          var patchedMouseUp = function(e) {
            if (pad._drawingStroke) { pad._strokeEnd(e); }
          };
          canvas.ownerDocument.addEventListener("mouseup", patchedMouseUp);
          pad.__patchedMouseUp = patchedMouseUp;

          pad.addEventListener("endStroke", function() {
            if (pad.isEmpty()) return;
            setProps(function(prev) {
              return Object.assign({}, prev, {
                signature_map: Object.assign({}, prev.signature_map || {}, (function() {
                  var o = {}; o[fieldKey] = pad.toDataURL("image/png"); return o;
                })())
              });
            });
          });

          padRef.current = pad;

          if (existingValue) {
            try { pad.fromDataURL(existingValue); } catch(e) { console.warn("Failed to restore signature", e); }
          }
        };

        // Delay initialization slightly to ensure canvas has layout dimensions
        // (useEffect runs before browser paint in some cases)
        var initTimer = setTimeout(resizeCanvas, 50);
        window.addEventListener("resize", resizeCanvas);

        return function() {
          clearTimeout(initTimer);
          window.removeEventListener("resize", resizeCanvas);
          if (padRef.current) {
            if (padRef.current.__patchedMouseUp) {
              canvas.ownerDocument.removeEventListener("mouseup", padRef.current.__patchedMouseUp);
            }
            padRef.current.off();
            padRef.current = null;
          }
        };
      }, [fieldKey, height, props.interactive]);

      var clearSignature = function() {
        if (padRef.current) { padRef.current.clear(); }
        setProps(function(prev) {
          var nextMap = Object.assign({}, prev.signature_map || {});
          delete nextMap[fieldKey];
          return Object.assign({}, prev, { signature_map: nextMap });
        });
      };

      // Non-interactive: show saved signature or placeholder
      if (!props.interactive) {
        var boxStyle = savedValue
          ? { border: "1px solid transparent", borderRadius: "6px", height: height + "px", position: "relative", background: "#fff" }
          : { border: "1px solid transparent", borderRadius: "6px", height: height + "px", position: "relative" };
        return React.createElement('div', { className: className, style: { marginBottom: "4px" } },
          React.createElement('div', { style: boxStyle },
            savedValue
              ? React.createElement('img', { src: savedValue, alt: label || fieldKey, style: { width: "100%", height: "100%", objectFit: "contain", display: "block", padding: "4px", boxSizing: "border-box" } })
              : React.createElement('div', { style: { width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", color: "#c0c7d0", fontSize: "13px", gap: "6px" } },
                  React.createElement('span', { style: { fontSize: "18px" } }, "\u270D"),
                  React.createElement('span', null, label || "Signature")
                )
          ),
          null
        );
      }

      // Interactive: canvas + clear button
      return React.createElement('div', { className: className, style: { marginBottom: "4px" } },
        React.createElement('div', { style: { border: "1px dashed #93c5fd", borderRadius: "6px", height: height + "px", position: "relative", background: "#f0f7ff" } },
          React.createElement('canvas', { ref: canvasRef, style: { width: "100%", height: "100%", display: "block", touchAction: "none", cursor: "crosshair" } })
        ),
        React.createElement('div', { style: { textAlign: "right", marginTop: "4px" } },
          React.createElement('button', {
            type: "button", onClick: clearSignature,
            style: { fontSize: "11px", color: "#6b7280", background: "#fff", border: "1px solid #e5e7eb", borderRadius: "4px", cursor: "pointer", padding: "2px 8px", lineHeight: "1.4" }
          }, "Clear")
        ),
        label ? React.createElement('div', { style: { textAlign: "center", fontSize: "12px", color: "#6b7280" } }, label) : null
      );
    };

    // LogoUploader — image upload for company seals / logos
    var LogoUploader = function(p) {
      var fieldKey = p.fieldKey;
      var props = p.props;
      var setProps = p.setProps;
      var className = p.className || "";

      var fileRef = React.useRef(null);
      var savedUrl = ((props.logo_map || {})[fieldKey]) || "";
      var cleanClass = savedUrl
        ? className.replace(/border-\\S*/g, "").replace(/rounded\\S*/g, "").trim()
        : className;

      var handleFile = function(e) {
        var file = e.target.files[0];
        if (!file) return;
        var reader = new FileReader();
        reader.onload = function() {
          setProps(function(prev) {
            var nextMap = Object.assign({}, prev.logo_map || {});
            nextMap[fieldKey] = reader.result;
            return Object.assign({}, prev, { logo_map: nextMap });
          });
        };
        reader.readAsDataURL(file);
      };

      return React.createElement('div', { className: cleanClass, style: { position: "relative" } },
        savedUrl
          ? React.createElement('div', { style: { position: "relative", display: "inline-block" } },
              React.createElement('img', { src: savedUrl, alt: fieldKey, style: { width: "100%", objectFit: "contain", display: "block" } }),
              props.interactive
                ? React.createElement('button', {
                    type: "button",
                    onClick: function() {
                      setProps(function(prev) {
                        var next = Object.assign({}, prev.logo_map || {});
                        delete next[fieldKey];
                        return Object.assign({}, prev, { logo_map: next });
                      });
                    },
                    style: { position: "absolute", top: 2, right: 2, background: "rgba(0,0,0,0.5)", color: "#fff", border: "none", borderRadius: "50%", width: 20, height: 20, fontSize: 12, cursor: "pointer", lineHeight: "18px", textAlign: "center" }
                  }, "\\u00d7")
                : null
            )
          : React.createElement('div', {
              onClick: function() { if (props.interactive && fileRef.current) fileRef.current.click(); },
              style: { width: "100%", height: "100%", minHeight: 48, border: "2px dashed #d1d5db", borderRadius: 6, display: "flex", alignItems: "center", justifyContent: "center", cursor: props.interactive ? "pointer" : "default", color: "#9ca3af", fontSize: 12 }
            }, props.interactive ? "Click to insert logo" : "Logo"),
        React.createElement('input', { ref: fileRef, type: "file", accept: "image/*", onChange: handleFile, style: { display: "none" } })
      );
    };

    // Compiled template
    ${compiled}

    // Stateful wrapper so editing works
    var currentProps = null; // Store current props for parent access
    function App() {
      var ref = React.useState(${JSON.stringify(placeholderProps)});
      var props = ref[0];
      var setProps = ref[1];
      currentProps = props; // Update global reference
      return React.createElement(Template, { props: props, setProps: setProps });
    }

    var root = ReactDOM.createRoot(document.getElementById('root'));
    root.render(React.createElement(App));

    // Signal parent that iframe content is ready
    requestAnimationFrame(function() {
      setTimeout(function() {
        window.parent.postMessage({ type: 'iframe-ready' }, '*');
      }, 100);
    });
    ${fitToHeight && !interactive ? `
    // Zoom-to-fit: scale body so the A4 page fits the viewport (by width or height).
    // Skipped in interactive/edit mode: a body transform breaks signature_pad's
    // pointer-to-canvas coordinate mapping (strokes get compressed/offset).
    requestAnimationFrame(function() {
      setTimeout(function() {
        var el = document.getElementById('root');
        var contentH = el.scrollHeight + 48; // body padding top+bottom
        var contentW = el.offsetWidth;
        var viewH = window.innerHeight;
        var viewW = window.innerWidth;
        var scaleH = (contentH > 0) ? viewH / contentH : 1;
        var scaleW = (contentW > 0) ? viewW / contentW : 1;
        var scale = Math.min(scaleH, scaleW, 1);
        if (scale < 1) {
          document.body.style.transformOrigin = 'top left';
          document.body.style.transform = 'scale(' + scale + ')';
          document.body.style.width = (100 / scale) + '%';
          document.body.style.overflow = 'hidden';
        }
      }, 150);
    });` : ''}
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
 *   layoutMode: boolean — enable drag-to-adjust mode
 *   layoutAdjustments: object — stored { layoutId → { dx, dy } }
 *   onLayoutAdjust: (id, dx, dy) => void — called when user drags an element
 *
 * Ref methods:
 *   print() — trigger print on the iframe content
 */
const JsxPreview = forwardRef(function JsxPreview({
  jsxCode,
  interactive = false,
  fitToHeight = false,
  schemaDefaults = null,
  layoutMode = false,
  layoutAdjustments = null,
  onLayoutAdjust = null,
  onLayoutReset = null,
}, ref) {
  const iframeRef = useRef(null)
  const iframeReady = useRef(false)
  const pendingMessages = useRef([])

  useImperativeHandle(ref, () => ({
    print: () => {
      iframeRef.current?.contentWindow?.postMessage('print', '*')
    },
    enableLayout: () => {
      iframeRef.current?.contentWindow?.postMessage('enable-layout', '*')
    },
    disableLayout: () => {
      iframeRef.current?.contentWindow?.postMessage('disable-layout', '*')
    },
    getProps: () => {
      return new Promise((resolve) => {
        const requestId = `props-${Date.now()}-${Math.random()}`
        const handler = (e) => {
          if (e.data && e.data.type === 'props-response' && e.data.requestId === requestId) {
            window.removeEventListener('message', handler)
            resolve(e.data.props)
          }
        }
        window.addEventListener('message', handler)
        // Send request with timeout fallback
        iframeRef.current?.contentWindow?.postMessage({ type: 'get-props', requestId }, '*')
        setTimeout(() => {
          window.removeEventListener('message', handler)
          resolve(null)
        }, 1000)
      })
    },
  }))

  // Send a message to the iframe, queuing if not ready yet
  const sendToIframe = useCallback((msg) => {
    const win = iframeRef.current?.contentWindow
    if (!win) return
    if (iframeReady.current) {
      win.postMessage(msg, '*')
    } else {
      pendingMessages.current.push(msg)
    }
  }, [])

  // Listen for messages FROM the iframe
  useEffect(() => {
    const handler = (e) => {
      if (!e.data || typeof e.data !== 'object') return

      // Iframe ready — flush queued messages
      if (e.data.type === 'iframe-ready') {
        iframeReady.current = true
        const win = iframeRef.current?.contentWindow
        if (win) {
          pendingMessages.current.forEach((msg) => win.postMessage(msg, '*'))
          pendingMessages.current = []
        }
        return
      }

      // Layout adjustment from drag
      if (e.data.type === 'layout-adjustment' && onLayoutAdjust) {
        onLayoutAdjust(e.data.id, e.data.dx, e.data.dy)
      }

      // Layout reset from iframe FAB
      if (e.data.type === 'layout-reset' && onLayoutReset) {
        onLayoutReset()
      }

      if (e.data.type === 'iframe-error') {
        console.error('[JsxPreview iframe error]', e.data.message, e.data.stack)
      }

    }
    window.addEventListener('message', handler)
    return () => window.removeEventListener('message', handler)
  }, [onLayoutAdjust, onLayoutReset])

  // Reset ready flag when HTML changes (iframe reloads)
  const html = useMemo(() => {
    if (!jsxCode) return null
    iframeReady.current = false
    pendingMessages.current = []
    return buildPreviewHtml(jsxCode, interactive, fitToHeight, schemaDefaults)
  }, [jsxCode, interactive, fitToHeight, schemaDefaults])

  // Send layout mode toggle to iframe
  useEffect(() => {
    sendToIframe(layoutMode ? 'enable-layout' : 'disable-layout')
  }, [layoutMode, sendToIframe])

  // Send stored adjustments to iframe
  useEffect(() => {
    if (layoutAdjustments && Object.keys(layoutAdjustments).length > 0) {
      sendToIframe({ type: 'set-adjustments', adjustments: layoutAdjustments })
    }
  }, [layoutAdjustments, sendToIframe])

  // When iframe becomes ready, push current state
  useEffect(() => {
    const handler = (e) => {
      if (e.data?.type === 'iframe-ready') {
        const win = iframeRef.current?.contentWindow
        if (!win) return
        // Apply stored adjustments
        if (layoutAdjustments && Object.keys(layoutAdjustments).length > 0) {
          win.postMessage({ type: 'set-adjustments', adjustments: layoutAdjustments }, '*')
        }
        // Restore layout mode if active
        if (layoutMode) {
          // Small delay so adjustments apply first
          setTimeout(() => win.postMessage('enable-layout', '*'), 50)
        }
      }
    }
    window.addEventListener('message', handler)
    return () => window.removeEventListener('message', handler)
  }, [layoutMode, layoutAdjustments])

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
      style={fitToHeight ? { height: '100%', display: 'block' } : { minHeight: '800px', display: 'block' }}
      title="Template Preview"
      sandbox="allow-scripts allow-modals"
    />
  )
})

export default JsxPreview
