import Foundation

// FastAPI :8000 — backend/main_server.py (/agent/chat-sessions*).
// Past Omni conversations, stored by the backend as one JSON file per session
// in data_local_storage/chat_storage/. The app's `ChatSnapshot` is sent and
// returned as-is (ISO-8601 dates, see `ChatPersistence.encoder/decoder`).

extension Endpoints {
    /// `GET /agent/chat-sessions[?user_id=]` — summaries, newest first.
    /// No `userId` lists every stored conversation.
    static func listChatSessions(userId: String?) -> Endpoint<ChatSessionsResponse> {
        Endpoint(
            service: .main, method: .get, path: "/agent/chat-sessions",
            query: userId.map { [URLQueryItem(name: "user_id", value: $0)] } ?? []
        )
    }

    /// `GET /agent/chat-sessions/{id}` — the full snapshot. 404 when missing.
    static func chatSession(id: String) -> Endpoint<ChatSnapshot> {
        Endpoint(service: .main, method: .get, path: "/agent/chat-sessions/\(segment(id))") { data in
            try ChatPersistence.decoder.decode(ChatSessionEnvelope.self, from: data).snapshot
        }
    }

    /// `PUT /agent/chat-sessions/{id}` — create or replace the stored conversation.
    static func saveChatSession(_ snapshot: ChatSnapshot, userId: String) -> Endpoint<EmptyResponse> {
        let body = (try? ChatPersistence.encoder.encode(ChatSessionUpload(userId: userId, snapshot: snapshot))) ?? Data("{}".utf8)
        return Endpoint(
            service: .main, method: .put,
            path: "/agent/chat-sessions/\(segment(snapshot.sessionId))",
            body: .rawJSON(body)
        )
    }

    /// `DELETE /agent/chat-sessions/{id}`.
    static func deleteChatSession(id: String) -> Endpoint<EmptyResponse> {
        Endpoint(service: .main, method: .delete, path: "/agent/chat-sessions/\(segment(id))")
    }

    /// `POST /agent/transcribe` — chat-bar dictation: a WAV recording in, text
    /// out (model DICTATION_STT_MODEL). `locale` is the app's speech locale
    /// ("zh-HK", "en-US"…); the backend uses it to pick the Chinese script.
    static func transcribe(wav: Data, locale: String) -> Endpoint<TranscriptionResponse> {
        var form = MultipartFormData()
        form.addFile(name: "file", fileName: "dictation.wav", mimeType: "audio/wav", data: wav)
        form.addField(name: "locale", value: locale)
        return Endpoint(
            service: .main, method: .post, path: "/agent/transcribe",
            body: .multipart(form), timeout: RequestTimeout.upload
        )
    }
}

struct TranscriptionResponse: Decodable, Sendable {
    let text: String
}

private struct ChatSessionEnvelope: Decodable {
    let snapshot: ChatSnapshot
}

private struct ChatSessionUpload: Encodable {
    let userId: String
    let snapshot: ChatSnapshot

    enum CodingKeys: String, CodingKey {
        case userId = "user_id", snapshot
    }
}
