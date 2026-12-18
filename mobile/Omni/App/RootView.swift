import SwiftUI

/// Auth gate: bypass mode or a Supabase session → tabs, otherwise Login.
struct RootView: View {
    @Environment(AuthService.self) private var auth
    @Environment(AppSettings.self) private var settings
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        Group {
            if auth.isAuthenticated {
                MainTabView()
                    .transition(.opacity)
            } else {
                LoginView()
                    .transition(.opacity)
            }
        }
        // App language (Profile → Language): `Text` keys resolve in this locale,
        // and rebuilding the tree re-reads `L(...)` strings. Navigation paths
        // live in AppRouter, so the user stays where they were.
        .environment(\.locale, settings.appLanguage.locale)
        .id(settings.appLanguage)
        .animation(.easeInOut(duration: 0.25), value: auth.isAuthenticated)
        .task { await auth.refreshIfNeeded() }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active {
                Task { await auth.refreshIfNeeded() }
            }
        }
    }
}
