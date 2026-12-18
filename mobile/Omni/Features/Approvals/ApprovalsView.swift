import SwiftUI

/// Approvals tab root. Segment is bound to `router.approvalsSegment` so deep links
/// (`/finance/reconcile*`, `/approvals*`) land on the right one.
/// Does NOT create a NavigationStack — MainTabView owns it.
struct ApprovalsView: View {
    @Environment(AppRouter.self) private var router
    @Environment(AppEnvironment.self) private var env

    var body: some View {
        @Bindable var router = router
        VStack(spacing: 0) {
            Picker("Segment", selection: $router.approvalsSegment) {
                ForEach(ApprovalsSegment.allCases) { Text(title(for: $0)).tag($0) }
            }
            .pickerStyle(.segmented)
            .padding(.horizontal, Theme.Spacing.lg)
            .padding(.top, Theme.Spacing.sm)
            .padding(.bottom, Theme.Spacing.xs)
            .onChange(of: router.approvalsSegment) { Haptics.selection() }

            Group {
                switch router.approvalsSegment {
                case .quotations:
                    QuotationApprovalsView()
                case .invoices:
                    InvoiceApprovalsView()
                case .receipts:
                    ReceiptApprovalsView()
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .omniScreenBackground()
        .navigationTitle("Approvals")
        .historyMenuButton()
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)   // same as Home
        #endif
    }
}

extension ApprovalsView {
    /// "報價單 (1)" — how many are waiting in each segment, shown on every segment.
    /// English uses short labels so the segments with counts still fit.
    func title(for segment: ApprovalsSegment) -> String {
        let n: Int
        let label: String
        switch segment {
        case .quotations: n = router.quotationsPendingCount; label = L("segment.quotations")
        case .invoices: n = router.invoicesPendingCount; label = segment.title
        case .receipts: n = router.receiptsPendingCount; label = segment.title
        }
        return n > 0 ? "\(label) (\(n))" : label
    }
}

/// Feature-local push to an exception's detail.
struct ExceptionRoute: Hashable {
    let id: String
}
