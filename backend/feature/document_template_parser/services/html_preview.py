"""
Generate a standalone interactive HTML preview for a template JSX component.
"""

import json
import re
from pathlib import Path


def _serialize_default_prop(key: str, info: dict) -> str:
    prop_type = info.get("type", "string")

    if key == "interactive":
        return "false"

    if "default" in info:
        return json.dumps(info["default"], ensure_ascii=False)

    if key == "items":
        return json.dumps(
            [{"description": "", "quantity": 1, "unit": "", "unit_price": 0}],
            ensure_ascii=False,
        )

    if prop_type == "array":
        return "[]"
    if prop_type == "object":
        return "{}"
    if prop_type == "number":
        return "0"
    if prop_type == "boolean":
        return "true"

    return '""'


_PAGE_LEVEL_CLASSES = {
    "bg-white", "p-6", "p-8", "p-10", "mx-auto", "max-w-3xl",
    "w-[250mm]", "w-[868px]", "min-h-[297mm]", "max-w-[250mm]", "max-w-[868px]",
}


def _strip_page_classes_from_root(jsx: str) -> str:
    """Remove page-level Tailwind classes from the root element's className.

    Only searches after `return (` to find the actual root element, avoiding
    false matches on helper functions or inner components.
    """
    marker = 'className="'
    # Only search after return statement to find the root element
    return_idx = jsx.find('return (')
    if return_idx == -1:
        return_idx = jsx.find('return(')
    search_start = return_idx if return_idx != -1 else 0

    start = jsx.find(marker, search_start)
    if start == -1:
        return jsx
    start += len(marker)
    end = jsx.find('"', start)
    if end == -1:
        return jsx

    original = jsx[start:end]
    classes = original.split()
    filtered = [c for c in classes if c not in _PAGE_LEVEL_CLASSES]
    if len(filtered) == len(classes):
        return jsx  # nothing to strip
    return jsx[:start] + " ".join(filtered) + jsx[end:]


def _clean_jsx_for_browser(template_jsx: str) -> str:
    """
    Sanitize LLM-generated JSX so it runs inside a <script type="text/babel"> block.

    Handles:
      1. Strip ES-module `import` lines  (crash Babel standalone)
      2. Strip `export default` / `export {` lines
      3. Rename default-exported component to `Document` alias
    """
    _EXTERNAL_COMPONENTS = ("const SignatureField", "const LogoUploader")

    lines = template_jsx.splitlines()
    cleaned: list[str] = []
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        # Remove import statements
        if re.match(r'^import\s+', stripped):
            i += 1
            continue
        # Remove export { ... } statements
        if re.match(r'^export\s*\{', stripped):
            i += 1
            continue
        # Remove LLM-generated external component definitions — the preview
        # HTML provides its own SignatureField/LogoUploader implementations.
        if stripped.startswith(_EXTERNAL_COMPONENTS):
            depth = lines[i].count("{") - lines[i].count("}")
            i += 1
            while i < len(lines) and depth > 0:
                depth += lines[i].count("{") - lines[i].count("}")
                i += 1
            while i < len(lines) and lines[i].strip() == "":
                i += 1
            continue
        cleaned.append(lines[i])
        i += 1

    jsx = "\n".join(cleaned)
    # Convert `export default function X` → `const Document = function`
    jsx = re.sub(
        r'export\s+default\s+function\b',
        'const Document = function',
        jsx,
    )
    # Convert `export default X` → `const Document = X`
    jsx = re.sub(r'export\s+default\s+', 'const Document = ', jsx)

    # Strip page-level classes from the root div — the .page CSS wrapper already
    # provides background, padding, sizing, and centering. Without this cleanup
    # the template renders a white box inside a white box with double padding.
    jsx = _strip_page_classes_from_root(jsx)

    return jsx.strip()


def generate_html_preview(
    template_jsx: str, props_schema: dict, output_path: Path
) -> Path:
    props_js_lines = []
    for key, info in props_schema.get("properties", {}).items():
        props_js_lines.append(f"    {key}: {_serialize_default_prop(key, info)}")
    props_js = ",\n".join(props_js_lines)

    clean_jsx = _clean_jsx_for_browser(template_jsx)

    html = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8">
  <title>Interactive Template Preview</title>
  <script crossorigin src="https://unpkg.com/react@18/umd/react.development.js"></script>
  <script crossorigin src="https://unpkg.com/react-dom@18/umd/react-dom.development.js"></script>
  <script src="https://unpkg.com/@babel/standalone/babel.min.js"></script>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="https://cdn.jsdelivr.net/npm/signature_pad@4.1.7/dist/signature_pad.umd.min.js"></script>
  <style>
    body {{ margin: 0; padding: 20px; background: #e8e8e8;
           font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC",
                        system-ui, -apple-system, sans-serif; }}
    .page {{ background: white; box-shadow: 0 2px 8px rgba(0,0,0,0.15); width: 868px; min-height: 297mm; margin: 0 auto; padding: 15mm; }}
    .toolbar {{ position: sticky; top: 0; right: 0; margin-left: auto; width: fit-content;
                background: white; padding: 10px; border-radius: 8px;
                box-shadow: 0 2px 10px rgba(0,0,0,0.2); display: flex; gap: 10px; z-index: 1000; }}
    /* Ghost input styles — inputs that look like plain text */
    .ghost-input {{ background: transparent; border: none; outline: none; font: inherit; color: inherit; padding: 0; width: 100%; }}
    .ghost-input:focus {{ border-bottom: 1px solid #93c5fd; background: rgba(219,234,254,0.3); }}
    .btn {{ padding: 6px 12px; background: #3b82f6; color: white; border-radius: 4px; border: none; cursor: pointer; font-size: 14px; font-weight: bold; }}
    .btn:hover {{ background: #2563eb; }}
    .btn-print {{ background: #10b981; }}
    .interactive input, .interactive textarea {{ transition: background 0.2s; border: none; border-bottom: 1px dashed #cbd5e1; background: #fafafa; min-height: 1.5em; }}
    .interactive input:focus, .interactive textarea:focus {{ background: #eff6ff; outline: 2px solid #3b82f6; border-radius: 2px; }}
    .interactive input:hover, .interactive textarea:hover {{ background: #f0f4ff; }}
    @page {{ margin: 1.5cm; }}
    @media print {{
      body {{ padding: 0; background: white; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
      .toolbar {{ display: none; }}
      .page {{ box-shadow: none; margin: 0; padding: 0; }}
      input, textarea {{ background: transparent !important; outline: none !important; border: none !important; }}
      tr, .totals-block, footer, section {{ page-break-inside: avoid; }}
    }}
  </style>
</head>
<body>
  <div id="root"></div>

  <!-- Catch script/Babel errors BEFORE React mounts -->
  <script>
    window.onerror = function(msg, src, line, col, err) {{
      var root = document.getElementById("root");
      if (root && !root.dataset.hasError) {{
        root.dataset.hasError = "1";
        root.innerHTML =
          '<div style="margin:40px auto;max-width:800px;font-family:monospace">' +
          '<h2 style="color:#dc2626;margin-bottom:12px">Template Preview Error</h2>' +
          '<div style="background:#fef2f2;border:1px solid #fca5a5;border-radius:8px;padding:16px;white-space:pre-wrap;font-size:13px;color:#991b1b;overflow-x:auto">' +
          (msg || "Unknown error") + "\\n\\nLine: " + (line || "?") + ", Col: " + (col || "?") +
          (err && err.stack ? "\\n\\n" + err.stack : "") +
          '</div>' +
          '<p style="margin-top:12px;font-size:12px;color:#6b7280">Check the browser console for details.</p>' +
          '</div>';
      }}
    }};
  </script>

  <script type="text/babel">
    const {{ useState }} = React;

    /* ── shadcn/ui shims ──
       LLM-generated JSX uses shadcn Table components with Tailwind flex classes
       (e.g. "flex items-center justify-center").  Native <th>/<td> have
       display:table-cell which conflicts with flex.  So we render everything
       as <div> with display:table-* defaults, letting Tailwind flex override
       cleanly when present. */
    const Table       = ({{children, className = "", ...rest}}) => <div {{...rest}} className={{`table w-full ${{className}}`}} style={{{{ display: "table", width: "100%", borderCollapse: "collapse", ...rest.style }}}} >{{children}}</div>;
    const TableHeader = ({{children, className = "", ...rest}}) => <div {{...rest}} className={{className}} style={{{{ display: "table-header-group", ...rest.style }}}}>{{children}}</div>;
    const TableBody   = ({{children, className = "", ...rest}}) => <div {{...rest}} className={{className}} style={{{{ display: "table-row-group", ...rest.style }}}}>{{children}}</div>;
    const TableFooter = ({{children, className = "", ...rest}}) => <div {{...rest}} className={{className}} style={{{{ display: "table-footer-group", ...rest.style }}}}>{{children}}</div>;
    const TableRow    = ({{children, className = "", ...rest}}) => <div {{...rest}} className={{className}} style={{{{ display: "table-row", ...rest.style }}}}>{{children}}</div>;
    const TableHead   = ({{children, className = "", ...rest}}) => <div {{...rest}} className={{className}} style={{{{ display: "table-cell", verticalAlign: "middle", fontWeight: 600, padding: "8px", ...rest.style }}}}>{{children}}</div>;
    const TableCell   = ({{children, className = "", ...rest}}) => <div {{...rest}} className={{className}} style={{{{ display: "table-cell", verticalAlign: "middle", padding: "8px", ...rest.style }}}}>{{children}}</div>;
    const TableCaption = (p) => <div {{...p}} />;
    const Card        = (p) => <div {{...p}} />;
    const CardContent = (p) => <div {{...p}} />;
    const CardHeader  = (p) => <div {{...p}} />;
    const CardTitle   = (p) => <h3 {{...p}} />;
    const Separator   = (p) => <hr {{...p}} />;

    {clean_jsx}

    const SignatureField = ({{
      fieldKey,
      label = "",
      props,
      setProps,
      className = "",
      height = 96
    }}) => {{
      const canvasRef = React.useRef(null);
      const padRef = React.useRef(null);
      const savedValue = ((props.signature_map || {{}})[fieldKey]) || "";

      React.useEffect(() => {{
        if (!props.interactive || !canvasRef.current || typeof SignaturePad === "undefined") {{
          return undefined;
        }}

        const canvas = canvasRef.current;

        const resizeCanvas = () => {{
          const ratio = Math.max(window.devicePixelRatio || 1, 1);
          const width = canvas.offsetWidth || (canvas.parentElement ? canvas.parentElement.offsetWidth : 300) || 300;
          const existingValue = padRef.current && !padRef.current.isEmpty()
            ? padRef.current.toDataURL("image/png")
            : savedValue;

          canvas.width = width * ratio;
          canvas.height = height * ratio;
          canvas.style.width = `${{width}}px`;
          canvas.style.height = `${{height}}px`;

          const context = canvas.getContext("2d");
          if (context) {{
            context.setTransform(ratio, 0, 0, ratio, 0, 0);
          }}

          if (padRef.current) {{
            padRef.current.off();
          }}

          const pad = new SignaturePad(canvas, {{
            minWidth: 0.8,
            maxWidth: 2.2,
            penColor: "black",
            backgroundColor: "rgba(255,255,255,0)"
          }});

          pad.addEventListener("endStroke", () => {{
            if (pad.isEmpty()) {{
              return;
            }}
            setProps((prev) => ({{
              ...prev,
              signature_map: {{
                ...(prev.signature_map || {{}}),
                [fieldKey]: pad.toDataURL("image/png")
              }}
            }}));
          }});

          padRef.current = pad;

          if (existingValue) {{
            try {{
              pad.fromDataURL(existingValue);
            }} catch (error) {{
              console.warn("Failed to restore signature", error);
            }}
          }}
        }};

        resizeCanvas();
        window.addEventListener("resize", resizeCanvas);

        return () => {{
          window.removeEventListener("resize", resizeCanvas);
          if (padRef.current) {{
            padRef.current.off();
            padRef.current = null;
          }}
        }};
      }}, [fieldKey, height, props.interactive, savedValue, setProps]);

      const clearSignature = () => {{
        if (padRef.current) {{
          padRef.current.clear();
        }}
        setProps((prev) => {{
          const nextMap = {{ ...(prev.signature_map || {{}}) }};
          delete nextMap[fieldKey];
          return {{
            ...prev,
            signature_map: nextMap
          }};
        }});
      }};

      return (
        <div className={{className}} style={{{{ marginBottom: "4px" }}}}>
          <div style={{{{
            borderBottom: "1px solid #000",
            height: `${{height}}px`,
            position: "relative",
            background: props.interactive ? "#f5f5f5" : "transparent"
          }}}}>
            {{props.interactive ? (
              <canvas
                ref={{canvasRef}}
                data-signature-canvas="true"
                style={{{{ width: "100%", height: "100%", display: "block", touchAction: "none" }}}}
              />
            ) : savedValue ? (
              <img
                src={{savedValue}}
                alt={{label || fieldKey}}
                style={{{{ width: "100%", height: "100%", objectFit: "contain", display: "block" }}}}
              />
            ) : null}}
          </div>
          {{props.interactive ? (
            <div style={{{{ textAlign: "right" }}}}>
              <button
                type="button"
                onClick={{clearSignature}}
                style={{{{
                  fontSize: "11px",
                  color: "#6b7280",
                  background: "transparent",
                  border: "none",
                  cursor: "pointer",
                  padding: "2px 0"
                }}}}
              >
                Clear
              </button>
            </div>
          ) : null}}
          {{label ? <div style={{{{ textAlign: "center" }}}}>{{label}}</div> : null}}
        </div>
      );
    }};

    const LogoUploader = ({{
      fieldKey,
      props,
      setProps,
      className = ""
    }}) => {{
      const fileRef = React.useRef(null);
      const savedUrl = ((props.logo_map || {{}})[fieldKey]) || "";
      const cleanClass = savedUrl
        ? className.replace(/border-\\S*/g, "").replace(/rounded\\S*/g, "").trim()
        : className;

      const handleFile = (e) => {{
        const file = e.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = () => {{
          setProps((prev) => ({{
            ...prev,
            logo_map: {{
              ...(prev.logo_map || {{}}),
              [fieldKey]: reader.result
            }}
          }}));
        }};
        reader.readAsDataURL(file);
      }};

      return (
        <div className={{cleanClass}} style={{{{ position: "relative" }}}}>
          {{savedUrl ? (
            <div style={{{{ position: "relative", display: "inline-block" }}}}>
              <img
                src={{savedUrl}}
                alt={{fieldKey}}
                style={{{{ width: "100%", objectFit: "contain", display: "block" }}}}
              />
              {{props.interactive ? (
                <button
                  type="button"
                  onClick={{() => {{
                    setProps((prev) => {{
                      const next = {{ ...(prev.logo_map || {{}}) }};
                      delete next[fieldKey];
                      return {{ ...prev, logo_map: next }};
                    }});
                  }}}}
                  style={{{{
                    position: "absolute", top: 2, right: 2,
                    background: "rgba(0,0,0,0.5)", color: "#fff",
                    border: "none", borderRadius: "50%", width: 20, height: 20,
                    fontSize: 12, cursor: "pointer", lineHeight: "18px", textAlign: "center"
                  }}}}
                >×</button>
              ) : null}}
            </div>
          ) : (
            <div
              onClick={{() => props.interactive && fileRef.current && fileRef.current.click()}}
              style={{{{
                width: "100%", height: "100%", minHeight: 48,
                border: "2px dashed #d1d5db", borderRadius: 6,
                display: "flex", alignItems: "center", justifyContent: "center",
                cursor: props.interactive ? "pointer" : "default",
                color: "#9ca3af", fontSize: 12
              }}}}
            >
              {{props.interactive ? "Click to insert logo" : "Logo"}}
            </div>
          )}}
          <input
            ref={{fileRef}}
            type="file"
            accept="image/*"
            onChange={{handleFile}}
            style={{{{ display: "none" }}}}
          />
        </div>
      );
    }};

    const INITIAL_PROPS = {{
{props_js}
    }};

    /* ── ErrorBoundary — catches React render/lifecycle errors ── */
    class ErrorBoundary extends React.Component {{
      constructor(props) {{
        super(props);
        this.state = {{ hasError: false, error: null, errorInfo: null }};
      }}
      static getDerivedStateFromError(error) {{
        return {{ hasError: true, error }};
      }}
      componentDidCatch(error, errorInfo) {{
        this.setState({{ errorInfo }});
        console.error("ErrorBoundary caught:", error, errorInfo);
      }}
      render() {{
        if (this.state.hasError) {{
          return (
            <div style={{{{ margin: "40px auto", maxWidth: 800, fontFamily: "monospace" }}}}>
              <h2 style={{{{ color: "#dc2626", marginBottom: 12 }}}}>Template Render Error</h2>
              <div style={{{{ background: "#fef2f2", border: "1px solid #fca5a5", borderRadius: 8, padding: 16, whiteSpace: "pre-wrap", fontSize: 13, color: "#991b1b", overflowX: "auto" }}}}>
                {{String(this.state.error)}}
                {{this.state.errorInfo && this.state.errorInfo.componentStack
                  ? "\\n\\nComponent stack:" + this.state.errorInfo.componentStack
                  : ""}}
              </div>
              <p style={{{{ marginTop: 12, fontSize: 12, color: "#6b7280" }}}}>Check the browser console for details.</p>
            </div>
          );
        }}
        return this.props.children;
      }}
    }}

    const App = () => {{
      const [data, setData] = useState(INITIAL_PROPS);
      const [interactive, setInteractive] = useState(false);

      const setProps = (nextValue) => {{
        setData((prev) => (typeof nextValue === "function" ? nextValue(prev) : nextValue));
      }};

      let ComponentToRender = null;
      if (typeof Template !== "undefined") ComponentToRender = Template;
      else if (typeof Document !== "undefined" && typeof Document === "function") ComponentToRender = Document;
      else if (typeof Page !== "undefined") ComponentToRender = Page;

      if (!ComponentToRender) {{
        return <div style={{{{ color: "red", padding: "20px" }}}}>Error: No renderable component found (expected Template, Document, or Page).</div>;
      }}

      return (
        <div>
          <div className="toolbar">
            <button className="btn" onClick={{() => setInteractive(!interactive)}}>
              {{interactive ? "Preview Mode" : "Edit Mode"}}
            </button>
            <button className="btn btn-print" onClick={{() => window.print()}}>Print / PDF</button>
          </div>

          <div className={{`page ${{interactive ? "interactive" : ""}}`}}>
            <ErrorBoundary>
              <ComponentToRender
                props={{{{ ...data, interactive }}}}
                setProps={{setProps}}
              />
            </ErrorBoundary>
          </div>
        </div>
      );
    }};

    const root = ReactDOM.createRoot(document.getElementById("root"));
    root.render(<App />);
  </script>
</body>
</html>"""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    print(
        f"  Saved: {output_path.parent.name}/{output_path.name} ({output_path.stat().st_size} bytes)"
    )
    return output_path
