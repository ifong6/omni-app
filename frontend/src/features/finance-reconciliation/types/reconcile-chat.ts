export interface UiAction {
  type: string;
  path: string;
  state?: Record<string, unknown>;
}

export interface AttachedFile {
  file: File;
  name: string;
  id: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "agent" | "confirmation";
  content: string;
  timestamp: number;
  /** Confirmation-specific fields (only present when role === "confirmation") */
  confirmationStatus?: "pending" | "confirmed" | "cancelled";
  uiAction?: UiAction | null;
  attachedFiles?: AttachedFile[];
}

export interface ReconcileAgentRequest {
  message: string;
  session_id: string;
  files: {
    bankbook: string[];
    statements: string[];
  };
}

export interface ReconcileAgentResponse {
  reply: string;
  status: "success" | "error";
}
