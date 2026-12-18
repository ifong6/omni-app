import SwiftUI

/// Receipts awaiting a human step: CREATED ("To send" → Mark as Sent, once the receipt
/// has been given / sent to the client). Sent receipts drop off; they stay on their job page.
/// Backend: GET /agent/dashboard/receipts, PATCH /agent/dashboard/receipts/{rec_no}/status.
struct ReceiptApprovalsView: View {
    @Environment(AppEnvironment.self) private var env
    @Environment(AppRouter.self) private var router

    @State private var receipts: [JobReceipt] = []
    @State private var hasLoaded = false
    @State private var loadError: APIError?
    @State private var actionMessage: String?
    @State private var updating: Set<String> = []
    @State private var preview: DocumentSource?

    private var toSend: [JobReceipt] {   // oldest first
        receipts.filter(\.isToSend).sorted { ($0.date ?? "") < ($1.date ?? "") }
    }

    var body: some View {
        content
            .task { await load() }
            // Reload on close: signing / editing in the sheet can change the status.
            .sheet(item: $preview, onDismiss: { Task { await load() } }) { DocumentPreviewSheet(source: $0) }
    }

    @ViewBuilder
    private var content: some View {
        if !hasLoaded && loadError == nil {
            LoadingView("Loading receipts…")
        } else if let loadError, receipts.isEmpty {
            ScrollView {
                VStack(spacing: Theme.Spacing.lg) {
                    ErrorBanner(error: loadError, retry: { Task { await load() } })
                    EmptyStateView(systemImage: "doc.text.magnifyingglass", title: "Couldn't load receipts",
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
            if toSend.isEmpty {
                Section {
                    EmptyStateView(systemImage: "checkmark.seal.fill", title: "All caught up",
                                   message: "No receipts are waiting to be sent.", tint: Theme.Status.green)
                        .listRowBackground(Color.clear)
                }
            } else {
                Section {
                    ForEach(toSend) { receipt in
                        ReceiptApprovalRow(receipt: receipt, isUpdating: updating.contains(receipt.id),
                                           markSent: { Task { await markSent(receipt) } })
                            .approvalRow()
                            .contentShape(Rectangle())
                            .onTapGesture { Haptics.tap(); preview = .receipt(recNo: receipt.receiptNo) }
                            .swipeActions(edge: .trailing, allowsFullSwipe: true) {
                                Button { Task { await markSent(receipt) } } label: {
                                    Label(L("Mark as Sent"), systemImage: "paperplane.fill")
                                }
                                .tint(Theme.Status.blue)
                            }
                            .contextMenu {
                                Button { preview = .receipt(recNo: receipt.receiptNo) } label: {
                                    Label("Preview", systemImage: "doc.richtext")
                                }
                                Button { Task { await markSent(receipt) } } label: {
                                    Label(L("Mark as Sent"), systemImage: "checkmark.circle")
                                }
                            }
                            .accessibilityIdentifier("receipt-approval-row")
                    }
                } header: {
                    ApprovalSectionHeader(title: "To send", count: toSend.count)
                }
            }
        }
        .approvalCardList()
        .refreshable { await load() }
        .animation(.default, value: receipts)
    }

    // MARK: Networking

    private func load() async {
        do {
            let response = try await env.api.send(Endpoints.dashboardReceipts())
            receipts = response.receipts
            router.receiptsPendingCount = response.receipts.approvalsPendingCount
            loadError = nil
        } catch {
            let e = APIError.wrap(error)
            if e.isCancellation { return }
            loadError = e
        }
        hasLoaded = true
    }

    /// Optimistically drops the receipt from "To send", then reloads from the server.
    private func markSent(_ receipt: JobReceipt) async {
        guard receipt.isToSend, !updating.contains(receipt.id) else { return }
        Haptics.impact()
        updating.insert(receipt.id)
        defer { updating.remove(receipt.id) }
        if let index = receipts.firstIndex(where: { $0.id == receipt.id }) {
            withAnimation { receipts[index].status = .issued }
        }
        do {
            _ = try await env.api.send(Endpoints.updateReceiptStatus(recNo: receipt.receiptNo, to: "ISSUED"))
            Haptics.success()
            actionMessage = nil
        } catch {
            let e = APIError.wrap(error)
            if e.isCancellation { return }
            Haptics.error()
            actionMessage = L("Couldn't update %@:", receipt.receiptNo) + " " + e.localizedDescription
        }
        await load()
    }
}

// MARK: - Row

private struct ReceiptApprovalRow: View {
    let receipt: JobReceipt
    let isUpdating: Bool
    let markSent: () -> Void

    var body: some View {
        let since = receipt.date ?? receipt.dateCreated
        ApprovalCard(
            client: receipt.receivedFrom?.nonEmpty ?? L("Unknown client"),
            project: receipt.projectName?.nonEmpty,
            docNo: receipt.receiptNo,
            // "用於 INV-…  ·  支票 123456  ·  大豐銀行"
            meta: [receipt.invRef?.nonEmpty.map { L("For %@", $0) }, receipt.paymentMethodLabel.nonEmpty,
                   receipt.bankName?.nonEmpty].compactMap { $0 },
            amount: receipt.amount, currency: receipt.currency,
            waitingIcon: "clock", waitingText: approvalWaiting("Received %@", since: since),
            urgency: ApprovalUrgency(days: approvalDays(since: since), warn: 7),
            action: ApprovalCardAction(title: L("Mark as Sent"), systemImage: "paperplane.fill",
                                       isLoading: isUpdating, perform: markSent))
            .accessibilityIdentifier("receipt-mark-sent")
            .accessibilityHint("Opens a preview. Swipe left to mark as sent.")
    }
}
