export interface ChatMessage {
  id: string;
  role: "user" | "agent";
  content: string;
  timestamp: number;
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
