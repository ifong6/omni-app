import SwiftUI

/// Quotations awaiting a human step, in order: 待我簽署 (sign it) → 待發送 (mark as sent)
/// → 待客戶簽回 (mark when the client signs it back: ACCEPTED, the job goes 進行中).
/// Web ref: pages/JobDetail.jsx status buttons (PATCH /agent/dashboard/quotations/{quo_no}/status).
struct QuotationApprovalsView: View {
    @Environment(AppEnvironment.self) private var env
    @Environment(AppRouter.self) private var router

    @State private var quotations: [DashboardQuotation] = []
    @State private var hasLoaded = false
    @State private var loadError: APIError?
    @State private var actionMessage: String?
    @State private var updating: Set<String> = []
    @State private var preview: DocumentSource?

    // Oldest first: what has waited longest is the most urgent.
    private func waiting(_ step: DashboardQuotation.Step) -> [DashboardQuotation] {
        quotations.filter { $0.step == step }
            .sorted { ($0.dateIssued ?? $0.dateCreated ?? "") < ($1.dateIssued ?? $1.dateCreated ?? "") }
    }

    var body: some View {
        content
            .task { await load() }   // quiet reload on reappear (statuses may change elsewhere)
            // Reload on close: signing / editing in the sheet can change the status.
            .sheet(item: $preview, onDismiss: { Task { await load() } }) { DocumentPreviewSheet(source: $0) }
    }

    @ViewBuilder
    private var content: some View {
        if !hasLoaded && loadError == nil {
            LoadingView("Loading quotations…")
        } else if let loadError, quotations.isEmpty {
            ScrollView {
                VStack(spacing: Theme.Spacing.lg) {
                    ErrorBanner(error: loadError, retry: { Task { await load() } })
                    EmptyStateView(systemImage: "doc.text.magnifyingglass", title: "Couldn't load quotations",
                                   message: "Pull to refresh or tap Retry.")
                }
                .padding(Theme.Spacing.lg)
            }
            .refreshable { await load() }
        } else {
            list
        }
    }

    private var list: some View {
        List {
            if let actionMessage {
                Section {
                    ErrorBanner(message: actionMessage, dismiss: { self.actionMessage = nil })
                        .listRowInsets(EdgeInsets())
                        .listRowBackground(Color.clear)
                }
            }

            if quotations.allSatisfy({ $0.step == nil }) {
                Section {
                    EmptyStateView(systemImage: "checkmark.seal.fill", title: "All caught up",
                                   message: "No quotations are waiting to be sent or signed.", tint: Theme.Status.green)
                        .listRowBackground(Color.clear)
                }
            } else {
                quotationSection("To sign", items: waiting(.sign))
                quotationSection("To send", items: waiting(.send))
                quotationSection("Awaiting client", items: waiting(.clientSigned))
            }
        }
        .approvalCardList()
        .refreshable { await load() }
        .animation(.default, value: quotations)
    }

    @ViewBuilder
    private func quotationSection(_ title: String, items: [DashboardQuotation]) -> some View {
        if !items.isEmpty {
            Section {
                ForEach(items) { quotation in
                    QuotationApprovalRow(
                        quotation: quotation,
                        isUpdating: updating.contains(quotation.id),
                        advance: { perform(quotation) },
                        open: { Haptics.tap(); preview = .quotation(quoNo: quotation.quoNo) }
                    )
                    .approvalRow()
                    .contentShape(Rectangle())
                    .onTapGesture { Haptics.tap(); preview = .quotation(quoNo: quotation.quoNo) }
                    .swipeActions(edge: .trailing, allowsFullSwipe: true) {
                        if let action = quotation.stepAction {
                            Button { perform(quotation) } label: {
                                Label(action.title, systemImage: action.icon)
                            }
                            .tint(quotation.step == .clientSigned ? Theme.Status.green : Theme.Status.blue)
                        }
                    }
                    .contextMenu {
                        Button { preview = .quotation(quoNo: quotation.quoNo) } label: {
                            Label("Preview", systemImage: "doc.richtext")
                        }
                        if let action = quotation.stepAction {
                            Button { perform(quotation) } label: {
                                Label(action.title, systemImage: action.icon)
                            }
                        }
                    }
                }
            } header: {
                ApprovalSectionHeader(title: title, count: items.count)
            }
        }
    }

    // MARK: Networking

    private func load() async {
        do {
            let response = try await env.api.send(Endpoints.dashboardQuotations())
            quotations = response.quotations
            router.quotationsPendingCount = response.quotations.approvalsPendingCount
            loadError = nil
        } catch {
            let e = APIError.wrap(error)
            if e.isCancellation { return }
            loadError = e
        }
        hasLoaded = true
    }

    /// The step's action: sign → open the quotation (the signature box is on its Summary tab);
    /// send / client signed → change the status.
    private func perform(_ quotation: DashboardQuotation) {
        switch quotation.step {
        case .sign: Haptics.tap(); preview = .quotation(quoNo: quotation.quoNo)
        case .send, .clientSigned: Task { await advance(quotation) }
        case nil: break
        }
    }

    /// Optimistically moves the quotation on (CREATED→ISSUED moves it to "Awaiting client";
    /// ISSUED→ACCEPTED — the client signed it back — removes it), then reloads from the server.
    private func advance(_ quotation: DashboardQuotation) async {
        let next: QuotationStatus? = quotation.step == .send ? .issued : quotation.step == .clientSigned ? .accepted : nil
        guard let next, !updating.contains(quotation.id) else { return }
        Haptics.impact()
        updating.insert(quotation.id)
        defer { updating.remove(quotation.id) }

        if let index = quotations.firstIndex(where: { $0.id == quotation.id }) {
            withAnimation {
                if next == .accepted {
                    quotations.remove(at: index)
                } else {
                    quotations[index].status = next
                }
            }
        }

        do {
            _ = try await env.api.send(Endpoints.updateQuotationStatus(quoNo: quotation.quoNo, to: next))
            Haptics.success()
            actionMessage = nil
        } catch {
            let e = APIError.wrap(error)
            if e.isCancellation { return }
            Haptics.error()
            actionMessage = L("Couldn't update %@:", quotation.quoNo) + " " + e.localizedDescription
        }
        await load()
    }
}

// MARK: - Row

private struct QuotationApprovalRow: View {
    let quotation: DashboardQuotation
    let isUpdating: Bool
    let advance: () -> Void
    let open: () -> Void

    var body: some View {
        card
            .accessibilityHint(quotation.step == .sign ? "Opens the quotation to sign."
                                                       : "Opens a preview. Swipe left for the next step.")
    }

    @ViewBuilder
    private var card: some View {
        let client = quotation.clientName?.nonEmpty ?? L("Unknown client")
        let action = quotation.stepAction
        switch quotation.step {
        case .sign:
            // Not signed by us yet: amber after a week.
            let since = quotation.dateCreated ?? quotation.dateIssued
            ApprovalCard(
                client: client, project: quotation.projectName?.nonEmpty, docNo: quotation.quoNo,
                amount: quotation.totalAmount, currency: quotation.currency,
                waitingIcon: "clock", waitingText: approvalWaiting("Created %@", since: since),
                urgency: ApprovalUrgency(days: approvalDays(since: since), warn: 7),
                action: action.map { ApprovalCardAction(title: $0.title, systemImage: $0.icon, perform: open) })
        case .send:
            // Signed, not sent yet: amber after a week.
            let since = quotation.dateCreated ?? quotation.dateIssued
            ApprovalCard(
                client: client, project: quotation.projectName?.nonEmpty, docNo: quotation.quoNo,
                amount: quotation.totalAmount, currency: quotation.currency,
                waitingIcon: "clock", waitingText: approvalWaiting("Created %@", since: since),
                urgency: ApprovalUrgency(days: approvalDays(since: since), warn: 7),
                action: action.map { ApprovalCardAction(title: $0.title, systemImage: $0.icon,
                                                        isLoading: isUpdating, perform: advance) })
        default:
            // Sent, waiting for the client to sign it back: amber after 2 weeks, red after a month.
            let since = quotation.dateIssued ?? quotation.dateCreated
            ApprovalCard(
                client: client, project: quotation.projectName?.nonEmpty, docNo: quotation.quoNo,
                amount: quotation.totalAmount, currency: quotation.currency,
                waitingIcon: "hourglass", waitingText: approvalWaiting("Sent %@", since: since),
                urgency: ApprovalUrgency(days: approvalDays(since: since), warn: 14, late: 30),
                action: action.map { ApprovalCardAction(title: $0.title, systemImage: $0.icon,
                                                        isLoading: isUpdating, perform: advance) })
        }
    }
}

extension DashboardQuotation {
    /// Button for the quotation's next step.
    var stepAction: (title: String, icon: String)? {
        switch step {
        case .sign: return (L("Sign"), "pencil.line")
        case .send: return (L("Mark as Sent"), "paperplane.fill")
        case .clientSigned: return (L("Client signed"), "checkmark.seal.fill")
        case nil: return nil
        }
    }
}

// MARK: - Shared approval card

/// How late an item is: grey, amber, red.
enum ApprovalUrgency {
    case normal, warning, overdue

    var color: Color {
        switch self {
        case .normal: return Theme.Colors.textSecondary
        case .warning: return Theme.Status.amber
        case .overdue: return Theme.Status.red
        }
    }

    /// Urgency from days waited: amber after `warn` days, red after `late`.
    init(days: Int, warn: Int, late: Int = .max) {
        self = days > late ? .overdue : days > warn ? .warning : .normal
    }
}

struct ApprovalCardAction {
    let title: String
    let systemImage: String
    var isLoading = false
    let perform: () -> Void
}

/// One item waiting on the user (Approvals tabs).
/// Layout: who (client) and what (project) first, the amount right-aligned so a list
/// scans like a ledger, the document number as quiet metadata, then a footer with how
/// long it has waited (amber / red when late) and the one thing to do next.
struct ApprovalCard: View {
    let client: String
    let project: String?
    let docNo: String
    var meta: [String] = []
    let amount: Double?
    let currency: String?
    /// e.g. "共 MOP 23,800" under a part-paid balance.
    var amountNote: String? = nil
    let waitingIcon: String
    let waitingText: String
    var urgency: ApprovalUrgency = .normal
    var action: ApprovalCardAction? = nil
    /// A second, separate warning under the number line (e.g. 「供應商單逾期 4 日」 on a job).
    var alert: String? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .firstTextBaseline, spacing: Theme.Spacing.md) {
                VStack(alignment: .leading, spacing: 3) {
                    Text(client)
                        .font(.headline)
                        .foregroundStyle(Theme.Colors.textPrimary)
                        .lineLimit(2)
                    if let project {
                        Text(project)
                            .font(.subheadline)
                            .foregroundStyle(Theme.Colors.textSecondary)
                            .lineLimit(2)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                VStack(alignment: .trailing, spacing: 2) {
                    ApprovalAmount(amount: amount, currency: currency)
                    if let amountNote {
                        Text(amountNote)
                            .font(.caption2)
                            .foregroundStyle(Theme.Colors.textTertiary)
                    }
                }
                .layoutPriority(1)
            }

            metaLine
                .padding(.top, Theme.Spacing.sm)

            if let alert {
                Label(alert, systemImage: "exclamationmark.circle.fill")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(ApprovalUrgency.overdue.color)
                    .lineLimit(1)
                    .padding(.top, Theme.Spacing.xs)
            }

            Divider()
                .padding(.top, Theme.Spacing.md)

            HStack(spacing: Theme.Spacing.sm) {
                HStack(spacing: 5) {
                    Image(systemName: waitingIcon)
                        .font(.caption.weight(.semibold))
                    Text(waitingText)
                        .font(.footnote.weight(urgency == .normal ? .regular : .semibold))
                        .lineLimit(1)
                }
                .foregroundStyle(urgency.color)
                Spacer(minLength: Theme.Spacing.sm)
                if let action {
                    Button(action: action.perform) {
                        HStack(spacing: 5) {
                            if action.isLoading {
                                ProgressView().controlSize(.mini)
                            } else {
                                Image(systemName: action.systemImage)
                                    .font(.caption.weight(.semibold))
                            }
                            Text(action.title)
                                .font(.footnote.weight(.semibold))
                                .lineLimit(1)
                        }
                        .foregroundStyle(Theme.Colors.primary)
                        .padding(.horizontal, 14)
                        .frame(minHeight: 34)
                        .background(Theme.Colors.primarySoft, in: Capsule())
                        .contentShape(Capsule())
                    }
                    .buttonStyle(.borderless)
                    .disabled(action.isLoading)
                }
            }
            .padding(.top, Theme.Spacing.md)
        }
        .accessibilityElement(children: .combine)
    }

    /// "Q-JICP-26-11-1 · 用於 INV-… · 支票 · 大豐銀行" — the number monospaced.
    private var metaLine: some View {
        meta.reduce(Text(docNo).font(.caption.monospaced())) { line, part in
            line + Text("  ·  " + part).font(.caption)
        }
        .foregroundStyle(Theme.Colors.textTertiary)
        .lineLimit(1)
        .truncationMode(.middle)
    }
}

/// "MOP 52,900" — the code small and grey, the number large with aligned digits;
/// cents only when there are some.
struct ApprovalAmount: View {
    let amount: Double?
    let currency: String?

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 4) {
            Text(currency?.nonEmpty ?? "MOP")
                .font(.caption.weight(.semibold))
                .foregroundStyle(Theme.Colors.textTertiary)
            Text(number)
                .font(.title3.weight(.semibold).monospacedDigit())
                .foregroundStyle(Theme.Colors.textPrimary)
        }
        .lineLimit(1)
        .fixedSize()
    }

    private var number: String {
        guard let amount, amount > 0 else { return "—" }
        let f = NumberFormatter()
        f.numberStyle = .decimal
        f.locale = Locale(identifier: "en_US_POSIX")
        f.groupingSeparator = ","
        f.usesGroupingSeparator = true
        let whole = amount.rounded() == amount
        f.minimumFractionDigits = whole ? 0 : 2
        f.maximumFractionDigits = whole ? 0 : 2
        return f.string(from: NSNumber(value: amount)) ?? "\(amount)"
    }
}

/// Days from an ISO date string to today (0 when unknown).
func approvalDays(since iso: String?) -> Int {
    guard let date = Formatters.parseDate(iso) else { return 0 }
    return max(0, Calendar.current.dateComponents([.day], from: Calendar.current.startOfDay(for: date),
                                                   to: Calendar.current.startOfDay(for: Date())).day ?? 0)
}

/// "9天前建立" / "Created 9 days ago" — counted in days (not "1 week ago") up to two
/// months, since how many days something has waited is what matters here.
func approvalWaiting(_ key: String, since iso: String?) -> String {
    guard let date = Formatters.parseDate(iso) else { return L(key, "—") }
    let days = approvalDays(since: iso)
    let f = RelativeDateTimeFormatter()
    f.locale = AppLanguage.current.locale
    f.unitsStyle = .short
    f.dateTimeStyle = .named   // "today" / "yesterday"
    let when = days <= 60 ? f.localizedString(from: DateComponents(day: -days)) : Formatters.relative(date)
    return L(key, when)
}

/// Section title with a quiet count: "待發送 2".
struct ApprovalSectionHeader: View {
    let title: String
    let count: Int

    var body: some View {
        HStack(spacing: Theme.Spacing.sm) {
            Text(L(title))
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(Theme.Colors.textPrimary)
            Text(String(count))
                .font(.caption.weight(.bold).monospacedDigit())
                .foregroundStyle(Theme.Colors.textSecondary)
                .padding(.horizontal, 7)
                .padding(.vertical, 1)
                .background(Theme.Colors.surfaceMuted, in: Capsule())
            Spacer()
        }
        .textCase(nil)
        .padding(.leading, 2)
    }
}

extension View {
    /// An approvals list: one card per item with even gaps (like the Jobs tab).
    func approvalCardList() -> some View {
        approvalsListStyle()
            #if os(iOS)
            .listRowSpacing(Theme.Spacing.md)
            .listSectionSpacing(Theme.Spacing.lg)
            #endif
    }

    /// Row chrome for an ApprovalCard: its own card, no separator, even padding.
    func approvalRow() -> some View {
        self
            .listRowInsets(EdgeInsets(top: 14, leading: 16, bottom: 12, trailing: 16))
            .listRowSeparator(.hidden)
            // Same card edge as everywhere else: 1px outline.
            .listRowBackground(
                RoundedRectangle(cornerRadius: ApprovalCardShape.radius, style: .continuous)
                    .fill(Theme.Colors.card)
                    .overlay(RoundedRectangle(cornerRadius: ApprovalCardShape.radius, style: .continuous)
                        .strokeBorder(Theme.Colors.cardBorder, lineWidth: 1))
            )
    }
}

/// Corner radius of a card row in an inset-grouped list (matches the system's rounded cell).
enum ApprovalCardShape {
    static var radius: CGFloat {
        if #available(iOS 26.0, *) { return 26 }
        return 12
    }
}

// MARK: - Shared list styling

extension View {
    /// Inset-grouped list on the Omni background.
    func approvalsListStyle() -> some View {
        #if os(iOS)
        return self
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
        #else
        return self
            .scrollContentBackground(.hidden)
        #endif
    }
}
