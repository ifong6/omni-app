import SwiftUI

/// Past Omni conversations (stored by the backend in data_local_storage/chat_storage),
/// shown in the left drawer (`HistoryDrawerContainer`). Tapping one reopens it in
/// the Omni tab; the current one is saved first. Long-press a row to delete it.
struct ChatHistoryPanel: View {
    /// Close the drawer.
    var onClose: () -> Void

    @Environment(ChatStore.self) private var chat
    @Environment(AppRouter.self) private var router

    @State private var entries: [ChatHistoryEntry]?
    @State private var loadError: String?
    @State private var actionError: String?
    @State private var openingId: String?
    @State private var search = ""
    @FocusState private var searchFocused: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            header
            tabLinks
            content
        }
        .safeAreaInset(edge: .bottom, spacing: 0) { bottomBar }
        .background(Theme.Colors.card.ignoresSafeArea())
        // Mounted only while the drawer is open, so this reloads on every open.
        .onChange(of: router.isHistoryOpen) { _, open in
            if !open { searchFocused = false }
        }
        .task { await reload() }
    }

    // MARK: Header

    private var header: some View {
        HStack {
            Text("Omnigence")
                .font(.largeTitle.weight(.bold))
                .foregroundStyle(Theme.Colors.textPrimary)
            Spacer()
        }
        .padding(.horizontal, Theme.Spacing.xl)
        .padding(.top, Theme.Spacing.lg)
        .padding(.bottom, Theme.Spacing.md)
    }

    // MARK: Tab shortcuts

    /// Jump to another tab straight from the drawer.
    private var tabLinks: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach([AppTab.home, .jobs, .approvals, .reconciliation]) { tab in
                Button {
                    Haptics.tap()
                    onClose()
                    router.selectedTab = tab
                } label: {
                    HStack(spacing: Theme.Spacing.md) {
                        Image(systemName: tab.systemImage)
                            .font(.system(size: 18, weight: .medium))
                            .foregroundStyle(Theme.Colors.textSecondary)
                            .frame(width: 26)
                        Text(tab.title)
                            .font(.body)
                            .foregroundStyle(Theme.Colors.textPrimary)
                            .frame(maxWidth: .infinity, alignment: .leading)
                        if tab == .approvals, router.approvalsBadgeCount > 0 {
                            Text(String(router.approvalsBadgeCount))
                                .font(.caption.weight(.semibold))
                                .foregroundStyle(.white)
                                .padding(.horizontal, 7)
                                .padding(.vertical, 2)
                                .background(Theme.Colors.primary, in: Capsule())
                        }
                    }
                    .padding(.horizontal, Theme.Spacing.xl)
                    .padding(.vertical, 10)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("drawer-tab-\(tab.rawValue)")
            }
            Divider()
                .padding(.horizontal, Theme.Spacing.xl)
                .padding(.top, Theme.Spacing.sm)
        }
    }

    // MARK: Content

    @ViewBuilder
    private var content: some View {
        if let loadError {
            VStack(alignment: .leading, spacing: Theme.Spacing.md) {
                Text(loadError)
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textSecondary)
                Button("Try again") { Task { await reload() } }
                    .font(.subheadline.weight(.semibold))
            }
            .padding(.horizontal, Theme.Spacing.xl)
            Spacer()
        } else if let entries {
            let groups = Self.grouped(filtered(entries))
            if groups.isEmpty {
                Text(search.isEmpty ? L("Your conversations with Omni appear here.") : L("No conversations match “%@”.", search))
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .padding(.horizontal, Theme.Spacing.xl)
                Spacer()
            } else {
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 0) {
                        if let actionError {
                            Label(actionError, systemImage: "exclamationmark.triangle.fill")
                                .font(.footnote)
                                .foregroundStyle(Theme.Status.red)
                                .padding(.horizontal, Theme.Spacing.xl)
                                .padding(.bottom, Theme.Spacing.sm)
                        }
                        ForEach(groups, id: \.title) { group in
                            Text(group.title)
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(Theme.Colors.textTertiary)
                                .padding(.horizontal, Theme.Spacing.xl)
                                .padding(.top, Theme.Spacing.lg)
                                .padding(.bottom, Theme.Spacing.xs)
                            ForEach(group.entries) { row($0) }
                        }
                    }
                    .padding(.bottom, Theme.Spacing.lg)
                }
                .scrollDismissesKeyboard(.immediately)
                .refreshable { await reload() }
            }
        } else {
            ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    private func row(_ entry: ChatHistoryEntry) -> some View {
        let isCurrent = entry.id == chat.sessionId
        return Button {
            Task { await open(entry) }
        } label: {
            HStack(spacing: Theme.Spacing.md) {
                Text(entry.title)
                    .font(.body.weight(isCurrent ? .semibold : .regular))
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(1)
                    .frame(maxWidth: .infinity, alignment: .leading)
                if openingId == entry.id {
                    ProgressView().controlSize(.small)
                } else if isCurrent {
                    Circle()
                        .fill(Theme.Colors.primary)
                        .frame(width: 8, height: 8)
                        .accessibilityLabel("Current conversation")
                }
            }
            .padding(.horizontal, Theme.Spacing.xl)
            .padding(.vertical, 12)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(openingId != nil)
        .contextMenu {
            if !isCurrent {
                Button("Delete", systemImage: "trash", role: .destructive) { delete(entry) }
            }
        }
        .accessibilityIdentifier("chat-history-row")
    }

    // MARK: Bottom bar (settings + search + new conversation)

    private var bottomBar: some View {
        HStack(spacing: Theme.Spacing.md) {
            // Settings live in the Profile tab.
            Button {
                Haptics.tap()
                onClose()
                router.openProfile()
            } label: {
                Image(systemName: "gearshape")
                    .font(.system(size: 20, weight: .medium))
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .frame(width: 50, height: 50)
                    .background(Theme.Colors.card, in: Circle())
                    .overlay(Circle().strokeBorder(Theme.Colors.border, lineWidth: 1))
            }
            .buttonStyle(PressableButtonStyle())
            .accessibilityLabel("Settings")
            .accessibilityIdentifier("drawer-settings")

            HStack(spacing: Theme.Spacing.sm) {
                Image(systemName: "magnifyingglass")
                    .foregroundStyle(Theme.Colors.textTertiary)
                TextField("Search", text: $search)
                    .focused($searchFocused)
                    .submitLabel(.search)
                if !search.isEmpty {
                    Button { search = "" } label: {
                        Image(systemName: "xmark.circle.fill").foregroundStyle(Theme.Colors.textTertiary)
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Clear search")
                }
            }
            .padding(.horizontal, Theme.Spacing.lg)
            .frame(height: 50)
            .background(Theme.Colors.surfaceMuted, in: Capsule())

            Button {
                Haptics.impact()
                chat.newSession()
                router.chatEntrance = true   // the fresh chat rises in, same as opening one from a screen
                onClose()
                router.selectedTab = .omni
            } label: {
                Image(systemName: "square.and.pencil")
                    .font(.system(size: 19, weight: .semibold))
                    .foregroundStyle(.white)
                    .frame(width: 50, height: 50)
                    .background(Theme.Colors.primary, in: Circle())
                    .shadow(color: Theme.Colors.primary.opacity(0.35), radius: 8, y: 3)
            }
            .buttonStyle(PressableButtonStyle())
            .accessibilityLabel("New conversation")
            .accessibilityIdentifier("drawer-new-conversation")
        }
        .padding(.horizontal, Theme.Spacing.lg)
        .padding(.top, Theme.Spacing.sm)
        .padding(.bottom, Theme.Spacing.sm)
        .background(Theme.Colors.card)
    }

    // MARK: Actions

    private func filtered(_ entries: [ChatHistoryEntry]) -> [ChatHistoryEntry] {
        let query = search.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty else { return entries }
        return entries.filter {
            $0.title.localizedCaseInsensitiveContains(query) || $0.preview.localizedCaseInsensitiveContains(query)
        }
    }

    private func reload() async {
        do {
            entries = try await chat.loadHistory()
            loadError = nil
        } catch {
            if entries == nil { loadError = L("Couldn't load your conversations.") + " " + error.localizedDescription }
        }
    }

    private func open(_ entry: ChatHistoryEntry) async {
        guard entry.id != chat.sessionId else { onClose(); router.selectedTab = .omni; return }
        openingId = entry.id
        actionError = nil
        do {
            try await chat.openPastSession(entry.sessionId)
            Haptics.tap()
            openingId = nil
            onClose()
            router.selectedTab = .omni   // opened from Home / Jobs / Approvals
        } catch {
            openingId = nil
            actionError = L("Couldn't open that conversation.")
        }
    }

    private func delete(_ entry: ChatHistoryEntry) {
        entries?.removeAll { $0.id == entry.id }
        Task {
            do {
                try await chat.deletePastSession(entry.sessionId)
            } catch {
                actionError = L("Couldn't delete that conversation.")
                await reload()
            }
        }
    }

    // MARK: Grouping

    private struct Group {
        let title: String
        var entries: [ChatHistoryEntry]
    }

    /// Today / Yesterday / Previous 7 days / Month Year — newest first.
    private static func grouped(_ entries: [ChatHistoryEntry]) -> [Group] {
        let calendar = Calendar.current
        let now = Date()
        var groups: [Group] = []
        for entry in entries {
            let title: String
            if calendar.isDateInToday(entry.savedAt) {
                title = L("Today")
            } else if calendar.isDateInYesterday(entry.savedAt) {
                title = L("Yesterday")
            } else if let days = calendar.dateComponents([.day], from: entry.savedAt, to: now).day, days < 7 {
                title = L("Previous 7 days")
            } else {
                title = entry.savedAt.formatted(.dateTime.month(.wide).year().locale(AppLanguage.current.locale))
            }
            if groups.last?.title == title {
                groups[groups.count - 1].entries.append(entry)
            } else {
                groups.append(Group(title: title, entries: [entry]))
            }
        }
        return groups
    }
}

// MARK: - Drawer container

/// Wraps the whole app: when `router.isHistoryOpen`, the app slides right (rounded
/// corners + shadow, like a card) and the history panel shows on the left. Tap
/// the visible part of the app — or drag it left — to close.
struct HistoryDrawerContainer<Content: View>: View {
    @Environment(AppRouter.self) private var router
    @ViewBuilder var content: Content

    /// Leftward drag while open (≤ 0).
    @GestureState private var drag: CGFloat = 0
    /// The panel exists only while open (or animating closed), so its fields
    /// never sit hidden in the view tree.
    @State private var panelMounted = false

    var body: some View {
        GeometryReader { proxy in
            let width = min(proxy.size.width * 0.86, 380)
            let base: CGFloat = router.isHistoryOpen ? width : 0
            let offset = max(0, base + drag)
            let progress = width > 0 ? offset / width : 0

            ZStack(alignment: .leading) {
                if panelMounted {
                    ChatHistoryPanel(onClose: close)
                        // The stack below ignores the safe area, so give the
                        // panel the status-bar / home-indicator margins itself.
                        .padding(.top, proxy.safeAreaInsets.top)
                        .padding(.bottom, proxy.safeAreaInsets.bottom)
                        .frame(width: width)
                        // Slight parallax: the panel trails the app as it slides.
                        .offset(x: (progress - 1) * width * 0.25)
                        .allowsHitTesting(router.isHistoryOpen)
                }

                content
                    .clipShape(RoundedRectangle(cornerRadius: progress > 0 ? 34 : 0, style: .continuous))
                    .shadow(color: .black.opacity(0.12 * progress), radius: 18, x: -4)
                    .offset(x: offset)
                    .overlay {
                        if router.isHistoryOpen {
                            // Catches taps / drags on the visible part of the app.
                            Color.black.opacity(0.06 * progress)
                                .clipShape(RoundedRectangle(cornerRadius: 34, style: .continuous))
                                .offset(x: offset)
                                .contentShape(Rectangle().offset(x: offset))
                                .onTapGesture(perform: close)
                                .gesture(closeDrag(width: width))
                                .accessibilityElement()
                                .accessibilityLabel("Close history")
                                .accessibilityAddTraits(.isButton)
                                .accessibilityIdentifier("close-history")
                        }
                    }
            }
            // Cover the whole screen: the rounded clip must not cut the tab bar /
            // home-indicator area. The keyboard region is left alone so the
            // composer still lifts above the keyboard.
            .ignoresSafeArea(.container)
        }
        .background(Theme.Colors.card.ignoresSafeArea())
        .onChange(of: router.isHistoryOpen, initial: true) { _, open in
            if open { panelMounted = true }
        }
    }

    private func closeDrag(width: CGFloat) -> some Gesture {
        DragGesture(minimumDistance: 8)
            .updating($drag) { value, state, _ in
                state = min(0, value.translation.width)
            }
            .onEnded { value in
                let moved = min(0, value.predictedEndTranslation.width)
                if -moved > width * 0.35 { close() }
            }
    }

    private func close() {
        withAnimation(.snappy(duration: 0.32)) {
            router.isHistoryOpen = false
        } completion: {
            if !router.isHistoryOpen { panelMounted = false }
        }
    }
}


/// Top-left "menu" mark (long line over a shorter one) that opens the
/// conversations drawer. Used on Omni, Home, Jobs and Approvals.
struct HistoryMenuButton: View {
    @Environment(AppRouter.self) private var router
    /// Extra work before opening (Omni stops dictation and drops the keyboard).
    var beforeOpen: () -> Void = {}

    var body: some View {
        Button {
            Haptics.tap()
            beforeOpen()
            withAnimation(.snappy(duration: 0.32)) { router.isHistoryOpen = true }
        } label: {
            VStack(alignment: .leading, spacing: 5) {
                Capsule().frame(width: 19, height: 2.2)
                Capsule().frame(width: 11, height: 2.2)
            }
            .foregroundStyle(Theme.Colors.textPrimary)
            .frame(width: 22, height: 22, alignment: .leading)
        }
        .accessibilityLabel("Past conversations")
        .accessibilityIdentifier("chat-history")
    }
}

extension View {
    /// The conversations-drawer button at the top left (see HistoryMenuButton).
    func historyMenuButton() -> some View {
        toolbar {
            ToolbarItem(placement: .topBarLeading) { HistoryMenuButton() }
        }
    }
}
