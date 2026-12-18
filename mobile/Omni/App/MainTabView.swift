import SwiftUI

/// Five tabs, each with its own NavigationStack bound to the router's path.
struct MainTabView: View {
    @Environment(AppRouter.self) private var router
    @Environment(AppEnvironment.self) private var env
    @Environment(\.scenePhase) private var scenePhase
    @State private var keyboardShown = false

    var body: some View {
        @Bindable var router = router
        // The Omni history drawer slides the whole app aside (ChatHistoryPanel.swift).
        HistoryDrawerContainer {
            // Borderless icon bar under the tabs (replaces the system glass tab
            // bar); hidden while typing so the composer sits on the keyboard.
            VStack(spacing: 0) {
            TabView(selection: $router.selectedTab) {
                tab(.home) { HomeView() }
                tab(.jobs) { JobsListView() }
                tab(.omni) { ChatView() }
                tab(.approvals) { ApprovalsView() }
                    .badge(router.approvalsBadgeCount)
                tab(.reconciliation) { ReconciliationTabView() }
                // Profile isn't a tab (a 6th tab lands in a "More" list): AppRouter.openProfile().
            }
            .tint(Theme.Colors.textPrimary)   // toolbar buttons & menus are dark; blue is set explicitly where wanted
                if !keyboardShown {
                    OmniTabBar(selection: $router.selectedTab, badges: [.approvals: router.approvalsBadgeCount])
                }
            }
        }
        #if canImport(UIKit)
        .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillShowNotification)) { _ in
            keyboardShown = true
        }
        .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillHideNotification)) { _ in
            keyboardShown = false
        }
        #endif
        .task { await refreshApprovalsBadge() }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active { Task { await refreshApprovalsBadge() } }
        }
        .onChange(of: router.selectedTab) { _, _ in
            Task { await refreshApprovalsBadge() }
        }
    }

    private func tab<Content: View>(_ tab: AppTab, @ViewBuilder content: () -> Content) -> some View {
        NavigationStack(path: router.pathBinding(for: tab)) {
            content()
                .appDestinations()
        }
        .toolbar(.hidden, for: .tabBar)
        .tag(tab)
    }

    /// Best effort: failures keep the previous count.
    private func refreshApprovalsBadge() async {
        if let response = try? await env.api.send(Endpoints.dashboardQuotations()) {
            router.quotationsPendingCount = response.quotations.approvalsPendingCount
        }
        if let response = try? await env.api.send(Endpoints.dashboardInvoices()) {
            router.invoicesPendingCount = response.invoices.approvalsPendingCount
        }
        if let response = try? await env.api.send(Endpoints.dashboardReceipts()) {
            router.receiptsPendingCount = response.receipts.approvalsPendingCount
        }
    }
}

/// Icons only, a soft pill behind the selected tab, no outer border.
struct OmniTabBar: View {
    @Binding var selection: AppTab
    var badges: [AppTab: Int] = [:]

    var body: some View {
        HStack(spacing: 0) {
            ForEach(AppTab.barTabs) { tab in
                item(tab)
            }
        }
        .padding(.horizontal, Theme.Spacing.lg)
        .padding(.top, 6)
        .padding(.bottom, max(Self.windowBottomInset - 6, 8))
        .background(barColor.ignoresSafeArea(edges: .bottom))
    }

    /// The app root ignores the container safe area (history drawer), so read
    /// the home-indicator inset from the window.
    private static var windowBottomInset: CGFloat {
        #if canImport(UIKit)
        let scene = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first
        return scene?.keyWindow?.safeAreaInsets.bottom ?? 0
        #else
        return 0
        #endif
    }

    /// Same as the screen behind it, so the bar has no visible edge.
    private var barColor: Color {
        selection == .omni ? ChatColors.chatBackground : Theme.Colors.background
    }

    private func item(_ tab: AppTab) -> some View {
        let selected = tab == selection
        return Button {
            if !selected { Haptics.selection() }
            selection = tab
        } label: {
            icon(tab, selected: selected)
                .foregroundStyle(selected ? Theme.Colors.textPrimary : Theme.Colors.textTertiary)
                .frame(width: 64, height: 44)
                .background {
                    if selected {
                        // The Omni tab lights up in its logo blue; others use a grey pill.
                        Capsule().fill(tab == .omni ? Self.logoBlue.opacity(0.12) : Color(light: 0x000000, lightOpacity: 0.06, dark: 0xFFFFFF, darkOpacity: 0.10))
                    }
                }
                .overlay(alignment: .topTrailing) {
                    if let count = badges[tab], count > 0 {
                        Text("\(count)")
                            .font(.caption2.weight(.bold))
                            .foregroundStyle(.white)
                            .padding(.horizontal, 5)
                            .frame(minWidth: 17, minHeight: 17)
                            .background(Theme.Status.red, in: Capsule())
                            .offset(x: -8, y: 2)
                    }
                }
                .frame(maxWidth: .infinity)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .animation(.snappy(duration: 0.2), value: selection)
        .accessibilityLabel(tab.title)
        .accessibilityAddTraits(selected ? [.isSelected, .isButton] : .isButton)
        .accessibilityIdentifier("tab-\(tab.rawValue)")
    }

    static let logoBlue = Theme.Colors.logoBlue

    @ViewBuilder
    private func icon(_ tab: AppTab, selected: Bool) -> some View {
        if tab == .omni {
            // Always the blue logo; brightens and pops slightly when selected.
            Image("OmniLogo")
                .renderingMode(.template)
                .resizable()
                .scaledToFit()
                .frame(width: 23, height: 23)
                .foregroundStyle(selected ? Self.logoBlue : Self.logoBlue.opacity(0.55))
                .scaleEffect(selected ? 1.08 : 1)
        } else {
            Image(systemName: tab.filledSystemImage)
                .font(.system(size: 20, weight: .semibold))
        }
    }
}

extension AppTab {
    var filledSystemImage: String {
        switch self {
        case .home: return "house.fill"
        case .jobs: return "doc.text.fill"
        case .omni: return "sparkles"
        case .approvals: return "checkmark.seal.fill"
        case .reconciliation: return "arrow.left.arrow.right.circle.fill"
        case .profile: return "person.crop.circle.fill"
        }
    }
}

extension [DashboardQuotation] {
    /// Quotations waiting on a human step (sign → send → client signs back).
    var approvalsPendingCount: Int { filter { $0.step != nil }.count }
}
