import SwiftUI

/// Server base URLs for the three backends, each with a connection test.
/// Edits are validated and saved on submit / "Save"; "Test" pings the text in
/// the field (saved or not) via `APIClient.ping(_:baseURL:)`.
struct SettingsView: View {
    @Environment(AppEnvironment.self) private var env
    @Environment(AppSettings.self) private var settings

    @State private var drafts: [Service: String] = [:]
    @State private var results: [Service: PingResult] = [:]
    @State private var lanHost = ""
    @State private var confirmReset = false
    @FocusState private var focused: Service?

    private static let services: [Service] = [.main, .flask, .voice]

    enum PingResult: Equatable {
        case testing
        case ok(ms: Int)
        case failed(String)
    }

    var body: some View {
        Form {
            ForEach(Self.services, id: \.self) { service in
                Section {
                    urlField(for: service)
                    if let error = validationError(for: service) {
                        Label(error, systemImage: "exclamationmark.triangle.fill")
                            .font(.footnote)
                            .foregroundStyle(Theme.Status.red)
                    }
                    testRow(for: service)
                    if case .failed(let message) = results[service] {
                        Text(L(message))
                            .font(.caption)
                            .foregroundStyle(Theme.Colors.textSecondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                } header: {
                    Text("\(service.displayName) · :\(String(Self.defaultPort(for: service)))")
                } footer: {
                    Text(footer(for: service))
                }
            }

            Section {
                HStack {
                    TextField("192.168.1.20", text: $lanHost)
                        .autocorrectionDisabled()
                        #if os(iOS)
                        .keyboardType(.decimalPad)
                        .textInputAutocapitalization(.never)
                        #endif
                    Button("Apply") { applyLANHost() }
                        .disabled(lanHost.trimmingCharacters(in: .whitespaces).isEmpty)
                }
            } header: {
                Text("Use LAN IP")
            } footer: {
                Text("""
                The simulator reaches your Mac at 127.0.0.1. A physical iPhone needs the Mac's LAN IP \
                (System Settings → Wi-Fi → Details, or run `ipconfig getifaddr en0` / `en1`), e.g. http://192.168.1.x:8000. Start the servers with \
                BIND_HOST=0.0.0.0 so they accept connections from other devices. Applying sets all \
                three URLs with their default ports.
                """)
            }

            Section {
                Button("Test All") { testAll() }
                Button("Reset to Defaults", role: .destructive) { confirmReset = true }
            }
        }
        .navigationTitle("Server Settings")
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .toolbar {
            ToolbarItem(placement: .confirmationAction) {
                if focused != nil {
                    Button("Done") { focused = nil }
                }
            }
        }
        .onAppear(perform: loadDrafts)
        .onChange(of: focused) { old, _ in
            if let old { commit(old) }
        }
        .onDisappear { Self.services.forEach(commit) }
        .confirmationDialog("Reset server URLs?", isPresented: $confirmReset, titleVisibility: .visible) {
            Button("Reset", role: .destructive) {
                settings.resetServerURLs()
                loadDrafts()
                results = [:]
            }
        } message: {
            Text("All three URLs go back to 127.0.0.1 with their default ports.")
        }
    }

    // MARK: - Rows

    private func urlField(for service: Service) -> some View {
        TextField(AppSettings.defaultBaseURL(for: service), text: binding(for: service))
            .font(.body.monospaced())
            .autocorrectionDisabled()
            .focused($focused, equals: service)
            .submitLabel(.done)
            .onSubmit { commit(service) }
            #if os(iOS)
            .keyboardType(.URL)
            .textInputAutocapitalization(.never)
            .textContentType(.URL)
            #endif
    }

    private func testRow(for service: Service) -> some View {
        HStack(spacing: Theme.Spacing.sm) {
            Button {
                Task { await test(service) }
            } label: {
                Label("Test", systemImage: "antenna.radiowaves.left.and.right")
            }
            .disabled(results[service] == .testing || validationError(for: service) != nil)
            .buttonStyle(.borderless)

            Spacer(minLength: Theme.Spacing.sm)

            switch results[service] {
            case .testing:
                ProgressView().controlSize(.small)
            case .ok(let ms):
                Label("\(ms) ms", systemImage: "checkmark.circle.fill")
                    .font(.subheadline.monospacedDigit())
                    .foregroundStyle(Theme.Status.green)
            case .failed:
                Label("Failed", systemImage: "xmark.circle.fill")
                    .font(.subheadline)
                    .foregroundStyle(Theme.Status.red)
            case nil:
                EmptyView()
            }
        }
    }

    private func footer(for service: Service) -> String {
        switch service {
        case .main: return L("Orchestrator, dashboard and reconciliation. Tests GET /health.")
        case .flask: return L("Legacy Flask API, used for the template library. Tests GET /api/health.")
        case .voice: return L("Optional voice agent. Tests GET /health.")
        }
    }

    // MARK: - State

    private func binding(for service: Service) -> Binding<String> {
        Binding(
            get: { drafts[service] ?? settings.baseURL(for: service) },
            set: { newValue in
                drafts[service] = newValue
                results[service] = nil
            }
        )
    }

    private func loadDrafts() {
        for service in Self.services {
            drafts[service] = settings.baseURL(for: service)
        }
    }

    private func draft(for service: Service) -> String {
        (drafts[service] ?? settings.baseURL(for: service)).trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// nil when valid: needs http(s) scheme and a host.
    private func validationError(for service: Service) -> String? {
        Self.validate(draft(for: service))
    }

    static func validate(_ raw: String) -> String? {
        if raw.isEmpty { return "Enter a URL." }
        guard let url = URL(string: raw), let scheme = url.scheme?.lowercased() else {
            return L("Not a valid URL.")
        }
        guard scheme == "http" || scheme == "https" else { return "URL must start with http:// or https://." }
        guard let host = url.host, !host.isEmpty else { return "URL is missing a host." }
        return nil
    }

    /// Saves the draft if it's valid and changed. Strips a trailing slash.
    private func commit(_ service: Service) {
        var value = draft(for: service)
        guard Self.validate(value) == nil else { return }
        while value.hasSuffix("/") { value.removeLast() }
        drafts[service] = value
        if value != settings.baseURL(for: service) {
            settings.setBaseURL(value, for: service)
        }
    }

    private func applyLANHost() {
        var host = lanHost.trimmingCharacters(in: .whitespacesAndNewlines)
        // Accept a pasted URL too ("http://192.168.1.20:8000" → "192.168.1.20").
        if host.contains("://"), let parsed = URL(string: host)?.host { host = parsed }
        guard !host.isEmpty else { return }
        settings.applyHost(host)
        loadDrafts()
        results = [:]
        lanHost = ""
        focused = nil
        Haptics.success()
    }

    private func test(_ service: Service) async {
        commit(service)
        let base = draft(for: service)
        guard Self.validate(base) == nil else { return }
        results[service] = .testing
        do {
            let ms = try await env.api.ping(service, baseURL: base)
            results[service] = .ok(ms: ms)
            Haptics.success()
        } catch {
            let apiError = APIError.wrap(error)
            if apiError.isCancellation {
                results[service] = nil
            } else {
                results[service] = .failed(apiError.localizedDescription)
                Haptics.error()
            }
        }
    }

    private func testAll() {
        focused = nil
        for service in Self.services {
            Task { await test(service) }
        }
    }

    private static func defaultPort(for service: Service) -> Int {
        URL(string: AppSettings.defaultBaseURL(for: service))?.port ?? 0
    }
}

#if DEBUG
#Preview {
    NavigationStack { SettingsView() }
        .omniEnvironment(.preview())
}
#endif
