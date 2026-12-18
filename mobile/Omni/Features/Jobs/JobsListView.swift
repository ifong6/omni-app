import SwiftUI

/// 工作 tab: a grid of stage tiles — tap the one you care about and its jobs come up
/// already filtered (`JobsTileListView`). Open work counts every year; 已完成 is this year.
/// Search (all years) above the grid; 「＋」 top right starts a new job in Omni.
struct JobsListView: View {
    @Environment(AppEnvironment.self) private var env
    @Environment(AppRouter.self) private var router
    @State private var tiles: JobsTilesResponse?
    @State private var tilesError: APIError?
    /// Search results (the grid hides while searching).
    @State private var search = JobsListViewModel(query: {
        var q = JobsQuery()
        q.period = .thisYear   // this year's matches first, then 其他年份
        q.view = .all
        q.sort = .updated
        return q
    }())
    @State private var searchActive = false
    @State private var pendingDelete: JobsPageItem?
    @State private var preview: DocumentSource?

    var body: some View {
        content
            .omniScreenBackground()
            .navigationTitle("Jobs")
            .historyMenuButton()
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)   // same as Home: title centred in the bar
            #endif
            .searchable(text: $search.query.searchText, isPresented: $searchActive,
                        prompt: Text("Search project, client or number"))
            .toolbar { toolbarContent }
            .refreshable { await reload() }
            .task { await loadTiles() }   // re-runs on reappear: counts follow changes made elsewhere
            .task(id: search.query.searchText) {
                guard search.isSearching else { return }
                try? await Task.sleep(for: .milliseconds(250))
                guard !Task.isCancelled else { return }
                await search.load(api: env.api)
            }
            .sheet(item: $preview, onDismiss: { Task { await reload() } }) { DocumentPreviewSheet(source: $0) }
            .confirmationDialog("Delete this job?", isPresented: deleteDialogBinding,
                                titleVisibility: .visible, presenting: pendingDelete) { item in
                Button(L("Delete %@", item.jobNo), role: .destructive) {
                    Task { await search.delete(item, api: env.api); await loadTiles() }
                }
                Button("Cancel", role: .cancel) {}
            } message: { item in
                Text(L("%@ and its records will be removed. This can't be undone.", item.project))
            }
    }

    @ViewBuilder
    private var content: some View {
        if search.isSearching {
            searchResults
        } else {
            ScrollView {
                VStack(alignment: .leading, spacing: Theme.Spacing.xl) {
                    if let tilesError, tiles == nil {
                        ErrorBanner(error: tilesError, retry: { Task { await loadTiles() } })
                    }
                    // Same section headings as Home.
                    VStack(alignment: .leading, spacing: Theme.Spacing.md + 2) {
                        SectionHeader("Needs your attention")
                        grid
                    }
                    VStack(alignment: .leading, spacing: Theme.Spacing.md + 2) {
                        SectionHeader("Browse")
                        moreRows
                    }
                }
                .padding(.horizontal, Theme.Spacing.lg)
                .padding(.top, Theme.Spacing.sm)
                .padding(.bottom, Theme.Spacing.xl)
            }
        }
    }

    // MARK: - Grid

    /// Tiles are reminders, so only stages with jobs in them show (same order always).
    /// While loading: placeholders; nothing to attend to: one "all caught up" card.
    @ViewBuilder
    private var grid: some View {
        let columns = [GridItem(.flexible(), spacing: Theme.Spacing.md),
                       GridItem(.flexible(), spacing: Theme.Spacing.md)]
        if let tiles {
            let shown = JobsTile.grid.filter { (tiles.tile($0)?.count ?? 0) > 0 }
            if shown.isEmpty {
                AllCaughtUpCard()
            } else {
                VStack(spacing: Theme.Spacing.md) {
                    // The one act-now tile leads, full width, on soft amber: everything past a date.
                    if shown.contains(.overdue) {
                        NavigationLink(value: AppRoute.jobList(.overdue)) {
                            JobsTileCard(tile: .overdue, data: tiles.tile(.overdue), loaded: true)
                        }
                        .buttonStyle(PressableButtonStyle())
                    }
                    // Two columns; an odd one out takes the full width instead of leaving a gap.
                    let rest = shown.filter { $0 != .overdue }
                    let paired = rest.count % 2 == 0 ? rest : Array(rest.dropLast())
                    LazyVGrid(columns: columns, spacing: Theme.Spacing.md) {
                        ForEach(paired, id: \.self) { tile in
                            NavigationLink(value: AppRoute.jobList(tile)) {
                                JobsTileCard(tile: tile, data: tiles.tile(tile), loaded: true,
                                             followUpDays: tiles.followUpDays)
                            }
                            .buttonStyle(PressableButtonStyle())
                        }
                    }
                    if rest.count % 2 == 1, let last = rest.last {
                        NavigationLink(value: AppRoute.jobList(last)) {
                            JobsTileCard(tile: last, data: tiles.tile(last), loaded: true,
                                         followUpDays: tiles.followUpDays)
                        }
                        .buttonStyle(PressableButtonStyle())
                    }
                }
            }
        } else if tilesError == nil {
            LazyVGrid(columns: columns, spacing: Theme.Spacing.md) {
                ForEach(JobsTile.grid.prefix(4), id: \.self) { tile in
                    JobsTileCard(tile: tile, data: nil, loaded: false).redacted(reason: .placeholder)
                }
            }
        }
    }

    /// Less frequent lookups: rows under the grid, so the grid stays about action.
    /// 未完成工作 / 已完成 / 全部工作 — views, not tasks.
    private var moreRows: some View {
        let year = tiles?.year ?? Calendar.current.component(.year, from: Date())
        let rows: [(JobsTile, Int?)] = [
            (.open, tiles?.tile(.open)?.count),
            (.closed(year: year), tiles?.closedThisYear),
            (.all, tiles?.all),
        ]
        return VStack(spacing: 0) {
            ForEach(Array(rows.enumerated()), id: \.offset) { index, row in
                if index > 0 { Divider().padding(.leading, 56) }   // aligned with the text after the icon
                NavigationLink(value: AppRoute.jobList(row.0)) {
                    HStack(spacing: Theme.Spacing.md) {
                        IconBadge(systemName: row.0.icon, hue: row.0.hue, size: 28)
                        Text(row.0.title)
                            .font(.subheadline.weight(.medium))
                            .foregroundStyle(Theme.Colors.textPrimary)
                        Spacer()
                        Text(row.1.map(String.init) ?? "–")
                            .font(.subheadline.monospacedDigit())
                            .foregroundStyle(Theme.Colors.textSecondary)
                        Image(systemName: "chevron.right")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(Theme.Colors.textTertiary)
                    }
                    .padding(.horizontal, Theme.Spacing.lg)
                    .frame(minHeight: 48)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
        .background(Theme.Colors.card, in: RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous)
            .strokeBorder(Theme.Colors.cardBorder, lineWidth: 1))
        .shadow(color: Theme.Shadow.color, radius: Theme.Shadow.radius, x: 0, y: Theme.Shadow.y)
    }

    // MARK: - Search

    private var searchResults: some View {
        List {
            if let error = search.error {
                Section {
                    ErrorBanner(error: error, retry: { Task { await search.load(api: env.api) } },
                                dismiss: { search.error = nil })
                        .listRowInsets(EdgeInsets())
                        .listRowBackground(Color.clear)
                }
            }
            if !search.hasLoaded {
                Section { ForEach(0..<3, id: \.self) { _ in JobPageRow.placeholder.approvalRow() } }
            } else if search.sections.allSatisfy({ $0.items.isEmpty }) {
                Section {
                    Text("No matching jobs")
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(Theme.Colors.textSecondary)
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, Theme.Spacing.xl)
                        .listRowBackground(Color.clear)
                }
            } else {
                ForEach(search.sections.filter { !$0.items.isEmpty }, id: \.group.id) { section in
                    Section {
                        ForEach(section.items) { item in
                            JobListRow(item: item,
                                       isBusy: search.deletingIds.contains(item.id) || search.updatingIds.contains(item.id),
                                       showsStage: true,
                                       onDelete: { pendingDelete = item },
                                       onSign: { preview = .quotation(quoNo: $0) },
                                       onClientSigned: {
                                           Task { await search.markClientSigned(item, api: env.api); await loadTiles() }
                                       })
                        }
                    } header: {
                        JobsGroupHeader(group: section.group)
                    }
                }
            }
        }
        .approvalCardList()
    }

    // MARK: - Toolbar

    @ToolbarContentBuilder
    private var toolbarContent: some ToolbarContent {
        ToolbarItem(placement: .primaryAction) {
            Button {
                Haptics.tap()
                router.openChat(intent: JobChatIntents.createJob,
                                placeholder: L(JobChatIntents.jobPlaceholder), newConversation: true)
            } label: {
                Image(systemName: "plus")
                    .font(.body.weight(.semibold))
                    .foregroundStyle(Theme.Colors.primary)
            }
            .accessibilityLabel(L("New job"))
            .accessibilityIdentifier("new-job")
        }
    }

    // MARK: - Loading

    private func loadTiles() async {
        do {
            tiles = try await env.api.send(Endpoints.jobsTiles())
            tilesError = nil
        } catch {
            let e = APIError.wrap(error)
            if !e.isCancellation { tilesError = e }
        }
    }

    private func reload() async {
        await loadTiles()
        if search.isSearching { await search.load(api: env.api) }
    }

    private var deleteDialogBinding: Binding<Bool> {
        Binding(get: { pendingDelete != nil }, set: { if !$0 { pendingDelete = nil } })
    }
}

/// Shown instead of the grid when no stage has a job waiting.
private struct AllCaughtUpCard: View {
    var body: some View {
        HStack(spacing: Theme.Spacing.md) {
            Image(systemName: "checkmark.seal.fill")
                .font(.title2)
                .foregroundStyle(JobTone.positive)
            VStack(alignment: .leading, spacing: 2) {
                Text("All caught up")
                    .font(.headline)
                    .foregroundStyle(Theme.Colors.textPrimary)
                Text("No jobs are waiting on anything.")
                    .font(.footnote)
                    .foregroundStyle(Theme.Colors.textSecondary)
            }
            Spacer(minLength: 0)
        }
        .padding(Theme.Spacing.lg)
        .background(Theme.Colors.card, in: RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous))
    }
}

/// One grid tile, in Home's card language: coloured icon + grey title, a big count, and a
/// note line. Colour only where it means something: 已逾期 sits on soft amber with an amber
/// count; overdue counts are red; a wait past `followUpDays` is amber.
struct JobsTileCard: View {
    let tile: JobsTile
    let data: JobsTilesResponse.Tile?
    let loaded: Bool
    /// 「最舊 N 日」 turns amber past this many days (jobs_page.follow_up_days).
    var followUpDays = 7

    private var count: Int { data?.count ?? 0 }
    private var isHero: Bool { tile == .overdue }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.xs) {
            HStack(spacing: 8) {
                IconBadge(systemName: tile.icon, hue: tile.hue, size: 26)
                Text(tile.title)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .lineLimit(1)
                    .minimumScaleFactor(0.85)
                Spacer(minLength: 0)
                Image(systemName: "chevron.right")   // every tile opens its list
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textTertiary)
            }
            Text(loaded ? "\(count)" : "–")
                .font(.system(.title, design: .rounded).weight(.bold).monospacedDigit())
                .foregroundStyle(isHero && count > 0 ? Theme.Status.amber : Theme.Colors.textPrimary)
            subline
                .font(.caption.monospacedDigit())
                .lineLimit(1)
                .minimumScaleFactor(0.8)
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(isHero ? Tokens.statusWarningSubtle : Theme.Colors.card,
                    in: RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous)
            .strokeBorder(isHero ? Theme.Status.amber.opacity(0.35) : Theme.Colors.cardBorder, lineWidth: 1))
        .shadow(color: Theme.Shadow.color, radius: Theme.Shadow.radius, x: 0, y: Theme.Shadow.y)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isButton)
    }

    /// One note line per tile — money only where it is real (待收款 / 待開發票 / 未付供應商),
    /// plus what makes it urgent; overdue / late parts are red, a long wait amber.
    /// "$154,300 · 4 項逾期", 待我簽署: "最舊 51 日", 進行中: "1 項已過交期", else "最近交期 12月17日".
    /// 已逾期: what is in it, named after the tiles below — 「4 項待收款 · 2 項未付供應商 · 1 項已過交期」.
    private var subline: Text {
        var parts: [Text] = []
        func quiet(_ s: String) -> Text { Text(s).foregroundColor(Theme.Colors.textSecondary) }
        func alarm(_ s: String) -> Text { Text(s).foregroundColor(Theme.Status.red).fontWeight(.semibold) }
        func caution(_ s: String) -> Text { Text(s).foregroundColor(Theme.Status.amber).fontWeight(.semibold) }

        if tile == .overdue {
            if let n = data?.clientOverdue, n > 0 { parts.append(alarm(L("%lld to collect", n))) }
            if let n = data?.vendorOverdue, n > 0 { parts.append(alarm(L("%lld unpaid to vendors", n))) }
            if let n = data?.pastDeadline, n > 0 { parts.append(alarm(L("%lld past deadline", n))) }
        } else if tile == .stage(.inProgress) {
            // The most urgent fact only (a half-width tile can't fit both): a missed deadline, else the next one.
            if let late = data?.late, late > 0 {
                parts.append(alarm(L("%lld past deadline", late)))
            } else if let next = data?.nextDeadline, let date = Formatters.parseDate(next) {
                let day = date.formatted(.dateTime.month(.abbreviated).day().locale(AppLanguage.current.locale))
                parts.append(quiet(L("Next deadline %@", day)))
            }
        } else {
            if let amount = data?.amount, amount > 0 {
                parts.append(quiet("$" + amount.formatted(.number.precision(.fractionLength(0)))))
            }
            if let days = data?.oldestDays, days > 0 {
                let text = L("Oldest %lld days", days)
                parts.append(days > followUpDays ? caution(text) : quiet(text))
            }
            if let late = data?.overdue, late > 0 { parts.append(alarm(L("%lld overdue", late))) }
        }
        guard let first = parts.first else { return Text(" ") }
        return parts.dropFirst().reduce(first) { $0 + Text(" · ").foregroundColor(Theme.Colors.textTertiary) + $1 }
    }
}
