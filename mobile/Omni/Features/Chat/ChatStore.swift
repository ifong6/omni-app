import Foundation
import Observation

/// One chat bubble.
struct ChatMessage: Identifiable, Codable, Hashable, Sendable {
    enum Role: String, Codable, Sendable {
        case user
        case agent
        /// Agent reply that carries a `uiAction` and needs Confirm / Cancel.
        case confirmation
        /// Request failed (network / `status: "fail"`).
        case error
    }

    enum ConfirmationState: String, Codable, Sendable {
        case pending, confirmed, cancelled
    }

    var id: String
    var role: Role
    var content: String
    var timestamp: Date
    /// Rendered document card (opens `DocumentPreviewSheet(source: .attached(doc))`).
    var attachedDocument: AttachedDocument?
    /// Report card under a business-numbers answer (table / chart / comparison).
    var report: ReportBlock?
    /// The Insight Agent's strip under `report` (what the numbers mean); arrives after the reply.
    var insight: InsightBlock?
    /// Only on `.confirmation` messages.
    var uiAction: UIAction?
    /// Only on `.confirmation` messages.
    var confirmationState: ConfirmationState?
    /// Progress steps streamed while this agent reply was being produced.
    var steps: [AgentStep]?
    /// Action chips shown under this reply (pick one, then type 1 / 1,3 / all).
    var actions: [QuickAction]?

    init(
        id: String = UUID().uuidString,
        role: Role,
        content: String,
        timestamp: Date = Date(),
        attachedDocument: AttachedDocument? = nil,
        report: ReportBlock? = nil,
        insight: InsightBlock? = nil,
        uiAction: UIAction? = nil,
        confirmationState: ConfirmationState? = nil,
        steps: [AgentStep]? = nil,
        actions: [QuickAction]? = nil
    ) {
        self.id = id
        self.role = role
        self.content = content
        self.timestamp = timestamp
        self.attachedDocument = attachedDocument
        self.report = report
        self.insight = insight
        self.uiAction = uiAction
        self.confirmationState = confirmationState
        self.steps = steps
        self.actions = actions
    }
}

/// The card coach mode is about: while it is set, sends go to the coach (`/agent/coach-chat`).
struct CoachContext: Hashable, Sendable {
    var spec: JSONValue
    /// The card's title, for the composer pill.
    var title: String
}

/// Chat state + send routing. Ported from frontend/src/features/chat/state/chatSlice.ts
/// (`sendMessage`, lines ~450-564).
///
/// Routing for `send(_:)`:
/// 0. `coach != nil` (and no intent / pending question) → `POST /agent/coach-chat`; a `handoff` (a new
///    request) leaves coach mode and the same message goes on through 1–3.
/// 1. `pendingIntent != nil` → `POST /agent/finance` (then `pendingIntent` is cleared).
/// 2. `isWaitingForFeedback` → resume via `resumeVia` (`/agent/finance/resume` or
///    `/agent/resume-flow`); if the resume throws, clear the waiting flags and retry
///    as a fresh orchestrator call.
/// 3. otherwise → `POST /agent/agent-orchestrator` with `financeContext`.
///
/// Lives in `AppEnvironment` so Home/Jobs can call
/// `router.openChat(prefill:intent:context:)` without importing Chat UI.
///
/// OWNER: Wave 2 Agent B. Public API below is the frozen contract; the
/// implementation (persistence, voice, polish) is Agent B's to finish.
@MainActor
@Observable
final class ChatStore {
    // MARK: Public state

    private(set) var messages: [ChatMessage] = []
    /// A request is in flight.
    private(set) var isLoading = false
    /// Backend `session_id` (UUID string). Rotated by `newSession()`.
    private(set) var sessionId: String = UUID().uuidString.lowercased()
    /// Finance intent for the NEXT send (quick actions / "job:create" etc.).
    var pendingIntent: String?
    /// The agent is paused on an interrupt; the next send resumes it.
    private(set) var isWaitingForFeedback = false
    /// Which graph to resume (only meaningful while waiting).
    private(set) var resumeVia: ResumeTarget?
    /// Active job/quotation context sent with orchestrator calls.
    var financeContext: FinanceContext?
    /// Composer text (bind to the TextField).
    var draft: String = ""
    /// Composer placeholder override (from a quick action's `placeholder`).
    var composerPlaceholder: String?
    /// Quick-action chips (`GET /agent/quick-actions`).
    private(set) var quickActions: [QuickAction] = []
    private(set) var quickActionsError: APIError?
    /// When the in-flight request started (drives the "still working" hint).
    private(set) var loadingStartedAt: Date?
    /// Live progress labels for the in-flight request (SSE `step` events);
    /// the last one is the step currently running.
    private(set) var liveSteps: [AgentStep] = []
    /// Replies whose Insight Agent strip is on its way (message ids). Not persisted: a strip that never
    /// arrived simply isn't shown after a relaunch.
    private(set) var insightLoading: Set<String> = []
    /// Coach mode (the strip's 「繼續問」): the next messages go to the coach about this card, until the user
    /// leaves it (pill ✕), picks an Omni action, or asks for something new (the coach hands it back).
    /// Not persisted: after a relaunch the chat starts with Omni.
    private(set) var coach: CoachContext?

    // MARK: Dependencies

    @ObservationIgnored private let api: APIClient
    @ObservationIgnored private let auth: AuthService
    /// In-flight send, owned by the store so leaving the tab doesn't cancel it.
    @ObservationIgnored private var sendTask: Task<Void, Never>?
    /// Debounced persistence write.
    @ObservationIgnored private var saveTask: Task<Void, Never>?
    /// Debounced upload of the conversation to the backend (History).
    @ObservationIgnored private var uploadTask: Task<Void, Never>?

    init(api: APIClient, auth: AuthService) {
        self.api = api
        self.auth = auth
        restore()
    }

    // MARK: - Actions

    /// Sends `text` using the routing rules above. Appends the user bubble
    /// immediately and the agent / confirmation / error bubble when done.
    func send(_ text: String) async {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !isLoading else { return }

        messages.append(ChatMessage(role: .user, content: trimmed))
        if draft.trimmingCharacters(in: .whitespacesAndNewlines) == trimmed { draft = "" }
        isLoading = true
        loadingStartedAt = Date()
        liveSteps = []
        persist()

        let session = sessionId
        let intent = pendingIntent
        var waitingForFeedback = isWaitingForFeedback
        let currentResumeVia = resumeVia

        defer {
            // `newSession()` already reset everything if the session rotated mid-flight.
            if sessionId == session {
                isLoading = false
                loadingStartedAt = nil
                liveSteps = []
                if intent != nil {
                    pendingIntent = nil
                    composerPlaceholder = nil
                }
                persist()
            }
        }

        do {
            if let coach, intent == nil, !waitingForFeedback {
                let response = try await api.send(Endpoints.coachChat(
                    CoachChatRequest(sessionId: session, message: trimmed, spec: coach.spec)))
                guard sessionId == session else { return }
                switch response.status {
                case "success":
                    let block = response.insight?.isSupported == true ? response.insight : nil
                    messages.append(ChatMessage(role: .agent, content: response.result ?? block?.mainText ?? "",
                                                insight: block))
                    return
                case "handoff":
                    self.coach = nil      // a new request (a quotation, a payment…): Omni takes it from here
                default:
                    messages.append(ChatMessage(role: .error, content: L("The coach couldn't answer that. Try again.")))
                    return
                }
            }

            let reply: NormalizedAgentReply
            if let intent {
                reply = try await api.agent(
                    Endpoints.financeDirect(FinanceDirectRequest(
                        sessionId: sessionId, message: trimmed, intent: intent,
                        context: financeContext?.nilIfEmpty
                    )),
                    kind: .finance,
                    onStep: stepHandler(for: session)
                )
            } else if waitingForFeedback {
                do {
                    let target = currentResumeVia ?? .orchestrator
                    reply = try await api.agent(
                        target.endpoint(HumanFeedbackRequest(sessionId: sessionId, message: trimmed)),
                        kind: .resume,
                        onStep: stepHandler(for: session)
                    )
                } catch {
                    // Stale interrupt (backend restarted / flow expired) — retry fresh.
                    if APIError.wrap(error).isCancellation || sessionId != session { throw error }
                    waitingForFeedback = false
                    isWaitingForFeedback = false
                    resumeVia = nil
                    reply = try await orchestrator(trimmed)
                }
            } else {
                reply = try await orchestrator(trimmed)
            }

            // Reply for a conversation the user already replaced — drop it.
            guard sessionId == session else { return }
            let steps = liveSteps.isEmpty ? nil : liveSteps

            if let action = reply.uiAction {
                // Confirmation bubble replaces the plain agent bubble (avoids duplicates).
                messages.append(ChatMessage(
                    role: .confirmation,
                    content: reply.message,
                    attachedDocument: reply.attachedDocument,
                    uiAction: action,
                    confirmationState: .pending,
                    steps: steps
                ))
            } else {
                let message = ChatMessage(
                    role: .agent,
                    content: reply.message,
                    attachedDocument: reply.attachedDocument,
                    report: reply.report,
                    steps: steps,
                    actions: reply.suggestedActions.isEmpty ? nil : reply.suggestedActions
                )
                messages.append(message)
                requestInsight(for: message)
            }

            let stillWaiting = reply.needsHumanFeedback
            var nextResumeVia: ResumeTarget?
            if stillWaiting {
                if intent != nil { nextResumeVia = .finance }
                else if waitingForFeedback { nextResumeVia = currentResumeVia ?? .orchestrator }
                else { nextResumeVia = .orchestrator }
            }
            isWaitingForFeedback = stillWaiting
            resumeVia = nextResumeVia
        } catch {
            let apiError = APIError.wrap(error)
            guard !apiError.isCancellation, sessionId == session else { return }
            messages.append(ChatMessage(role: .error, content: apiError.localizedDescription))
        }
    }

    /// A card button with a `spec` (查看全部 / 按工程睇 / 今年 ▾ / a client row): the chip's label
    /// shows as the user's turn, and the report engine answers directly — no router, no steps.
    func runCard(base: JSONValue?, spec: JSONValue?, label: String) async {
        guard let base, !isLoading else { return }
        coach = nil
        messages.append(ChatMessage(role: .user, content: label))
        isLoading = true
        loadingStartedAt = Date()
        liveSteps = []
        persist()
        let session = sessionId
        defer {
            if sessionId == session {
                isLoading = false
                loadingStartedAt = nil
                persist()
            }
        }
        do {
            let reply = try await api.agent(
                Endpoints.reportCard(ReportCardRequest(sessionId: session, baseSpec: base,
                                                       spec: spec ?? .object([:]), label: label)),
                kind: .orchestrator
            )
            guard sessionId == session else { return }
            let message = ChatMessage(role: .agent, content: reply.message, report: reply.report)
            messages.append(message)
            requestInsight(for: message)
        } catch {
            let apiError = APIError.wrap(error)
            guard !apiError.isCancellation, sessionId == session else { return }
            messages.append(ChatMessage(role: .error, content: apiError.localizedDescription))
        }
    }

    /// Asks the Insight Agent about a reply's card — only when the card has an `insight_lens`. Runs on its
    /// own after the card is shown (never blocks the chat); the strip appears when it arrives, or not at all.
    private func requestInsight(for message: ChatMessage) {
        guard let report = message.report, report.isSupported, report.insightLens != nil,
              let spec = report.spec, message.insight == nil else { return }
        let session = sessionId
        let id = message.id
        insightLoading.insert(id)
        Task { [weak self] in
            guard let self else { return }
            let response = try? await self.api.send(Endpoints.reportInsight(
                ReportInsightRequest(sessionId: session, spec: spec, said: message.content)))
            self.insightLoading.remove(id)
            guard self.sessionId == session, let insight = response?.insight, insight.isSupported,
                  let index = self.messages.firstIndex(where: { $0.id == id }) else { return }
            self.messages[index].insight = insight
            self.persist()
        }
    }

    /// A card button in `arm` mode (記錄收款 …): puts its words in the input box for the user to finish —
    /// an Omni action, so it leaves coach mode.
    func arm(_ prefill: String) {
        coach = nil
        draft = prefill
    }

    /// Enters coach mode for a card (「繼續問」 on its insight or on a coach reply). `title` = the card's
    /// title for the pill; nil looks it up from the card in the conversation.
    func startCoach(spec: JSONValue?, title: String? = nil) {
        guard let spec else { return }
        let card = messages.last { $0.report != nil && ($0.report?.spec == spec || $0.insight?.spec == spec) }
        coach = CoachContext(spec: spec, title: title ?? card?.report?.title ?? L("Insight"))
        pendingIntent = nil
        composerPlaceholder = nil
        persist()
    }

    /// Leaves coach mode: the next message goes to Omni.
    func endCoach() {
        coach = nil
    }

    /// Starts a fresh conversation: new `session_id`, clears messages and flags.
    /// The current conversation stays in History (stored by the backend).
    func newSession() {
        stopAndArchiveCurrent()
        sessionId = UUID().uuidString.lowercased()
        messages = []
        insightLoading = []
        coach = nil
        pendingIntent = nil
        isWaitingForFeedback = false
        resumeVia = nil
        financeContext = nil
        draft = ""
        composerPlaceholder = nil
        ChatPersistence.clear()
    }

    /// Reopens a past conversation from the backend (same `session_id`, so
    /// the agent keeps its memory of it). The current one is saved first.
    func openPastSession(_ id: String) async throws {
        guard id != sessionId else { return }
        let snapshot = try await api.send(Endpoints.chatSession(id: id))
        stopAndArchiveCurrent()
        coach = nil
        apply(snapshot)
        draft = ""
        persist()
    }

    /// Past conversations stored by the backend (data_local_storage/chat_storage),
    /// newest first; includes the current one once it has been uploaded.
    func loadHistory() async throws -> [ChatHistoryEntry] {
        // Filter by account only when signed in: the dev user id is random per
        // install, so filtering by it would hide history after a reinstall.
        try await api.send(Endpoints.listChatSessions(userId: auth.session?.userId)).sessions
    }

    /// Deletes a stored conversation (not the current one).
    func deletePastSession(_ id: String) async throws {
        guard id != sessionId else { return }
        _ = try await api.send(Endpoints.deleteChatSession(id: id))
    }

    /// Cancels any in-flight request and uploads the current conversation
    /// right away, so History has its final state.
    private func stopAndArchiveCurrent() {
        sendTask?.cancel()
        sendTask = nil
        saveTask?.cancel()
        saveTask = nil
        uploadTask?.cancel()
        uploadTask = nil
        isLoading = false
        loadingStartedAt = nil
        liveSteps = []
        upload(currentSnapshot())
    }

    /// Best-effort `PUT /agent/chat-sessions/{id}` (only conversations with a user message).
    private func upload(_ snapshot: ChatSnapshot) {
        guard snapshot.messages.contains(where: { $0.role == .user }) else { return }
        let api = api
        let userId = auth.currentUserId
        Task { _ = try? await api.send(Endpoints.saveChatSession(snapshot, userId: userId)) }
    }

    /// Called by `AppRouter.openChat`. Sets the composer text, the next-send
    /// intent and the finance context. Nil arguments leave the current value
    /// unchanged, except `intent` which is always replaced.
    func prepare(prefill: String?, intent: String?, context: FinanceContext?, placeholder: String? = nil) {
        if intent != nil { coach = nil }
        if let prefill { draft = prefill }
        pendingIntent = intent
        if intent == nil { composerPlaceholder = nil } else if let placeholder { composerPlaceholder = placeholder }
        if let context { financeContext = context.nilIfEmpty }
        persist()
    }

    /// Selects a quick action: with an intent → arm it (placeholder as hint);
    /// without → send its label as a normal message.
    func selectQuickAction(_ action: QuickAction) async {
        coach = nil
        if let intent = action.intent {
            pendingIntent = intent
            composerPlaceholder = action.placeholder
            persist()
        } else {
            await send(action.label)
        }
    }

    /// Marks a confirmation bubble confirmed and returns its `UIAction` so the
    /// caller can act (e.g. `router.handle(uiAction:)`; `template_upload` → show
    /// "available on desktop").
    @discardableResult
    func confirm(messageId: String) -> UIAction? {
        guard let index = messages.firstIndex(where: { $0.id == messageId }),
              messages[index].confirmationState == .pending else { return nil }
        messages[index].confirmationState = .confirmed
        persist()
        return messages[index].uiAction
    }

    /// Marks a confirmation bubble cancelled.
    func cancel(messageId: String) {
        guard let index = messages.firstIndex(where: { $0.id == messageId }),
              messages[index].confirmationState == .pending else { return }
        messages[index].confirmationState = .cancelled
        persist()
    }

    /// Loads quick-action chips. Errors are kept in `quickActionsError`.
    func loadQuickActions() async {
        do {
            quickActions = try await api.send(Endpoints.quickActions()).actions
            quickActionsError = nil
        } catch {
            let apiError = APIError.wrap(error)
            if !apiError.isCancellation { quickActionsError = apiError }
        }
    }

    // MARK: - Store-owned tasks (used by ChatView)

    /// Fire-and-forget `send` in a Task owned by the store, so switching tabs
    /// (which tears down view-scoped tasks) never cancels the request.
    func submit(_ text: String) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !isLoading else { return }
        draft = ""
        sendTask = Task { [weak self] in
            await self?.send(trimmed)
        }
    }

    /// Store-owned variant of `selectQuickAction`.
    func submitQuickAction(_ action: QuickAction) {
        coach = nil
        if let intent = action.intent {
            pendingIntent = intent
            composerPlaceholder = action.placeholder
            persist()
        } else {
            submit(action.prompt ?? action.label)
        }
    }

    /// Removes an error bubble and re-sends the user message that produced it.
    func retry(messageId: String) {
        guard !isLoading, let index = messages.firstIndex(where: { $0.id == messageId }),
              messages[index].role == .error else { return }
        let userIndex = messages[..<index].lastIndex(where: { $0.role == .user })
        guard let userIndex else {
            messages.remove(at: index)
            persist()
            return
        }
        let text = messages[userIndex].content
        messages.remove(at: index)
        messages.remove(at: userIndex)
        sendTask = Task { [weak self] in
            await self?.send(text)
        }
    }

    /// Clears the armed intent and its placeholder.
    func clearPendingIntent() {
        pendingIntent = nil
        composerPlaceholder = nil
        persist()
    }

    /// Clears the job/quotation context.
    func clearFinanceContext() {
        financeContext = nil
        persist()
    }

    // MARK: - Private

    /// Appends streamed step labels while `session` is still the active conversation.
    private func stepHandler(for session: String) -> @MainActor (AgentStep) -> Void {
        { [weak self] step in
            guard let self, self.sessionId == session, self.isLoading,
                  self.liveSteps.last?.label != step.label else { return }
            self.liveSteps.append(step)
        }
    }

    private func orchestrator(_ text: String) async throws -> NormalizedAgentReply {
        try await api.agent(
            Endpoints.agentOrchestrator(AgentOrchestratorRequest(
                sessionId: sessionId,
                message: text,
                userId: auth.currentUserId,
                context: financeContext?.nilIfEmpty
            )),
            kind: .orchestrator,
            onStep: stepHandler(for: sessionId)
        )
    }

    /// Debounced (~250 ms) background save of the current state.
    private func persist() {
        let snapshot = currentSnapshot()
        saveTask?.cancel()
        saveTask = Task {
            try? await Task.sleep(for: .milliseconds(250))
            guard !Task.isCancelled else { return }
            ChatPersistence.saveInBackground(snapshot)
        }
        // Backend copy for History, debounced further (persist runs often while streaming).
        uploadTask?.cancel()
        uploadTask = Task { [weak self] in
            try? await Task.sleep(for: .seconds(2))
            guard !Task.isCancelled, let self else { return }
            self.upload(snapshot)
        }
    }

    private func currentSnapshot() -> ChatSnapshot {
        ChatSnapshot(
            sessionId: sessionId,
            messages: messages,
            pendingIntent: pendingIntent,
            isWaitingForFeedback: isWaitingForFeedback,
            resumeVia: resumeVia,
            financeContext: financeContext,
            composerPlaceholder: composerPlaceholder
        )
    }

    private func restore() {
        guard let snapshot = ChatPersistence.load() else { return }
        apply(snapshot)
    }

    private func apply(_ snapshot: ChatSnapshot) {
        sessionId = snapshot.sessionId
        messages = snapshot.messages
        pendingIntent = snapshot.pendingIntent
        isWaitingForFeedback = snapshot.isWaitingForFeedback
        resumeVia = snapshot.resumeVia
        financeContext = snapshot.financeContext
        composerPlaceholder = snapshot.pendingIntent == nil ? nil : snapshot.composerPlaceholder
    }
}
