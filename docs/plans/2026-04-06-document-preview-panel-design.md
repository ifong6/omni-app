# Document Preview Panel — Design

## Summary

Add a document preview panel to the chat experience. When the agent generates a filled template (e.g., quotation, invoice), a preview panel opens alongside the chat — similar to how Claude shows code artifacts. Users can view, edit, sign, print, and download the generated document. A compact document card also appears inline in the chat message for re-opening the preview later.

## Decisions

| Question | Answer |
|----------|--------|
| Document format | React JSX templates rendered via existing `JsxPreview` (iframe + Sucrase) |
| Preview trigger | Auto-opens on generation + user can re-open from chat card |
| Panel style | Claude-style artifact — dedicated panel alongside chat, not splitting it |
| Actions | View, edit, print, sign (signature first, more annotation types later) |
| Chat integration | Compact `DocumentCard` in agent message + full preview panel |
| Data source | Backend returns filled JSX code directly |
| Multi-source handling | Tab bar in existing `TemplatePreviewPanel` — Library tab + Chat doc tabs |
| Approach | Extend existing `activeTemplateStore` and `TemplatePreviewPanel` |

## Architecture

### Store Changes (`activeTemplateStore`)

Extend the existing Zustand store with chat document state:

```ts
interface ChatDocument {
  id: string;          // unique ID from backend response
  name: string;        // display name, e.g. "Quotation - Chunpak #Q-2026-01"
  jsxCode: string;     // filled JSX from backend
  docType: string;     // "quotation", "invoice", etc.
  timestamp: number;   // when generated
}

// New state fields
chatDocuments: ChatDocument[];
activeChatDocId: string | null;
activeSource: 'library' | 'chat';

// New actions
addChatDocument: (doc: ChatDocument) => void;
removeChatDocument: (id: string) => void;
setActiveChatDoc: (id: string) => void;
setActiveSource: (source: 'library' | 'chat') => void;
```

`addChatDocument` pushes the doc, sets `activeChatDocId` to it, sets `activeSource` to `'chat'`, and opens the panel.

The panel reads `activeSource` to decide whether to render from `jsxCode` (library) or from `chatDocuments.find(d => d.id === activeChatDocId).jsxCode` (chat).

### Panel UI (`TemplatePreviewPanel`)

Tab bar between the existing header and toolbar:

```
┌─────────────────────────────────────────┐
│ ● Template Preview                    ✕ │  header
├─────────────────────────────────────────┤
│ [Library]  [Quotation #Q-01 ✕] [Inv ✕] │  tab bar
├─────────────────────────────────────────┤
│ quotation  │  Edit  │  Print            │  toolbar
├─────────────────────────────────────────┤
│                                         │
│         JsxPreview (iframe)             │  preview
│                                         │
└─────────────────────────────────────────┘
```

Tab behavior:
- **Library tab**: visible when a Library template is loaded (`template !== null`). No close button.
- **Chat doc tabs**: one per generated document. Each has a close button. Truncated name with tooltip.
- Active tab gets purple `#8B5CF6` underline.
- If no Library template and all chat docs closed, panel closes entirely.

Toolbar adapts per source:
- Library active: existing toolbar (doc_type badge, Adjust, Edit/Preview, Print)
- Chat active: simplified toolbar (doc_type badge, Edit/Preview, Print). No Adjust mode.

### Document Card in Chat (`DocumentCard`)

Inline card in agent message bubble:

```
┌──────────────────────────────────┐
│ ┌────┐  Quotation - Chunpak     │
│ │icon│  Q-2026-01               │
│ │    │  quotation · just now     │
│ └────┘                           │
│         [Open Preview]           │
└──────────────────────────────────┘
```

- Lucide `FileText` icon with doc_type color badge
- Document name, reference, doc_type + relative timestamp
- "Open Preview" button calls `addChatDocument()` or `setActiveChatDoc()` + `setActiveSource('chat')`
- Appears as part of agent message via new `attachedDocument` field on `ChatMessage`

Type extension:
```ts
interface ChatMessage {
  // ...existing fields
  attachedDocument?: {
    id: string;
    name: string;
    jsxCode: string;
    docType: string;
  } | null;
}
```

Auto-open: when agent response includes `attachedDocument`, the chat store handler automatically calls `addChatDocument()`.

### Layout Integration (`MainLayout`)

Three-column layout when both chat and preview are open:

```
┌──────┬──────────────────┬───────────┬──────────┐
│ Side │   Main Content   │  Preview  │   Chat   │
│ bar  │                  │  Panel    │  Panel   │
└──────┴──────────────────┴───────────┴──────────┘
```

Visibility logic:
- `chatExpanded && isPanelOpen` → Main + PreviewPanel + ChatPanel
- `chatExpanded && !isPanelOpen` → Main + ChatPanel
- `!chatExpanded && isPanelOpen` → Main + PreviewPanel
- `!chatExpanded && !isPanelOpen` → Main + ChatBar at bottom

Main content has `min-width: 300px`. Desktop SaaS context means viewport is large enough.

### Data Flow (End to End)

```
User sends message → agentOrchestratorService → Backend fills template
    → Returns { message, attached_document: { id, name, jsx_code, doc_type } }
    → reconcileChatSlice.sendMessage():
        1. Creates agent message with content + attachedDocument
        2. Calls activeTemplateStore.addChatDocument()
    → activeTemplateStore pushes doc, switches source, opens panel
    → MainLayout shows PreviewPanel alongside ChatPanel
    → TemplatePreviewPanel renders chat doc tab via JsxPreview
```

Backend response contract (new field):
```json
{
  "status": "success",
  "message": "Here's your quotation for job #123",
  "ui_action": null,
  "attached_document": {
    "id": "doc_abc123",
    "name": "Quotation - Chunpak #Q-2026-01",
    "jsx_code": "<filled JSX string>",
    "doc_type": "quotation"
  }
}
```

Frontend maps `attached_document` (snake_case) to `attachedDocument` (camelCase).

## Out of Scope (Future)

- Text annotations, freehand drawing (beyond signature)
- Multi-page document navigation
- Real-time collaborative editing
- Document versioning/history
- Backend PDF export (currently uses browser print-to-PDF)
