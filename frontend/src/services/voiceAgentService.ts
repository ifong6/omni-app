import { apiConfig } from "../config";
import { getSessionId } from "./agentOrchestratorService";

const VOICE_CONFIG = (apiConfig as any).voiceAgent;

export interface VoiceAgentResponse {
  transcript: string;
  message: string;
  templateData?: Record<string, unknown> | null;
  ui_action?: { type: string; path?: string; state?: Record<string, unknown> } | null;
  voice_confirm?: boolean;
  voice_cancel?: boolean;
}

/**
 * Send recorded audio to the voice-agent backend for Whisper STT + intent routing.
 */
export async function callVoiceAgentAudioTurn(
  audioBlob: Blob,
  attachedFiles?: Array<{ file_id: string; filename: string }>
): Promise<VoiceAgentResponse> {
  const formData = new FormData();
  formData.append("file", audioBlob, "utterance.webm");
  formData.append("session_id", getSessionId());

  if (attachedFiles && attachedFiles.length > 0) {
    formData.append("attached_files", JSON.stringify(attachedFiles));
  }

  const url = `${VOICE_CONFIG.baseURL}${VOICE_CONFIG.endpoints.audioTurn}`;

  const response = await fetch(url, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(
      `Voice agent request failed: ${response.status} ${errorText}`
    );
  }

  const data = await response.json();

  return {
    transcript: data.user_input || "",
    message: data.response_text || "",
    templateData: data.template_data || null,
    ui_action: data.ui_action || null,
    voice_confirm: data.voice_confirm || false,
    voice_cancel: data.voice_cancel || false,
  };
}
