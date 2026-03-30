# Voice Button Integration Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a mic/send toggle button to ReconcileChatBar that records audio via MediaRecorder, sends it to the voice-agent backend for Whisper STT + intent routing, and feeds the response into the chat store.

**Architecture:** A `useVoiceRecorder` hook encapsulates MediaRecorder + API logic. ReconcileChatBar consumes the hook and swaps between mic (empty input) and send (has text) buttons. A recording overlay with timer and stop button appears inline during recording. A thin `voiceAgentService.ts` handles the HTTP call to port 8010.

**Tech Stack:** React 19, TypeScript, Zustand, MediaRecorder API, Lucide icons, TailwindCSS, FastAPI voice-agent backend (port 8010)

---

### Task 1: Voice Agent Service

**Files:**
- Create: `frontend/src/services/voiceAgentService.ts`
- Modify: `frontend/src/config/api.config.js`

**Step 1: Add voice-agent config to api.config.js**

In `frontend/src/config/api.config.js`, add a `voiceAgent` section to the config object after the `backend` section:

```js
// Voice Agent API配置
voiceAgent: {
  baseURL: import.meta.env.VITE_VOICE_AGENT_URL || 'http://127.0.0.1:8010',
  endpoints: {
    audioTurn: '/voice-agent/audio-turn',
    turn: '/voice-agent/turn',
    clearSession: '/voice-agent/session/clear',
    health: '/health',
  },
},
```

**Step 2: Create voiceAgentService.ts**

Create `frontend/src/services/voiceAgentService.ts`:

```ts
import { apiConfig } from "../config";
import { getSessionId } from "./agentOrchestratorService";

const VOICE_CONFIG = apiConfig.voiceAgent;

export interface VoiceAgentResponse {
  status: "success";
  user_input: string;
  response_text: string;
  template_data?: Record<string, unknown> | null;
  ui_action?: { type: string; path: string; state?: Record<string, unknown> } | null;
}

/**
 * Send recorded audio to the voice-agent for transcription + intent routing.
 */
export async function sendAudioTurn(
  audioBlob: Blob,
  filename = "utterance.webm"
): Promise<VoiceAgentResponse> {
  const formData = new FormData();
  formData.append("file", audioBlob, filename);
  formData.append("session_id", getSessionId());

  const url = `${VOICE_CONFIG.baseURL}${VOICE_CONFIG.endpoints.audioTurn}`;

  const response = await fetch(url, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(`Voice agent request failed: ${response.status} ${errorText}`);
  }

  return response.json();
}
```

**Step 3: Commit**

```bash
git add frontend/src/config/api.config.js frontend/src/services/voiceAgentService.ts
git commit -m "feat: add voice-agent API service and config"
```

---

### Task 2: useVoiceRecorder Hook

**Files:**
- Create: `frontend/src/hooks/useVoiceRecorder.ts`

**Step 1: Create the hook**

Create `frontend/src/hooks/useVoiceRecorder.ts`:

```ts
import { useState, useRef, useCallback, useEffect } from "react";
import { sendAudioTurn, type VoiceAgentResponse } from "../services/voiceAgentService";

export interface UseVoiceRecorderReturn {
  isRecording: boolean;
  isProcessing: boolean;
  elapsedSeconds: number;
  error: string | null;
  startRecording: () => Promise<void>;
  stopRecording: () => void;
}

export function useVoiceRecorder(
  onResult: (res: VoiceAgentResponse) => void
): UseVoiceRecorderReturn {
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  // Clean up on unmount
  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  const startRecording = useCallback(async () => {
    setError(null);
    chunksRef.current = [];

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setError("Microphone access denied");
      return;
    }

    streamRef.current = stream;

    const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";

    const recorder = new MediaRecorder(stream, { mimeType });

    recorder.ondataavailable = (e) => {
      if (e.data.size > 0) chunksRef.current.push(e.data);
    };

    recorder.onstop = async () => {
      // Stop timer
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }

      // Stop mic stream
      stream.getTracks().forEach((t) => t.stop());
      streamRef.current = null;

      setIsRecording(false);
      setElapsedSeconds(0);

      const blob = new Blob(chunksRef.current, { type: mimeType });

      if (blob.size === 0) return;

      setIsProcessing(true);
      try {
        const result = await sendAudioTurn(blob);
        onResult(result);
      } catch (err: any) {
        setError(err.message || "Voice agent request failed");
      } finally {
        setIsProcessing(false);
      }
    };

    mediaRecorderRef.current = recorder;
    recorder.start();
    setIsRecording(true);

    // Elapsed timer
    setElapsedSeconds(0);
    timerRef.current = setInterval(() => {
      setElapsedSeconds((s) => s + 1);
    }, 1000);
  }, [onResult]);

  const stopRecording = useCallback(() => {
    if (mediaRecorderRef.current?.state === "recording") {
      mediaRecorderRef.current.stop();
    }
  }, []);

  return { isRecording, isProcessing, elapsedSeconds, error, startRecording, stopRecording };
}
```

**Step 2: Commit**

```bash
git add frontend/src/hooks/useVoiceRecorder.ts
git commit -m "feat: add useVoiceRecorder hook with MediaRecorder + voice-agent API"
```

---

### Task 3: Integrate Voice into ReconcileChatBar

**Files:**
- Modify: `frontend/src/features/finance-reconciliation/components/reconcile-chat/ReconcileChatBar.tsx`

**Step 1: Add imports**

Add to the existing imports at the top of ReconcileChatBar.tsx:

```ts
import { Mic, Square, Loader2 } from "lucide-react";
import { useVoiceRecorder } from "../../../../hooks/useVoiceRecorder";
import { useReconcileChatStore } from "../../state/reconcileChatSlice";
```

Note: `ArrowUp` import stays. `useReconcileChatStore` is already imported — just adding the new icons and hook.

**Step 2: Consume the hook inside the component**

Inside the `ReconcileChatBar` component body, after the existing state/refs, add:

```ts
const handleVoiceResult = useCallback(
  (res) => {
    if (res.user_input) {
      // Add the transcribed text as a user message, then the agent response
      const { messages } = useReconcileChatStore.getState();
      const mkId = () => `msg-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;

      useReconcileChatStore.setState({
        messages: [
          ...messages,
          { id: mkId(), role: "user", content: res.user_input, timestamp: Date.now() },
          ...(res.response_text
            ? [{ id: mkId(), role: "agent" as const, content: res.response_text, timestamp: Date.now() }]
            : []),
        ],
        isExpanded: true,
        pendingUiAction: res.ui_action || null,
      });
    }
  },
  []
);

const { isRecording, isProcessing, elapsedSeconds, error: voiceError, startRecording, stopRecording } =
  useVoiceRecorder(handleVoiceResult);

const formatTime = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
```

**Step 3: Add recording overlay above the bottom toolbar**

Between the `{/* Textarea */}` section and `{/* Bottom toolbar */}`, insert:

```tsx
{/* Voice recording overlay */}
{isRecording && (
  <div className="flex items-center gap-3 px-1 py-2">
    <span className="relative flex h-3 w-3">
      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75" />
      <span className="relative inline-flex rounded-full h-3 w-3 bg-red-500" />
    </span>
    <span className="text-sm text-gray-600">Recording...</span>
    <span className="text-sm font-mono text-gray-400">{formatTime(elapsedSeconds)}</span>
    <button
      type="button"
      onClick={stopRecording}
      className="ml-auto flex h-8 w-8 items-center justify-center rounded-lg bg-red-100 text-red-600 hover:bg-red-200 transition-colors"
      aria-label="Stop recording"
    >
      <Square className="h-3.5 w-3.5" fill="currentColor" />
    </button>
  </div>
)}

{/* Voice processing indicator */}
{isProcessing && (
  <div className="flex items-center gap-2 px-1 py-2">
    <Loader2 className="h-4 w-4 animate-spin text-gray-400" />
    <span className="text-sm text-gray-500">Transcribing...</span>
  </div>
)}

{/* Voice error */}
{voiceError && !isRecording && !isProcessing && (
  <div className="px-1 py-1">
    <span className="text-xs text-red-500">{voiceError}</span>
  </div>
)}
```

**Step 4: Replace the send button with a mic/send toggle**

Replace the existing send button in the bottom toolbar's right side `<div className="flex items-center gap-1.5">` with:

```tsx
<div className="flex items-center gap-1.5">
  {canSend ? (
    <button
      type="button"
      onClick={handleSend}
      className={`flex items-center justify-center rounded-full shadow-sm transition-colors ${
        isHome ? "h-10 w-10" : "h-9 w-9"
      } bg-emerald-400 text-white hover:bg-emerald-500`}
      aria-label="Send message"
    >
      <ArrowUp className={isHome ? "h-5 w-5" : "h-4 w-4"} strokeWidth={2.5} />
    </button>
  ) : (
    <button
      type="button"
      onClick={startRecording}
      disabled={loading || isRecording || isProcessing}
      className={`flex items-center justify-center rounded-full shadow-sm transition-colors ${
        isHome ? "h-10 w-10" : "h-9 w-9"
      } ${
        loading || isRecording || isProcessing
          ? "bg-gray-100 text-gray-400 cursor-not-allowed"
          : "bg-emerald-400 text-white hover:bg-emerald-500"
      }`}
      aria-label="Start voice input"
    >
      <Mic className={isHome ? "h-5 w-5" : "h-4 w-4"} strokeWidth={2.5} />
    </button>
  )}
</div>
```

**Step 5: Commit**

```bash
git add frontend/src/features/finance-reconciliation/components/reconcile-chat/ReconcileChatBar.tsx
git commit -m "feat: add voice mic/send toggle to ReconcileChatBar with recording overlay"
```

---

### Task 4: Clean Up Home.jsx

**Files:**
- Modify: `frontend/src/pages/Home.jsx`

**Step 1: Remove voice-related code from Home.jsx**

1. Remove `HiMicrophone` from the `react-icons/hi` import
2. Remove state: `isListening`, `voiceSupported`
3. Remove ref: `speechRecognitionRef`
4. Remove the `useEffect` that sets up `SpeechRecognition` (lines 167-217)
5. Remove `handleVoiceInput` function (lines 227-240)
6. Remove the standalone mic button block (lines 293-308 — the `<div className="mt-2 flex justify-end">` containing the mic button)

**Step 2: Commit**

```bash
git add frontend/src/pages/Home.jsx
git commit -m "refactor: remove standalone voice button from Home (replaced by inline mic in chat bar)"
```

---

### Task 5: Manual Smoke Test

**Step 1: Start voice-agent backend**

```bash
cd backend/feature/voice-agent && python server.py
```

Verify: `http://127.0.0.1:8010/health` returns `{"status": "ok"}`

**Step 2: Start frontend**

```bash
cd frontend && npm run dev
```

**Step 3: Test the following scenarios**

1. **Home page:** Chat bar shows mic button when empty, send button when typing
2. **Mic button:** Click mic → browser asks for mic permission → recording overlay with red dot + timer appears
3. **Stop recording:** Click stop → overlay changes to "Transcribing..." → response appears in chat panel
4. **Empty input toggle:** Type text → button changes to send arrow. Clear text → button changes back to mic
5. **Default variant:** Navigate to a page with the non-home chat bar, verify same mic/send behavior
6. **Error handling:** Deny mic permission → error message appears briefly

**Step 4: Commit any fixes if needed**
