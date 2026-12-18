import { useState, useRef, useCallback, useEffect } from "react";

/** Language hint for the browser (Web Speech) recognizer. Swap freely
 * (e.g. "cmn-Hans-CN" for Mandarin, "en-US" for English). Cantonese handles
 * embedded English reasonably; the field is editable so users fix mistakes. */
const LIVE_STT_LANG = "yue-Hant-HK";

/** Minimal shape of the Web Speech API recognizer (not in TS lib dom). */
interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onresult: ((event: any) => void) | null;
  onerror: ((event: any) => void) | null;
  onend: (() => void) | null;
}

function createRecognition(): SpeechRecognitionLike | null {
  const Ctor =
    (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
  if (!Ctor) return null;
  try {
    return new Ctor() as SpeechRecognitionLike;
  } catch {
    return null;
  }
}

export interface UseVoiceRecorderReturn {
  /** True while the browser recognizer is actively listening. */
  isRecording: boolean;
  /** Live transcript shown in the input while listening. */
  liveTranscript: string;
  error: string | null;
  startRecording: () => void;
  /** Stop listening and commit the transcript (✓). */
  stopRecording: () => void;
  /** Stop listening and discard the transcript (✗). */
  cancelRecording: () => void;
}

/**
 * Speech-to-text dictation via the browser Web Speech API. Produces a live
 * transcript while listening; on commit (✓) hands the final text to `onCommit`
 * so the caller can drop it into an editable input for the user to review and
 * send. There is no audio recording or backend transcription.
 */
export function useVoiceRecorder(
  onCommit: (text: string) => void
): UseVoiceRecorderReturn {
  const [isRecording, setIsRecording] = useState(false);
  const [liveTranscript, setLiveTranscript] = useState("");
  const [error, setError] = useState<string | null>(null);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const finalTranscriptRef = useRef("");
  const latestTextRef = useRef("");
  // While true, an auto-`onend` (Chrome stops after pauses) restarts listening.
  const shouldListenRef = useRef(false);
  // Latest onCommit without forcing the recognizer to be re-created each render.
  const onCommitRef = useRef(onCommit);
  useEffect(() => {
    onCommitRef.current = onCommit;
  }, [onCommit]);

  const teardownRecognition = useCallback(() => {
    shouldListenRef.current = false;
    const rec = recognitionRef.current;
    recognitionRef.current = null;
    if (rec) {
      rec.onresult = null;
      rec.onerror = null;
      rec.onend = null;
      try {
        rec.stop();
      } catch {
        // already stopped — ignore
      }
    }
  }, []);

  // Clean up on unmount
  useEffect(() => teardownRecognition, [teardownRecognition]);

  const startRecording = useCallback(() => {
    setError(null);
    setLiveTranscript("");
    finalTranscriptRef.current = "";
    latestTextRef.current = "";

    const recognition = createRecognition();
    if (!recognition) {
      setError("Voice input isn't supported in this browser.");
      return;
    }

    recognition.lang = LIVE_STT_LANG;
    recognition.continuous = true;
    recognition.interimResults = true;

    recognition.onresult = (event: any) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        const text = result[0]?.transcript ?? "";
        if (result.isFinal) {
          finalTranscriptRef.current += text;
        } else {
          interim += text;
        }
      }
      const full = (finalTranscriptRef.current + interim).trimStart();
      latestTextRef.current = full;
      setLiveTranscript(full);
    };

    recognition.onerror = (event: any) => {
      const code = event?.error;
      if (code === "not-allowed" || code === "service-not-allowed") {
        setError("Microphone permission denied.");
        teardownRecognition();
        setIsRecording(false);
        setLiveTranscript("");
      } else if (code === "audio-capture") {
        setError("No microphone found.");
        teardownRecognition();
        setIsRecording(false);
        setLiveTranscript("");
      }
      // 'no-speech' / 'aborted' are non-fatal; keep listening.
    };

    recognition.onend = () => {
      // Chrome ends recognition after a pause; keep going until the user acts.
      if (shouldListenRef.current && recognitionRef.current) {
        try {
          recognitionRef.current.start();
        } catch {
          // start() throws if it's mid-transition; ignore.
        }
      }
    };

    recognitionRef.current = recognition;
    shouldListenRef.current = true;
    try {
      recognition.start();
      setIsRecording(true);
    } catch {
      teardownRecognition();
      setError("Couldn't start voice input. Please try again.");
    }
  }, [teardownRecognition]);

  const stopRecording = useCallback(() => {
    const text = latestTextRef.current.trim();
    teardownRecognition();
    setIsRecording(false);
    setLiveTranscript("");
    if (text) onCommitRef.current(text);
  }, [teardownRecognition]);

  const cancelRecording = useCallback(() => {
    teardownRecognition();
    setIsRecording(false);
    setLiveTranscript("");
  }, [teardownRecognition]);

  return {
    isRecording,
    liveTranscript,
    error,
    startRecording,
    stopRecording,
    cancelRecording,
  };
}
