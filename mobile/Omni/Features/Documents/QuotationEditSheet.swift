import SwiftUI

/// Form for editing a quotation from its Summary tab. Only changed values are
/// sent; the caller saves them and swaps in the re-rendered document, so the
/// Preview (PDF) updates right away.
struct QuotationEditSheet: View {
    let summary: DocumentSummary
    let props: JSONValue?
    /// Prop keys not offered in "Details" (signature dates etc.).
    var hiddenFieldKeys: Set<String> = []
    /// Returns an error message, or nil on success (the sheet then closes).
    let onSave: (QuotationEditRequest) async -> String?
    /// Signed company signatures, below Details — only to remove one (signing is
    /// the Sign button on the summary).
    var signatures: [SignatureSlot] = []
    var busySignatureKey: String? = nil
    /// Saves (image) or clears (nil) a signature right away; returns an error.
    var onSignature: ((SignatureSlot, String?) async -> String?)? = nil
    @State private var signingSlot: SignatureSlot?

    @Environment(\.dismiss) private var dismiss

    private struct EditableItem: Identifiable, Equatable {
        let id = UUID()
        var description: String
        var quantity: Double
        var unit: String
        var unitPrice: Double
        var amount: Double { quantity * unitPrice }
    }

    @State private var clientName = ""
    @State private var clientAddress = ""
    @State private var clientPhone = ""
    @State private var projectName = ""
    @State private var date = Date()
    @State private var items: [EditableItem] = []
    @State private var remarks = ""
    @State private var fields: [String: String] = [:]
    @State private var original: Snapshot?
    @State private var isSaving = false
    @State private var error: String?

    /// Values at open time, to send only what changed.
    private struct Snapshot {
        var clientName, clientAddress, clientPhone, projectName, date, remarks: String
        var items: [EditableItem]
        var fields: [String: String]
    }

    private var currency: String { summary.currency ?? "MOP" }

    private var remarksKey: String {
        let object = props?.objectValue ?? [:]
        return ["remarks", "remark", "notes", "note", "terms"].first { object[$0] != nil } ?? "remarks"
    }

    private var editableFields: [DocumentSummary.Field] {
        summary.otherFields.filter { !hiddenFieldKeys.contains($0.key) }
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Client") {
                    TextField("Client name", text: $clientName)
                    TextField("Address", text: $clientAddress, axis: .vertical)
                    TextField("Phone", text: $clientPhone)
                        #if os(iOS)
                        .keyboardType(.phonePad)
                        #endif
                }

                Section("Quotation") {
                    TextField("Project name", text: $projectName)
                    DatePicker("Date", selection: $date, displayedComponents: .date)
                }

                Section {
                    ForEach($items) { $item in
                        itemEditor($item)
                    }
                    .onDelete { items.remove(atOffsets: $0) }
                    Button {
                        withAnimation { items.append(EditableItem(description: "", quantity: 1, unit: "Lot", unitPrice: 0)) }
                    } label: {
                        Label("Add item", systemImage: "plus.circle.fill")
                    }
                } header: {
                    Text("Items")
                } footer: {
                    HStack {
                        Text("Total")
                        Spacer()
                        Text(Formatters.currency(items.reduce(0) { $0 + $1.amount }, code: currency))
                            .font(.subheadline.weight(.semibold).monospacedDigit())
                            .foregroundStyle(Theme.Colors.primary)
                    }
                    .padding(.top, Theme.Spacing.xs)
                }

                Section("Remarks") {
                    TextField("Remarks", text: $remarks, axis: .vertical)
                        .lineLimit(3...12)
                        .accessibilityIdentifier("edit-remarks")
                }

                if !editableFields.isEmpty {
                    Section("Details") {
                        ForEach(editableFields) { field in
                            VStack(alignment: .leading, spacing: Theme.Spacing.xxs) {
                                Text(L(field.label))
                                    .font(.caption)
                                    .foregroundStyle(Theme.Colors.textSecondary)
                                TextField(L(field.label), text: binding(for: field.key), axis: .vertical)
                            }
                        }
                    }
                }

                if !signatures.isEmpty, let onSignature {
                    Section {
                        SignatureCard(
                            slots: signatures,
                            busyKey: busySignatureKey,
                            onSign: { signingSlot = $0 },
                            onClear: { slot in Task { _ = await onSignature(slot, nil) } },
                            embedded: true,
                            allowsResign: false
                        )
                    } header: {
                        Text("Signatures")
                    } footer: {
                        Text("Removing the signature saves right away and lets you sign again from the summary.")
                    }
                }

                if let error {
                    Section {
                        Label(error, systemImage: "exclamationmark.triangle.fill")
                            .font(.footnote)
                            .foregroundStyle(Theme.Status.red)
                    }
                }
            }
            .scrollDismissesKeyboard(.interactively)
            .navigationTitle(L("Edit %@", summary.number ?? L("quotation")))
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
                            .disabled(!canSave)
                            .accessibilityIdentifier("edit-save")
                    }
                }
            }
            .interactiveDismissDisabled(isSaving || request().map { !$0.isEmpty } ?? true)
        }
        .onAppear(perform: populate)
        .sheet(item: $signingSlot) { slot in
            SignaturePadSheet(slot: slot) { image in
                await onSignature?(slot, image)
            }
        }
    }

    private func itemEditor(_ item: Binding<EditableItem>) -> some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            TextField("Description", text: item.description, axis: .vertical)
                .font(.subheadline.weight(.medium))
            HStack(spacing: Theme.Spacing.sm) {
                labeled("Qty") {
                    TextField("1", value: item.quantity, format: .number)
                        #if os(iOS)
                        .keyboardType(.decimalPad)
                        #endif
                }
                .frame(width: 48)
                labeled("Unit") {
                    TextField("Lot", text: item.unit)
                }
                .frame(width: 56)
                labeled("Unit price") {
                    TextField("0", value: item.unitPrice, format: .number)
                        #if os(iOS)
                        .keyboardType(.decimalPad)
                        #endif
                }
                labeled("Amount") {
                    Text(Formatters.currency(item.wrappedValue.amount, code: currency))
                        .monospacedDigit()
                        .foregroundStyle(Theme.Colors.textSecondary)
                        .lineLimit(1)
                        .fixedSize()
                }
                .fixedSize()
            }
        }
        .padding(.vertical, Theme.Spacing.xxs)
    }

    private func labeled<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(L(title))
                .font(.caption2)
                .foregroundStyle(Theme.Colors.textTertiary)
            content()
                .font(.subheadline)
                .padding(.horizontal, 8)
                .padding(.vertical, 6)
                .background(Theme.Colors.surfaceMuted, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
        }
    }

    private func binding(for key: String) -> Binding<String> {
        Binding(get: { fields[key] ?? "" }, set: { fields[key] = $0 })
    }

    // MARK: Draft

    private func populate() {
        guard original == nil else { return }
        clientName = summary.clientName ?? ""
        clientAddress = summary.clientAddress ?? ""
        clientPhone = summary.clientPhone ?? ""
        projectName = summary.projectName ?? ""
        date = Formatters.parseDate(summary.date) ?? Date()
        remarks = summary.remarks ?? ""
        items = summary.items.map { item in
            let quantity = item.quantity ?? 1
            let unitPrice = item.unitPrice ?? ((item.amount ?? 0) / (quantity == 0 ? 1 : quantity))
            return EditableItem(description: item.description, quantity: quantity, unit: item.unit ?? "", unitPrice: unitPrice)
        }
        fields = Dictionary(uniqueKeysWithValues: editableFields.map { ($0.key, $0.value) })
        original = Snapshot(
            clientName: clientName, clientAddress: clientAddress, clientPhone: clientPhone,
            projectName: projectName, date: Self.isoDate(date), remarks: remarks,
            items: items, fields: fields
        )
    }

    private var canSave: Bool {
        guard let request = request(), !request.isEmpty else { return false }
        return !items.isEmpty && items.allSatisfy { !$0.description.trimmingCharacters(in: .whitespaces).isEmpty }
    }

    /// Only the values that differ from the snapshot.
    private func request() -> QuotationEditRequest? {
        guard let original else { return nil }
        var r = QuotationEditRequest()
        if clientName != original.clientName { r.clientName = clientName }
        if clientAddress != original.clientAddress { r.clientAddress = clientAddress }
        if clientPhone != original.clientPhone { r.clientPhone = clientPhone }
        if projectName != original.projectName { r.projectName = projectName }
        if Self.isoDate(date) != original.date { r.date = Self.isoDate(date) }
        if !Self.sameItems(items, original.items) {
            r.items = items.map {
                .init(description: $0.description.trimmingCharacters(in: .whitespacesAndNewlines),
                      quantity: $0.quantity, unit: $0.unit, unitPrice: $0.unitPrice)
            }
        }
        var changed: [String: String] = [:]
        if remarks != original.remarks { changed[remarksKey] = remarks }
        for (key, value) in fields where value != original.fields[key] { changed[key] = value }
        if !changed.isEmpty { r.fields = changed }
        return r
    }

    private static func sameItems(_ a: [EditableItem], _ b: [EditableItem]) -> Bool {
        a.count == b.count && zip(a, b).allSatisfy {
            $0.description == $1.description && $0.quantity == $1.quantity && $0.unit == $1.unit && $0.unitPrice == $1.unitPrice
        }
    }

    private static func isoDate(_ date: Date) -> String {
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd"
        return f.string(from: date)
    }

    private func save() async {
        guard let request = request(), !request.isEmpty else { return }
        isSaving = true
        error = nil
        defer { isSaving = false }
        if let failure = await onSave(request) {
            error = failure
            Haptics.error()
        } else {
            Haptics.success()
            dismiss()
        }
    }
}
