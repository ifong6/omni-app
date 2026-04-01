# Voice Button Integration Design

## Summary

Integrate the voice-agent backend (port 8010, Whisper STT + LangGraph intent routing) into the frontend's ReconcileChatBar component. The send button swaps to a mic button when the textarea is empty (Claude AI pattern). Recording uses MediaRecorder to capture audio/webm, sends to `/voice-agent/audio-turn`, and feeds the response into the existing chat store.

## Architecture

```
ReconcileChatBar
├── textarea (input)
├── bottom toolbar
│   ├── file attach + collapse (left)
│   └── action button (right)
│       ├── input empty + not recording → Mic button (emerald)
│       ├── input empty + recording → Recording overlay
│       └── input has text → Send button (emerald, existing)
│
└── uses useVoiceRecorder hook
    ├── state: isRecording, isProcessing
    ├── startRecording() → getUserMedia → MediaRecorder → collect chunks
    ├── stopRecording() → blob → POST /voice-agent/audio-turn → returns transcript + response
    └── cleanup on unmount
```

## Data Flow

1. User taps mic → `startRecording()` → browser prompts for mic permission → MediaRecorder starts collecting audio as `audio/webm`
2. Recording overlay appears: pulsing red dot + elapsed timer + stop button
3. User taps stop → `stopRecording()` → audio chunks assembled into Blob
4. Blob sent as `FormData` to `POST http://127.0.0.1:8010/voice-agent/audio-turn` with `session_id`
5. Voice-agent backend: Whisper transcribes → LangGraph routes by intent → returns `{ response_text, ui_action }`
6. Response fed into the existing chat store via `sendMessage()` pattern (add user msg with transcript, add agent msg with response)

## New Files

- `frontend/src/hooks/useVoiceRecorder.ts` — MediaRecorder + API call logic
- `frontend/src/services/voiceAgentService.ts` — thin API wrapper for the voice-agent endpoints

## Modified Files

- `ReconcileChatBar.tsx` — swap send/mic button, render recording overlay
- `Home.jsx` — remove standalone mic button + SpeechRecognition code
- `api.config.js` — add `voiceAgent` config section (baseURL: `http://127.0.0.1:8010`)

## Recording Overlay

When recording, a small bar appears inside the chat card:
- Red pulsing dot + "Recording..." + elapsed time (0:03)
- Stop button (square icon) to finish

When processing (after stop, waiting for Whisper response):
- Spinner + "Transcribing..."

## Edge Cases

- **Mic permission denied** — show brief inline error, revert to mic button
- **Empty transcript** — voice-agent returns empty response_text, show nothing
- **Recording while loading** — mic button disabled when loading is true
- **Browser compatibility** — MediaRecorder supported in all modern browsers

## Decisions

- Voice-agent acts as intent redirector (team decision)
- Approach B: useVoiceRecorder hook for separation of concerns
- Claude-style overlay UX (recording indicator with stop button)
- Remove standalone Home.jsx mic button (replaced by inline mic in chat bar)
- Both "home" and "default" ReconcileChatBar variants get the mic button
