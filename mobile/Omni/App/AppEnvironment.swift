import SwiftUI
import Observation

/// Root dependency container, created once in `OmniApp`.
///
/// Injected into the view tree as:
/// - `.environment(env)`            → `@Environment(AppEnvironment.self) private var env`
/// - `.environment(env.settings)`   → `@Environment(AppSettings.self)`
/// - `.environment(env.auth)`       → `@Environment(AuthService.self)`
/// - `.environment(env.chat)`       → `@Environment(ChatStore.self)`
/// - `.environment(env.router)`     → `@Environment(AppRouter.self)`
///
/// `APIClient` is not `@Observable`; reach it through `env.api`.
@MainActor
@Observable
final class AppEnvironment {
    let settings: AppSettings
    let api: APIClient
    let auth: AuthService
    let chat: ChatStore
    let router: AppRouter

    init(settings: AppSettings? = nil) {
        let settings = settings ?? AppSettings()
        self.settings = settings
        let api = APIClient(settings: settings)
        let auth = AuthService(settings: settings)
        let chat = ChatStore(api: api, auth: auth)
        self.api = api
        self.auth = auth
        self.chat = chat
        self.router = AppRouter(chatStore: chat)
    }

    /// For SwiftUI previews (uses an isolated UserDefaults suite).
    static func preview() -> AppEnvironment {
        let defaults = UserDefaults(suiteName: "omni.preview") ?? .standard
        return AppEnvironment(settings: AppSettings(defaults: defaults))
    }
}

extension View {
    /// Injects the environment and all its observable members.
    func omniEnvironment(_ env: AppEnvironment) -> some View {
        self
            .environment(env)
            .environment(env.settings)
            .environment(env.auth)
            .environment(env.chat)
            .environment(env.router)
    }
}
