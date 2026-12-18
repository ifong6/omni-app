import Foundation

/// Persisted chat state so a conversation survives an app relaunch
/// (the web loses it on reload). Stored as JSON in Application Support.
///
/// OWNER: Wave 2 Agent B (Chat). New fields must stay optional (or have a
/// default that old snapshots carry) so earlier snapshots still decode.
struct ChatSnapshot: Codable, Sendable {
    var version: Int = 1
    var sessionId: String
    var messages: [ChatMessage]
    var pendingIntent: String?
    var isWaitingForFeedback: Bool
    var resumeVia: ResumeTarget?
    var financeContext: FinanceContext?
    var savedAt: Date = Date()
    /// Composer hint that belongs to `pendingIntent` (quick-action placeholder).
    var composerPlaceholder: String?
}

enum ChatPersistence {
    /// Only the most recent messages are written to disk.
    static let maxStoredMessages = 200

    /// `Application Support/Omni/chat-session.json`.
    static var fileURL: URL {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? FileManager.default.temporaryDirectory
        return base.appendingPathComponent("Omni", isDirectory: true).appendingPathComponent("chat-session.json")
    }

    /// Serial queue so background saves and `clear()` land in call order.
    private static let queue = DispatchQueue(label: "com.omniapp.mobile.chat-persistence", qos: .utility)

    /// Writes the snapshot atomically (synchronously). Errors are swallowed (best effort).
    static func save(_ snapshot: ChatSnapshot) {
        write(snapshot)
    }

    /// Same as `save`, but encodes and writes on a background serial queue.
    static func saveInBackground(_ snapshot: ChatSnapshot) {
        queue.async { write(snapshot) }
    }

    /// Loads the last snapshot, or nil when none / unreadable.
    static func load() -> ChatSnapshot? {
        guard let data = try? Data(contentsOf: fileURL) else { return nil }
        return try? decoder.decode(ChatSnapshot.self, from: data)
    }

    /// Snapshot coding (ISO-8601 dates) — also used for the backend copy.
    static var encoder: JSONEncoder {
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        return encoder
    }

    static var decoder: JSONDecoder {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return decoder
    }

    /// Deletes the saved snapshot (Profile → Developer → Reset chat).
    /// Ordered after any background save already queued.
    static func clear() {
        let url = fileURL
        queue.async { try? FileManager.default.removeItem(at: url) }
    }

    // MARK: - Private

    private static func write(_ snapshot: ChatSnapshot) {
        var trimmed = snapshot
        if trimmed.messages.count > maxStoredMessages {
            trimmed.messages = Array(trimmed.messages.suffix(maxStoredMessages))
        }
        trimmed.savedAt = Date()

        guard let data = try? encoder.encode(trimmed) else { return }

        let url = fileURL
        do {
            try FileManager.default.createDirectory(
                at: url.deletingLastPathComponent(),
                withIntermediateDirectories: true
            )
            try data.write(to: url, options: [.atomic])
        } catch {
            // Best effort — a failed save only loses history across relaunch.
        }
    }
}

// MARK: - Past conversations

/// One row in the chat History sheet (`GET /agent/chat-sessions`).
/// Conversations are stored by the backend in data_local_storage/chat_storage/.
struct ChatHistoryEntry: Identifiable, Hashable, Sendable, Decodable {
    var id: String { sessionId }
    let sessionId: String
    /// First thing the user asked.
    let title: String
    /// Last agent reply (or last message), one line.
    let preview: String
    let savedAt: Date
    let messageCount: Int

    private enum CodingKeys: String, CodingKey {
        case sessionId = "session_id", title, preview
        case messageCount = "message_count", updatedAt = "updated_at"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        sessionId = try c.decode(String.self, forKey: .sessionId)
        title = (try? c.decode(String.self, forKey: .title)) ?? "Conversation"
        preview = (try? c.decode(String.self, forKey: .preview)) ?? ""
        messageCount = (try? c.decode(Int.self, forKey: .messageCount)) ?? 0
        let raw = (try? c.decode(String.self, forKey: .updatedAt)) ?? ""
        savedAt = Self.parseDate(raw) ?? .distantPast
    }

    private static func parseDate(_ raw: String) -> Date? {
        let plain = ISO8601DateFormatter()
        if let date = plain.date(from: raw) { return date }
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return fractional.date(from: raw)
    }
}

struct ChatSessionsResponse: Decodable, Sendable {
    var sessions: [ChatHistoryEntry]

    private enum CodingKeys: String, CodingKey { case sessions }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        sessions = (try? c.decode([ChatHistoryEntry].self, forKey: .sessions)) ?? []
    }
}
