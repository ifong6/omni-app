import SwiftUI
import Observation

/// Tabs of `MainTabView`.
enum AppTab: String, CaseIterable, Hashable, Identifiable {
    case home, jobs, omni, approvals, reconciliation, profile

    var id: String { rawValue }

    /// The bottom bar = the TabView's tabs (at most 5, or SwiftUI adds a "More" list).
    /// Profile isn't one: it is pushed from the drawer (Profile / ⚙︎), see `openProfile()`.
    static let barTabs: [AppTab] = [.home, .jobs, .omni, .approvals, .reconciliation]

    var title: String {
        switch self {
        case .home: return L("Home")
        case .jobs: return L("Jobs")
        case .omni: return L("Omni")
        case .approvals: return L("Approvals")
        case .reconciliation: return L("Reconciliation")
        case .profile: return L("Profile")
        }
    }

    var systemImage: String {
        switch self {
        case .home: return "house"
        case .jobs: return "doc.text"
        case .omni: return "sparkles"
        case .approvals: return "checkmark.seal"
        case .reconciliation: return "arrow.left.arrow.right.circle"
        case .profile: return "person.crop.circle"
        }
    }
}

/// App-wide navigation destinations, pushed onto a tab's `NavigationPath`.
/// Resolved by `View.appDestinations()` (applied to every tab's stack).
/// Feature-local destinations may use their own Hashable types +
/// `.navigationDestination(for:)` inside the feature.
enum AppRoute: Hashable {
    /// Job detail by job UUID (`DashboardJob.id`), opened on `segment`
    /// (Overview / Quotations / Invoices).
    case job(id: String, segment: JobDetailViewModel.Segment = .overview)
    /// Profile & settings — opened from the drawer onto the current tab
    /// (it isn't a tab: SwiftUI moves a 6th tab into a "More" list).
    case profile
    /// A 工作 tile's list (需跟進, 待收款, 已完成 · 2026, …).
    case jobList(JobsTile)
}

/// Approvals screen segment (deep-linkable).
enum ApprovalsSegment: String, CaseIterable, Hashable, Identifiable {
    case quotations, invoices, receipts   // reconciliation is its own tab
    var id: String { rawValue }
    var title: String {
        switch self {
        case .quotations: return L("Quotations")
        case .invoices: return L("Invoices")
        case .receipts: return L("Receipts")
        }
    }
}

/// Tab selection, per-tab navigation stacks, and cross-feature navigation.
@MainActor
@Observable
final class AppRouter {
    var selectedTab: AppTab = AppRouter.initialTab

    /// DEBUG: launch with `-OmniStartTab jobs` (any AppTab raw value) to open a specific tab.
    private static var initialTab: AppTab {
        #if DEBUG
        if let raw = UserDefaults.standard.string(forKey: "OmniStartTab"), let tab = AppTab(rawValue: raw),
           AppTab.barTabs.contains(tab) {
            return tab
        }
        #endif
        return .home
    }

    var homePath = NavigationPath()
    var jobsPath = NavigationPath()
    var omniPath = NavigationPath()
    var approvalsPath = NavigationPath()
    var reconciliationPath = NavigationPath()
    var profilePath = NavigationPath()

    /// Segment the Approvals tab should show (set by deep links; the view binds to it).
    var approvalsSegment: ApprovalsSegment = .quotations

    /// Approvals tab badge: quotations in CREATED + ISSUED. Refreshed by `MainTabView`
    /// (appear / foreground / tab switch) and by `QuotationApprovalsView` after each load.
    var approvalsBadgeCount: Int { quotationsPendingCount + invoicesPendingCount + receiptsPendingCount }
    /// Quotations to send / awaiting signature.
    var quotationsPendingCount = 0
    /// Invoices to send / awaiting payment.
    var invoicesPendingCount = 0
    /// Receipts to send.
    var receiptsPendingCount = 0

    /// Omni chat history drawer (slides in from the left over the whole app;
    /// see `HistoryDrawerContainer`). Opened from the Omni tab's History button.
    var isHistoryOpen = false

    /// Bumped whenever `openChat` runs, so ChatView can focus the composer
    /// (`.onChange(of: router.chatFocusRequest)`).
    private(set) var chatFocusRequest = 0

    /// Set when another screen opens Omni; ChatView slides up + fades in, then clears it.
    var chatEntrance = false

    @ObservationIgnored private let chatStore: ChatStore

    init(chatStore: ChatStore) {
        self.chatStore = chatStore
    }

    // MARK: - Paths

    /// Binding to a tab's NavigationPath (for `NavigationStack(path:)`).
    func pathBinding(for tab: AppTab) -> Binding<NavigationPath> {
        Binding(
            get: { self.path(for: tab) },
            set: { self.setPath($0, for: tab) }
        )
    }

    func path(for tab: AppTab) -> NavigationPath {
        switch tab {
        case .home: return homePath
        case .jobs: return jobsPath
        case .omni: return omniPath
        case .approvals: return approvalsPath
        case .reconciliation: return reconciliationPath
        case .profile: return profilePath
        }
    }

    func setPath(_ path: NavigationPath, for tab: AppTab) {
        switch tab {
        case .home: homePath = path
        case .jobs: jobsPath = path
        case .omni: omniPath = path
        case .approvals: approvalsPath = path
        case .reconciliation: reconciliationPath = path
        case .profile: profilePath = path
        }
    }

    func popToRoot(_ tab: AppTab) {
        setPath(NavigationPath(), for: tab)
    }

    // MARK: - Cross-feature navigation

    /// Switches to the Omni tab and primes the chat:
    /// - `prefill`: composer text (not sent).
    /// - `intent`: e.g. "quotation:create" → next send goes to `/agent/finance`.
    /// - `context`: active job/quotation for orchestrator calls.
    /// `newConversation`: start a fresh conversation first (the current one is
    /// kept in the history drawer) — used by "Create …" actions so the task
    /// isn't mixed up with an earlier chat. An empty current chat is reused.
    func openChat(
        prefill: String? = nil, intent: String? = nil, context: FinanceContext? = nil,
        placeholder: String? = nil, newConversation: Bool = false
    ) {
        if newConversation && !chatStore.messages.isEmpty { chatStore.newSession() }
        chatStore.prepare(prefill: prefill, intent: intent, context: context, placeholder: placeholder)
        popToRoot(.omni)
        if selectedTab != .omni { chatEntrance = true }
        selectedTab = .omni
        chatFocusRequest += 1
    }

    /// Chat bar on Home / a job page: open Omni and send `text` right away.
    func sendToChat(_ text: String, context: FinanceContext? = nil) {
        openChat(context: context)
        chatStore.submit(text)
    }

    /// The + menu on Home / a job page: run a quick action in Omni (or follow its route).
    func runQuickAction(_ action: QuickAction, context: FinanceContext? = nil) {
        if action.intent == nil, let route = action.route {
            handle(path: route)
            return
        }
        openChat(context: context)
        chatStore.submitQuickAction(action)
    }

    /// Pushes Profile onto the current tab's stack (drawer → Profile / ⚙︎).
    func openProfile() {
        let tab = selectedTab == .profile ? .home : selectedTab
        var path = self.path(for: tab)
        path.append(AppRoute.profile)
        setPath(path, for: tab)
        selectedTab = tab
    }

    /// Switches to Jobs and pushes the job detail.
    func openJob(id: String) {
        selectedTab = .jobs
        var path = NavigationPath()
        path.append(AppRoute.job(id: id))
        jobsPath = path
    }

    /// Switches to Approvals on the given segment.
    func openApprovals(_ segment: ApprovalsSegment) {
        approvalsSegment = segment
        popToRoot(.approvals)
        selectedTab = .approvals
    }

    /// Maps an agent `ui_action` to native navigation. Returns true if handled.
    /// - `navigate` + `/dashboard/jobs/:id` → job detail
    /// - `/dashboard` (and other `/dashboard/*`) → Jobs tab
    /// - `/finance/reconcile*` → Approvals › Reconciliation
    /// - `/finance/quotations*`, `/approvals*` → Approvals › Quotations
    /// - `/`, `/home` → Home; `/profile`, `/settings*` → Profile; `/chat` → Omni
    /// `template_upload` is NOT handled (desktop-only) → returns false.
    @discardableResult
    func handle(uiAction: UIAction) -> Bool {
        guard case .navigate(let rawPath) = uiAction.kind else { return false }
        return handle(path: rawPath)
    }

    /// Path-based variant of `handle(uiAction:)`.
    @discardableResult
    func handle(path rawPath: String) -> Bool {
        let path = Self.normalize(rawPath)
        let parts = path.split(separator: "/").map(String.init)

        if parts.count >= 3, parts[0] == "dashboard", parts[1] == "jobs" {
            openJob(id: parts[2].removingPercentEncoding ?? parts[2])
            return true
        }
        if parts.first == "dashboard" || parts.first == "jobs" {
            popToRoot(.jobs)
            selectedTab = .jobs
            return true
        }
        if parts.first == "finance", parts.count >= 2, parts[1].hasPrefix("reconcil") {
            popToRoot(.reconciliation)
            selectedTab = .reconciliation
            return true
        }
        if parts.first == "approvals" || (parts.first == "finance" && parts.dropFirst().first?.hasPrefix("quotation") == true) {
            openApprovals(.quotations)
            return true
        }
        if parts.isEmpty || parts.first == "home" {
            popToRoot(.home)
            selectedTab = .home
            return true
        }
        if parts.first == "profile" || parts.first == "settings" {
            openProfile()
            return true
        }
        if parts.first == "chat" {
            selectedTab = .omni
            return true
        }
        return false
    }

    /// Strips scheme/host, query and fragment; lowercases nothing (ids are case-sensitive).
    private static func normalize(_ raw: String) -> String {
        var path = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if let url = URL(string: path), url.scheme != nil { path = url.path }
        if let q = path.firstIndex(where: { $0 == "?" || $0 == "#" }) { path = String(path[..<q]) }
        return path
    }
}

extension View {
    /// Registers `AppRoute` destinations. Applied to every tab's NavigationStack root.
    func appDestinations() -> some View {
        navigationDestination(for: AppRoute.self) { route in
            switch route {
            case .job(let id, let segment):
                JobDetailView(jobId: id, segment: segment)
            case .profile:
                ProfileView()
            case .jobList(let tile):
                JobsTileListView(tile: tile)
            }
        }
    }
}
