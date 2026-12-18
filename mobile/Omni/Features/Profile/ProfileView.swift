import SwiftUI

/// Feature-local pushes from the Profile tab.
enum ProfileRoute: Hashable {
    case settings
    case templates
    case developer
    case language
}

/// Profile tab: account, server settings, voice language, template library,
/// developer tools and sign out. Web refs: `frontend/src/pages/Profile.jsx`.
struct ProfileView: View {
    @Environment(AuthService.self) private var auth
    @Environment(AppSettings.self) private var settings

    @State private var confirmSignOut = false
    @State private var copiedId = false

    var body: some View {
        @Bindable var settings = settings
        List {
            Section { accountHeader }

            Section {
                NavigationLink(value: ProfileRoute.language) {
                    row("Language", systemImage: "globe", tint: Theme.Colors.primary,
                        detail: settings.appLanguage.nativeName)
                }
                .accessibilityIdentifier("profile-language")
            } header: {
                Text("General")
            } footer: {
                Text("The language of the app's menus and labels.")
            }

            Section {
                NavigationLink(value: ProfileRoute.settings) {
                    row("Server Settings", systemImage: "server.rack", tint: Theme.Status.blue,
                        detail: hostSummary)
                }
            } header: {
                Text("Server")
            }

            Section {
                Picker(selection: $settings.speechLocale) {
                    ForEach(AppSettings.supportedSpeechLocales, id: \.id) { locale in
                        Text(L(locale.name)).tag(locale.id)
                    }
                } label: {
                    row("Speech Language", systemImage: "waveform", tint: Theme.Colors.accent)
                }
            } header: {
                Text("Voice")
            } footer: {
                Text("Used for on-device dictation in the Omni chat composer.")
            }

            Section {
                NavigationLink(value: ProfileRoute.templates) {
                    row("Template Library", systemImage: "doc.on.doc", tint: Theme.Status.amber)
                }
            } header: {
                Text("Templates")
            }

            Section {
                NavigationLink(value: ProfileRoute.developer) {
                    row("Developer", systemImage: "hammer", tint: Theme.Status.gray,
                        detail: settings.authBypass ? "Bypass on" : nil)
                }
            } header: {
                Text("Developer")
            }

            Section {
                Button(role: .destructive) {
                    confirmSignOut = true
                } label: {
                    HStack {
                        Spacer()
                        Text(settings.authBypass && auth.session == nil ? "Exit Dev Mode" : "Sign Out")
                            .fontWeight(.semibold)
                        Spacer()
                    }
                }
            } footer: {
                if settings.authBypass && auth.session == nil {
                    Text("You're using a dev account (login bypass). Exiting turns bypass off and shows the sign-in screen.")
                }
            }
        }
        #if os(iOS)
        .listStyle(.insetGrouped)
        #endif
        .navigationTitle("Profile")
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)   // same as Home
        #endif
        .navigationDestination(for: ProfileRoute.self) { route in
            switch route {
            case .settings: SettingsView()
            case .templates: TemplatesLibraryView()
            case .developer: DeveloperView()
            case .language: LanguageSettingsView()
            }
        }
        .confirmationDialog(signOutTitle, isPresented: $confirmSignOut, titleVisibility: .visible) {
            Button(settings.authBypass && auth.session == nil ? "Exit Dev Mode" : "Sign Out", role: .destructive) {
                signOut()
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text(signOutMessage)
        }
    }

    // MARK: - Account header

    private var accountHeader: some View {
        HStack(spacing: Theme.Spacing.md) {
            ZStack {
                Circle()
                    .fill(Theme.Colors.brandGradient)   // brand blue, never purple
                Text(initial)
                    .font(.title2.weight(.bold))
                    .foregroundStyle(.white)
            }
            .frame(width: 56, height: 56)
            .accessibilityHidden(true)

            VStack(alignment: .leading, spacing: Theme.Spacing.xxs) {
                Text(auth.email ?? auth.displayName)
                    .font(.headline)
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(1)
                    .truncationMode(.middle)
                if settings.authBypass && auth.session == nil {
                    StatusBadge(text: L("Login bypass"), tone: .warning, size: .small)
                } else if auth.session != nil {
                    StatusBadge(text: L("Signed in"), tone: .success, size: .small)
                }
                Button {
                    copyUserId()
                } label: {
                    HStack(spacing: Theme.Spacing.xs) {
                        Text(auth.currentUserId)
                            .font(Theme.Fonts.mono)
                            .lineLimit(1)
                            .truncationMode(.middle)
                        Image(systemName: copiedId ? "checkmark" : "doc.on.doc")
                            .font(.caption2)
                    }
                    .foregroundStyle(copiedId ? Theme.Status.green : Theme.Colors.textSecondary)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Copy user ID")
            }
        }
        .padding(.vertical, Theme.Spacing.xs)
    }

    private var initial: String {
        let source = auth.email ?? auth.displayName
        return source.first.map { String($0).uppercased() } ?? "D"
    }

    private var hostSummary: String? {
        URL(string: settings.mainBaseURL)?.host
    }

    // MARK: - Rows

    private func row(_ title: String, systemImage: String, tint: Color, detail: String? = nil) -> some View {
        HStack(spacing: Theme.Spacing.md) {
            Image(systemName: systemImage)
                .font(.footnote.weight(.semibold))
                .foregroundStyle(.white)
                .frame(width: 28, height: 28)
                .background(tint, in: RoundedRectangle(cornerRadius: 7, style: .continuous))
            Text(L(title))
                .foregroundStyle(Theme.Colors.textPrimary)
            if let detail {
                Spacer()
                Text(L(detail))
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .lineLimit(1)
            }
        }
    }

    // MARK: - Actions

    private var signOutTitle: String {
        L(settings.authBypass && auth.session == nil ? "Exit dev mode?" : "Sign out?")
    }

    private var signOutMessage: String {
        if settings.authBypass && auth.session == nil {
            return L(auth.isSupabaseConfigured
                ? "Login bypass will be turned off and you'll need to sign in with your Omni account."
                : "Supabase isn't configured in this build, so you'll only be able to continue without login.")
        }
        return L("You'll need to sign in again to use Omni.")
    }

    private func signOut() {
        Haptics.warning()
        auth.signOut()
        // In bypass mode the gate would stay open; turn bypass off to reach Login.
        settings.authBypass = false
    }

    private func copyUserId() {
        #if os(iOS)
        UIPasteboard.general.string = auth.currentUserId
        #endif
        Haptics.success()
        copiedId = true
        Task {
            try? await Task.sleep(for: .seconds(1.5))
            copiedId = false
        }
    }
}

#if DEBUG
#Preview {
    NavigationStack { ProfileView() }
        .omniEnvironment(.preview())
}
#endif
