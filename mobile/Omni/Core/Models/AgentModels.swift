import Foundation

// Agent (chat) request/response models.
// Source of truth: backend/main_server.py (/agent/agent-orchestrator, /resume-flow,
// /finance, /finance/resume) and backend/core/api_contract/request_models.py.

// MARK: - Context

/// Active page context sent with orchestrator calls so the agent can act on
/// the job/quotation the user is looking at. Encodes as
/// `{"active_job_no": ..., "active_quo_no": ...}` (nil keys omitted).
struct FinanceContext: Codable, Hashable, Sendable {
    var activeJobNo: String?
    var activeQuoNo: String?

    init(activeJobNo: String? = nil, activeQuoNo: String? = nil) {
        self.activeJobNo = activeJobNo
        self.activeQuoNo = activeQuoNo
    }

    enum CodingKeys: String, CodingKey {
        case activeJobNo = "active_job_no"
        case activeQuoNo = "active_quo_no"
    }

    var isEmpty: Bool {
        (activeJobNo ?? "").isEmpty && (activeQuoNo ?? "").isEmpty
    }

    /// `nil` when empty, so callers can pass `context.nilIfEmpty` to requests.
    var nilIfEmpty: FinanceContext? { isEmpty ? nil : self }
}

// MARK: - Requests

/// `POST /agent/agent-orchestrator` — `UserRequest`.
struct AgentOrchestratorRequest: Encodable, Sendable {
    var sessionId: String
    var message: String
    var userId: String?
    var context: FinanceContext?

    enum CodingKeys: String, CodingKey {
        case sessionId = "session_id"
        case message
        case userId = "user_id"
        case context
    }
}

/// `POST /agent/finance` — `FinanceDirectRequest`. `intent` e.g. "job:create", "quotation:create", "invoice:create".
/// A card button (`spec` laid over the card's own ReportSpec) — `POST /agent/report-card`.
struct ReportCardRequest: Encodable, Sendable {
    var sessionId: String
    var baseSpec: JSONValue
    var spec: JSONValue
    var label: String

    enum CodingKeys: String, CodingKey {
        case sessionId = "session_id"
        case baseSpec = "base_spec"
        case spec, label
    }
}

struct FinanceDirectRequest: Encodable, Sendable {
    var sessionId: String
    var message: String
    var intent: String
    /// The job / quotation the chips refer to (omitted when nil).
    var context: FinanceContext? = nil

    enum CodingKeys: String, CodingKey {
        case sessionId = "session_id"
        case message
        case intent
        case context
    }
}

/// `POST /agent/resume-flow` and `POST /agent/finance/resume` — `HumanFeedbackRequest`.
struct HumanFeedbackRequest: Encodable, Sendable {
    var sessionId: String
    var message: String

    enum CodingKeys: String, CodingKey {
        case sessionId = "session_id"
        case message
    }
}

// MARK: - Raw response

/// `status` of an agent response. HTTP is always 200; failures use `.fail`.
enum AgentStatus: Hashable, Sendable, Codable {
    case success
    case interrupt
    case fail
    case unknown(String)

    init(rawValue: String) {
        switch rawValue.lowercased() {
        case "success": self = .success
        case "interrupt": self = .interrupt
        case "fail", "error": self = .fail
        default: self = .unknown(rawValue)
        }
    }

    var rawValue: String {
        switch self {
        case .success: return "success"
        case .interrupt: return "interrupt"
        case .fail: return "fail"
        case .unknown(let raw): return raw
        }
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        self.init(rawValue: (try? container.decode(String.self)) ?? "")
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        try container.encode(rawValue)
    }
}

/// Raw body of every agent endpoint:
/// `{ status, result, ui_action?, attached_document?, session_id? }`.
/// `result` may be a string, a JSON-encoded string, or an object
/// (interrupts carry `{messages|message, ...}`). Use `normalized(kind:)`.
struct AgentResponse: Decodable, Sendable, Hashable {
    var status: AgentStatus
    var result: JSONValue?
    var uiAction: UIAction?
    var attachedDocument: AttachedDocument?
    /// Report card (table / chart / comparison) for a business-numbers answer (report:query).
    var report: ReportBlock?
    var sessionId: String?
    /// Action chips under a numbered list (pick an action, then type 1 / 1,3 / all).
    var suggestedActions: [QuickAction] = []

    enum CodingKeys: String, CodingKey {
        case status, result, report
        case uiAction = "ui_action"
        case attachedDocument = "attached_document"
        case sessionId = "session_id"
        case suggestedActions = "suggested_actions"
    }

    init(status: AgentStatus, result: JSONValue? = nil, uiAction: UIAction? = nil, attachedDocument: AttachedDocument? = nil, sessionId: String? = nil) {
        self.status = status
        self.result = result
        self.uiAction = uiAction
        self.attachedDocument = attachedDocument
        self.sessionId = sessionId
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        status = AgentStatus(rawValue: c.lenientString(.status) ?? "success")
        result = c.json(.result)
        uiAction = c.lenient(UIAction.self, .uiAction)
        attachedDocument = c.lenient(AttachedDocument.self, .attachedDocument)
        report = c.lenient(ReportBlock.self, .report)
        sessionId = c.lenientString(.sessionId)
        suggestedActions = c.lenientArray(QuickAction.self, .suggestedActions)
    }
}

// MARK: - Attached document

/// A rendered document carried on an agent reply (quotation / invoice / receipt):
/// `{id, name, doc_type, jsx_code, data}`. `data` are the template props
/// (keys preserved exactly). Also built from `RenderedQuotation`.
struct AttachedDocument: Codable, Hashable, Sendable, Identifiable {
    var id: String
    var name: String
    var docType: String
    var jsxCode: String?
    var data: JSONValue?

    init(id: String, name: String, docType: String, jsxCode: String?, data: JSONValue?) {
        self.id = id
        self.name = name
        self.docType = docType
        self.jsxCode = jsxCode
        self.data = data
    }

    enum CodingKeys: String, CodingKey {
        case id, name
        case docType = "doc_type"
        case jsxCode = "jsx_code"
        case data
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let docType = c.lenientString(.docType) ?? "document"
        let id = c.lenientString(.id) ?? UUID().uuidString
        self.id = id
        self.docType = docType
        name = c.lenientString(.name) ?? "\(id) \(docType.capitalized)"
        jsxCode = c.lenientString(.jsxCode)
        data = c.json(.data)
    }

    /// True when the WKWebView renderer has something to render.
    var hasRenderableJSX: Bool { !(jsxCode ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
}

// MARK: - UI action

/// Client-side action requested by the agent, e.g.
/// `{"type": "template_upload", "state": {"maxFiles": 1}}` or
/// `{"type": "navigate", "path": "/dashboard/jobs/123", "state": {...}}`.
struct UIAction: Codable, Hashable, Sendable {
    var type: String
    var path: String?
    var state: JSONValue?

    init(type: String, path: String? = nil, state: JSONValue? = nil) {
        self.type = type
        self.path = path
        self.state = state
    }

    enum Kind: Hashable, Sendable {
        /// Template creation needs a file upload — desktop-only in v1.
        case templateUpload
        /// Web route; map with `AppRouter.handle(uiAction:)`.
        case navigate(path: String)
        case other(String)
    }

    var kind: Kind {
        switch type {
        case "template_upload": return .templateUpload
        case "navigate":
            if let path, !path.isEmpty { return .navigate(path: path) }
            return .other(type)
        default: return .other(type)
        }
    }

    enum CodingKeys: String, CodingKey { case type, path, state }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        type = c.lenientString(.type) ?? ""
        path = c.lenientString(.path)
        state = c.json(.state)
    }
}

// MARK: - Normalization

/// Which endpoint produced a response — they normalize slightly differently
/// (ported from frontend/src/services/agentOrchestratorService.js).
enum AgentCallKind: String, Codable, Sendable {
    /// `/agent/agent-orchestrator` — `callAgentOrchestrator`.
    case orchestrator
    /// `/agent/finance` — `callFinanceDirect`.
    case finance
    /// `/agent/resume-flow` or `/agent/finance/resume` — `sendHumanFeedback`.
    case resume
}

/// UI-ready agent reply. Produced by `AgentResponse.normalized(kind:)`.
struct NormalizedAgentReply: Hashable, Sendable {
    /// Text to show in the agent bubble.
    var message: String
    /// Parsed `result` (object/array/scalar) for callers that need structured data.
    var data: JSONValue?
    /// True on `status: "interrupt"` — the next user message must be sent as a resume.
    var needsHumanFeedback: Bool
    var uiAction: UIAction?
    var attachedDocument: AttachedDocument?
    var status: AgentStatus
    /// Backend `suggested_actions` (see `AgentResponse.suggestedActions`).
    var suggestedActions: [QuickAction] = []
    /// Report card for a business-numbers answer.
    var report: ReportBlock? = nil

    /// Default text when an interrupt carries no message (same as web).
    static var defaultInterruptMessage: String { L("Your confirmation is needed.") }
    /// Default text when a resume succeeds with no message (same as web).
    static var defaultFeedbackReceivedMessage: String { L("Feedback received.") }
    static var noResponseMessage: String { L("No response") }
}

extension AgentResponse {
    /// Ports agentOrchestratorService.js normalization:
    /// - success: `result` may be a plain string, a JSON-encoded `{message, data}`
    ///   string, or an object → `message` = `.message` (stringified if non-string).
    /// - interrupt: message from `result` string, else `result.messages`, else `result.message`.
    /// - fail: throws `APIError.agentFailed(result)`.
    /// - `.resume` kind follows `sendHumanFeedback` (no JSON-string parsing; object →
    ///   `messages || message || JSON`; non-success/non-interrupt statuses don't throw).
    func normalized(kind: AgentCallKind) throws -> NormalizedAgentReply {
        var reply: NormalizedAgentReply
        switch kind {
        case .resume:
            reply = try normalizedResume()
        case .orchestrator, .finance:
            reply = try normalizedCall(kind: kind)
        }
        reply.suggestedActions = suggestedActions
        reply.report = report
        return reply
    }

    private func normalizedCall(kind: AgentCallKind) throws -> NormalizedAgentReply {
        switch status {
        case .success:
            let (message, data) = Self.extractSuccessPayload(result)
            return NormalizedAgentReply(
                message: message,
                data: data,
                needsHumanFeedback: false,
                uiAction: uiAction,
                attachedDocument: attachedDocument,
                status: status
            )
        case .interrupt:
            // JS: const resultObj = data.result || {}
            let resultObj: JSONValue = result.flatMap { $0.isTruthy ? $0 : nil } ?? .object([:])
            var display = NormalizedAgentReply.defaultInterruptMessage
            if case .string(let text) = resultObj {
                display = text
            } else if let messages = resultObj["messages"], messages.isTruthy {
                display = Self.displayString(messages)
            } else if let message = resultObj["message"], message.isTruthy {
                display = Self.displayString(message)
            }
            return NormalizedAgentReply(
                message: display,
                data: resultObj,
                needsHumanFeedback: true,
                uiAction: uiAction,
                attachedDocument: attachedDocument,
                status: status
            )
        case .fail:
            let fallback = kind == .finance ? "The finance agent failed." : "The agent orchestrator failed."
            throw APIError.agentFailed(Self.failMessage(result) ?? fallback)
        case .unknown(let raw):
            throw APIError.agentFailed("Unknown agent response status: \(raw)")
        }
    }

    private func normalizedResume() throws -> NormalizedAgentReply {
        // JS: let message = data.result; if object → messages || message || JSON.stringify
        var message: String?
        switch result {
        case .none, .some(.null):
            message = nil
        case .some(let obj) where obj.objectValue != nil || obj.arrayValue != nil:
            if let m = obj["messages"], m.isTruthy {
                message = Self.displayString(m)
            } else if let m = obj["message"], m.isTruthy {
                message = Self.displayString(m)
            } else {
                message = obj.jsonString()
            }
        case .some(let scalar):
            message = scalar.stringValue
        }

        if status == .fail {
            throw APIError.agentFailed((message?.isEmpty == false ? message : nil) ?? "Couldn't process your feedback.")
        }

        let isInterrupt = status == .interrupt
        let finalMessage: String
        if let message, !message.isEmpty {
            finalMessage = message
        } else {
            finalMessage = isInterrupt ? NormalizedAgentReply.defaultInterruptMessage : NormalizedAgentReply.defaultFeedbackReceivedMessage
        }
        return NormalizedAgentReply(
            message: finalMessage,
            data: result,
            needsHumanFeedback: isInterrupt,
            uiAction: uiAction,
            attachedDocument: attachedDocument,
            status: status
        )
    }

    /// Port of `extractSuccessPayload(rawResult)`.
    static func extractSuccessPayload(_ raw: JSONValue?) -> (message: String, data: JSONValue?) {
        var parsed: JSONValue? = raw
        if case .string(let text)? = raw {
            guard let json = JSONValue.parse(text) else {
                // Not JSON — treat the raw string as the message.
                return (text.isEmpty ? NormalizedAgentReply.noResponseMessage : text, raw)
            }
            parsed = json
        }

        switch parsed {
        case .some(.object(let dict)):
            let message: String
            if case .string(let text)? = dict["message"] {
                message = text
            } else if let value = dict["message"], value.isTruthy {
                message = value.jsonString()
            } else {
                message = NormalizedAgentReply.noResponseMessage
            }
            return (message, parsed)
        case .some(.array):
            // JS `typeof [] === 'object'` and `[].message` is undefined.
            return (NormalizedAgentReply.noResponseMessage, parsed)
        case .none, .some(.null):
            return (NormalizedAgentReply.noResponseMessage, parsed)
        case .some(let scalar):
            return (scalar.stringValue ?? NormalizedAgentReply.noResponseMessage, parsed)
        }
    }

    /// Text for a message-ish value: strings as-is, everything else as JSON.
    private static func displayString(_ value: JSONValue) -> String {
        if case .string(let text) = value { return text }
        return value.stringValue ?? value.jsonString()
    }

    private static func failMessage(_ value: JSONValue?) -> String? {
        guard let value, value.isTruthy else { return nil }
        if let text = value.stringValue { return text }
        if let m = value["message"]?.stringValue ?? value["messages"]?.stringValue ?? value["detail"]?.stringValue { return m }
        return value.jsonString()
    }
}


/// One live progress step streamed by the agent (`omni-staged.yaml` → `step_types`).
struct AgentStep: Codable, Hashable, Sendable {
    /// Icon names the backend sends; unknown names render as `.dot`.
    enum Icon: String {
        case eye, dot, tool
    }

    var label: String
    var icon: String

    init(label: String, icon: String = Icon.dot.rawValue) {
        self.label = label
        self.icon = icon
    }

    var iconKind: Icon { Icon(rawValue: icon) ?? .dot }

    // Older saved chats stored steps as plain strings.
    init(from decoder: Decoder) throws {
        if let label = try? decoder.singleValueContainer().decode(String.self) {
            self.init(label: label)
            return
        }
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.init(
            label: try c.decode(String.self, forKey: .label),
            icon: (try? c.decodeIfPresent(String.self, forKey: .icon)) ?? Icon.dot.rawValue
        )
    }
}


// MARK: - Report block (report:query)

/// A report answer's card, built from the `cards:` section of omni-staged.yaml
/// (`backend/finance_agent/services/report_cards.py`). `type` decides the drawing:
/// metric (+ trend) / breakdown (+ aging) / list. An unknown `schema_version`
/// shows the reply text only (`isSupported`).
struct ReportBlock: Codable, Hashable, Sendable {
    static let supportedSchema = 1

    struct Period: Codable, Hashable, Sendable {
        var id: String?
        var label: String?
        var range: String?
    }
    struct Hero: Codable, Hashable, Sendable {
        var value: Double?
        var text: String
        var exact: String?
        var sub: String?
        /// neutral | info | positive | caution | critical
        var tone: String?
    }
    struct Delta: Codable, Hashable, Sendable {
        var pct: Double?
        var text: String?
        /// up | down | flat
        var direction: String?
        var vs: String?
        var tone: String?
        /// "amount": `text` is the earlier period's amount (the % would mislead) — no arrow.
        var basis: String?
    }
    struct Ratio: Codable, Hashable, Sendable {
        var label: String
        var text: String
    }
    struct Component: Codable, Hashable, Sendable {
        var label: String
        var value: Double
        var text: String?
        /// in | out | result
        var role: String?
        var tone: String?
    }
    struct Point: Codable, Hashable, Sendable, Identifiable {
        var label: String
        var value: Double
        var text: String?
        var id: String { label }
    }
    struct Chart: Codable, Hashable, Sendable {
        var kind: String?
        var points: [Point]?
    }
    struct Segment: Codable, Hashable, Sendable, Identifiable {
        var id: String
        var label: String
        var value: Double
        var text: String?
        /// 0 = not due (grey), 1–4 = later and later (amber → red)
        var level: Int?
        var share: Double?
    }
    struct Pill: Codable, Hashable, Sendable {
        var key: String?
        var text: String
        var tone: String?
    }
    /// A chip: `spec` reruns the report (instant), `mode: arm` fills the input box with `prefill`.
    struct Action: Codable, Hashable, Sendable {
        var label: String
        var spec: JSONValue?
        var intent: String?
        var mode: String?
        var prefill: String?
        var share: String?
    }
    struct Row: Codable, Hashable, Sendable {
        var key: String?
        var title: String
        var sub: String?
        var value: Double?
        var text: String?
        var meta: String?
        var metaTone: String?
        var share: Double?
        /// 0…1 of the card total (bar_scale share_of_total)
        var bar: Double?
        /// aging: balance per segment, in `segments` order
        var levels: [Double]?
        var pill: Pill?
        var spec: JSONValue?
        var actions: [Action]?
        var daysOverdue: Int?
        var date: String?
        /// this row's records, shown in its sheet (aging; breakdown with row_tap "sheet")
        var items: [Item]?
        /// breakdown: the jobs behind the row ("10 個工程")
        var note: String?
        /// breakdown: change vs the same days earlier ("↑45%"; basis amount "去年 $4,200"; basis new "去年無")
        var delta: Delta?
        /// breakdown: hidden behind the card's 「其他 N 個」 row until it's tapped
        var folded: Bool?

        enum CodingKeys: String, CodingKey {
            case key, title, sub, value, text, meta, share, bar, levels, pill, spec, actions, date, items, note, delta, folded
            case metaTone = "meta_tone"
            case daysOverdue = "days_overdue"
        }
    }
    /// One record inside a row's sheet (a bill / an invoice).
    struct Item: Codable, Hashable, Sendable {
        var title: String
        var sub: String?
        var meta: String?
        var level: Int?
        var text: String?
    }
    struct Fold: Codable, Hashable, Sendable {
        var label: String
        var text: String?
        var count: Int?
    }
    struct More: Codable, Hashable, Sendable {
        var step: Int?
        var label: String?
    }
    struct Footer: Codable, Hashable, Sendable {
        var text: String
        var spec: JSONValue?
    }
    struct Chip: Codable, Hashable, Sendable {
        var id: String?
        var label: String
        var selected: Bool?
        var spec: JSONValue?
    }

    var type: String
    var variant: String?
    var schemaVersion: Int?
    var spec: JSONValue?
    var title: String
    var period: Period?
    var currency: String?
    var hero: Hero?
    var delta: Delta?
    var ratio: Ratio?
    var components: [Component] = []
    var sparkline: [Point] = []
    var chart: Chart?
    var note: String?
    var segments: [Segment] = []
    var rows: [Row] = []
    var rowsShow: Int?
    var fold: Fold?
    var more: More?
    var footer: Footer?
    var actions: [Action] = []
    var periodChips: [Chip] = []
    var numbered: Bool?
    var empty: String?
    /// "sheet": the whole row opens a sheet; "first_row_action": swipe shortcut
    var rowTap: String?
    var rowSwipe: String?
    /// Insight Agent lens for this card (backend `insights.select`); nil = no insight strip, so the app
    /// never asks `/agent/report-insight` for it.
    var insightLens: String?

    var isSupported: Bool { (schemaVersion ?? 1) <= Self.supportedSchema && ["metric", "breakdown", "list"].contains(type) }

    enum CodingKeys: String, CodingKey {
        case type, variant, spec, title, period, currency, hero, delta, ratio, components, sparkline, chart, note,
             segments, rows, fold, more, footer, actions, numbered, empty
        case schemaVersion = "schema_version"
        case rowsShow = "rows_show"
        case periodChips = "period_chips"
        case rowTap = "row_tap"
        case rowSwipe = "row_swipe"
        case insightLens = "insight_lens"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        type = c.lenientString(.type) ?? ""
        variant = c.lenientString(.variant)
        schemaVersion = c.lenientInt(.schemaVersion)
        spec = try? c.decodeIfPresent(JSONValue.self, forKey: .spec)
        title = c.lenientString(.title) ?? ""
        period = c.lenient(Period.self, .period)
        currency = c.lenientString(.currency)
        hero = c.lenient(Hero.self, .hero)
        delta = c.lenient(Delta.self, .delta)
        ratio = c.lenient(Ratio.self, .ratio)
        components = c.lenientArray(Component.self, .components)
        sparkline = c.lenientArray(Point.self, .sparkline)
        chart = c.lenient(Chart.self, .chart)
        note = c.lenientString(.note)
        segments = c.lenientArray(Segment.self, .segments)
        rows = c.lenientArray(Row.self, .rows)
        rowsShow = c.lenientInt(.rowsShow)
        rowTap = c.lenientString(.rowTap)
        rowSwipe = c.lenientString(.rowSwipe)
        insightLens = c.lenientString(.insightLens)
        fold = c.lenient(Fold.self, .fold)
        more = c.lenient(More.self, .more)
        footer = c.lenient(Footer.self, .footer)
        actions = c.lenientArray(Action.self, .actions)
        periodChips = c.lenientArray(Chip.self, .periodChips)
        numbered = c.lenientBool(.numbered)
        empty = c.lenientString(.empty)
    }
}

extension ReportBlock.Row: Identifiable {
    var id: String { key ?? title }
}

// MARK: - Insight (POST /agent/report-insight)

/// The Insight Agent's strip under a report card (backend `finance_agent/insight/`): a verdict pill
/// (`tone` comes from thresholds in omni-staged.yaml → insights, never from the LLM), 1–2 sentences on
/// what the numbers mean, and up to 2 chips in the card-action shape (`spec` reruns the report,
/// `mode: arm` fills the input box).
struct InsightBlock: Codable, Hashable, Sendable {
    static let supportedSchema = 1

    var schemaVersion: Int?
    var lens: String?
    /// positive | neutral | caution | critical
    var tone: String?
    /// The pill's words (良好 / 平穩 / 留意 / 要處理).
    var label: String?
    /// The strip's heading (分析 / Insight).
    var title: String?
    var text: String
    var actions: [ReportBlock.Action] = []
    /// The card's spec: the base the chips' `spec` is laid over (`/agent/report-card`).
    var spec: JSONValue?

    var isSupported: Bool { (schemaVersion ?? 1) <= Self.supportedSchema && !text.isEmpty }

    enum CodingKeys: String, CodingKey {
        case lens, tone, label, title, text, actions, spec
        case schemaVersion = "schema_version"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        schemaVersion = c.lenientInt(.schemaVersion)
        lens = c.lenientString(.lens)
        tone = c.lenientString(.tone)
        label = c.lenientString(.label)
        title = c.lenientString(.title)
        text = c.lenientString(.text) ?? ""
        actions = c.lenientArray(ReportBlock.Action.self, .actions)
        spec = try? c.decodeIfPresent(JSONValue.self, forKey: .spec)
    }
}

/// `POST /agent/report-insight` — asked after a card with an `insight_lens` is shown.
struct ReportInsightRequest: Encodable, Sendable {
    var sessionId: String
    var spec: JSONValue
    /// The reply sentence above the card, so the insight adds to it instead of repeating it.
    var said: String

    enum CodingKeys: String, CodingKey {
        case sessionId = "session_id"
        case spec, said
    }
}

/// `status`: success (+ `insight`) · none (nothing worth saying) · fail.
struct ReportInsightResponse: Decodable, Sendable {
    var status: String
    var insight: InsightBlock?

    enum CodingKeys: String, CodingKey { case status, insight }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        status = c.lenientString(.status) ?? "fail"
        insight = c.lenient(InsightBlock.self, .insight)
    }
}
