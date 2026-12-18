import Foundation

/// `GET /agent/quick-actions` → `{"actions": [...]}`.
struct QuickActionsResponse: Decodable, Sendable {
    var actions: [QuickAction]

    enum CodingKeys: String, CodingKey { case actions }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        actions = c.lenientArray(QuickAction.self, .actions).sorted { $0.sortOrder < $1.sortOrder }
    }
}

/// A chat quick-action chip (backend `QuickActionItem`).
/// With an `intent`, tapping sets `ChatStore.pendingIntent` (next send goes to
/// `/agent/finance`) and uses `placeholder` as the composer hint. Without one,
/// the `label` is sent as a normal orchestrator message.
struct QuickAction: Codable, Hashable, Sendable, Identifiable {
    var id: Int
    var label: String
    /// react-icons name, e.g. "HiOutlineDocumentText". Use `systemImage`.
    var iconKey: String
    /// e.g. "job:create", "quotation:create", "invoice:create"; nil = plain prompt.
    var intent: String?
    var placeholder: String?
    var sortOrder: Int
    /// Without an intent: message to send (defaults to `label`).
    var prompt: String?
    /// Without an intent: app path to open instead of chatting (`AppRouter.handle(path:)`).
    var route: String?

    init(id: Int, label: String, iconKey: String, intent: String? = nil, placeholder: String? = nil,
         sortOrder: Int = 0, prompt: String? = nil, route: String? = nil) {
        self.prompt = prompt
        self.route = route
        self.id = id
        self.label = label
        self.iconKey = iconKey
        self.intent = intent
        self.placeholder = placeholder
        self.sortOrder = sortOrder
    }

    enum CodingKeys: String, CodingKey {
        case id, label
        case iconKey = "icon_key"
        case intent, placeholder
        case sortOrder = "sort_order"
        case prompt, route
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = c.lenientInt(.id) ?? 0
        label = c.lenientString(.label) ?? ""
        iconKey = c.lenientString(.iconKey) ?? ""
        intent = c.lenientString(.intent)?.nonEmpty
        placeholder = c.lenientString(.placeholder)?.nonEmpty
        sortOrder = c.lenientInt(.sortOrder) ?? id
        prompt = c.lenientString(.prompt)?.nonEmpty
        route = c.lenientString(.route)?.nonEmpty
    }

    /// SF Symbol for the web's react-icons key.
    var systemImage: String {
        let key = iconKey.lowercased()
        if key.contains("briefcase") { return "briefcase" }
        if key.contains("switchhorizontal") || key.contains("reconcil") { return "arrow.left.arrow.right" }
        if key.contains("clipboard") { return "list.clipboard" }
        if key.contains("documenttext") || key.contains("document") { return "doc.text" }
        if key.contains("currency") || key.contains("dollar") || key.contains("cash") { return "dollarsign.circle" }
        if key.contains("trending") || key.contains("chart") { return "chart.line.uptrend.xyaxis" }
        if key.contains("lightbulb") { return "lightbulb" }
        if key.contains("receipt") { return "doc.plaintext" }
        if key.contains("user") { return "person.crop.circle" }
        return "sparkles"
    }
}
