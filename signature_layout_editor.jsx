import { useState, useRef, useCallback, useEffect } from "react";

/*
 * Step 7.9 — Signature Layout Editor (Prototype)
 *
 * Pipeline integration point:
 *   After step 7.5 (signature normalize), before step 8 (final output),
 *   this UI lets users drag signature sub-elements to fix alignment.
 *
 * Output: a `signature_adjustments` map of { elementId → { dx, dy } }
 *   that gets baked into the JSX as inline transform styles before storage.
 */

// ── Simulated signature classification from pipeline step 7.5 ──────────
const MOCK_CLASSIFICATION = {
  pattern: "dual_signature",
  fields: [
    { field_key: "customer_signature", label: "客戶簽署", role: "customer", has_name_line: true, has_date_line: true },
    { field_key: "prepared_by_signature", label: "負責人", role: "prepared", has_name_line: true, has_date_line: true },
  ],
  has_company_stamp: false,
};

// ── Build draggable elements from classification ───────────────────────
function buildElementsFromClassification(classification) {
  const fields = classification.fields;
  const count = fields.length;

  // Distribute columns evenly across footer width
  const FOOTER_W = 660;
  const colWidth = Math.floor(FOOTER_W / Math.max(count, 1));

  const elements = [];
  fields.forEach((f, i) => {
    const baseX = i * colWidth;
    const blockId = f.field_key.replace("_signature", "");

    // Label
    elements.push({
      id: `${blockId}_label`,
      parentField: f.field_key,
      kind: "label",
      text: f.label,
      x: baseX,
      y: 0,
      w: colWidth - 20,
      h: 24,
    });

    // Signature pad
    elements.push({
      id: f.field_key,
      parentField: f.field_key,
      kind: "signature_pad",
      text: "Signature Pad",
      x: baseX,
      y: 30,
      w: Math.min(colWidth - 20, 220),
      h: 80,
    });

    // Underline
    elements.push({
      id: `${blockId}_line`,
      parentField: f.field_key,
      kind: "underline",
      text: "",
      x: baseX,
      y: 116,
      w: Math.min(colWidth - 20, 200),
      h: 2,
    });

    // Name line
    if (f.has_name_line) {
      elements.push({
        id: `${blockId}_name`,
        parentField: f.field_key,
        kind: "name_line",
        text: f.role === "prepared" ? "姓名：{props.prepared_by}" : "姓名：",
        x: baseX,
        y: 126,
        w: colWidth - 20,
        h: 22,
      });
    }

    // Date line
    if (f.has_date_line) {
      elements.push({
        id: `${blockId}_date`,
        parentField: f.field_key,
        kind: "date_line",
        text: f.role === "prepared" ? "日期：{props.prepared_date}" : "日期：",
        x: baseX,
        y: 152,
        w: colWidth - 20,
        h: 22,
      });
    }
  });

  // Footer contact bar
  elements.push({
    id: "footer_contact",
    parentField: "__footer__",
    kind: "contact_bar",
    text: "地址：澳門宋玉生廣場180號東南亞商業中心4樓A　　電話：(853)28530688　　email:chunpak.consultancy@gmail.com",
    x: 0,
    y: 210,
    w: FOOTER_W,
    h: 24,
  });

  return elements;
}

// ── Kind → visual style mapping ────────────────────────────────────────
const KIND_STYLE = {
  label:         { bg: "transparent", border: "#3b82f6", textColor: "#1e293b", fontWeight: 600, fontSize: 13 },
  signature_pad: { bg: "#fafafa",     border: "#e2e8f0", textColor: "#94a3b8", fontWeight: 400, fontSize: 10 },
  underline:     { bg: "#1e293b",     border: "#1e293b", textColor: "transparent", fontWeight: 400, fontSize: 0 },
  name_line:     { bg: "transparent", border: "#94a3b8", textColor: "#374151", fontWeight: 400, fontSize: 12 },
  date_line:     { bg: "transparent", border: "#94a3b8", textColor: "#374151", fontWeight: 400, fontSize: 12 },
  contact_bar:   { bg: "#f8fafc",     border: "#e2e8f0", textColor: "#64748b", fontWeight: 400, fontSize: 10 },
};

// ── Snap-to-grid helper ────────────────────────────────────────────────
const GRID = 4;
const snap = (v) => Math.round(v / GRID) * GRID;

// ── Draggable Element ──────────────────────────────────────────────────
function DragElement({ el, selected, onSelect, onMove, zoom }) {
  const ref = useRef(null);
  const startRef = useRef({ mx: 0, my: 0, ex: 0, ey: 0 });
  const style = KIND_STYLE[el.kind] || KIND_STYLE.name_line;

  const onPointerDown = useCallback((e) => {
    e.stopPropagation();
    onSelect(el.id);
    startRef.current = { mx: e.clientX, my: e.clientY, ex: el.x, ey: el.y };
    ref.current.setPointerCapture(e.pointerId);

    const move = (ev) => {
      const dx = (ev.clientX - startRef.current.mx) / zoom;
      const dy = (ev.clientY - startRef.current.my) / zoom;
      onMove(el.id, snap(startRef.current.ex + dx), snap(startRef.current.ey + dy));
    };
    const up = () => {
      ref.current.removeEventListener("pointermove", move);
      ref.current.removeEventListener("pointerup", up);
    };
    ref.current.addEventListener("pointermove", move);
    ref.current.addEventListener("pointerup", up);
  }, [el, onSelect, onMove, zoom]);

  const isUnderline = el.kind === "underline";
  const isSigPad = el.kind === "signature_pad";

  return (
    <div
      ref={ref}
      onPointerDown={onPointerDown}
      style={{
        position: "absolute",
        left: el.x,
        top: el.y,
        width: el.w,
        height: el.h,
        border: selected
          ? "2px solid #3b82f6"
          : `1px ${isSigPad ? "dashed" : isUnderline ? "solid" : "dashed"} ${selected ? "#3b82f6" : style.border}40`,
        borderRadius: isUnderline ? 0 : 4,
        background: isSigPad ? style.bg : selected ? "#eff6ff" : "transparent",
        cursor: "grab",
        userSelect: "none",
        display: "flex",
        alignItems: "center",
        justifyContent: isSigPad ? "center" : "flex-start",
        paddingLeft: isUnderline || isSigPad ? 0 : 4,
        fontSize: style.fontSize,
        fontWeight: style.fontWeight,
        color: style.textColor,
        boxShadow: selected ? "0 0 0 3px #3b82f633" : "none",
        transition: "box-shadow 0.1s, border-color 0.1s",
        zIndex: selected ? 20 : 10,
        overflow: "hidden",
        whiteSpace: "nowrap",
      }}
    >
      {isSigPad ? (
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 2, color: "#94a3b8" }}>
          <span style={{ fontSize: 18, lineHeight: 1 }}>✎</span>
          <span style={{ fontSize: 9 }}>Signature Pad</span>
        </div>
      ) : isUnderline ? null : (
        <span>{el.text}</span>
      )}
    </div>
  );
}

// ── Alignment Guides ───────────────────────────────────────────────────
function AlignmentGuides({ elements, selectedId }) {
  if (!selectedId) return null;
  const sel = elements.find((e) => e.id === selectedId);
  if (!sel) return null;

  const guides = [];
  const THRESHOLD = 3;

  elements.forEach((e) => {
    if (e.id === selectedId) return;
    // Horizontal alignment (same Y)
    if (Math.abs(e.y - sel.y) < THRESHOLD) {
      guides.push({ type: "h", y: sel.y, x1: Math.min(e.x, sel.x), x2: Math.max(e.x + e.w, sel.x + sel.w) });
    }
    // Vertical alignment (same X)
    if (Math.abs(e.x - sel.x) < THRESHOLD) {
      guides.push({ type: "v", x: sel.x, y1: Math.min(e.y, sel.y), y2: Math.max(e.y + e.h, sel.y + sel.h) });
    }
  });

  return (
    <>
      {guides.map((g, i) =>
        g.type === "h" ? (
          <div key={i} style={{ position: "absolute", left: g.x1, top: g.y, width: g.x2 - g.x1, height: 1, background: "#3b82f6", opacity: 0.5, zIndex: 5, pointerEvents: "none" }} />
        ) : (
          <div key={i} style={{ position: "absolute", left: g.x, top: g.y1, width: 1, height: g.y2 - g.y1, background: "#3b82f6", opacity: 0.5, zIndex: 5, pointerEvents: "none" }} />
        )
      )}
    </>
  );
}

// ── Property Inspector ─────────────────────────────────────────────────
function Inspector({ el, originals, onUpdate, onReset }) {
  if (!el) return (
    <div style={{ padding: 24, textAlign: "center", color: "#94a3b8", fontSize: 12, lineHeight: 1.6 }}>
      <div style={{ fontSize: 28, marginBottom: 6, opacity: 0.25 }}>↖</div>
      Click or drag any element<br />in the signature area
    </div>
  );

  const orig = originals.find((o) => o.id === el.id);
  const dx = orig ? el.x - orig.x : 0;
  const dy = orig ? el.y - orig.y : 0;
  const moved = dx !== 0 || dy !== 0;

  return (
    <div style={{ padding: 14, fontSize: 12 }}>
      <div style={{ fontWeight: 700, fontSize: 13, color: "#1e293b", marginBottom: 2 }}>
        {el.kind.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())}
      </div>
      <div style={{ fontFamily: "monospace", fontSize: 10, color: "#94a3b8", marginBottom: 14 }}>{el.id}</div>

      {/* XY inputs */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 12 }}>
        {["x", "y"].map((axis) => (
          <label key={axis} style={{ display: "flex", flexDirection: "column", gap: 3 }}>
            <span style={{ fontSize: 10, fontWeight: 600, color: "#64748b", textTransform: "uppercase", fontFamily: "monospace" }}>{axis}</span>
            <input
              type="number"
              step={GRID}
              value={el[axis]}
              onChange={(e) => onUpdate(el.id, axis, parseFloat(e.target.value) || 0)}
              style={{ padding: "5px 7px", borderRadius: 5, border: "1px solid #e2e8f0", fontSize: 12, fontFamily: "monospace", width: "100%" }}
            />
          </label>
        ))}
      </div>

      {/* Delta display */}
      {moved && (
        <div style={{ background: "#fefce8", border: "1px solid #fde68a", borderRadius: 6, padding: "6px 10px", marginBottom: 12, fontSize: 11, color: "#92400e", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span>Moved: <b>Δx={dx > 0 ? "+" : ""}{dx}</b> <b>Δy={dy > 0 ? "+" : ""}{dy}</b></span>
          <button onClick={() => onReset(el.id)} style={{ background: "none", border: "none", color: "#b45309", cursor: "pointer", fontWeight: 600, fontSize: 11 }}>Reset</button>
        </div>
      )}

      {/* Nudge */}
      <div style={{ fontSize: 10, fontWeight: 600, color: "#64748b", marginBottom: 6, textTransform: "uppercase", letterSpacing: "0.06em" }}>Nudge ({GRID}px)</div>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 3, width: 108, margin: "0 auto 14px" }}>
        {[
          [null, "↑", null],
          ["←", null, "→"],
          [null, "↓", null],
        ].flat().map((label, i) => label ? (
          <button key={i} onClick={() => {
            const axis = [1,7].includes(i) ? "y" : "x";
            const delta = [1,3].includes(i) ? -GRID : GRID;
            onUpdate(el.id, axis, el[axis] + delta);
          }} style={{
            width: 32, height: 32, borderRadius: 5, border: "1px solid #e2e8f0",
            background: "white", fontSize: 13, cursor: "pointer", display: "flex",
            alignItems: "center", justifyContent: "center", color: "#475569",
          }}>{label}</button>
        ) : <div key={i} />)}
      </div>

      {/* Size (read only for now) */}
      <div style={{ fontSize: 10, fontWeight: 600, color: "#64748b", marginBottom: 6, textTransform: "uppercase", letterSpacing: "0.06em" }}>Size</div>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, fontSize: 11, color: "#64748b", marginBottom: 14 }}>
        <span style={{ fontFamily: "monospace" }}>W: {el.w}px</span>
        <span style={{ fontFamily: "monospace" }}>H: {el.h}px</span>
      </div>
    </div>
  );
}

// ── Export logic: compute deltas → generate transform styles ───────────
function computeAdjustments(elements, originals) {
  const adj = {};
  elements.forEach((el) => {
    const orig = originals.find((o) => o.id === el.id);
    if (!orig) return;
    const dx = Math.round(el.x - orig.x);
    const dy = Math.round(el.y - orig.y);
    if (dx !== 0 || dy !== 0) {
      adj[el.id] = { dx, dy };
    }
  });
  return adj;
}

// ── Main Editor ────────────────────────────────────────────────────────
export default function SignatureLayoutEditor() {
  const initElements = buildElementsFromClassification(MOCK_CLASSIFICATION);
  const [elements, setElements] = useState(initElements);
  const [originals] = useState(() => initElements.map((e) => ({ ...e })));
  const [selectedId, setSelectedId] = useState(null);
  const [zoom, setZoom] = useState(1);
  const [showExport, setShowExport] = useState(false);
  const canvasRef = useRef(null);

  const selected = elements.find((e) => e.id === selectedId) || null;

  const handleMove = useCallback((id, x, y) => {
    setElements((prev) => prev.map((e) => (e.id === id ? { ...e, x, y } : e)));
  }, []);

  const handleUpdate = useCallback((id, axis, val) => {
    setElements((prev) => prev.map((e) => (e.id === id ? { ...e, [axis]: val } : e)));
  }, []);

  const handleReset = useCallback((id) => {
    const orig = originals.find((o) => o.id === id);
    if (orig) {
      setElements((prev) => prev.map((e) => (e.id === id ? { ...e, x: orig.x, y: orig.y } : e)));
    }
  }, [originals]);

  const handleResetAll = useCallback(() => {
    setElements(originals.map((e) => ({ ...e })));
    setSelectedId(null);
  }, [originals]);

  // Keyboard nudge
  useEffect(() => {
    const handler = (e) => {
      if (!selectedId) return;
      const el = elements.find((el) => el.id === selectedId);
      if (!el) return;
      const map = { ArrowUp: ["y", -GRID], ArrowDown: ["y", GRID], ArrowLeft: ["x", -GRID], ArrowRight: ["x", GRID] };
      const action = map[e.key];
      if (action) {
        e.preventDefault();
        handleUpdate(el.id, action[0], el[action[0]] + action[1]);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [selectedId, elements, handleUpdate]);

  const adjustments = computeAdjustments(elements, originals);
  const hasChanges = Object.keys(adjustments).length > 0;

  return (
    <div style={{ display: "flex", height: "100vh", fontFamily: "'Segoe UI', system-ui, sans-serif", background: "#f1f5f9", overflow: "hidden" }}>
      {/* ── Left: Canvas ── */}
      <div style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden" }}>
        {/* Top bar */}
        <div style={{
          display: "flex", alignItems: "center", justifyContent: "space-between",
          padding: "10px 16px", background: "white", borderBottom: "1px solid #e2e8f0",
        }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span style={{ fontWeight: 700, fontSize: 14, color: "#1e293b" }}>Step 7.9</span>
            <span style={{ fontSize: 12, color: "#64748b" }}>Signature Layout Adjustment</span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            {/* Zoom control */}
            <div style={{ display: "flex", alignItems: "center", gap: 4, background: "#f1f5f9", borderRadius: 6, padding: "3px 4px" }}>
              {[0.75, 1, 1.25, 1.5].map((z) => (
                <button key={z} onClick={() => setZoom(z)} style={{
                  padding: "3px 8px", borderRadius: 4, border: "none",
                  background: zoom === z ? "white" : "transparent",
                  boxShadow: zoom === z ? "0 1px 2px rgba(0,0,0,0.1)" : "none",
                  fontSize: 11, fontWeight: zoom === z ? 600 : 400,
                  cursor: "pointer", color: zoom === z ? "#1e293b" : "#64748b",
                }}>{Math.round(z * 100)}%</button>
              ))}
            </div>

            <button onClick={handleResetAll} style={{
              padding: "5px 12px", borderRadius: 6, border: "1px solid #e2e8f0",
              background: "white", fontSize: 11, cursor: "pointer", color: "#64748b",
            }}>Reset All</button>

            <button onClick={() => setShowExport(true)} disabled={!hasChanges} style={{
              padding: "5px 14px", borderRadius: 6, border: "none",
              background: hasChanges ? "#3b82f6" : "#cbd5e1",
              color: "white", fontSize: 11, fontWeight: 600, cursor: hasChanges ? "pointer" : "default",
            }}>Confirm Layout →</button>
          </div>
        </div>

        {/* Canvas area */}
        <div style={{ flex: 1, overflow: "auto", display: "flex", justifyContent: "center", padding: 32 }}>
          <div style={{ position: "relative" }}>
            {/* Page mock */}
            <div
              ref={canvasRef}
              onClick={() => setSelectedId(null)}
              style={{
                width: 700 * zoom,
                background: "white",
                borderRadius: 6,
                boxShadow: "0 2px 12px rgba(0,0,0,0.08)",
                padding: `${20 * zoom}px`,
                position: "relative",
                transform: `scale(${zoom})`,
                transformOrigin: "top center",
              }}
            >
              {/* Context: rest of document (faded) */}
              <div style={{ opacity: 0.15, marginBottom: 16, pointerEvents: "none" }}>
                <div style={{ textAlign: "center", marginBottom: 12 }}>
                  <div style={{ fontWeight: 700, fontSize: 18, letterSpacing: 3 }}>浚珀工程顧問有限公司</div>
                  <div style={{ fontSize: 10 }}>CHUNPAK ENGINEERING CONSULTANCY, LTD.</div>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, marginBottom: 10 }}>
                  <div><span>客戶：</span><span>{"{{customer_name}}"}</span></div>
                  <div><span>編號：</span><span>{"{{quotation_number}}"}</span></div>
                </div>
                <div style={{ textAlign: "center", fontWeight: 700, fontSize: 16, marginBottom: 8 }}>報價單 Quotation</div>
                <div style={{ background: "#f1f5f9", height: 80, borderRadius: 4, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 10, color: "#94a3b8" }}>
                  [ Table Content ]
                </div>
              </div>

              {/* Editable signature footer area */}
              <div style={{
                position: "relative",
                border: "2px dashed #3b82f633",
                borderRadius: 8,
                minHeight: 260,
                background: "#fafbff",
                padding: 16,
              }}>
                <div style={{
                  position: "absolute", top: -10, left: 16,
                  background: "#eff6ff", color: "#3b82f6",
                  fontSize: 10, fontWeight: 600, padding: "2px 8px",
                  borderRadius: 4, letterSpacing: "0.04em",
                }}>
                  SIGNATURE SECTION — Drag to adjust
                </div>

                <div style={{ position: "relative", marginTop: 8 }}>
                  <AlignmentGuides elements={elements} selectedId={selectedId} />
                  {elements.map((el) => (
                    <DragElement
                      key={el.id}
                      el={el}
                      selected={selectedId === el.id}
                      onSelect={setSelectedId}
                      onMove={handleMove}
                      zoom={zoom}
                    />
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* ── Right: Inspector Panel ── */}
      <div style={{
        width: 240, background: "white", borderLeft: "1px solid #e2e8f0",
        display: "flex", flexDirection: "column",
      }}>
        <div style={{ padding: "12px 14px", borderBottom: "1px solid #e2e8f0" }}>
          <div style={{ fontWeight: 700, fontSize: 12, color: "#1e293b" }}>Inspector</div>
        </div>
        <div style={{ flex: 1, overflow: "auto" }}>
          <Inspector el={selected} originals={originals} onUpdate={handleUpdate} onReset={handleReset} />
        </div>

        {/* Changes summary */}
        {hasChanges && (
          <div style={{ borderTop: "1px solid #e2e8f0", padding: "10px 14px" }}>
            <div style={{ fontSize: 10, fontWeight: 600, color: "#64748b", marginBottom: 6, textTransform: "uppercase" }}>
              Pending Changes ({Object.keys(adjustments).length})
            </div>
            <div style={{ maxHeight: 100, overflow: "auto" }}>
              {Object.entries(adjustments).map(([id, d]) => (
                <div key={id} style={{ fontSize: 10, fontFamily: "monospace", color: "#475569", padding: "2px 0", display: "flex", justifyContent: "space-between" }}>
                  <span style={{ opacity: 0.7 }}>{id}</span>
                  <span>{d.dx > 0 ? "+" : ""}{d.dx}, {d.dy > 0 ? "+" : ""}{d.dy}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* ── Export Modal ── */}
      {showExport && (
        <div style={{
          position: "fixed", inset: 0, background: "rgba(0,0,0,0.4)",
          display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100,
        }} onClick={() => setShowExport(false)}>
          <div onClick={(e) => e.stopPropagation()} style={{
            background: "white", borderRadius: 12, padding: 24,
            width: 520, maxHeight: "80vh", overflow: "auto",
            boxShadow: "0 20px 60px rgba(0,0,0,0.15)",
          }}>
            <div style={{ fontWeight: 700, fontSize: 16, marginBottom: 4, color: "#1e293b" }}>Layout Confirmed</div>
            <p style={{ fontSize: 12, color: "#64748b", marginBottom: 16, lineHeight: 1.5 }}>
              These adjustments will be applied as <code style={{ background: "#f1f5f9", padding: "1px 4px", borderRadius: 3 }}>transform: translate()</code> styles
              to the corresponding JSX elements before final storage.
            </p>

            <div style={{ background: "#1e293b", borderRadius: 8, padding: 16, fontFamily: "monospace", fontSize: 11, color: "#e2e8f0", marginBottom: 16, whiteSpace: "pre", overflow: "auto" }}>
              {`// signature_adjustments.json\n`}
              {JSON.stringify(adjustments, null, 2)}
            </div>

            <div style={{ background: "#f8fafc", borderRadius: 8, padding: 12, marginBottom: 16, fontSize: 11, color: "#475569", lineHeight: 1.6 }}>
              <strong>Pipeline integration:</strong><br />
              1. Save adjustments to <code>7_9_layout_editor/adjustments.json</code><br />
              2. In <code>step_8_final_output</code>, apply each delta as:<br />
              <code style={{ display: "block", marginTop: 4, padding: 6, background: "#f1f5f9", borderRadius: 4 }}>
                {`style={{ transform: "translate(\${dx}px, \${dy}px)" }}`}
              </code>
              3. Match elements by <code>data-layout-id</code> attribute on the JSX nodes.
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button onClick={() => setShowExport(false)} style={{
                padding: "7px 16px", borderRadius: 6, border: "1px solid #e2e8f0",
                background: "white", fontSize: 12, cursor: "pointer", color: "#64748b",
              }}>Back to Editor</button>
              <button onClick={() => {
                // In real pipeline: POST adjustments → step 8
                alert("Adjustments saved! Pipeline will apply transforms in Step 8.");
                setShowExport(false);
              }} style={{
                padding: "7px 16px", borderRadius: 6, border: "none",
                background: "#3b82f6", color: "white", fontSize: 12,
                fontWeight: 600, cursor: "pointer",
              }}>Save & Continue →</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
