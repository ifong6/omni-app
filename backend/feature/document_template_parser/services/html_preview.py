"""
Generate a standalone interactive HTML preview for a template JSX component.
"""

import json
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


def generate_html_preview(
    template_jsx: str, props_schema: dict, output_path: Path
) -> Path:
    props_js_lines = []
    for key, info in props_schema.get("properties", {}).items():
        props_js_lines.append(f"    {key}: {_serialize_default_prop(key, info)}")
    props_js = ",\n".join(props_js_lines)

    clean_jsx = template_jsx
    clean_jsx = clean_jsx.replace("export default function", "const Document = function")
    clean_jsx = clean_jsx.replace("export default ", "const Document = ")
    clean_jsx = clean_jsx.strip()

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
    body {{ margin: 0; padding: 20px; background: #e8e8e8; font-family: sans-serif; }}
    .page {{ background: white; box-shadow: 0 2px 8px rgba(0,0,0,0.15); max-width: 250mm; min-height: 297mm; margin: 0 auto; padding: 15mm; }}
    .toolbar {{ position: fixed; top: 20px; right: 20px; background: white; padding: 10px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.2); display: flex; gap: 10px; z-index: 1000; }}
    .btn {{ padding: 6px 12px; background: #3b82f6; color: white; border-radius: 4px; border: none; cursor: pointer; font-size: 14px; font-weight: bold; }}
    .btn:hover {{ background: #2563eb; }}
    .btn-print {{ background: #10b981; }}
    .interactive input, .interactive textarea {{ transition: background 0.2s; border: none; border-bottom: 1px dashed #cbd5e1; background: #fafafa; min-height: 1.5em; }}
    .interactive input:focus, .interactive textarea:focus {{ background: #eff6ff; outline: 2px solid #3b82f6; border-radius: 2px; }}
    .interactive input:hover, .interactive textarea:hover {{ background: #f0f4ff; }}
    @media print {{
      body {{ padding: 0; background: white; }}
      .toolbar {{ display: none; }}
      .page {{ box-shadow: none; margin: 0; padding: 0; }}
      input, textarea {{ background: transparent !important; outline: none !important; }}
    }}
  </style>
</head>
<body>
  <div id="root"></div>

  <script type="text/babel">
    const {{ useState }} = React;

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

    const INITIAL_PROPS = {{
{props_js}
    }};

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
        return <div style={{{{ color: "red", padding: "20px" }}}}>Error: No renderable component found.</div>;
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
            <ComponentToRender
              props={{{{ ...data, interactive }}}}
              setProps={{setProps}}
            />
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
