import SwiftUI

/// Job detail, pushed via `AppRoute.job(id:)`. OWNER: Wave 2 Agent A.
/// `Endpoints.jobDetail(id:)` → header + Overview | Quotations | Invoices,
/// status PATCH buttons, quotation preview sheet, "Ask Omni about this job".
struct JobDetailView: View {
    let jobId: String

    @Environment(AppEnvironment.self) private var env
    @Environment(AppRouter.self) private var router
    @Environment(\.dismiss) private var dismiss
    @State private var model: JobDetailViewModel
    @State private var previewSource: DocumentSource?
    @State private var confirmDelete = false

    init(jobId: String, segment: JobDetailViewModel.Segment = .overview) {
        self.jobId = jobId
        _model = State(initialValue: JobDetailViewModel(jobId: jobId, segment: segment))
    }

    var body: some View {
        content
            .omniScreenBackground()
            .navigationTitle(model.detail?.jobNo ?? L("Job"))
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar { toolbarContent }
            .task { await model.load(api: env.api) }
            // Reload on close too: signing / editing in the sheet changes statuses and totals.
            .sheet(item: $previewSource, onDismiss: { Task { await model.load(api: env.api) } }) { source in
                DocumentPreviewSheet(source: source) {
                    Task { await model.load(api: env.api) }
                }
            }
            .confirmationDialog(
                "Delete this job?",
                isPresented: $confirmDelete,
                titleVisibility: .visible
            ) {
                Button("Delete Job", role: .destructive) {
                    Task {
                        if await model.delete(api: env.api) { dismiss() }
                    }
                }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text(L("%@ will be removed. This can't be undone.", model.detail?.displayTitle ?? L("This job")))
            }
    }

    // MARK: - States

    @ViewBuilder
    private var content: some View {
        if let detail = model.detail {
            loaded(detail)
        } else if model.notFound {
            EmptyStateView(
                systemImage: "questionmark.folder",
                title: "Job not found",
                message: "It may have been deleted.",
                actionTitle: "Back to Jobs"
            ) { dismiss() }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else if let error = model.error {
            ScrollView {
                ErrorBanner(error: error, retry: { Task { await model.load(api: env.api) } })
                    .padding(Theme.Spacing.lg)
            }
            .refreshable { await model.load(api: env.api) }
        } else {
            LoadingView("Loading job…")
        }
    }

    private func loaded(_ detail: JobDetail) -> some View {
        ScrollViewReader { proxy in
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Spacing.md) {
                if let error = model.error {
                    ErrorBanner(
                        error: error,
                        retry: { Task { await model.load(api: env.api) } },
                        dismiss: { model.error = nil }
                    )
                }

                JobHeaderCard(
                    detail: detail,
                    stage: detail.stage,
                    onClientTap: JobCompanyCard.hasContact(detail.company) ? { showContact(proxy) } : nil
                )

                // Money summary always visible; the tabs switch what's below it.
                VStack(alignment: .leading, spacing: Theme.Spacing.md) {
                    SectionHeader("Overview")
                    JobTotalsGrid(
                        currency: model.currency,
                        quoted: model.quotedTotal,
                        invoiced: model.invoicedTotal,
                        paid: model.paidTotal,
                        outstanding: model.outstandingTotal
                    )
                    // Vendor side + profit, once the job has money on either side.
                    if let ledger = detail.ledger, ledger.payable > 0 || ledger.receivable > 0 {
                        JobProfitCard(currency: model.currency, ledger: ledger, payables: detail.payables)
                    }
                    VendorBillsSection(bills: detail.payables, currency: model.currency,
                                       jobTitle: detail.title, recordPayment: recordVendorPayment)
                }
                .padding(.top, Theme.Spacing.sm)

                SectionHeader("Activity")
                    .padding(.top, Theme.Spacing.sm)

                Picker("Section", selection: $model.segment) {
                    ForEach(JobDetailViewModel.Segment.allCases) { s in
                        Text(segmentTitle(s)).tag(s)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()

                switch model.segment {
                case .overview: overview(detail)
                case .quotations: quotationsSection
                case .invoices: invoicesSection
                case .receipts: receiptsSection
                }
            }
            .padding(.horizontal, Theme.Spacing.lg)
            .padding(.vertical, Theme.Spacing.md)
            .frame(maxWidth: 700)
            .frame(maxWidth: .infinity)
            .animation(.snappy, value: model.segment)
        }
        .refreshable { await model.load(api: env.api) }
        .safeAreaInset(edge: .bottom) { askOmniBar }
        }
    }

    private static let contactAnchor = "job-contact"

    /// 記錄付款 on a vendor bill: Omni opens with 「已付 <vendor> <balance> 」 for the user to finish
    /// (method / date); the amount can be edited for a part payment.
    private func recordVendorPayment(_ bill: JobPayable) {
        let prefill = L("paid.prefill %@ %@", bill.vendorName ?? bill.payNo, VendorBillFormat.amount(bill.balance))
        router.openChat(prefill: prefill, intent: "payable:record", context: model.financeContext, newConversation: true)
    }

    /// "All (15)", "Quotes (4)" … — how many activity entries each tab lists (the job's stored history,
    /// so the numbers follow every quotation / invoice / receipt / vendor change).
    private func segmentTitle(_ s: JobDetailViewModel.Segment) -> String {
        let history = model.detail?.history ?? []
        switch s {
        case .overview: return countTitle(s.title, history.count)
        // Four segments don't fit "Quotations (1)" in English; the key's English value is "Quotes".
        case .quotations: return countTitle(L("segment.quotations"), history.filter(\.isQuotation).count)
        case .invoices: return countTitle(s.title, history.filter(\.isInvoice).count)
        case .receipts: return countTitle(s.title, history.filter(\.isReceipt).count)
        }
    }

    private func countTitle(_ title: String, _ n: Int) -> String {
        n > 0 ? "\(title) (\(n))" : title
    }

    /// Header client tap → Overview tab, scrolled to the contact card.
    private func showContact(_ proxy: ScrollViewProxy) {
        Haptics.selection()
        model.segment = .overview
        DispatchQueue.main.async {
            withAnimation(.snappy) { proxy.scrollTo(Self.contactAnchor, anchor: .top) }
        }
    }

    // MARK: - Overview

    private func overview(_ detail: JobDetail) -> some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            // "All": every quotation / invoice change once there is any history
            // (else the create cards), then contact / details when present.
            if detail.history.isEmpty {
                SectionHeader("Quotations")
                    .padding(.top, Theme.Spacing.xs)
                quotationsSection
                SectionHeader("Invoices")
                    .padding(.top, Theme.Spacing.sm)
                invoicesSection
            } else {
                historyList(detail.history)
            }
            JobCompanyCard(company: detail.company)
                .id(Self.contactAnchor)
            JobInfoCard(detail: detail)
        }
    }

    // MARK: - Quotations

    /// The job's quotation history (created / updated / sent / signed / deleted);
    /// the create card when there's none yet.
    @ViewBuilder
    private var quotationsSection: some View {
        let events = model.detail?.history.filter(\.isQuotation) ?? []
        if events.isEmpty {
            EmptyStateView(
                systemImage: "doc.badge.plus",
                title: "No quotations yet",
                message: "Ask Omni to draft one for this job.",
                actionTitle: "Create Quotation"
            ) { createQuotation() }
            .cardStyle()
        } else {
            historyList(events)
        }
    }

    private func historyList(_ events: [JobHistoryEvent]) -> some View {
        JobHistoryList(
            events: events,
            fallbackCurrency: model.currency,
            onOpenQuotation: { previewSource = .quotation(quoNo: $0) },
            openableQuoNos: Set(model.quotations.map(\.quoNo)),
            onOpenInvoice: { previewSource = .invoice(invNo: $0) },
            openableInvNos: Set(model.invoices.map(\.invoiceNo)),
            onOpenReceipt: { previewSource = .receipt(recNo: $0) },
            openableRecNos: Set(model.receipts.map(\.receiptNo))
        )
    }

    // MARK: - Invoices

    /// The job's invoice history; the create card when there's none yet.
    @ViewBuilder
    private var invoicesSection: some View {
        let events = model.detail?.history.filter(\.isInvoice) ?? []
        if events.isEmpty {
            EmptyStateView(
                systemImage: "doc.text",
                title: "No invoices yet",
                message: "Invoices issued for this job will appear here.",
                actionTitle: "Create Invoice"
            ) { createInvoice() }
            .cardStyle()
        } else {
            historyList(events)
        }
    }

    // MARK: - Receipts

    /// Payments received for this job; a "record payment" card when there are none.
    @ViewBuilder
    private var receiptsSection: some View {
        let events = model.detail?.history.filter(\.isReceipt) ?? []
        if events.isEmpty {
            EmptyStateView(
                systemImage: "banknote",
                title: "No receipts yet",
                message: "Payments received for this job will appear here.",
                actionTitle: "Record payment"
            ) { recordPayment() }
            .cardStyle()
        } else {
            historyList(events)
        }
    }

    // MARK: - Bottom bar

    private var askOmniBar: some View {
        AskOmniField(context: model.financeContext, placeholder: "Ask Omni about this job…")
        .padding(.horizontal, 20)   // same side inset as the tab bar
        .padding(.top, Theme.Spacing.sm)
        .padding(.bottom, Theme.Spacing.sm)
        .background(Theme.Colors.background)   // same as the page, no visible band
    }

    // MARK: - Toolbar

    @ToolbarContentBuilder
    private var toolbarContent: some ToolbarContent {
        ToolbarItem(placement: .primaryAction) {
            Menu {
                Button { createQuotation() } label: {
                    Label("Create Quotation", systemImage: "doc.badge.plus")
                }
                Button { createInvoice() } label: {
                    Label("Create Invoice", systemImage: "doc.text")
                }
                Divider()
                Button(role: .destructive) { confirmDelete = true } label: {
                    Label("Delete Job", systemImage: "trash")
                }
            } label: {
                if model.isDeleting {
                    ProgressView()
                } else {
                    Label("Actions", systemImage: "ellipsis.circle")
                }
            }
            .disabled(model.detail == nil || model.isDeleting)
            .tint(Theme.Colors.textPrimary)   // dark, like the back button
        }
    }

    private func createQuotation() {
        router.openChat(
            prefill: "",
            intent: JobChatIntents.createQuotation,
            context: model.financeContext,
            placeholder: JobChatIntents.quotationPlaceholder,
            newConversation: true
        )
    }

    private func recordPayment() {
        router.openChat(
            prefill: L("Record a payment: "),
            intent: "receipt:create",
            context: model.financeContext,
            newConversation: true
        )
    }

    private func createInvoice() {
        router.openChat(
            prefill: JobChatIntents.invoicePrefill,
            intent: JobChatIntents.createInvoice,
            context: model.financeContext,
            newConversation: true
        )
    }
}

#if DEBUG
#Preview {
    NavigationStack { JobDetailView(jobId: "preview") }
        .omniEnvironment(.preview())
}
#endif
