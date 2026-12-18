import SwiftUI

/// Body of `PUT /agent/dashboard/receipts/{rec_no}` — nil fields are unchanged.
struct ReceiptEditRequest: Encodable, Sendable {
    var receivedFrom: String?
    var paymentFor: String?
    var date: String?
    var amount: Double?
    var bankName: String?
    var checkNumber: String?

    enum CodingKeys: String, CodingKey {
        case date, amount
        case receivedFrom = "received_from"
        case paymentFor = "payment_for"
        case bankName = "bank_name"
        case checkNumber = "check_number"
    }

    var isEmpty: Bool {
        receivedFrom == nil && paymentFor == nil && date == nil && amount == nil && bankName == nil && checkNumber == nil
    }
}

/// Form for editing a receipt from its Summary tab: who paid, how much, when, and the
/// payment details (付款銀行, 支票/轉賬) that are often filled in later. Only changed
/// values are sent; the caller swaps in the re-rendered receipt.
struct ReceiptEditSheet: View {
    let receiptNo: String
    let props: JSONValue?
    let currency: String
    /// Returns an error message, or nil on success (the sheet then closes).
    let onSave: (ReceiptEditRequest) async -> String?

    @Environment(\.dismiss) private var dismiss

    @State private var receivedFrom = ""
    @State private var paymentFor = ""
    @State private var amount: Double = 0
    @State private var date = Date()
    @State private var bankName = ""
    @State private var checkNumber = ""
    @State private var original: ReceiptEditRequest?
    @State private var isSaving = false
    @State private var error: String?

    var body: some View {
        NavigationStack {
            Form {
                Section("Payment") {
                    labeled("Received from") {
                        TextField("Received from", text: $receivedFrom)
                            .accessibilityIdentifier("receipt-edit-from")
                    }
                    labeled("Amount") {
                        HStack {
                            Text(currency).foregroundStyle(Theme.Colors.textSecondary)
                            TextField("Amount", value: $amount, format: .number.precision(.fractionLength(2)))
                                #if os(iOS)
                                .keyboardType(.decimalPad)
                                #endif
                                .accessibilityIdentifier("receipt-edit-amount")
                        }
                    }
                    DatePicker("Date", selection: $date, displayedComponents: .date)
                    labeled("Payment for") {
                        TextField("Payment for", text: $paymentFor, axis: .vertical)
                    }
                }
                Section {
                    labeled("Paying bank") {
                        TextField("Paying bank", text: $bankName)
                            .accessibilityIdentifier("receipt-edit-bank")
                    }
                    labeled("Cheque no. / transfer") {
                        TextField("Cheque no. / transfer", text: $checkNumber)
                            .accessibilityIdentifier("receipt-edit-cheque")
                    }
                } header: {
                    Text("Payment details")
                } footer: {
                    Text("Optional. Leave blank when paid in cash.")
                }
                if let error {
                    Section {
                        Text(error)
                            .font(.footnote)
                            .foregroundStyle(Theme.Status.red)
                    }
                }
            }
            .scrollDismissesKeyboard(.interactively)
            .navigationTitle(L("Edit %@", receiptNo))
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }.disabled(isSaving)
                }
                ToolbarItem(placement: .confirmationAction) {
                    if isSaving {
                        ProgressView()
                    } else {
                        Button("Save") { Task { await save() } }
                            .fontWeight(.semibold)
                            .disabled(changes.isEmpty || receivedFrom.trimmingCharacters(in: .whitespaces).isEmpty
                                      || amount <= 0)
                            .accessibilityIdentifier("receipt-edit-save")
                    }
                }
            }
            .interactiveDismissDisabled(isSaving || !changes.isEmpty)
        }
        .onAppear(perform: populate)
    }

    /// Small caption above a field, so filled-in rows still say what they are.
    private func labeled<Field: View>(_ title: String, @ViewBuilder field: () -> Field) -> some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.xxs) {
            Text(L(title))
                .font(.caption)
                .foregroundStyle(Theme.Colors.textSecondary)
            field()
        }
    }

    // MARK: Values

    private static let dayFormat: DateFormatter = {
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd"
        return f
    }()

    private var current: ReceiptEditRequest {
        ReceiptEditRequest(
            receivedFrom: receivedFrom.trimmingCharacters(in: .whitespacesAndNewlines),
            paymentFor: paymentFor.trimmingCharacters(in: .whitespacesAndNewlines),
            date: Self.dayFormat.string(from: date),
            amount: (amount * 100).rounded() / 100,
            bankName: bankName.trimmingCharacters(in: .whitespacesAndNewlines),
            checkNumber: checkNumber.trimmingCharacters(in: .whitespacesAndNewlines)
        )
    }

    /// Only what changed since the sheet opened.
    private var changes: ReceiptEditRequest {
        guard let original else { return ReceiptEditRequest() }
        let now = current
        return ReceiptEditRequest(
            receivedFrom: now.receivedFrom != original.receivedFrom ? now.receivedFrom : nil,
            paymentFor: now.paymentFor != original.paymentFor ? now.paymentFor : nil,
            date: now.date != original.date ? now.date : nil,
            amount: now.amount != original.amount ? now.amount : nil,
            bankName: now.bankName != original.bankName ? now.bankName : nil,
            checkNumber: now.checkNumber != original.checkNumber ? now.checkNumber : nil
        )
    }

    private func text(_ key: String) -> String {
        props?[key]?.stringValue?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
    }

    private func populate() {
        guard original == nil else { return }
        receivedFrom = text("received_from")
        paymentFor = text("payment_for")
        amount = Double(text("amount_mop").replacingOccurrences(of: ",", with: "")) ?? props?["amount_mop"]?.doubleValue ?? 0
        date = Self.dayFormat.date(from: text("date")) ?? Date()
        bankName = text("bank_name")
        checkNumber = text("check_number")
        original = current
    }

    private func save() async {
        let request = changes
        guard !request.isEmpty else { dismiss(); return }
        isSaving = true
        defer { isSaving = false }
        if let message = await onSave(request) {
            error = message
            Haptics.error()
        } else {
            Haptics.success()
            dismiss()
        }
    }
}
