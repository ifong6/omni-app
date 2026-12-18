import SwiftUI

/// Supabase email/password sign-in. Shown by `RootView` when bypass is off and
/// there is no session. Web ref: `frontend/src/pages/Login.jsx`.
struct LoginView: View {
    @Environment(AuthService.self) private var auth
    @Environment(AppSettings.self) private var settings

    @State private var email = ""
    @State private var password = ""
    @State private var errorMessage: String?
    @State private var showServerSettings = false
    @FocusState private var focus: Field?

    private enum Field { case email, password }

    private var canSubmit: Bool {
        !email.trimmingCharacters(in: .whitespaces).isEmpty && !password.isEmpty && !auth.isWorking
    }

    var body: some View {
        ScrollView {
            VStack(spacing: Theme.Spacing.xl) {
                header
                    .padding(.top, Theme.Spacing.xxl)

                VStack(spacing: Theme.Spacing.md) {
                    if !auth.isSupabaseConfigured {
                        notice("Supabase isn't configured in this build. Add mobile/Config/Secrets.xcconfig, or continue without login.",
                               systemImage: "info.circle.fill", tint: Theme.Status.amber)
                    }

                    field(systemImage: "envelope") {
                        TextField("Email", text: $email)
                            .textContentType(.username)
                            .autocorrectionDisabled()
                            .focused($focus, equals: .email)
                            .submitLabel(.next)
                            .onSubmit { focus = .password }
                            #if os(iOS)
                            .keyboardType(.emailAddress)
                            .textInputAutocapitalization(.never)
                            #endif
                    }

                    field(systemImage: "lock") {
                        SecureField("Password", text: $password)
                            .textContentType(.password)
                            .focused($focus, equals: .password)
                            .submitLabel(.go)
                            .onSubmit(signIn)
                    }

                    if let errorMessage {
                        notice(errorMessage, systemImage: "exclamationmark.triangle.fill", tint: Theme.Status.red)
                            .transition(.opacity.combined(with: .move(edge: .top)))
                    }

                    PrimaryButton("Sign In", isLoading: auth.isWorking, action: signIn)
                        .disabled(!canSubmit)
                        .padding(.top, Theme.Spacing.xs)
                }
                .cardStyle(padding: Theme.Spacing.xl, cornerRadius: Theme.Radius.xl)

                VStack(spacing: Theme.Spacing.md) {
                    Button {
                        Haptics.tap()
                        settings.authBypass = true
                    } label: {
                        Label("Continue without login (dev)", systemImage: "hammer")
                            .font(.subheadline.weight(.medium))
                    }
                    .tint(Theme.Colors.primary)

                    Button {
                        showServerSettings = true
                    } label: {
                        Label("Server settings", systemImage: "server.rack")
                            .font(.footnote)
                    }
                    .tint(Theme.Colors.textSecondary)
                }
            }
            .padding(.horizontal, Theme.Spacing.xl)
            .padding(.bottom, Theme.Spacing.xxl)
            .frame(maxWidth: 480)
            .frame(maxWidth: .infinity)
            .animation(.easeInOut(duration: 0.2), value: errorMessage)
        }
        .scrollDismissesKeyboard(.interactively)
        .background(backdrop)
        .sheet(isPresented: $showServerSettings) {
            NavigationStack {
                SettingsView()
                    .toolbar {
                        ToolbarItem(placement: .cancellationAction) {
                            Button("Close") { showServerSettings = false }
                        }
                    }
            }
        }
        .onChange(of: email) { _, _ in errorMessage = nil }
        .onChange(of: password) { _, _ in errorMessage = nil }
    }

    // MARK: - Pieces

    private var header: some View {
        VStack(spacing: Theme.Spacing.md) {
            ZStack {
                RoundedRectangle(cornerRadius: 22, style: .continuous)
                    .fill(.white)
                    .frame(width: 76, height: 76)
                    .shadow(color: .black.opacity(0.12), radius: 16, y: 8)
                OmniLogo(size: 48)
            }
            .accessibilityHidden(true)
            Text("Omni")
                .font(.system(size: 34, weight: .bold, design: .rounded))
                .foregroundStyle(Theme.Colors.primaryDark)
            Text("Sign in to manage jobs, quotations and approvals.")
                .font(.subheadline)
                .foregroundStyle(Theme.Colors.textSecondary)
                .multilineTextAlignment(.center)
        }
    }

    private var backdrop: some View {
        ZStack(alignment: .top) {
            Theme.Colors.background
            LinearGradient(colors: [Theme.Colors.primary.opacity(0.16), .clear],
                           startPoint: .top, endPoint: .center)
        }
        .ignoresSafeArea()
    }

    private func field<Content: View>(systemImage: String, @ViewBuilder content: () -> Content) -> some View {
        HStack(spacing: Theme.Spacing.md) {
            Image(systemName: systemImage)
                .foregroundStyle(Theme.Colors.textTertiary)
                .frame(width: 20)
            content()
        }
        .padding(.horizontal, Theme.Spacing.md)
        .padding(.vertical, 14)
        .background(Theme.Colors.surfaceMuted, in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous)
                .stroke(Theme.Colors.border, lineWidth: 1)
        )
    }

    private func notice(_ text: String, systemImage: String, tint: Color) -> some View {
        HStack(alignment: .top, spacing: Theme.Spacing.sm) {
            Image(systemName: systemImage).foregroundStyle(tint)
            Text(L(text))
                .font(.footnote)
                .foregroundStyle(Theme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .padding(Theme.Spacing.md)
        .background(tint.opacity(0.10), in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
    }

    // MARK: - Actions

    private func signIn() {
        guard canSubmit else { return }
        focus = nil
        errorMessage = nil
        Task {
            do {
                try await auth.signIn(email: email, password: password)
                Haptics.success()
                password = ""
            } catch {
                let apiError = APIError.wrap(error)
                guard !apiError.isCancellation else { return }
                Haptics.error()
                errorMessage = apiError.localizedDescription
            }
        }
    }
}

#if DEBUG
#Preview {
    LoginView().omniEnvironment(.preview())
}
#endif
