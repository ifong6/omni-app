import SwiftUI

@main
struct OmniApp: App {
    @State private var env = AppEnvironment()

    var body: some Scene {
        WindowGroup {
            RootView()
                .omniEnvironment(env)
                .tint(Theme.Colors.textPrimary)   // toolbar buttons & menus are dark; blue is set explicitly where wanted
        }
    }
}
