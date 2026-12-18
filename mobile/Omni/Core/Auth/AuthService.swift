import Foundation
import Observation

/// Supabase session persisted in the Keychain.
struct AuthSession: Codable, Hashable, Sendable {
    var accessToken: String
    var refreshToken: String
    /// Absolute expiry.
    var expiresAt: Date
    var userId: String
    var email: String?

    var isExpired: Bool { expiresAt <= Date() }
    /// True within 60 s of expiry.
    var needsRefresh: Bool { expiresAt.timeIntervalSinceNow < 60 }
}

/// Supabase email/password auth over the GoTrue REST API (no SDK).
///
/// The backend never checks tokens, so by default (`settings.authBypass == true`,
/// matching web `AUTH_BYPASS=true`) the user is treated as signed in and
/// `currentUserId` is `settings.devUserId`.
@MainActor
@Observable
final class AuthService {
    private static let keychainKey = "omni.auth.session"
    /// UserDefaults marker. Keychain items survive app deletion but UserDefaults
    /// don't, so a missing marker means a fresh install → drop any stale session.
    private static let installMarkerKey = "omni.auth.installMarker"

    /// Current Supabase session (nil in bypass mode or when signed out).
    private(set) var session: AuthSession?
    /// True while a sign-in / refresh request is running.
    private(set) var isWorking = false

    @ObservationIgnored private let settings: AppSettings
    @ObservationIgnored private let urlSession: URLSession

    init(settings: AppSettings, urlSession: URLSession = .shared) {
        self.settings = settings
        self.urlSession = urlSession
        let defaults = UserDefaults.standard
        if !defaults.bool(forKey: Self.installMarkerKey) {
            Keychain.delete(Self.keychainKey)
            defaults.set(true, forKey: Self.installMarkerKey)
        }
        self.session = Keychain.codable(AuthSession.self, for: Self.keychainKey)
    }

    // MARK: - Public API

    /// Signed in, or auth bypass is on.
    var isAuthenticated: Bool { settings.authBypass || session != nil }

    /// Whether `Config/Secrets.xcconfig` provided Supabase URL + anon key.
    var isSupabaseConfigured: Bool { Secrets.isSupabaseConfigured }

    /// User id to send as `user_id`: Supabase user id, else the dev UUID.
    var currentUserId: String { session?.userId ?? settings.devUserId }

    /// Signed-in email (nil in bypass mode).
    var email: String? { session?.email }

    /// Bearer token if signed in (backend currently ignores it).
    var accessToken: String? { session?.accessToken }

    /// Display name for Profile ("Felix" in bypass mode, matching the web app).
    var displayName: String {
        if let email, let local = email.split(separator: "@").first { return String(local) }
        return settings.authBypass ? "Felix" : "Guest"
    }

    /// `POST {SUPABASE_URL}/auth/v1/token?grant_type=password`.
    func signIn(email: String, password: String) async throws {
        let trimmedEmail = email.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmedEmail.isEmpty, !password.isEmpty else {
            throw APIError.unauthorized("Enter your email and password.")
        }
        isWorking = true
        defer { isWorking = false }
        let body = ["email": trimmedEmail, "password": password]
        let token = try await tokenRequest(grantType: "password", body: body)
        store(token, fallbackEmail: trimmedEmail)
    }

    /// Clears the local session; best-effort `POST /auth/v1/logout`.
    func signOut() {
        if let token = session?.accessToken, let request = try? makeRequest(path: "/auth/v1/logout", query: [], body: nil, bearer: token) {
            let urlSession = self.urlSession
            Task.detached { _ = try? await urlSession.data(for: request) }
        }
        session = nil
        Keychain.delete(Self.keychainKey)
    }

    /// Refreshes the access token when it's within 60 s of expiry.
    /// On a rejected refresh token the session is cleared (user must sign in again).
    func refreshIfNeeded() async {
        guard let current = session, current.needsRefresh, !isWorking else { return }
        isWorking = true
        defer { isWorking = false }
        do {
            let token = try await tokenRequest(grantType: "refresh_token", body: ["refresh_token": current.refreshToken])
            store(token, fallbackEmail: current.email)
        } catch let error as APIError {
            if case .unauthorized = error {
                session = nil
                Keychain.delete(Self.keychainKey)
            }
            // Network / 5xx errors: keep the session and retry next time.
        } catch {}
    }

    // MARK: - GoTrue

    private struct TokenResponse: Decodable {
        var accessToken: String
        var refreshToken: String
        var expiresIn: Double?
        var expiresAt: Double?
        var user: User?

        struct User: Decodable {
            var id: String
            var email: String?
        }

        enum CodingKeys: String, CodingKey {
            case accessToken = "access_token"
            case refreshToken = "refresh_token"
            case expiresIn = "expires_in"
            case expiresAt = "expires_at"
            case user
        }
    }

    private func tokenRequest(grantType: String, body: [String: String]) async throws -> TokenResponse {
        let request = try makeRequest(
            path: "/auth/v1/token",
            query: [URLQueryItem(name: "grant_type", value: grantType)],
            body: try JSONEncoder().encode(body),
            bearer: nil
        )
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await urlSession.data(for: request)
        } catch {
            throw APIError.transport("Can't reach Supabase: \(error.localizedDescription)")
        }
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        guard (200..<300).contains(status) else {
            let message = Self.goTrueErrorMessage(data)
            // Only 4xx means the credentials / refresh token were rejected. A 5xx or
            // rate limit must not wipe a valid session in `refreshIfNeeded`.
            if status >= 500 || status == 429 {
                throw APIError.http(status: status, message: message ?? "Supabase auth is unavailable (HTTP \(status)).")
            }
            throw APIError.unauthorized(message ?? "Sign-in failed (HTTP \(status)).")
        }
        do {
            return try JSONDecoder().decode(TokenResponse.self, from: data)
        } catch {
            throw APIError.decoding("Unexpected Supabase auth response.")
        }
    }

    private func makeRequest(path: String, query: [URLQueryItem], body: Data?, bearer: String?) throws -> URLRequest {
        guard let base = Secrets.supabaseURL, let anonKey = Secrets.supabaseAnonKey else {
            throw APIError.unauthorized("Supabase isn't configured. Add mobile/Config/Secrets.xcconfig or enable auth bypass.")
        }
        guard var components = URLComponents(url: base.appendingPathComponent(path), resolvingAgainstBaseURL: false) else {
            throw APIError.invalidURL(base.absoluteString)
        }
        if !query.isEmpty { components.queryItems = query }
        guard let url = components.url else { throw APIError.invalidURL(base.absoluteString) }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.timeoutInterval = 20
        request.setValue(anonKey, forHTTPHeaderField: "apikey")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("Bearer \(bearer ?? anonKey)", forHTTPHeaderField: "Authorization")
        request.httpBody = body
        return request
    }

    private func store(_ token: TokenResponse, fallbackEmail: String?) {
        let expiresAt: Date
        if let absolute = token.expiresAt {
            expiresAt = Date(timeIntervalSince1970: absolute)
        } else {
            expiresAt = Date().addingTimeInterval(token.expiresIn ?? 3600)
        }
        let newSession = AuthSession(
            accessToken: token.accessToken,
            refreshToken: token.refreshToken,
            expiresAt: expiresAt,
            userId: token.user?.id ?? session?.userId ?? settings.devUserId,
            email: token.user?.email ?? fallbackEmail
        )
        session = newSession
        Keychain.setCodable(newSession, for: Self.keychainKey)
    }

    /// GoTrue errors: `{error_description}`, `{msg}`, `{message}`, or `{error}`.
    private static func goTrueErrorMessage(_ data: Data) -> String? {
        guard let json = try? JSONDecoder().decode(JSONValue.self, from: data) else { return nil }
        for key in ["error_description", "msg", "message", "error"] {
            if let text = json[key]?.stringValue, !text.isEmpty { return text }
        }
        return nil
    }
}
