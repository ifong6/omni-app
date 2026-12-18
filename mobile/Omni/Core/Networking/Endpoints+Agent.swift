import Foundation

// FastAPI :8000 — backend/main_server.py (/agent/*). All agent calls use a
// 600 s timeout because they run LLM graphs. HTTP is always 200; check the
// body via `AgentResponse.normalized(kind:)` (or `APIClient.agent(_:)`).

extension Endpoints {
    /// `POST /agent/agent-orchestrator` — fresh message to the multi-agent router.
    static func agentOrchestrator(_ request: AgentOrchestratorRequest) -> Endpoint<AgentResponse> {
        Endpoint(service: .main, method: .post, path: "/agent/agent-orchestrator", body: .json(request), timeout: RequestTimeout.agent)
    }

    /// `POST /agent/resume-flow` — resume an interrupted orchestrator graph.
    static func resumeFlow(_ request: HumanFeedbackRequest) -> Endpoint<AgentResponse> {
        Endpoint(service: .main, method: .post, path: "/agent/resume-flow", body: .json(request), timeout: RequestTimeout.agent)
    }

    /// `POST /agent/finance` — direct finance call with an intent (quick actions, "job:create", …).
    static func financeDirect(_ request: FinanceDirectRequest) -> Endpoint<AgentResponse> {
        Endpoint(service: .main, method: .post, path: "/agent/finance", body: .json(request), timeout: RequestTimeout.agent)
    }

    /// `POST /agent/finance/resume` — resume an interrupted finance-direct graph.
    /// (Backend falls back to the orchestrator when nothing is pending.)
    static func financeResume(_ request: HumanFeedbackRequest) -> Endpoint<AgentResponse> {
        Endpoint(service: .main, method: .post, path: "/agent/finance/resume", body: .json(request), timeout: RequestTimeout.agent)
    }

    /// `POST /agent/report-card` — a card button: reruns the report engine directly (no router, no steps).
    static func reportCard(_ request: ReportCardRequest) -> Endpoint<AgentResponse> {
        Endpoint(service: .main, method: .post, path: "/agent/report-card", body: .json(request), timeout: RequestTimeout.agent)
    }

    /// `POST /agent/report-insight` — the Insight Agent strip for a card with an `insight_lens`. Asked after
    /// the card is shown (one LLM call), so the card never waits for it.
    static func reportInsight(_ request: ReportInsightRequest) -> Endpoint<ReportInsightResponse> {
        Endpoint(service: .main, method: .post, path: "/agent/report-insight", body: .json(request), timeout: 90)
    }

    /// `POST /agent/coach-chat` — coach mode: the owner asks the coach about a card. Can take 10–20 s
    /// (a larger model, sometimes with a planning step that looks up client or vendor history).
    static func coachChat(_ request: CoachChatRequest) -> Endpoint<CoachChatResponse> {
        Endpoint(service: .main, method: .post, path: "/agent/coach-chat", body: .json(request), timeout: 90)
    }

    /// `GET /agent/quick-actions` — chat chips (sorted by `sort_order`).
    static func quickActions() -> Endpoint<QuickActionsResponse> {
        Endpoint(service: .main, method: .get, path: "/agent/quick-actions")
    }

    /// `GET /health` on :8000.
    static func mainHealth() -> Endpoint<JSONValue> {
        Endpoint(service: .main, method: .get, path: "/health", timeout: 5)
    }
}

/// Which graph an interrupted conversation is paused in (web `resumeVia`).
enum ResumeTarget: String, Codable, Sendable {
    /// Interrupt came from `/agent/finance` → resume via `/agent/finance/resume`.
    case finance
    /// Interrupt came from the orchestrator → resume via `/agent/resume-flow`.
    case orchestrator

    func endpoint(_ request: HumanFeedbackRequest) -> Endpoint<AgentResponse> {
        switch self {
        case .finance: return Endpoints.financeResume(request)
        case .orchestrator: return Endpoints.resumeFlow(request)
        }
    }
}

extension APIClient {
    /// Sends an agent endpoint and normalizes the reply. Throws
    /// `APIError.agentFailed` for `status: "fail"` (HTTP 200 failures).
    func agent(_ endpoint: Endpoint<AgentResponse>, kind: AgentCallKind) async throws -> NormalizedAgentReply {
        try await send(endpoint).normalized(kind: kind)
    }

    /// Streaming variant: reports live progress labels via `onStep`, then
    /// returns the same normalized reply.
    func agent(
        _ endpoint: Endpoint<AgentResponse>,
        kind: AgentCallKind,
        onStep: @escaping @MainActor (AgentStep) -> Void
    ) async throws -> NormalizedAgentReply {
        try await sendStreaming(endpoint, onStep: onStep).normalized(kind: kind)
    }
}
