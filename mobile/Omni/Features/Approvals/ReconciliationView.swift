import SwiftUI

/// Reconciliation tab root (bottom bar). Owns the store the reconciliation
/// screens share, and pushes an exception's detail.
/// Does NOT create a NavigationStack — MainTabView owns it.
struct ReconciliationTabView: View {
    @Environment(AppEnvironment.self) private var env
    @State private var store = ReconciliationStore()

    var body: some View {
        ReconciliationView()
            .environment(store)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .omniScreenBackground()
            .navigationTitle("Reconciliation")
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)   // same as Home
            #endif
            .historyMenuButton()
            .task { await store.loadIfNeeded(env: env) }
            .navigationDestination(for: ExceptionRoute.self) { route in
                ExceptionDetailView(exceptionId: route.id)
                    .environment(store)
            }
    }
}

/// Reconciliation screen: saved run (summary + OPEN exception queue) or entry points
/// (demo run / statement upload). Web refs: finance-reconciliation/components/ExceptionQueue.tsx,
/// ReconciliationDashboardPage.tsx.
struct ReconciliationView: View {
    @Environment(AppEnvironment.self) private var env
    @Environment(ReconciliationStore.self) private var store

    @State private var isSelecting = false
    @State private var selection: Set<String> = []
    @State private var pendingAction: PendingExceptionAction?
    @State private var showStatement = false
    @State private var showBankbookPhoto = false
    @State private var bankbookPhoto: BankbookPhoto?
    @State private var confirmClear = false

    var body: some View {
        content
            .task(id: env.settings.lastRunId) { await store.loadIfNeeded(env: env) }
            .toolbar { toolbarContent }
            .sheet(item: $pendingAction) { pending in
                ExceptionActionSheet(pending: pending) { note in
                    exitSelection()
                    return await store.perform(pending.action, on: pending.exceptionIds, reasoning: note, env: env)
                }
            }
            .sheet(isPresented: $showStatement) { ReconcileStatementView() }
            // Photo of the bankbook → read and reconcile it right away.
            .bankbookPhotoSource(isPresented: $showBankbookPhoto) { bankbookPhoto = $0 }
            .sheet(item: $bankbookPhoto) { ReconcileStatementView(initialPhoto: $0) }
            #if DEBUG
            // UI tests: `-OmniReconcileSample <path>` reconciles that statement file
            // (the system file picker can't be driven from UI tests).
            .task {
                if let path = UserDefaults.standard.string(forKey: "OmniReconcileSample"), bankbookPhoto == nil,
                   let data = FileManager.default.contents(atPath: path) {
                    bankbookPhoto = BankbookPhoto(fileName: (path as NSString).lastPathComponent, data: data)
                }
            }
            #endif
            .confirmationDialog("Clear this reconciliation run?", isPresented: $confirmClear, titleVisibility: .visible) {
                Button("Clear run", role: .destructive) {
                    exitSelection()
                    store.clearRun(env: env)
                }
            } message: {
                Text("The run stays on the server; the app just forgets it.")
            }
    }

    // MARK: Phases

    @ViewBuilder
    private var content: some View {
        switch store.phase {
        case .idle:
            ScrollView { noRunState.padding(Theme.Spacing.lg) }
        case .loading:
            LoadingView("Loading reconciliation…")
        case .unavailable:
            ScrollView { unavailableState.padding(Theme.Spacing.lg) }
        case .failed:
            ScrollView {
                VStack(spacing: Theme.Spacing.lg) {
                    if let error = store.loadError {
                        ErrorBanner(error: error, retry: { Task { await store.load(env: env) } })
                    }
                    EmptyStateView(systemImage: "arrow.triangle.2.circlepath", title: "Couldn't load the run",
                                   message: "Check your connection to the server, or clear the run and start again.",
                                   actionTitle: "Clear run") { store.clearRun(env: env) }
                }
                .padding(Theme.Spacing.lg)
            }
            .refreshable { await store.load(env: env) }
        case .loaded:
            runList
        }
    }

    private var noRunState: some View {
        VStack(spacing: Theme.Spacing.lg) {
            if let message = store.bannerMessage {
                ErrorBanner(message: message, dismiss: { store.bannerMessage = nil })
            }
            if let notice = store.notice {
                HStack(alignment: .top, spacing: Theme.Spacing.sm) {
                    Image(systemName: "info.circle.fill").foregroundStyle(Theme.Status.blue)
                    Text(notice)
                        .font(.subheadline)
                        .foregroundStyle(Theme.Colors.textPrimary)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                .padding(Theme.Spacing.md)
                .background(Theme.Status.blue.opacity(0.08), in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
            }
            EmptyStateView(systemImage: "arrow.left.arrow.right.circle",
                           title: "No reconciliation run",
                           message: "Load a demo run to review exceptions, or reconcile a bank statement against your invoices.")
            VStack(spacing: Theme.Spacing.md) {
                PrimaryButton("Load demo run", systemImage: "sparkles", isLoading: store.isSeeding) {
                    Task { await store.seedDemo(env: env) }
                }
                PrimaryButton("Reconcile a statement", systemImage: "doc.badge.arrow.up", style: .outline) {
                    showStatement = true
                }
                PrimaryButton("Bankbook photo", systemImage: "camera", style: .tinted) {
                    showBankbookPhoto = true
                }
            }
        }
    }

    private var unavailableState: some View {
        VStack(spacing: Theme.Spacing.lg) {
            EmptyStateView(systemImage: "exclamationmark.icloud",
                           title: "Reconciliation dashboard unavailable on this server",
                           message: "This backend doesn't expose the exception dashboard. You can still reconcile a bank statement.")
            VStack(spacing: Theme.Spacing.md) {
                PrimaryButton("Reconcile a statement", systemImage: "doc.badge.arrow.up") {
                    showStatement = true
                }
                PrimaryButton("Bankbook photo", systemImage: "camera", style: .tinted) {
                    showBankbookPhoto = true
                }
                PrimaryButton("Try again", systemImage: "arrow.clockwise", style: .outline) {
                    Task { await store.retryAvailability(env: env) }
                }
                if env.settings.lastRunId != nil {
                    Button("Clear saved run", role: .destructive) { store.clearRun(env: env) }
                        .font(.subheadline)
                }
            }
        }
    }

    // MARK: Run list

    private var runList: some View {
        Group {
            // Selection-enabled List only while selecting so NavigationLink taps push normally.
            if isSelecting {
                List(selection: $selection) { runListContent }
            } else {
                List { runListContent }
            }
        }
        .approvalsListStyle()
        .refreshable { await store.load(env: env) }
        .animation(.default, value: store.exceptions)
        #if os(iOS)
        .environment(\.editMode, .constant(isSelecting ? .active : .inactive))
        #endif
        .safeAreaInset(edge: .bottom) {
            if isSelecting { bulkBar }
        }
    }

    @ViewBuilder
    private var runListContent: some View {
        if let message = store.bannerMessage {
            Section {
                ErrorBanner(message: message, dismiss: { store.bannerMessage = nil })
                    .listRowInsets(EdgeInsets())
                    .listRowBackground(Color.clear)
            }
        }

        if let summary = store.summary {
            Section {
                ReconcileSummaryHeader(
                    summary: summary,
                    openCount: store.exceptions.count,
                    aiFixableCount: aiFixable.count,
                    isRefreshing: store.isRefreshing,
                    onAcceptAIFixes: aiFixable.isEmpty || isSelecting ? nil : { request(.approve, for: aiFixable) }
                )
                .listRowInsets(EdgeInsets())
                .listRowBackground(Color.clear)
            }
        }

        if store.exceptions.isEmpty {
            Section {
                EmptyStateView(systemImage: "checkmark.seal.fill", title: "All caught up",
                               message: "No open exceptions in this run.", tint: Theme.Status.green)
                    .listRowBackground(Color.clear)
            }
        } else {
            // Who has to act: you first, then what AI can already fix.
            let needsYou = store.exceptions.filter { !$0.aiFixable }
            if !needsYou.isEmpty {
                Section {
                    ForEach(needsYou) { exceptionRow($0) }
                } header: {
                    ApprovalSectionHeader(title: "Needs your review", count: needsYou.count)
                }
            }
            if !aiFixable.isEmpty {
                Section {
                    ForEach(aiFixable) { exceptionRow($0) }
                } header: {
                    ApprovalSectionHeader(title: "AI suggested a fix", count: aiFixable.count)
                } footer: {
                    Text("Open one to check the fix, or accept them all above.")
                }
            }
        }
    }

    private var aiFixable: [ReconcileException] { store.exceptions.filter(\.aiFixable) }

    @ViewBuilder
    private func exceptionRow(_ exception: ReconcileException) -> some View {
        let row = ExceptionRow(exception: exception)
            .tag(exception.id)
            .swipeActions(edge: .trailing, allowsFullSwipe: false) {
                actionButton(.reject, for: exception)
                actionButton(.approve, for: exception)
            }
            .swipeActions(edge: .leading, allowsFullSwipe: false) {
                actionButton(.escalate, for: exception)
            }
            .contextMenu {
                ForEach(exception.status.allowedActions) { action in
                    Button { request(action, for: [exception]) } label: {
                        Label(action.label, systemImage: action.systemImage)
                    }
                }
            }
        if isSelecting {
            row
        } else {
            NavigationLink(value: ExceptionRoute(id: exception.id)) { row }
        }
    }

    @ViewBuilder
    private func actionButton(_ action: ExceptionAction, for exception: ReconcileException) -> some View {
        if !isSelecting && exception.status.allowedActions.contains(action) {
            Button { request(action, for: [exception]) } label: {
                Label(action.label, systemImage: action.systemImage)
            }
            .tint(action.tone.color)
        }
    }

    private var bulkBar: some View {
        let selected = store.exceptions.filter { selection.contains($0.id) }
        let aiFixable = store.exceptions.filter(\.aiFixable)
        return VStack(spacing: Theme.Spacing.sm) {
            HStack {
                Text(selected.isEmpty ? L("Select exceptions") : L("%lld selected", selected.count))
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(Theme.Colors.textSecondary)
                Spacer()
                if !aiFixable.isEmpty {
                    Button("Select AI-fixable (\(aiFixable.count))") {
                        Haptics.selection()
                        selection = Set(aiFixable.map(\.id))
                    }
                    .font(.subheadline.weight(.medium))
                    .tint(Theme.Colors.primary)
                }
            }
            PrimaryButton(selected.isEmpty ? "Approve" : "Approve \(selected.count)", systemImage: ExceptionAction.approve.systemImage) {
                request(.approve, for: selected)
            }
            .disabled(selected.isEmpty)
        }
        .padding(.horizontal, Theme.Spacing.lg)
        .padding(.vertical, Theme.Spacing.md)
        .background(.bar)
    }

    // MARK: Toolbar

    @ToolbarContentBuilder
    private var toolbarContent: some ToolbarContent {
        ToolbarItemGroup(placement: .primaryAction) {
            if store.phase == .loaded && !store.exceptions.isEmpty {
                Button(isSelecting ? "Done" : "Select") {
                    Haptics.selection()
                    if isSelecting { exitSelection() } else { isSelecting = true }
                }
            }
            Menu {
                Button { showStatement = true } label: {
                    Label("Reconcile a statement", systemImage: "doc.badge.arrow.up")
                }
                if store.phase != .unavailable {
                    Button { Task { exitSelection(); await store.seedDemo(env: env) } } label: {
                        Label(env.settings.lastRunId == nil ? "Load demo run" : "Load new demo run", systemImage: "sparkles")
                    }
                }
                if env.settings.lastRunId != nil {
                    Button(role: .destructive) { confirmClear = true } label: {
                        Label("Clear run", systemImage: "trash")
                    }
                }
            } label: {
                Image(systemName: "ellipsis.circle")
            }
            .accessibilityLabel("Reconciliation options")
        }
    }

    // MARK: Helpers

    private func request(_ action: ExceptionAction, for exceptions: [ReconcileException]) {
        guard !exceptions.isEmpty else { return }
        Haptics.tap()
        pendingAction = PendingExceptionAction(action: action, exceptions: exceptions)
    }

    private func exitSelection() {
        isSelecting = false
        selection = []
    }
}

// MARK: - Summary header

/// What the user needs to know first: how many items need them, how much is
/// already matched, and the one obvious next step (accept the AI's fixes).
struct ReconcileSummaryHeader: View {
    let summary: ReconcileSummary
    var openCount: Int
    var aiFixableCount: Int
    var isRefreshing = false
    var onAcceptAIFixes: (() -> Void)? = nil

    private var progress: Double { max(0, min(1, summary.matchRatePercent / 100)) }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            HStack(alignment: .firstTextBaseline) {
                if openCount == 0 {
                    Label("All caught up", systemImage: "checkmark.seal.fill")
                        .font(.title3.weight(.bold))
                        .foregroundStyle(Theme.Status.green)
                } else {
                    Text(L("%lld items need attention", openCount))
                        .font(.title3.weight(.bold))
                        .foregroundStyle(Theme.Colors.textPrimary)
                }
                Spacer()
                if isRefreshing { ProgressView().controlSize(.small) }
            }

            VStack(alignment: .leading, spacing: 6) {
                HStack(alignment: .firstTextBaseline) {
                    Text(L("%lld of %lld transactions matched", summary.matchedCount, summary.totalRecords))
                        .font(.subheadline)
                        .foregroundStyle(Theme.Colors.textSecondary)
                    Spacer()
                    Text(Formatters.percent(summary.matchRatePercent))
                        .font(.subheadline.weight(.semibold).monospacedDigit())
                        .foregroundStyle(Theme.Colors.textPrimary)
                }
                GeometryReader { geo in
                    ZStack(alignment: .leading) {
                        Capsule().fill(Theme.Colors.surfaceMuted)
                        Capsule().fill(Theme.Colors.primary)
                            .frame(width: geo.size.width * progress)
                    }
                }
                .frame(height: 6)
                .accessibilityHidden(true)
            }

            if let onAcceptAIFixes, aiFixableCount > 0 {
                PrimaryButton(L("Accept AI fixes (%lld)", aiFixableCount), systemImage: "sparkles",
                              style: .tinted, action: onAcceptAIFixes)
                    .accessibilityIdentifier("accept-ai-fixes")
            }
        }
        .cardStyle()
        .accessibilityElement(children: .contain)
    }
}

// MARK: - Exception row

struct ExceptionRow: View {
    let exception: ReconcileException

    /// The transaction itself (payer / description); the issue type when there's none.
    private var title: String {
        exception.transaction?.counterparty?.nonEmpty
            ?? exception.transaction?.description?.nonEmpty
            ?? exception.issueType.label
    }

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Spacing.md) {
            Image(systemName: exception.issueType.systemImage)
                .font(.system(size: 14, weight: .semibold))
                .foregroundStyle(exception.issueType.color)
                .frame(width: 30, height: 30)
                .background(exception.issueType.color.opacity(0.12), in: Circle())

            VStack(alignment: .leading, spacing: 3) {
                HStack(alignment: .firstTextBaseline, spacing: Theme.Spacing.sm) {
                    Text(title)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(Theme.Colors.textPrimary)
                        .lineLimit(1)
                    Spacer(minLength: Theme.Spacing.sm)
                    if let amount = exception.transaction?.amount {
                        // Compact: small "MOP", no ".00" on whole amounts — leaves room for the name.
                        HStack(alignment: .firstTextBaseline, spacing: 3) {
                            Text("MOP")
                                .font(.caption2.weight(.semibold))
                                .foregroundStyle(Theme.Colors.textTertiary)
                            Text(Self.compact(amount))
                                .font(.subheadline.weight(.medium).monospacedDigit())
                                .foregroundStyle(Theme.Colors.textPrimary)
                        }
                        .fixedSize()
                    }
                }
                Text([exception.issueType.label, exception.transaction?.date.map { Formatters.date($0) }]
                    .compactMap { $0 }.joined(separator: " · "))
                    .font(.caption.weight(.medium))
                    .foregroundStyle(exception.issueType.color)
                    .lineLimit(1)
                if !exception.explanation.isEmpty {
                    Text(exception.explanation)
                        .font(.caption)
                        .foregroundStyle(Theme.Colors.textSecondary)
                        .lineLimit(1)
                }
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }

    /// -45000 → "-45,000"; -24999.5 → "-24,999.50".
    static func compact(_ amount: Double) -> String {
        let f = NumberFormatter()
        f.numberStyle = .decimal
        f.locale = Locale(identifier: "en_US_POSIX")
        f.usesGroupingSeparator = true
        f.groupingSeparator = ","
        let whole = amount.rounded() == amount
        f.minimumFractionDigits = whole ? 0 : 2
        f.maximumFractionDigits = whole ? 0 : 2
        return f.string(from: NSNumber(value: amount)) ?? "\(amount)"
    }
}
