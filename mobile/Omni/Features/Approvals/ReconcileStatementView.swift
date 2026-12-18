import SwiftUI
import PhotosUI
import UniformTypeIdentifiers

/// Bank statement → AI extraction → reconcile against invoices/receipts.
/// POST parse-statement (multipart `file`) → review → POST reconcile (extraction body).
/// Both are LLM-backed (600 s timeout). Web ref: ReconcileAgentPanel.tsx.
/// Presented as a sheet, so it owns its NavigationStack.
struct ReconcileStatementView: View {
    private enum Step {
        case pick
        case parsing(fileName: String)
        case review(fileName: String, extraction: BankStatementExtraction)
        case reconciling(fileName: String, extraction: BankStatementExtraction)
        case result(fileName: String, result: ReconciliationResult)
    }

    @Environment(AppEnvironment.self) private var env
    @Environment(\.dismiss) private var dismiss

    /// A bankbook photo taken on the Reconciliation page: read it straight away.
    var initialPhoto: BankbookPhoto? = nil

    @State private var step: Step = .pick
    @State private var startedInitialPhoto = false
    @State private var showBankbookPhoto = false
    @State private var errorMessage: String?
    @State private var showImporter = false
    @State private var work: Task<Void, Never>?
    @State private var startedAt = Date()

    private static let allowedTypes: [UTType] = {
        var types = [UTType(filenameExtension: "xlsx"), UTType(filenameExtension: "xls")].compactMap { $0 }
        types.append(.spreadsheet)
        return types
    }()

    var body: some View {
        NavigationStack {
            content
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .omniScreenBackground()
                .navigationTitle("Reconcile statement")
                #if os(iOS)
                .navigationBarTitleDisplayMode(.inline)
                #endif
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button(isFinished ? "Done" : "Cancel") {
                            work?.cancel()
                            dismiss()
                        }
                    }
                }
        }
        .fileImporter(isPresented: $showImporter, allowedContentTypes: Self.allowedTypes, allowsMultipleSelection: false) { result in
            handleImport(result)
        }
        .bankbookPhotoSource(isPresented: $showBankbookPhoto) { photo in
            parse(fileName: photo.fileName, data: photo.data)
        }
        .interactiveDismissDisabled(isWorking)
        .task {
            if let initialPhoto, !startedInitialPhoto {
                startedInitialPhoto = true
                parse(fileName: initialPhoto.fileName, data: initialPhoto.data)
            }
        }
        .onDisappear { work?.cancel() }
    }

    private var isWorking: Bool {
        switch step {
        case .parsing, .reconciling: return true
        default: return false
        }
    }

    private var isFinished: Bool {
        if case .result = step { return true }
        return false
    }

    // MARK: Steps

    @ViewBuilder
    private var content: some View {
        switch step {
        case .pick:
            pickView
        case .parsing(let fileName):
            WorkingView(title: L("Reading %@", fileName),
                        message: "Omni is extracting transactions from your statement. This can take a minute or two.",
                        startedAt: startedAt)
        case .review(let fileName, let extraction):
            ReviewExtractionView(fileName: fileName, extraction: extraction, errorMessage: errorMessage,
                                 dismissError: { errorMessage = nil },
                                 confirm: { reconcile(fileName: fileName, extraction: extraction) },
                                 chooseAnother: { errorMessage = nil; showImporter = true })
        case .reconciling(let fileName, _):
            WorkingView(title: L("Reconciling %@", fileName),
                        message: "Matching each transaction against your invoices and receipts.",
                        startedAt: startedAt)
        case .result(let fileName, let result):
            ReconciliationResultView(fileName: fileName, result: result) {
                step = .pick
                showImporter = true
            }
        }
    }

    private var pickView: some View {
        ScrollView {
            VStack(spacing: Theme.Spacing.lg) {
                if let errorMessage {
                    ErrorBanner(message: errorMessage, dismiss: { self.errorMessage = nil })
                }
                EmptyStateView(systemImage: "tablecells",
                               title: "Upload a bank statement",
                               message: "Choose an Excel statement (.xlsx or .xls), or take a photo of your bankbook. Omni extracts the transactions, then matches them to your invoices and receipts.")
                PrimaryButton("Choose file", systemImage: "folder") {
                    errorMessage = nil
                    showImporter = true
                }
                PrimaryButton("Bankbook photo", systemImage: "camera", style: .outline) {
                    errorMessage = nil
                    showBankbookPhoto = true
                }
            }
            .padding(Theme.Spacing.lg)
        }
    }

    // MARK: Actions

    private func handleImport(_ result: Result<[URL], Error>) {
        switch result {
        case .failure(let error):
            if (error as NSError).code != NSUserCancelledError {
                errorMessage = error.localizedDescription
            }
        case .success(let urls):
            guard let url = urls.first else { return }
            let ext = url.pathExtension.lowercased()
            guard ext == "xlsx" || ext == "xls" else {
                errorMessage = "Choose an Excel statement (.xlsx or .xls). “\(url.lastPathComponent)” isn't supported."
                Haptics.error()
                return
            }
            let accessed = url.startAccessingSecurityScopedResource()
            defer { if accessed { url.stopAccessingSecurityScopedResource() } }
            do {
                let data = try Data(contentsOf: url)
                guard !data.isEmpty else {
                    errorMessage = "“\(url.lastPathComponent)” is empty."
                    return
                }
                parse(fileName: url.lastPathComponent, data: data)
            } catch {
                errorMessage = "Couldn't read “\(url.lastPathComponent)”: \(error.localizedDescription)"
                Haptics.error()
            }
        }
    }

    private func parse(fileName: String, data: Data) {
        work?.cancel()
        errorMessage = nil
        startedAt = Date()
        step = .parsing(fileName: fileName)
        work = Task {
            do {
                let extraction = try await env.api.send(Endpoints.parseStatement(fileName: fileName, data: data))
                guard !Task.isCancelled else { return }
                Haptics.success()
                step = .review(fileName: fileName, extraction: extraction)
            } catch {
                let e = APIError.wrap(error)
                guard !e.isCancellation else { return }
                Haptics.error()
                errorMessage = e.localizedDescription
                step = .pick
            }
        }
    }

    private func reconcile(fileName: String, extraction: BankStatementExtraction) {
        work?.cancel()
        errorMessage = nil
        startedAt = Date()
        step = .reconciling(fileName: fileName, extraction: extraction)
        work = Task {
            do {
                let result = try await env.api.send(Endpoints.reconcileStatement(extraction))
                guard !Task.isCancelled else { return }
                Haptics.success()
                step = .result(fileName: fileName, result: result)
            } catch {
                let e = APIError.wrap(error)
                guard !e.isCancellation else { return }
                Haptics.error()
                errorMessage = e.localizedDescription
                step = .review(fileName: fileName, extraction: extraction)
            }
        }
    }
}

// MARK: - Bankbook photo

/// A photo of a bankbook (存摺) page, ready to upload as a JPEG.
struct BankbookPhoto: Identifiable {
    let id = UUID()
    let fileName: String
    let data: Data

    static func from(_ image: UIImage) -> BankbookPhoto? {
        // Big enough to read every digit, small enough to upload quickly.
        let longest = max(image.size.width, image.size.height)
        let scale = min(1, 2400 / max(longest, 1))
        let size = CGSize(width: image.size.width * scale, height: image.size.height * scale)
        let format = UIGraphicsImageRendererFormat.default()
        format.scale = 1
        let scaled = UIGraphicsImageRenderer(size: size, format: format).image { _ in
            image.draw(in: CGRect(origin: .zero, size: size))
        }
        guard let jpeg = scaled.jpegData(compressionQuality: 0.85) else { return nil }
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd HHmm"
        return BankbookPhoto(fileName: "\(L("Bankbook")) \(formatter.string(from: Date())).jpg", data: jpeg)
    }
}

extension View {
    /// "Take Photo / Choose from Photos" for a bankbook page; `onPhoto` gets the JPEG.
    func bankbookPhotoSource(isPresented: Binding<Bool>, onPhoto: @escaping (BankbookPhoto) -> Void) -> some View {
        modifier(BankbookPhotoSource(isPresented: isPresented, onPhoto: onPhoto))
    }
}

private struct BankbookPhotoSource: ViewModifier {
    @Binding var isPresented: Bool
    let onPhoto: (BankbookPhoto) -> Void

    @State private var showCamera = false
    @State private var showLibrary = false
    @State private var item: PhotosPickerItem?

    func body(content: Content) -> some View {
        content
            .confirmationDialog("Photo of your bankbook", isPresented: $isPresented, titleVisibility: .visible) {
                if CameraPicker.isAvailable {
                    Button("Take Photo") { showCamera = true }
                }
                Button("Choose from Photos") { showLibrary = true }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("Lay the page flat in good light so every amount is readable.")
            }
            .fullScreenCover(isPresented: $showCamera) {
                CameraPicker { image in
                    guard let photo = BankbookPhoto.from(image) else { return }
                    // Let the camera finish dismissing before the next sheet appears.
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { onPhoto(photo) }
                }
                .ignoresSafeArea()
            }
            .photosPicker(isPresented: $showLibrary, selection: $item, matching: .images)
            .onChange(of: item) { _, picked in
                guard let picked else { return }
                item = nil
                Task {
                    if let data = try? await picked.loadTransferable(type: Data.self),
                       let image = UIImage(data: data), let photo = BankbookPhoto.from(image) {
                        onPhoto(photo)
                    }
                }
            }
    }
}

// MARK: - Working (long LLM call)

private struct WorkingView: View {
    let title: String
    let message: String
    let startedAt: Date

    var body: some View {
        VStack(spacing: Theme.Spacing.lg) {
            ProgressView()
                .controlSize(.large)
                .tint(Theme.Colors.primary)
            Text(L(title))
                .font(.headline)
                .foregroundStyle(Theme.Colors.textPrimary)
                .multilineTextAlignment(.center)
            Text(L(message))
                .font(.subheadline)
                .foregroundStyle(Theme.Colors.textSecondary)
                .multilineTextAlignment(.center)
            TimelineView(.periodic(from: startedAt, by: 1)) { context in
                let seconds = max(0, Int(context.date.timeIntervalSince(startedAt)))
                Text(L("%d:%02d elapsed", seconds / 60, seconds % 60))
                    .font(.caption.monospacedDigit())
                    .foregroundStyle(Theme.Colors.textTertiary)
            }
        }
        .padding(Theme.Spacing.xl)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

// MARK: - Review extraction

private struct ReviewExtractionView: View {
    let fileName: String
    let extraction: BankStatementExtraction
    let errorMessage: String?
    let dismissError: () -> Void
    let confirm: () -> Void
    let chooseAnother: () -> Void

    private var deposits: Double { extraction.transactions.reduce(0) { $0 + $1.deposit } }
    private var withdrawals: Double { extraction.transactions.reduce(0) { $0 + $1.withdrawal } }
    private var currency: String { extraction.currency?.nonEmpty ?? "MOP" }

    private var dateRange: String? {
        let dates = extraction.transactions.map(\.date).filter { !$0.isEmpty }.sorted()
        guard let first = dates.first, let last = dates.last else { return nil }
        return first == last ? Formatters.date(first) : "\(Formatters.date(first)) – \(Formatters.date(last))"
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Spacing.lg) {
                if let errorMessage {
                    ErrorBanner(message: errorMessage, retry: confirm, dismiss: dismissError)
                }

                VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
                    Label(fileName, systemImage: "tablecells")
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(Theme.Colors.textPrimary)
                        .lineLimit(1)
                    ApprovalKeyValueRow(key: "Bank", value: extraction.bankName)
                    ApprovalKeyValueRow(key: "Account holder", value: extraction.clientName)
                    ApprovalKeyValueRow(key: "Account", value: extraction.accountNumber)
                    ApprovalKeyValueRow(key: "Currency", value: currency)
                    ApprovalKeyValueRow(key: "Period", value: dateRange)
                }
                .cardStyle()

                HStack(spacing: Theme.Spacing.sm) {
                    ResultTile(value: "\(extraction.transactions.count)", label: "Transactions", tint: Theme.Colors.primary)
                    ResultTile(value: Formatters.compactCurrency(deposits, code: currency), label: "Deposits", tint: Theme.Status.green)
                    ResultTile(value: Formatters.compactCurrency(withdrawals, code: currency), label: "Withdrawals", tint: Theme.Status.red)
                }

                if extraction.transactions.isEmpty {
                    EmptyStateView(systemImage: "exclamationmark.magnifyingglass", title: "No transactions found",
                                   message: "Omni couldn't find any transactions in this file. Try another statement.")
                } else {
                    VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
                        SectionHeader("Transactions")
                        let shown = Array(extraction.transactions.prefix(50).enumerated())
                        ForEach(shown, id: \.offset) { item in
                            StatementTransactionRow(transaction: item.element, currency: currency)
                            if item.offset < shown.count - 1 { Divider() }
                        }
                        if extraction.transactions.count > 50 {
                            Text(L("+ %lld more", extraction.transactions.count - 50))
                                .font(.caption)
                                .foregroundStyle(Theme.Colors.textTertiary)
                        }
                    }
                    .cardStyle()
                }
            }
            .padding(Theme.Spacing.lg)
        }
        .safeAreaInset(edge: .bottom) {
            VStack(spacing: Theme.Spacing.sm) {
                PrimaryButton(L("Reconcile %lld transactions", extraction.transactions.count), systemImage: "checkmark.circle") {
                    confirm()
                }
                .disabled(extraction.transactions.isEmpty)
                Button("Choose another file", action: chooseAnother)
                    .font(.subheadline.weight(.medium))
                    .tint(Theme.Colors.primary)
            }
            .padding(.horizontal, Theme.Spacing.lg)
            .padding(.vertical, Theme.Spacing.md)
            .background(.bar)
        }
    }
}

private struct StatementTransactionRow: View {
    let transaction: StatementTransaction
    let currency: String

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Spacing.md) {
            VStack(alignment: .leading, spacing: 2) {
                Text(transaction.counterpartyName?.nonEmpty ?? transaction.type?.nonEmpty ?? L("Transaction"))
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(1)
                Text([Formatters.date(transaction.date), transaction.remarks?.nonEmpty].compactMap { $0 }.joined(separator: " · "))
                    .font(.caption)
                    .foregroundStyle(Theme.Colors.textTertiary)
                    .lineLimit(1)
            }
            Spacer(minLength: Theme.Spacing.sm)
            Text(signedAmount(transaction.netAmount, code: currency))
                .font(.subheadline.weight(.semibold).monospacedDigit())
                .foregroundStyle(transaction.netAmount >= 0 ? Theme.Status.green : Theme.Colors.textPrimary)
        }
    }
}

// MARK: - Result

private struct ReconciliationResultView: View {
    let fileName: String
    let result: ReconciliationResult
    let reconcileAnother: () -> Void

    /// Needs-review categories first, then cleared ones.
    private static let categoryOrder: [MatchCategory] = [
        .returnedCheque, .noMatch, .thirdPartyPayer, .partialPayment, .shortPayment, .awaitingReceipt,
        .vendorUnrecorded, .matchedInvoice, .matchedBatch, .vendorPayment, .internalTransfer,
    ]

    private var groups: [(category: MatchCategory, matches: [TransactionMatch])] {
        let grouped = Dictionary(grouping: result.matches, by: \.category)
        return grouped.keys
            .sorted { rank($0) == rank($1) ? $0.rawValue < $1.rawValue : rank($0) < rank($1) }
            .map { (category: $0, matches: grouped[$0] ?? []) }
    }

    private func rank(_ category: MatchCategory) -> Int {
        Self.categoryOrder.firstIndex(of: category) ?? Self.categoryOrder.count
    }

    var body: some View {
        List {
            Section {
                VStack(alignment: .leading, spacing: Theme.Spacing.md) {
                    HStack(spacing: Theme.Spacing.sm) {
                        ResultTile(value: "\(result.totalRows)", label: "Total", tint: Theme.Colors.primary)
                        ResultTile(value: "\(result.clearedCount)", label: "Cleared", tint: Theme.Status.green)
                        ResultTile(value: "\(result.reviewCount)", label: "Needs review", tint: Theme.Status.amber)
                    }
                    if let narrative = result.narrative.nonEmpty {
                        HStack(alignment: .top, spacing: Theme.Spacing.sm) {
                            Image(systemName: "sparkles").foregroundStyle(Theme.Colors.primary)
                            Text(narrative)
                                .font(.subheadline)
                                .foregroundStyle(Theme.Colors.textPrimary)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        .padding(Theme.Spacing.md)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(Theme.Colors.primarySoft, in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
                    }
                    Text(L("%@ · scanned %lld invoices, %lld receipts", fileName, result.invoicesScanned, result.receiptsScanned))
                        .font(.caption)
                        .foregroundStyle(Theme.Colors.textTertiary)
                }
                .listRowInsets(EdgeInsets())
                .listRowBackground(Color.clear)
            }

            // Money clients still owe — the first thing a small firm chases.
            if !result.outstandingInvoices.isEmpty {
                Section {
                    ForEach(result.outstandingInvoices) { OutstandingInvoiceRow(invoice: $0) }
                } header: {
                    HStack {
                        Label("Owed by clients", systemImage: "exclamationmark.circle")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(Theme.Status.red)
                        Spacer()
                        Text(Formatters.currency(result.owedTotal, code: "MOP"))
                            .font(.caption.weight(.bold).monospacedDigit())
                            .foregroundStyle(Theme.Colors.textSecondary)
                    }
                    .textCase(nil)
                }
            }

            if !result.receiptsNotBanked.isEmpty {
                Section {
                    ForEach(result.receiptsNotBanked) { UnbankedReceiptRow(receipt: $0) }
                } header: {
                    Label("Receipts not in the bank", systemImage: "banknote")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(Theme.Status.amber)
                        .textCase(nil)
                } footer: {
                    Text("Issued in this period, but the money isn't on the statement — a cheque not yet deposited?")
                }
            }

            // What the firm still owes its subcontractors at the statement's end.
            if !result.unpaidVendorBills.isEmpty {
                Section {
                    ForEach(result.unpaidVendorBills) { UnpaidVendorBillRow(bill: $0) }
                } header: {
                    HStack {
                        Label("Unpaid to vendors", systemImage: "arrow.up.right.square")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(Theme.Status.amber)
                        Spacer()
                        Text(Formatters.currency(result.unpaidVendorTotal, code: "MOP"))
                            .font(.caption.weight(.bold).monospacedDigit())
                            .foregroundStyle(Theme.Colors.textSecondary)
                    }
                    .textCase(nil)
                }
            }

            if result.matches.isEmpty {
                Section {
                    EmptyStateView(systemImage: "tray", title: "No transactions to show")
                        .listRowBackground(Color.clear)
                }
            }

            ForEach(groups, id: \.category) { group in
                Section {
                    ForEach(group.matches) { match in
                        TransactionMatchRow(match: match)
                    }
                } header: {
                    HStack {
                        StatusBadge(status: group.category, size: .small)
                        Spacer()
                        Text(group.category.isCleared ? "Cleared" : "Needs review")
                            .font(.caption2.weight(.semibold))
                            .foregroundStyle(Theme.Colors.textTertiary)
                        Text("\(group.matches.count)")
                            .font(.caption.weight(.bold))
                            .foregroundStyle(Theme.Colors.textSecondary)
                    }
                }
            }

            Section {
                PrimaryButton("Reconcile another statement", systemImage: "doc.badge.arrow.up", style: .outline, action: reconcileAnother)
                    .listRowInsets(EdgeInsets())
                    .listRowBackground(Color.clear)
            }
        }
        .approvalsListStyle()
    }
}

private struct TransactionMatchRow: View {
    let match: TransactionMatch

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Spacing.md) {
            Image(systemName: match.isIncoming ? "arrow.down.left" : "arrow.up.right")
                .font(.system(size: 13, weight: .bold))
                .foregroundStyle(match.isIncoming ? Theme.Status.green : Theme.Status.red)
                .frame(width: 28, height: 28)
                .background((match.isIncoming ? Theme.Status.green : Theme.Status.red).opacity(0.12), in: Circle())
            VStack(alignment: .leading, spacing: 3) {
                HStack(alignment: .firstTextBaseline) {
                    Text(match.counterpartyName?.nonEmpty ?? L(match.isIncoming ? "Incoming" : "Outgoing"))
                        .font(.subheadline.weight(.medium))
                        .foregroundStyle(Theme.Colors.textPrimary)
                        .lineLimit(1)
                    Spacer(minLength: Theme.Spacing.sm)
                    Text(signedAmount(match.isIncoming ? abs(match.amount) : -abs(match.amount)))
                        .font(.subheadline.weight(.semibold).monospacedDigit())
                        .foregroundStyle(match.isIncoming ? Theme.Status.green : Theme.Colors.textPrimary)
                }
                Text(Formatters.date(match.date))
                    .font(.caption)
                    .foregroundStyle(Theme.Colors.textTertiary)
                if !match.reason.isEmpty {
                    Text(match.reason)
                        .font(.caption)
                        .foregroundStyle(Theme.Colors.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
                if !(match.matchedInvoiceNos + match.matchedPayableNos).isEmpty {
                    Text((match.matchedInvoiceNos + match.matchedPayableNos).joined(separator: ", "))
                        .font(Theme.Fonts.mono)
                        .foregroundStyle(Theme.Colors.primary)
                        .lineLimit(2)
                }
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }
}

/// "建昇工程有限公司 · INV-JCP-26-02-1 ........ MOP 9,800 / 234 days"
private struct OutstandingInvoiceRow: View {
    let invoice: OutstandingInvoice

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Spacing.md) {
            VStack(alignment: .leading, spacing: 3) {
                Text(invoice.clientName?.nonEmpty ?? invoice.invNo)
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(1)
                if let project = invoice.projectName?.nonEmpty {
                    Text(project)
                        .font(.caption)
                        .foregroundStyle(Theme.Colors.textSecondary)
                        .lineLimit(1)
                }
                Text(invoice.invNo)
                    .font(Theme.Fonts.mono)
                    .foregroundStyle(Theme.Colors.primary)
            }
            Spacer(minLength: Theme.Spacing.sm)
            VStack(alignment: .trailing, spacing: 3) {
                Text(Formatters.currency(invoice.owedAmount, code: "MOP"))
                    .font(.subheadline.weight(.semibold).monospacedDigit())
                    .foregroundStyle(Theme.Colors.textPrimary)
                if invoice.owedAmount < invoice.totalAmount - 0.005 {
                    Text(L("of %@", Formatters.currency(invoice.totalAmount, code: "MOP")))
                        .font(.caption2)
                        .foregroundStyle(Theme.Colors.textTertiary)
                }
                Text(L("%lld days", invoice.daysOutstanding))
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(ageColor)
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }

    /// Over 90 days red, over 30 amber.
    private var ageColor: Color {
        invoice.daysOutstanding > 90 ? Theme.Status.red
            : invoice.daysOutstanding > 30 ? Theme.Status.amber : Theme.Colors.textSecondary
    }
}

/// "恒安消防工程有限公司 · AP-JICP-26-59-2 · JICP-26-59-1 ........ MOP 6,900 / 12 days overdue"
private struct UnpaidVendorBillRow: View {
    let bill: UnpaidVendorBill

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Spacing.md) {
            VStack(alignment: .leading, spacing: 3) {
                Text(bill.vendorName?.nonEmpty ?? bill.payNo)
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(1)
                if let description = bill.description?.nonEmpty {
                    Text(description)
                        .font(.caption)
                        .foregroundStyle(Theme.Colors.textSecondary)
                        .lineLimit(1)
                }
                Text([bill.payNo, bill.jobNo].compactMap { $0?.nonEmpty }.joined(separator: " · "))
                    .font(Theme.Fonts.mono)
                    .foregroundStyle(Theme.Colors.primary)
            }
            Spacer(minLength: Theme.Spacing.sm)
            VStack(alignment: .trailing, spacing: 3) {
                Text(Formatters.currency(bill.balance, code: "MOP"))
                    .font(.subheadline.weight(.semibold).monospacedDigit())
                    .foregroundStyle(Theme.Colors.textPrimary)
                if bill.daysOverdue > 0 {
                    Text(L("%lld days overdue", bill.daysOverdue))
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(bill.daysOverdue > 30 ? Theme.Status.red : Theme.Status.amber)
                } else if let due = bill.dueDate?.nonEmpty {
                    Text(L("Due %@", Formatters.date(due)))
                        .font(.caption)
                        .foregroundStyle(Theme.Colors.textSecondary)
                }
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }
}

private struct UnbankedReceiptRow: View {
    let receipt: UnbankedReceipt

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Spacing.md) {
            VStack(alignment: .leading, spacing: 3) {
                Text(receipt.clientName?.nonEmpty ?? receipt.recNo)
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(1)
                Text([receipt.recNo, receipt.date.map { Formatters.date($0) }, receipt.method]
                    .compactMap { $0?.nonEmpty }.joined(separator: " · "))
                    .font(.caption)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .lineLimit(1)
            }
            Spacer(minLength: Theme.Spacing.sm)
            Text(Formatters.currency(receipt.amount, code: "MOP"))
                .font(.subheadline.weight(.semibold).monospacedDigit())
                .foregroundStyle(Theme.Colors.textPrimary)
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }
}

// MARK: - Shared bits

private struct ResultTile: View {
    let value: String
    let label: String
    let tint: Color

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(value)
                .font(.system(.title3, design: .rounded).weight(.bold))
                .foregroundStyle(tint)
                .lineLimit(1)
                .minimumScaleFactor(0.5)
            Text(L(label))
                .font(.caption)
                .foregroundStyle(Theme.Colors.textSecondary)
                .lineLimit(1)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(Theme.Spacing.md)
        .background(Theme.Colors.card, in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
        .shadow(color: Theme.Shadow.color, radius: Theme.Shadow.radius, x: 0, y: Theme.Shadow.y)
        .accessibilityElement(children: .combine)
    }
}

/// "+MOP 1,200.00" / "-MOP 50.00".
private func signedAmount(_ amount: Double, code: String = "MOP") -> String {
    let text = Formatters.currency(abs(amount), code: code)
    return amount < 0 ? "-\(text)" : "+\(text)"
}
