import Foundation

/// The three backend processes the app talks to. Base URLs live in `AppSettings`.
enum Service: String, CaseIterable, Codable, Hashable, Sendable, Identifiable {
    /// FastAPI orchestrator + dashboard + reconciliation (`:8000`).
    case main
    /// Flask legacy API — templates (`:5001`).
    case flask
    /// Voice agent (`:8010`) — not used in v1 beyond the connection test.
    case voice

    var id: String { rawValue }

    var displayName: String {
        switch self {
        case .main: return L("Main API")
        case .flask: return L("Templates API")
        case .voice: return L("Voice API")
        }
    }

    /// Path used by the Profile "Test" button.
    var healthPath: String {
        switch self {
        case .main: return "/health"
        case .flask: return "/api/health"
        case .voice: return "/health"
        }
    }
}

enum HTTPMethod: String, Sendable {
    case get = "GET"
    case post = "POST"
    case put = "PUT"
    case patch = "PATCH"
    case delete = "DELETE"
}

/// Request body. JSON is encoded eagerly so `Endpoint` stays `Sendable`.
enum RequestBody: Sendable {
    case none
    /// Pre-encoded JSON bytes. Prefer `RequestBody.json(_:)` with an Encodable.
    case rawJSON(Data)
    case multipart(MultipartFormData)

    /// Encodes `value` with `JSONEncoder.omni` (explicit snake_case CodingKeys on the model).
    static func json<T: Encodable>(_ value: T) -> RequestBody {
        do {
            return .rawJSON(try JSONEncoder.omni.encode(value))
        } catch {
            assertionFailure("Failed to encode request body \(T.self): \(error)")
            return .rawJSON(Data("{}".utf8))
        }
    }
}

/// Default timeouts. Agent calls run LLM graphs and can take minutes.
enum RequestTimeout {
    static let standard: TimeInterval = 30
    static let agent: TimeInterval = 600
    static let upload: TimeInterval = 180
}

/// A typed description of one HTTP call. Build these with the factories in
/// `Endpoints+*.swift`, then run them with `APIClient.send(_:)`.
struct Endpoint<Response: Sendable>: Sendable {
    var service: Service
    var method: HTTPMethod
    /// Path beginning with "/" — already percent-encoded where needed (use `Endpoint.encodePath`).
    var path: String
    var query: [URLQueryItem]
    var body: RequestBody
    var timeout: TimeInterval
    /// Turns the raw 2xx response body into `Response`.
    var decode: @Sendable (Data) throws -> Response

    init(
        service: Service,
        method: HTTPMethod,
        path: String,
        query: [URLQueryItem] = [],
        body: RequestBody = .none,
        timeout: TimeInterval = RequestTimeout.standard,
        decode: @escaping @Sendable (Data) throws -> Response
    ) {
        self.service = service
        self.method = method
        self.path = path
        self.query = query
        self.body = body
        self.timeout = timeout
        self.decode = decode
    }
}

extension Endpoint where Response: Decodable {
    /// Endpoint whose response is decoded with `JSONDecoder.omni`.
    init(
        service: Service,
        method: HTTPMethod,
        path: String,
        query: [URLQueryItem] = [],
        body: RequestBody = .none,
        timeout: TimeInterval = RequestTimeout.standard
    ) {
        self.init(service: service, method: method, path: path, query: query, body: body, timeout: timeout) { data in
            try JSONDecoder.omni.decode(Response.self, from: data)
        }
    }
}

extension Endpoint {
    /// Percent-encodes a single path segment (ids like "Q-JCP-26-01-1" or
    /// template names with spaces / CJK characters such as "Bbb建築工程有限公司 Quotation").
    static func encodePath(_ segment: String) -> String {
        var allowed = CharacterSet.urlPathAllowed
        allowed.remove(charactersIn: "/?#")
        return segment.addingPercentEncoding(withAllowedCharacters: allowed) ?? segment
    }
}

/// Placeholder response for endpoints whose body we ignore.
struct EmptyResponse: Decodable, Sendable {
    init() {}
    init(from decoder: Decoder) throws {}
}
