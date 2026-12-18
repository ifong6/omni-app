import SwiftUI

/// One 工作 tile's list (需跟進, 待收款, 已完成 · 2026, …): already filtered, so the only
/// control is the sort menu (plus the year on 已完成). Rows push the job; swipe for the
/// job's next step or delete.
struct JobsTileListView: View {
    @Environment(AppEnvironment.self) private var env
    @State private var model: JobsListViewModel
    @State private var tile: JobsTile
    @State private var pendingDelete: JobsPageItem?
    @State private var preview: DocumentSource?
    /// Years with jobs, for 已完成's year menu.
    @State private var years: [Int] = []

    init(tile: JobsTile) {
        _tile = State(initialValue: tile)
        _model = State(initialValue: JobsListViewModel(query: tile.query))
    }

    var body: some View {
        List {
            if let error = model.error {
                Section {
                    ErrorBanner(error: error,
                                retry: { Task { await model.load(api: env.api) } },
                                dismiss: { model.error = nil })
                        .listRowInsets(EdgeInsets())
                        .listRowBackground(Color.clear)
                }
            }
            if !model.hasLoaded {
                Section { ForEach(0..<4, id: \.self) { _ in JobPageRow.placeholder.approvalRow() } }
            } else if model.sections.isEmpty {
                Section {
                    Text("Nothing here right now")
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(Theme.Colors.textSecondary)
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, Theme.Spacing.xl)
                        .listRowBackground(Color.clear)
                }
            } else {
                ForEach(model.sections, id: \.group.id) { section in
                    Section {
                        ForEach(section.items) { item in
                            JobListRow(item: item,
                                       isBusy: model.deletingIds.contains(item.id) || model.updatingIds.contains(item.id),
                                       // 已逾期's sections say what is late, not the stage
                                       showsStage: tile == .overdue,
                                       onDelete: { pendingDelete = item },
                                       onSign: { preview = .quotation(quoNo: $0) },
                                       onClientSigned: { Task { await model.markClientSigned(item, api: env.api) } })
                        }
                    } header: {
                        JobsGroupHeader(group: section.group)
                    }
                }
                if case .closed(let y) = tile {
                    Section {
                        Text(L("All %lld jobs of %@ shown", model.page?.total ?? 0, String(y)))
                            .font(.footnote)
                            .foregroundStyle(Theme.Colors.textSecondary)
                            .frame(maxWidth: .infinity)
                            .listRowBackground(Color.clear)
                    }
                }
            }
        }
        .approvalCardList()
        .omniScreenBackground()
        .navigationTitle(tile.title)
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .toolbar { toolbarContent }
        .refreshable { await model.load(api: env.api) }
        .task(id: model.query) { await model.load(api: env.api) }
        .task {
            if case .closed = tile, years.isEmpty {
                years = (try? await env.api.send(Endpoints.jobsTiles()).years) ?? []
            }
        }
        // Reload on close: signing in the sheet moves the job to 待客戶簽回.
        .sheet(item: $preview, onDismiss: { Task { await model.load(api: env.api) } }) {
            DocumentPreviewSheet(source: $0)
        }
        .confirmationDialog("Delete this job?", isPresented: deleteDialogBinding,
                            titleVisibility: .visible, presenting: pendingDelete) { item in
            Button(L("Delete %@", item.jobNo), role: .destructive) {
                Task { await model.delete(item, api: env.api) }
            }
            Button("Cancel", role: .cancel) {}
        } message: { item in
            Text(L("%@ and its records will be removed. This can't be undone.", item.project))
        }
    }

    @ToolbarContentBuilder
    private var toolbarContent: some ToolbarContent {
        ToolbarItem(placement: .primaryAction) {
            Menu {
                if case .closed(let current) = tile, years.count > 1 {
                    Picker("Year", selection: Binding(
                        get: { current },
                        set: { y in tile = .closed(year: y); model.query.period = .year(y) })) {
                        ForEach(years, id: \.self) { Text(String($0)).tag($0) }
                    }
                    Divider()
                }
                Picker("Sort", selection: $model.query.sort) {
                    ForEach(tile.sorts) { Text($0.label).tag($0) }
                }
            } label: {
                Image(systemName: "arrow.up.arrow.down")
            }
            .accessibilityLabel(L("Sort: %@", model.query.sort.label))
        }
    }

    private var deleteDialogBinding: Binding<Bool> {
        Binding(get: { pendingDelete != nil }, set: { if !$0 { pendingDelete = nil } })
    }
}

/// A job as an Approvals-style card (same layout as the Approvals tab): who and what,
/// the amount on the right, the job number, then a footer with where it stands (grey /
/// amber / red) and its next step as a button. Tap opens the job; swipe for the next
/// step or delete. Next steps: 待開報價 → 報價單, 待我簽署 → 簽署, 待客戶簽回 → 客戶已簽回,
/// 進行中 / 待開發票 → 發票, 待收款 → 收據.
struct JobListRow: View {
    @Environment(AppRouter.self) private var router
    let item: JobsPageItem
    var isBusy = false
    /// The section heading already names the stage (most tile lists), so the card doesn't
    /// repeat it; search results and 已逾期 aren't grouped by stage, so they show it.
    var showsStage = false
    let onDelete: () -> Void
    let onSign: (String) -> Void
    let onClientSigned: () -> Void

    var body: some View {
        ZStack {
            NavigationLink(value: AppRoute.job(id: item.id)) { EmptyView() }.opacity(0)
            card
        }
        .approvalRow()
        .opacity(isBusy ? 0.6 : 1)
        .swipeActions(edge: .trailing, allowsFullSwipe: false) {
            Button(role: .destructive, action: onDelete) {
                Label("Delete", systemImage: "trash")
            }
            .tint(Theme.Status.red)   // role alone renders grey on iOS 26
            if let next = nextStep {
                Button(action: next.run) { Label(next.title, systemImage: next.icon) }
                    .tint(next.tint)
            }
        }
    }

    private var card: some View {
        let client = item.client?.nonEmpty
        return ApprovalCard(
            client: client ?? item.project,
            project: client == nil ? nil : item.project,
            docNo: item.jobNo,
            meta: item.isPriorYear ? [L("Earlier year")] : [],
            amount: item.amount,
            currency: "MOP",
            amountNote: item.amountIsDraft ? L("Draft") : nil,
            waitingIcon: icon,
            waitingText: status,
            urgency: urgency,
            action: nextStep.map { ApprovalCardAction(title: $0.title, systemImage: $0.icon, isLoading: isBusy, perform: $0.run) },
            alert: item.vendorOverdue
        )
    }

    /// 「逾期 220 日」 under a 待收款 heading; 「待收款 · 逾期 220 日」 in search results.
    private var status: String {
        let detail = item.stageDetail?.nonEmpty
        if item.pageStage == .closed || !showsStage { return detail ?? item.stageLabel }
        return [item.stageLabel, detail].compactMap { $0 }.joined(separator: " · ")
    }

    private var urgency: ApprovalUrgency {
        switch item.tone {
        case "critical": return .overdue
        case "caution": return .warning
        default: return .normal
        }
    }

    /// What the status text is about: overdue → !, a due date or deadline → calendar,
    /// "N 日前…" → clock, closed → ✓. (Never the action button's own icon.)
    private var icon: String {
        if item.tone == "critical" { return "exclamationmark.circle" }
        switch item.pageStage {
        case .closed: return "checkmark.circle"
        case .toCollect, .inProgress: return "calendar"
        default: return "clock"
        }
    }

    private var nextStep: (title: String, icon: String, tint: Color, run: () -> Void)? {
        let context = FinanceContext(activeJobNo: item.jobNo).nilIfEmpty
        switch item.pageStage {
        case .toQuote:
            return (L("Quotation"), "doc.badge.plus", Theme.Colors.primary, {
                router.openChat(prefill: "", intent: JobChatIntents.createQuotation, context: context,
                                placeholder: JobChatIntents.quotationPlaceholder, newConversation: true)
            })
        case .toSign:
            guard let quoNo = item.quoNo else { return nil }
            return (L("Sign"), "pencil.line", Theme.Colors.primary, { onSign(quoNo) })
        case .awaitingSignature:
            guard item.quoNo != nil else { return nil }
            return (L("Client signed"), "checkmark.seal.fill", Theme.Status.green, onClientSigned)
        case .inProgress, .toInvoice:
            return (L("Invoice"), "doc.text", Theme.Colors.primary, {
                router.openChat(prefill: JobChatIntents.invoicePrefill, intent: JobChatIntents.createInvoice,
                                context: context, newConversation: true)
            })
        case .toCollect:
            return (L("Receipt"), "banknote", Theme.Colors.primary, {
                router.openChat(prefill: L("Record a payment: "), intent: "receipt:create",
                                context: context, newConversation: true)
            })
        case .closed, .none:
            return nil
        }
    }
}
