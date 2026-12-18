import SwiftUI

/// Invoices awaiting a human step: CREATED ("To send" → Mark as Sent) and sent invoices
/// with money still owed ("Awaiting payment" → Record payment in Omni). Paid invoices
/// drop off; they stay on their job page.
/// Backend: GET /agent/dashboard/invoices, PATCH /agent/dashboard/invoices/{inv_no}/status.
struct InvoiceApprovalsView: View {
    @Environment(AppEnvironment.self) private var env
    @Environment(AppRouter.self) private var router

    @State private var invoices: [DashboardInvoice] = []
    @State private var hasLoaded = false
    @State private var loadError: APIError?
    @State private var actionMessage: String?
    @State private var updating: Set<String> = []
    @State private var preview: DocumentSource?

    // Oldest first: the longest-unpaid invoice is the most urgent.
    private var toSend: [DashboardInvoice] {
        invoices.filter(\.isToSend).sorted { ($0.dateCreated ?? "") < ($1.dateCreated ?? "") }
    }
    private var awaitingPayment: [DashboardInvoice] {
        invoices.filter(\.isAwaitingPayment).sorted { ($0.dateIssued ?? "") < ($1.dateIssued ?? "") }
    }

    var body: some View {
        content
            .task { await load() }   // quiet reload on reappear (payments may arrive elsewhere)
            // Reload on close: signing / editing in the sheet can change the status.
            .sheet(item: $preview, onDismiss: { Task { await load() } }) { DocumentPreviewSheet(source: $0) }
    }

    @ViewBuilder
    private var content: some View {
        if !hasLoaded && loadError == nil {
            LoadingView("Loading invoices…")
        } else if let loadError, invoices.isEmpty {
            ScrollView {
                VStack(spacing: Theme.Spacing.lg) {
                    ErrorBanner(error: loadError, retry: { Task { await load() } })
                    EmptyStateView(systemImage: "doc.text.magnifyingglass", title: "Couldn't load invoices",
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

            if toSend.isEmpty && awaitingPayment.isEmpty {
                Section {
                    EmptyStateView(systemImage: "checkmark.seal.fill", title: "All caught up",
                                   message: "No invoices are waiting to be sent or paid.", tint: Theme.Status.green)
                        .listRowBackground(Color.clear)
                }
            } else {
                invoiceSection("To send", items: toSend)
                invoiceSection("Awaiting payment", items: awaitingPayment)
            }
        }
        .approvalCardList()
        .refreshable { await load() }
        .animation(.default, value: invoices)
    }

    @ViewBuilder
    private func invoiceSection(_ title: String, items: [DashboardInvoice]) -> some View {
        if !items.isEmpty {
            Section {
                ForEach(items) { invoice in
                    InvoiceApprovalRow(
                        invoice: invoice,
                        isUpdating: updating.contains(invoice.id),
                        markSent: { Task { await markSent(invoice) } },
                        recordPayment: { recordPayment(invoice) }
                    )
                    .approvalRow()
                    .contentShape(Rectangle())
                    .onTapGesture { Haptics.tap(); preview = .invoice(invNo: invoice.invoiceNo) }
                    .swipeActions(edge: .trailing, allowsFullSwipe: true) {
                        if invoice.isToSend {
                            Button { Task { await markSent(invoice) } } label: {
                                Label(L("Mark as Sent"), systemImage: "paperplane.fill")
                            }
                            .tint(Theme.Status.blue)
                        } else {
                            Button { recordPayment(invoice) } label: {
                                Label(L("Record payment"), systemImage: "banknote")
                            }
                            .tint(Theme.Status.green)
                        }
                    }
                    .contextMenu {
                        Button { preview = .invoice(invNo: invoice.invoiceNo) } label: {
                            Label("Preview", systemImage: "doc.richtext")
                        }
                        if invoice.isToSend {
                            Button { Task { await markSent(invoice) } } label: {
                                Label(L("Mark as Sent"), systemImage: "checkmark.circle")
                            }
                        } else {
                            Button { recordPayment(invoice) } label: {
                                Label(L("Record payment"), systemImage: "banknote")
                            }
                        }
                    }
                    .accessibilityIdentifier("invoice-approval-row")
                }
            } header: {
                ApprovalSectionHeader(title: title, count: items.count)
            }
        }
    }

    // MARK: Actions

    /// Payments are receipts: open Omni with the invoice filled in; the user adds the
    /// amount, method and date (the receipt flow asks for anything missing).
    private func recordPayment(_ invoice: DashboardInvoice) {
        Haptics.tap()
        router.openChat(
            prefill: L("Record a payment for invoice %@: ", invoice.invoiceNo),
            intent: "receipt:create",
            context: FinanceContext(activeJobNo: invoice.jobNo, activeQuoNo: invoice.quoRef),
            newConversation: true
        )
    }

    // MARK: Networking

    private func load() async {
        do {
            let response = try await env.api.send(Endpoints.dashboardInvoices())
            invoices = response.invoices
            router.invoicesPendingCount = response.invoices.approvalsPendingCount
            loadError = nil
        } catch {
            let e = APIError.wrap(error)
            if e.isCancellation { return }
            loadError = e
        }
        hasLoaded = true
    }

    /// Optimistically moves the invoice to "Awaiting payment", then reloads from the server.
    private func markSent(_ invoice: DashboardInvoice) async {
        guard invoice.isToSend, !updating.contains(invoice.id) else { return }
        Haptics.impact()
        updating.insert(invoice.id)
        defer { updating.remove(invoice.id) }

        if let index = invoices.firstIndex(where: { $0.id == invoice.id }) {
            withAnimation { invoices[index].status = .issued }
        }
        do {
            _ = try await env.api.send(Endpoints.updateInvoiceStatus(invNo: invoice.invoiceNo, to: "ISSUED"))
            Haptics.success()
            actionMessage = nil
        } catch {
            let e = APIError.wrap(error)
            if e.isCancellation { return }
            Haptics.error()
            actionMessage = L("Couldn't update %@:", invoice.invoiceNo) + " " + e.localizedDescription
        }
        await load()
    }
}

// MARK: - Row

private struct InvoiceApprovalRow: View {
    let invoice: DashboardInvoice
    let isUpdating: Bool
    let markSent: () -> Void
    let recordPayment: () -> Void

    private var owed: Double { invoice.balance ?? invoice.totalAmount ?? 0 }
    private var partlyPaid: Bool { (invoice.paidAmount ?? 0) > 0 }

    var body: some View {
        card
            .accessibilityHint(invoice.isToSend ? "Opens a preview. Swipe left to mark as sent."
                                                : "Opens a preview. Swipe left to record a payment.")
    }

    @ViewBuilder
    private var card: some View {
        let client = invoice.clientName?.nonEmpty ?? L("Unknown client")
        if invoice.isToSend {
            let since = invoice.dateCreated ?? invoice.dateIssued
            ApprovalCard(
                client: client, project: invoice.projectName?.nonEmpty, docNo: invoice.invoiceNo,
                amount: invoice.totalAmount, currency: invoice.currency,
                waitingIcon: "clock", waitingText: approvalWaiting("Created %@", since: since),
                urgency: ApprovalUrgency(days: approvalDays(since: since), warn: 7),
                action: ApprovalCardAction(title: L("Mark as Sent"), systemImage: "paperplane.fill",
                                           isLoading: isUpdating, perform: markSent))
                .accessibilityIdentifier("invoice-mark-sent")
        } else {
            // Sent and unpaid: what is still owed, and for how long (amber after 30 days, red after 90).
            let since = invoice.dateIssued ?? invoice.dateCreated
            let days = approvalDays(since: since)
            ApprovalCard(
                client: client, project: invoice.projectName?.nonEmpty, docNo: invoice.invoiceNo,
                amount: owed, currency: invoice.currency,
                amountNote: partlyPaid ? L("of %@", Formatters.currency(invoice.totalAmount, code: invoice.currency)) : nil,
                waitingIcon: days > 30 ? "exclamationmark.circle.fill" : "clock",
                waitingText: days > 0 ? L("Unpaid for %lld days", days) : approvalWaiting("Sent %@", since: since),
                urgency: ApprovalUrgency(days: days, warn: 30, late: 90),
                action: ApprovalCardAction(title: L("Record payment"), systemImage: "banknote", perform: recordPayment))
                .accessibilityIdentifier("invoice-record-payment")
        }
    }
}
