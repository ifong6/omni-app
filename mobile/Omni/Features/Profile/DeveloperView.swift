import SwiftUI

/// Dev toggles: login bypass, dev user id, chat / reconciliation resets, build info.
struct DeveloperView: View {
    @Environment(AuthService.self) private var auth
    @Environment(AppSettings.self) private var settings
    @Environment(ChatStore.self) private var chat

    @State private var confirm: PendingAction?
    @State private var toast: String?

    enum PendingAction: String, Identifiable {
        case regenerateUserId, resetChat, clearRunId
        var id: String { rawValue }
    }

    var body: some View {
        @Bindable var settings = settings
        List {
            Section {
                Toggle(isOn: $settings.authBypass) {
                    Label("Bypass login", systemImage: "person.badge.key")
                }
                .tint(Theme.Colors.primary)
                LabeledContent("Supabase", value: L(auth.isSupabaseConfigured ? "Configured" : "Not configured"))
                if let session = auth.session {
                    LabeledContent("Token expires", value: Formatters.dateTime(session.expiresAt))
                }
            } header: {
                Text("Authentication")
            } footer: {
                Text(settings.authBypass
                     ? "Matches web AUTH_BYPASS=true. The dev user id below is sent as user_id."
                     : "Turning bypass off without a session shows the sign-in screen.")
            }

            Section {
                VStack(alignment: .leading, spacing: Theme.Spacing.xs) {
                    Text("Dev user id")
                        .font(.subheadline)
                        .foregroundStyle(Theme.Colors.textSecondary)
                    Text(settings.devUserId)
                        .font(Theme.Fonts.mono)
                        .textSelection(.enabled)
                }
                LabeledContent("Current user_id") {
                    Text(auth.currentUserId)
                        .font(Theme.Fonts.mono)
                        .lineLimit(1)
                        .truncationMode(.middle)
                }
                Button("Regenerate dev user id") { confirm = .regenerateUserId }
            } header: {
                Text("Identity")
            } footer: {
                Text("Used as user_id while login is bypassed. A new id applies immediately.")
            }

            Section {
                Button("Reset chat session") { confirm = .resetChat }
                LabeledContent("Session id") {
                    Text(chat.sessionId)
                        .font(Theme.Fonts.mono)
                        .lineLimit(1)
                        .truncationMode(.middle)
                }
                Button("Clear reconciliation run id") { confirm = .clearRunId }
                    .disabled(settings.lastRunId == nil)
                LabeledContent("Run id", value: settings.lastRunId ?? "None")
            } header: {
                Text("Data")
            }

            Section {
                LabeledContent("Version", value: Self.version)
                LabeledContent("Build", value: Self.build)
                LabeledContent("Bundle id", value: Bundle.main.bundleIdentifier ?? "-")
            } header: {
                Text("About")
            }
        }
        #if os(iOS)
        .listStyle(.insetGrouped)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .navigationTitle("Developer")
        .confirmationDialog(confirmTitle, isPresented: isConfirming, titleVisibility: .visible, presenting: confirm) { action in
            Button(confirmButton(action), role: .destructive) { perform(action) }
            Button("Cancel", role: .cancel) {}
        }
        .overlay(alignment: .bottom) {
            if let toast {
                Text(toast)
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(.white)
                    .padding(.horizontal, Theme.Spacing.lg)
                    .padding(.vertical, Theme.Spacing.sm)
                    .background(Theme.Colors.textPrimary.opacity(0.9), in: Capsule())
                    .padding(.bottom, Theme.Spacing.xl)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            }
        }
        .animation(.easeInOut(duration: 0.2), value: toast)
    }

    // MARK: - Confirmation

    private var isConfirming: Binding<Bool> {
        Binding(get: { confirm != nil }, set: { if !$0 { confirm = nil } })
    }

    private var confirmTitle: String {
        switch confirm {
        case .regenerateUserId: return "Generate a new dev user id? Data tied to the old id won't be visible."
        case .resetChat: return "Start a new chat session? The current conversation is cleared."
        case .clearRunId: return "Forget the reconciliation run id?"
        case nil: return ""
        }
    }

    private func confirmButton(_ action: PendingAction) -> String {
        switch action {
        case .regenerateUserId: return "Regenerate"
        case .resetChat: return "Reset Chat"
        case .clearRunId: return "Clear"
        }
    }

    private func perform(_ action: PendingAction) {
        switch action {
        case .regenerateUserId:
            settings.regenerateDevUserId()
            show("New dev user id applied")
        case .resetChat:
            chat.newSession()
            show("Chat reset")
        case .clearRunId:
            settings.lastRunId = nil
            show("Run id cleared")
        }
        Haptics.success()
    }

    private func show(_ message: String) {
        toast = message
        Task {
            try? await Task.sleep(for: .seconds(2))
            if toast == message { toast = nil }
        }
    }

    // MARK: - Build info

    private static var version: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "-"
    }

    private static var build: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "-"
    }
}

#if DEBUG
#Preview {
    NavigationStack { DeveloperView() }
        .omniEnvironment(.preview())
}
#endif
