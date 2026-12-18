import Foundation
import os

/// HTTP client for all three backend services.
///
/// CONCURRENCY: `APIClient` is `@MainActor`-isolated. Call it directly from
/// SwiftUI views, `@MainActor` stores and `.task {}` blocks:
///
/// ```swift
/// let jobs = try await env.api.send(.dashboardJobs()).jobs
/// ```
///
/// `await`ing the network does not block the main thread (URLSession suspends);
/// only request building and JSON decoding run on main, which is cheap for our
/// payload sizes. Base URLs are read live from `AppSettings` on every request,
/// so a change in Profile → Server Settings applies immediately.
///
/// Errors: every thrown error is an `APIError` (see its cases).
@MainActor
final class APIClient {
    private let settings: AppSettings
    private let session: URLSession
    private let logger = Logger(subsystem: "com.omniapp.mobile", category: "API")

    init(settings: AppSettings, session: URLSession? = nil) {
        self.settings = settings
        if let session {
            self.session = session
        } else {
            let config = URLSessionConfiguration.default
            config.waitsForConnectivity = false
            config.timeoutIntervalForResource = RequestTimeout.agent + 60
            config.requestCachePolicy = .reloadIgnoringLocalCacheData
            self.session = URLSession(configuration: config)
        }
    }

    // MARK: - Public

    /// Performs `endpoint` and decodes its response.
    func send<Response>(_ endpoint: Endpoint<Response>) async throws -> Response {
        let request = try makeRequest(for: endpoint)
        let data = try await perform(request, service: endpoint.service)
        do {
            return try endpoint.decode(data)
        } catch let error as APIError {
            throw error
        } catch {
            #if DEBUG
            let snippet = String(decoding: data.prefix(500), as: UTF8.self)
            logger.error("Decode failed for \(endpoint.path, privacy: .public): \(String(describing: error), privacy: .public)\nBody: \(snippet, privacy: .public)")
            #endif
            throw APIError.decoding(Self.describe(decodingError: error))
        }
    }

    /// Server-sent-events variant for the agent `/stream` routes
    /// (backend `main_server._sse`). Each `data:` line is JSON:
    /// `{"type":"step","label":…}` → `onStep(label)`; `{"type":"result",…}` is
    /// the same body the plain route returns and is decoded with `endpoint`.
    /// Falls back to the plain route when the server has no stream route (404).
    func sendStreaming<Response>(
        _ endpoint: Endpoint<Response>,
        onStep: @escaping @MainActor (AgentStep) -> Void
    ) async throws -> Response {
        var streamEndpoint = endpoint
        streamEndpoint.path += "/stream"
        var request = try makeRequest(for: streamEndpoint)
        request.setValue("text/event-stream", forHTTPHeaderField: "Accept")

        let bytes: URLSession.AsyncBytes
        let response: URLResponse
        do {
            (bytes, response) = try await session.bytes(for: request)
        } catch {
            throw mapTransportError(error, service: endpoint.service, request: request)
        }
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        if status == 404 || status == 405 { return try await send(endpoint) }
        guard (200..<300).contains(status) else {
            throw APIError.http(status: status, message: "Request failed (\(status))")
        }

        do {
            for try await line in bytes.lines {
                guard line.hasPrefix("data:") else { continue }   // skips ": keep-alive"
                let payload = Data(line.dropFirst(5).trimmingCharacters(in: .whitespaces).utf8)
                guard let event = try? JSONDecoder().decode(StreamEvent.self, from: payload) else { continue }
                switch event.type {
                case "step":
                    if let label = event.label, !label.isEmpty {
                        onStep(AgentStep(label: label, icon: event.icon ?? AgentStep.Icon.dot.rawValue))
                    }
                case "result":
                    do {
                        return try endpoint.decode(payload)
                    } catch let error as APIError {
                        throw error
                    } catch {
                        throw APIError.decoding(Self.describe(decodingError: error))
                    }
                default:
                    continue
                }
            }
        } catch let error as APIError {
            throw error
        } catch {
            throw mapTransportError(error, service: endpoint.service, request: request)
        }
        throw APIError.transport("The stream ended before a reply arrived.")
    }

    private struct StreamEvent: Decodable {
        var type: String
        var label: String?
        var icon: String?
    }

    /// Raw-bytes variant (status-checked, not decoded).
    func sendRaw<Response>(_ endpoint: Endpoint<Response>) async throws -> Data {
        let request = try makeRequest(for: endpoint)
        return try await perform(request, service: endpoint.service)
    }

    /// Absolute URL for `path` on `service` (nil if the base URL is invalid).
    func url(for service: Service, path: String, query: [URLQueryItem] = []) -> URL? {
        Self.buildURL(base: settings.baseURL(for: service), path: path, query: query)
    }

    /// Connection test used by Profile → Server Settings.
    /// - Parameter baseURL: test this address instead of the saved one (unsaved text field).
    /// - Returns: round-trip time in milliseconds.
    @discardableResult
    func ping(_ service: Service, baseURL: String? = nil) async throws -> Int {
        let base = baseURL ?? settings.baseURL(for: service)
        guard let url = Self.buildURL(base: base, path: service.healthPath, query: []) else {
            throw APIError.invalidURL(base)
        }
        var request = URLRequest(url: url)
        request.timeoutInterval = 5
        let start = Date()
        _ = try await perform(request, service: service)
        return Int(Date().timeIntervalSince(start) * 1000)
    }

    // MARK: - Request building

    private func makeRequest<Response>(for endpoint: Endpoint<Response>) throws -> URLRequest {
        let base = settings.baseURL(for: endpoint.service)
        guard let url = Self.buildURL(base: base, path: endpoint.path, query: endpoint.query) else {
            throw APIError.invalidURL(base + endpoint.path)
        }
        var request = URLRequest(url: url)
        request.httpMethod = endpoint.method.rawValue
        request.timeoutInterval = endpoint.timeout
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        switch endpoint.body {
        case .none:
            break
        case .rawJSON(let data):
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = data
        case .multipart(let form):
            request.setValue(form.contentType, forHTTPHeaderField: "Content-Type")
            request.httpBody = form.encoded()
        }
        return request
    }

    private static func buildURL(base: String, path: String, query: [URLQueryItem]) -> URL? {
        var trimmed = base.trimmingCharacters(in: .whitespacesAndNewlines)
        while trimmed.hasSuffix("/") { trimmed.removeLast() }
        guard !trimmed.isEmpty else { return nil }
        if !trimmed.contains("://") { trimmed = "http://" + trimmed }
        let normalizedPath = path.hasPrefix("/") ? path : "/" + path
        guard var components = URLComponents(string: trimmed + normalizedPath) else { return nil }
        let items = query.filter { $0.value != nil }
        if !items.isEmpty { components.queryItems = (components.queryItems ?? []) + items }
        guard let url = components.url, url.host != nil else { return nil }
        return url
    }

    // MARK: - Transport

    private func perform(_ request: URLRequest, service: Service) async throws -> Data {
        #if DEBUG
        let start = Date()
        let method = request.httpMethod ?? "GET"
        let urlString = request.url?.absoluteString ?? "?"
        #endif
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            let mapped = mapTransportError(error, service: service, request: request)
            #if DEBUG
            logger.debug("✗ \(method, privacy: .public) \(urlString, privacy: .public) — \(mapped.localizedDescription, privacy: .public)")
            #endif
            throw mapped
        }

        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        #if DEBUG
        let elapsed = Int(Date().timeIntervalSince(start) * 1000)
        logger.debug("\(method, privacy: .public) \(urlString, privacy: .public) → \(status) (\(elapsed) ms, \(data.count) B)")
        #endif

        guard (200..<300).contains(status) else {
            throw APIError.http(status: status, message: Self.errorMessage(from: data, status: status))
        }
        return data
    }

    private func mapTransportError(_ error: Error, service: Service, request: URLRequest) -> APIError {
        if error is CancellationError { return .cancelled }
        guard let urlError = error as? URLError else { return .transport(error.localizedDescription) }
        let base = request.url.map { "\($0.scheme ?? "http")://\($0.host ?? "")\($0.port.map { ":\($0)" } ?? "")" } ?? settings.baseURL(for: service)
        switch urlError.code {
        case .cancelled:
            return .cancelled
        case .timedOut:
            return .timedOut(service: service)
        case .cannotConnectToHost, .cannotFindHost, .networkConnectionLost, .notConnectedToInternet,
             .dnsLookupFailed, .appTransportSecurityRequiresSecureConnection, .secureConnectionFailed,
             .internationalRoamingOff, .dataNotAllowed, .resourceUnavailable:
            return .cannotConnect(service: service, url: base)
        default:
            return .transport(urlError.localizedDescription)
        }
    }

    /// Extracts a readable message from an error body:
    /// FastAPI `{"detail": "..."}` or `{"detail": [{"msg": ...}]}` (422),
    /// Flask `{"error": "..."}`, or `{"message": "..."}`; falls back to raw text.
    nonisolated static func errorMessage(from data: Data, status: Int) -> String {
        if let json = try? JSONDecoder().decode(JSONValue.self, from: data) {
            if let detail = json["detail"] {
                if let text = detail.stringValue { return text }
                if let items = detail.arrayValue {
                    let messages = items.compactMap { item -> String? in
                        guard let msg = item["msg"]?.stringValue else { return item.stringValue }
                        let location = item["loc"]?.arrayValue?.compactMap(\.stringValue).joined(separator: ".")
                        return location.map { "\($0): \(msg)" } ?? msg
                    }
                    if !messages.isEmpty { return messages.joined(separator: "\n") }
                }
                return detail.jsonString()
            }
            if let error = json["error"]?.stringValue { return error }
            if let message = json["message"]?.stringValue { return message }
            if let result = json["result"]?.stringValue { return result }
        }
        let text = String(decoding: data.prefix(300), as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
        if text.isEmpty || text.hasPrefix("<") {
            return HTTPURLResponse.localizedString(forStatusCode: status).capitalized + " (HTTP \(status))"
        }
        return text
    }

    nonisolated private static func describe(decodingError error: Error) -> String {
        guard let error = error as? DecodingError else { return error.localizedDescription }
        func path(_ context: DecodingError.Context) -> String {
            context.codingPath.map(\.stringValue).joined(separator: ".")
        }
        switch error {
        case .keyNotFound(let key, let ctx): return "Missing '\(key.stringValue)' at \(path(ctx))."
        case .typeMismatch(_, let ctx): return "Type mismatch at \(path(ctx)): \(ctx.debugDescription)"
        case .valueNotFound(_, let ctx): return "Missing value at \(path(ctx))."
        case .dataCorrupted(let ctx): return "Corrupted data at \(path(ctx)): \(ctx.debugDescription)"
        @unknown default: return error.localizedDescription
        }
    }
}
