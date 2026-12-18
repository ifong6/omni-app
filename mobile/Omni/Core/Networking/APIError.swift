import Foundation

/// Every error thrown by `APIClient` (and by `AgentResponse.normalized`).
/// `errorDescription` is user-presentable — show it in `ErrorBanner`.
enum APIError: LocalizedError, Equatable, Sendable {
    /// The configured base URL (or path) could not form a URL.
    case invalidURL(String)
    /// The server could not be reached (refused, offline, DNS, ATS…).
    case cannotConnect(service: Service, url: String)
    /// No response within the request timeout.
    case timedOut(service: Service)
    /// Non-2xx status. `message` is FastAPI `detail` / Flask `error` when present.
    case http(status: Int, message: String)
    /// 2xx response whose body didn't match the expected model.
    case decoding(String)
    /// Agent endpoint answered HTTP 200 with `status: "fail"` (or an unknown status).
    case agentFailed(String)
    /// Task was cancelled (view disappeared, pull-to-refresh restarted…). Usually ignore.
    case cancelled
    /// Any other URLSession error.
    case transport(String)
    /// Auth-specific failure (GoTrue).
    case unauthorized(String)

    var errorDescription: String? {
        switch self {
        case .invalidURL(let url):
            return L("Invalid server address: %@. Check Profile → Server Settings.", url)
        case .cannotConnect(let service, let url):
            return "Can't reach the \(service.displayName) at \(url). Make sure the backend is running (BIND_HOST=0.0.0.0 for a device) and the address in Profile → Server Settings is correct."
        case .timedOut(let service):
            return L("The %@ took too long to respond. Please try again.", service.displayName)
        case .http(let status, let message):
            return message.isEmpty ? L("Request failed (HTTP %lld).", status) : message
        case .decoding(let detail):
            return "Unexpected response from server. \(detail)"
        case .agentFailed(let message):
            return message
        case .cancelled:
            return L("Request cancelled.")
        case .transport(let message):
            return message
        case .unauthorized(let message):
            return message
        }
    }

    var statusCode: Int? {
        if case .http(let status, _) = self { return status }
        return nil
    }

    /// True for HTTP 404 — e.g. a reconciliation `run_id` wiped by a backend restart.
    var isNotFound: Bool { statusCode == 404 }

    var isCancellation: Bool { self == .cancelled }

    /// True when retrying later might help (connection / timeout / 5xx).
    var isRetryable: Bool {
        switch self {
        case .cannotConnect, .timedOut, .transport: return true
        case .http(let status, _): return status >= 500
        default: return false
        }
    }

    /// Wraps any error as `APIError` (passes `APIError` through unchanged).
    static func wrap(_ error: Error) -> APIError {
        if let apiError = error as? APIError { return apiError }
        if error is CancellationError { return .cancelled }
        if let urlError = error as? URLError, urlError.code == .cancelled { return .cancelled }
        return .transport(error.localizedDescription)
    }
}
