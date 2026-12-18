import SwiftUI

// MARK: - Model

/// Normalized, display-ready view of a document's data. Built either from the
/// typed `QuotationUIData` (dashboard render) or tolerantly from template props
/// (`AttachedDocument.data` / schema defaults), whose keys vary per template.
struct DocumentSummary: Hashable, Sendable {
    struct LineItem: Hashable, Sendable, Identifiable {
        var id: Int
        var description: String
        var quantity: Double?
        var unit: String?
        var unitPrice: Double?
        var discount: Double?
        var amount: Double?
    }

    struct Field: Hashable, Sendable, Identifiable {
        var id: String { key }
        var key: String
        var label: String
        var value: String
    }

    var docType: String
    var number: String?
    var date: String?
    var revision: String?
    var clientName: String?
    var clientAddress: String?
    var clientPhone: String?
    var projectName: String?
    var items: [LineItem] = []
    var total: Double?
    var currency: String?
    var remarks: String?
    /// Scalar fields not used above (or everything, for unknown shapes).
    var otherFields: [Field] = []

    var hasClientBlock: Bool { clientName != nil || clientAddress != nil || clientPhone != nil || projectName != nil }

    var isEmpty: Bool {
        number == nil && date == nil && !hasClientBlock && items.isEmpty && total == nil && remarks == nil && otherFields.isEmpty
    }

    var docTypeLabel: String {
        let trimmed = docType.trimmingCharacters(in: .whitespaces)
        return L(trimmed.isEmpty ? "Document" : trimmed.replacingOccurrences(of: "_", with: " ").capitalized)
    }
}

extension DocumentSummary {
    /// From the flat quotation payload of `GET …/quotations/{quo_no}/render`.
    /// `props` (template data) fills anything the typed payload lacks.
    init(quotation q: QuotationUIData, props: JSONValue?) {
        let fromProps = props.map { DocumentSummary(docType: "quotation", props: $0) }
        self.init(docType: "quotation")
        number = Self.clean(q.quotationNo) ?? fromProps?.number
        date = Self.clean(q.date) ?? fromProps?.date
        revision = Self.clean(q.revision)
        clientName = Self.clean(q.clientName) ?? fromProps?.clientName
        clientAddress = Self.clean(q.clientAddress) ?? fromProps?.clientAddress
        clientPhone = Self.clean(q.clientPhone) ?? fromProps?.clientPhone
        projectName = Self.clean(q.projectName) ?? fromProps?.projectName
        items = q.projectItems.enumerated().map { index, item in
            LineItem(
                id: index,
                description: Self.clean(item.content) ?? L("Item %lld", item.no ?? index + 1),
                quantity: item.quantity,
                unit: Self.clean(item.unit),
                unitPrice: item.unitPrice,
                discount: item.discount,
                amount: item.subtotal ?? Self.lineAmount(quantity: item.quantity, unitPrice: item.unitPrice, discount: item.discount)
            )
        }
        if items.isEmpty, let propItems = fromProps?.items { items = propItems }
        total = q.totalAmount ?? fromProps?.total ?? Self.sum(items)
        currency = Self.clean(q.currency) ?? fromProps?.currency
        remarks = fromProps?.remarks
        otherFields = fromProps?.otherFields ?? []
    }

    /// Tolerant extraction from template props (keys differ per template).
    init(docType: String, props: JSONValue) {
        self.init(docType: docType)
        guard let object = props.objectValue else { return }
        var used = Set<String>(Self.ignoredKeys)

        func pick(_ keys: [String]) -> String? {
            for key in keys {
                if let value = object[key], let text = Self.clean(value.stringValue) {
                    used.insert(key)
                    return text
                }
            }
            return nil
        }
        func pickNumber(_ keys: [String]) -> Double? {
            for key in keys {
                if let value = object[key], let number = Self.number(value) {
                    used.insert(key)
                    return number
                }
            }
            return nil
        }

        // A receipt prints the invoice it pays ("invoice_number"), not its own number —
        // keep that as a detail row; the caller supplies the receipt number.
        number = pick(docType.lowercased() == "receipt" ? Keys.receiptNumber : Keys.number)
        date = pick(Keys.date)
        revision = pick(Keys.revision)
        clientName = pick(Keys.clientName)
        clientAddress = pick(Keys.clientAddress)
        clientPhone = pick(Keys.clientPhone)
        projectName = pick(Keys.project)
        currency = pick(Keys.currency)
        remarks = pick(Keys.remarks)

        for key in Keys.items {
            if let array = object[key]?.arrayValue {
                used.insert(key)
                items = array.enumerated().compactMap { Self.lineItem(index: $0.offset, value: $0.element) }
                break
            }
        }

        total = pickNumber(Keys.total) ?? Self.sum(items)

        otherFields = object
            .filter { !used.contains($0.key) }
            .compactMap { key, value -> Field? in
                guard let text = Self.clean(value.stringValue) else { return nil }
                return Field(key: key, label: Self.label(for: key), value: text)
            }
            .sorted { $0.label.localizedStandardCompare($1.label) == .orderedAscending }
    }

    private init(docType: String) {
        self.docType = docType
    }

    // MARK: Helpers

    private enum Keys {
        static let number = ["quotation_number", "quotation_no", "quo_no", "invoice_number", "invoice_no",
                             "receipt_number", "receipt_no", "document_number", "document_no", "doc_no", "number"]
        static let receiptNumber = ["receipt_number", "receipt_no", "rec_no"]
        static let date = ["quotation_date", "invoice_date", "receipt_date", "date", "date_issued", "issue_date", "issued_date"]
        static let revision = ["revision", "revision_no", "rev"]
        static let clientName = ["customer_name", "client_name", "received_from", "bill_to", "customer", "client"]
        static let clientAddress = ["customer_address", "client_address", "billing_address", "address"]
        static let clientPhone = ["customer_phone", "client_phone", "phone", "tel"]
        static let project = ["project_name", "project", "payment_for", "subject"]
        static let currency = ["currency", "currency_code"]
        static let remarks = ["remarks", "remark", "notes", "note", "terms"]
        static let items = ["items", "project_items", "line_items", "lineItems", "rows"]
        static let total = ["total_amount", "grand_total", "total", "amount_total", "amount_mop", "amount"]

        static let itemDescription = ["description", "content", "item_description", "project_item_description", "name", "item", "title"]
        static let itemQuantity = ["quantity", "qty"]
        static let itemUnit = ["unit", "uom"]
        static let itemUnitPrice = ["unit_price", "unitPrice", "price", "rate"]
        static let itemDiscount = ["discount"]
        static let itemAmount = ["amount", "subtotal", "sub_amount", "line_total", "total"]
    }

    /// Keys that never belong in the summary.
    private static let ignoredKeys = ["interactive", "signature_map", "logo_map", "id"]

    private static func lineItem(index: Int, value: JSONValue) -> LineItem? {
        guard let object = value.objectValue else {
            guard let text = clean(value.stringValue) else { return nil }
            return LineItem(id: index, description: text)
        }
        func text(_ keys: [String]) -> String? {
            keys.lazy.compactMap { object[$0].flatMap { clean($0.stringValue) } }.first
        }
        func number(_ keys: [String]) -> Double? {
            keys.lazy.compactMap { object[$0].flatMap { Self.number($0) } }.first
        }
        let quantity = number(Keys.itemQuantity)
        let unitPrice = number(Keys.itemUnitPrice)
        let discount = number(Keys.itemDiscount)
        let description = text(Keys.itemDescription)
        let amount = number(Keys.itemAmount) ?? lineAmount(quantity: quantity, unitPrice: unitPrice, discount: discount)
        // Skip pure placeholder rows (template defaults like `{{description}}`, qty 0).
        if description == nil, (amount ?? 0) == 0, (quantity ?? 0) == 0 { return nil }
        return LineItem(
            id: index,
            description: description ?? L("Item %lld", index + 1),
            quantity: quantity,
            unit: text(Keys.itemUnit),
            unitPrice: unitPrice,
            discount: discount,
            amount: amount
        )
    }

    private static func lineAmount(quantity: Double?, unitPrice: Double?, discount: Double?) -> Double? {
        guard let unitPrice else { return nil }
        return (quantity ?? 1) * unitPrice - (discount ?? 0)
    }

    private static func sum(_ items: [LineItem]) -> Double? {
        let amounts = items.compactMap(\.amount)
        return amounts.isEmpty ? nil : amounts.reduce(0, +)
    }

    private static func number(_ value: JSONValue) -> Double? {
        if case .string(let s) = value, isPlaceholder(s) { return nil }
        guard let d = value.doubleValue, d.isFinite else { return nil }
        return d
    }

    /// Trimmed, non-empty, non-`{{placeholder}}` text.
    static func clean(_ text: String?) -> String? {
        guard let trimmed = text?.trimmingCharacters(in: .whitespacesAndNewlines), !trimmed.isEmpty else { return nil }
        return isPlaceholder(trimmed) ? nil : trimmed
    }

    private static func isPlaceholder(_ text: String) -> Bool {
        let t = text.trimmingCharacters(in: .whitespaces)
        return t.hasPrefix("{{") && t.hasSuffix("}}")
    }

    /// Readable names for known template fields (English keys; the row localizes them).
    private static let knownLabels: [String: String] = [
        "amount_chinese": "Amount in words",
        "check_number": "Cheque no. / transfer",
        "bank_name": "Paying bank",
        "invoice_number": "Invoice no.",
        "invoice_no": "Invoice no.",
        "amount_mop": "Amount",
    ]

    /// "customer_signature_date" → "Customer Signature Date".
    static func label(for key: String) -> String {
        if let known = knownLabels[key] { return known }
        var spaced = ""
        for (i, ch) in key.enumerated() {
            if ch == "_" || ch == "-" { spaced.append(" "); continue }
            if ch.isUppercase, i > 0, spaced.last != " " { spaced.append(" ") }
            spaced.append(ch)
        }
        return spaced.split(separator: " ").map { word in
            let w = String(word)
            return w.count <= 3 && w == w.uppercased() ? w : w.prefix(1).uppercased() + w.dropFirst()
        }.joined(separator: " ")
    }
}

// MARK: - Views

/// Scrollable native summary (used when the JSX preview is unavailable, or on
/// the "Summary" segment).
struct NativeDocumentSummary: View {
    let summary: DocumentSummary
    var notice: String? = nil
    var noticeDetail: String? = nil
    /// Shows an "Edit Quotation" button pinned at the bottom (edits the whole
    /// document: client, items, prices, remarks).
    var onEdit: (() -> Void)? = nil
    /// Signature fields of the template; shown as a card at the very bottom.
    var signatures: [SignatureSlot] = []
    var busySignatureKey: String? = nil
    var onSign: ((SignatureSlot) -> Void)? = nil
    var onClearSignature: ((SignatureSlot) -> Void)? = nil
    /// The company signature (signed in the app): a Sign button beside Edit in the
    /// bottom bar; it turns into a disabled "Signed" once signed.
    var companySignature: SignatureSlot? = nil
    var isSigning = false
    var onSignCompany: (() -> Void)? = nil
    /// After our signature, the next step: the client signs it back (ACCEPTED).
    var clientSigned = false
    var isMarkingClientSigned = false
    var onClientSigned: (() -> Void)? = nil

    /// Signature dates are never listed in "Details" (the company one lives in
    /// the signature card; the customer's is filled on the paper copy).
    private var hiddenFieldKeys: Set<String> {
        Set(summary.otherFields.map(\.key).filter { $0.hasSuffix("_signature_date") })
            .union(signatures.map(\.dateKey))
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Spacing.lg) {
                if let notice {
                    SummaryNotice(text: notice, detail: noticeDetail)
                }
                if summary.isEmpty {
                    EmptyStateView(
                        systemImage: "doc.text.magnifyingglass",
                        title: "No details",
                        message: "This document doesn't include any data to summarize yet."
                    )
                    .frame(maxWidth: .infinity)
                    .padding(.top, Theme.Spacing.xl)
                } else {
                    DocumentSummaryContent(summary: summary, hiddenFieldKeys: hiddenFieldKeys)
                }
                if !signatures.isEmpty, let onSign {
                    SignatureCard(
                        slots: signatures,
                        busyKey: busySignatureKey,
                        onSign: onSign,
                        onClear: { onClearSignature?($0) }
                    )
                }
            }
            .padding(Theme.Spacing.lg)
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if onEdit != nil || onSignCompany != nil {
                // Edit on the left (2/3); Sign — the step that moves the quotation on — on the right (1/3).
                SplitRow(spacing: Theme.Spacing.md, leadingShare: 2.0 / 3.0) {
                    if let onEdit {
                        PrimaryButton(L("edit.document %@", summary.docTypeLabel.capitalized), systemImage: "square.and.pencil",
                                      style: signButton == nil ? .omni : .outline, action: onEdit)
                            .accessibilityIdentifier("summary-edit")
                    }
                    if let signButton {
                        signButton
                    }
                }
                .padding(.horizontal, Theme.Spacing.lg)
                .padding(.vertical, Theme.Spacing.sm)
                .background(Theme.Colors.background)
            }
        }
        .omniScreenBackground()
    }
}

extension NativeDocumentSummary {
    /// The step that moves the quotation on: "Sign" → 「客戶已簽回」 → a disabled
    /// "✓ 客戶已簽回" (or "✓ Signed" where the status isn't known).
    fileprivate var signButton: AnyView? {
        guard let slot = companySignature, let onSignCompany else { return nil }
        if slot.isSigned, let onClientSigned {
            return AnyView(
                PrimaryButton(L("Client signed"), systemImage: "checkmark.seal",
                              style: .omni, isLoading: isMarkingClientSigned, action: onClientSigned)
                    .accessibilityHint(L("Tap when the client has signed the quotation and returned it."))
                    .accessibilityIdentifier("summary-client-signed")
            )
        }
        if slot.isSigned, clientSigned {
            return AnyView(
                PrimaryButton(L("Client signed"), systemImage: "checkmark.seal.fill", style: .omni, action: {})
                    .disabled(true)
                    .accessibilityIdentifier("summary-client-signed")
            )
        }
        return AnyView(
            PrimaryButton(slot.isSigned ? L("Signed") : L("Sign"),
                          systemImage: slot.isSigned ? "checkmark.seal.fill" : "pencil.line",
                          style: .omni, isLoading: isSigning, action: onSignCompany)
                .disabled(slot.isSigned)
                .accessibilityHint(slot.isSigned ? L("Already signed. Remove the signature in Edit to sign again.") : "")
                .accessibilityIdentifier("summary-sign")
        )
    }
}

/// Two views side by side: the first takes `leadingShare` of the width, the second
/// the rest (a single child takes the full width).
private struct SplitRow: Layout {
    var spacing: CGFloat
    var leadingShare: CGFloat

    private func widths(_ total: CGFloat, count: Int) -> [CGFloat] {
        guard count > 1 else { return [total] }
        let usable = max(0, total - spacing)
        return [usable * leadingShare, usable * (1 - leadingShare)]
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let total = proposal.width ?? 360
        let w = widths(total, count: subviews.count)
        let height = zip(subviews, w).map { $0.sizeThatFits(ProposedViewSize(width: $1, height: nil)).height }.max() ?? 0
        return CGSize(width: total, height: height)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX
        for (view, width) in zip(subviews, widths(bounds.width, count: subviews.count)) {
            view.place(at: CGPoint(x: x, y: bounds.midY), anchor: .leading,
                       proposal: ProposedViewSize(width: width, height: bounds.height))
            x += width + spacing
        }
    }
}

/// A triangle ruler (set square) — SF Symbols has none. Drawn as an outlined right
/// triangle with a triangular cut-out, sized like a symbol at the current font.
struct SetSquareIcon: View {
    @ScaledMetric(relativeTo: .subheadline) private var size: CGFloat = 16

    var body: some View {
        ZStack {
            SetSquareShape(inset: 0)
                .stroke(style: StrokeStyle(lineWidth: size * 0.09, lineJoin: .round))
            SetSquareShape(inset: size * 0.3)
                .stroke(style: StrokeStyle(lineWidth: size * 0.07, lineJoin: .round))
        }
        .frame(width: size, height: size)
        .accessibilityHidden(true)
    }
}

private struct SetSquareShape: Shape {
    var inset: CGFloat

    func path(in rect: CGRect) -> Path {
        // Right angle at the bottom left; the inset triangle is the same shape, shrunk.
        let r = rect.insetBy(dx: rect.width * 0.06, dy: rect.height * 0.06)
        let a = CGPoint(x: r.minX + inset * 0.55, y: r.minY + inset * 1.35)   // top
        let b = CGPoint(x: r.minX + inset * 0.55, y: r.maxY - inset * 0.55)   // right angle
        let c = CGPoint(x: r.maxX - inset * 1.35, y: r.maxY - inset * 0.55)   // right
        var p = Path()
        guard a.y < b.y, c.x > b.x else { return p }
        p.move(to: a); p.addLine(to: b); p.addLine(to: c); p.closeSubpath()
        return p
    }
}

private struct SummaryNotice: View {
    let text: String
    let detail: String?
    @State private var showDetail = false

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.xs) {
            Label(L(text), systemImage: "info.circle")
                .font(.footnote)
                .foregroundStyle(Theme.Colors.textSecondary)
            if let detail, !detail.isEmpty {
                DisclosureGroup("Details", isExpanded: $showDetail) {
                    Text(detail)
                        .font(.caption2.monospaced())
                        .foregroundStyle(Theme.Colors.textTertiary)
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .lineLimit(12)
                }
                .font(.caption)
                .tint(Theme.Colors.textSecondary)
            }
        }
        .padding(Theme.Spacing.md)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.Colors.surfaceMuted, in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
    }
}

/// Non-scrolling body of the summary. Also rendered offscreen by `PDFExporter`
/// to produce a PDF when there is no JSX template.
struct DocumentSummaryContent: View {
    let summary: DocumentSummary
    var hiddenFieldKeys: Set<String> = []

    private var detailFields: [DocumentSummary.Field] {
        summary.otherFields.filter { !hiddenFieldKeys.contains($0.key) }
    }

    private var currency: String { summary.currency ?? "MOP" }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.lg) {
            header
            if summary.hasClientBlock { clientBlock }
            if !summary.items.isEmpty { itemsTable }
            if summary.total != nil { totals }
            if let remarks = summary.remarks {
                section("Remarks") {
                    Text(remarks)
                        .font(.subheadline)
                        .foregroundStyle(Theme.Colors.textPrimary)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            if !detailFields.isEmpty {
                section("Details") {
                    VStack(spacing: Theme.Spacing.sm) {
                        ForEach(detailFields) { field in
                            keyValueRow(field.label, field.value)
                        }
                    }
                }
            }
        }
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.xs) {
            HStack(alignment: .center) {
                Text(summary.docTypeLabel.uppercased())
                    .font(.caption.weight(.semibold))
                    .tracking(1)
                    .foregroundStyle(Theme.Colors.primary)
                Spacer(minLength: Theme.Spacing.sm)
            }
            Text(summary.number ?? L("Untitled"))
                .font(.title2.weight(.bold))
                .foregroundStyle(Theme.Colors.textPrimary)
                .textSelection(.enabled)
            HStack(spacing: Theme.Spacing.md) {
                if let date = summary.date {
                    Label(Self.displayDate(date), systemImage: "calendar")
                }
                if let revision = summary.revision {
                    Label("Rev \(Self.revisionText(revision))", systemImage: "arrow.triangle.2.circlepath")
                }
            }
            .font(.footnote)
            .foregroundStyle(Theme.Colors.textSecondary)
        }
        .cardStyle()
    }

    /// Revisions are two digits by design: 0 → "00", 3 → "03" (non-numeric kept as is).
    static func revisionText(_ revision: Any) -> String {
        let raw = "\(revision)".trimmingCharacters(in: .whitespaces)
        guard let n = Int(raw) else { return raw }
        return String(format: "%02d", n)
    }

    private var clientBlock: some View {
        section("Client") {
            VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
                if let name = summary.clientName {
                    Label {
                        Text(name).font(.headline).foregroundStyle(Theme.Colors.textPrimary)
                    } icon: {
                        Image(systemName: "building.2")
                    }
                }
                if let address = summary.clientAddress {
                    Label(address, systemImage: "mappin.and.ellipse")
                }
                if let phone = summary.clientPhone {
                    Label(phone, systemImage: "phone")
                }
                if let project = summary.projectName {
                    Label {
                        Text(project)
                    } icon: {
                        SetSquareIcon()
                    }
                }
            }
            .font(.subheadline)
            .foregroundStyle(Theme.Colors.textSecondary)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private var itemsTable: some View {
        section(L("Items (%lld)", summary.items.count)) {
            VStack(spacing: 0) {
                HStack {
                    Text("Description").frame(maxWidth: .infinity, alignment: .leading)
                    Text("Amount").frame(alignment: .trailing)
                }
                .font(.footnote.weight(.semibold))
                .foregroundStyle(Theme.Colors.textTertiary)
                .padding(.bottom, Theme.Spacing.sm)

                ForEach(summary.items) { item in
                    Divider().overlay(Theme.Colors.border)
                    HStack(alignment: .firstTextBaseline, spacing: Theme.Spacing.md) {
                        VStack(alignment: .leading, spacing: Theme.Spacing.xxs) {
                            Text(item.description)
                                .font(.body)
                                .foregroundStyle(Theme.Colors.textPrimary)
                                .fixedSize(horizontal: false, vertical: true)
                            if let detail = itemDetail(item) {
                                Text(detail)
                                    .font(.footnote)
                                    .foregroundStyle(Theme.Colors.textSecondary)
                            }
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                        Text(Formatters.currency(item.amount, code: currency))
                            .font(.body.weight(.medium).monospacedDigit())
                            .foregroundStyle(Theme.Colors.textPrimary)
                    }
                    .padding(.vertical, Theme.Spacing.md - 2)
                }
            }
        }
    }

    private var totals: some View {
        HStack {
            Text("Total")
                .font(.headline)
                .foregroundStyle(Theme.Colors.textPrimary)
            Spacer()
            Text(Formatters.currency(summary.total, code: currency))
                .font(.title3.weight(.bold).monospacedDigit())
                .foregroundStyle(Theme.Colors.primary)
        }
        .cardStyle()
    }

    private func itemDetail(_ item: DocumentSummary.LineItem) -> String? {
        var parts: [String] = []
        if let qty = item.quantity {
            parts.append([Formatters.number(qty), item.unit].compactMap { $0 }.joined(separator: " "))
        } else if let unit = item.unit {
            parts.append(unit)
        }
        if let price = item.unitPrice {
            parts.append("× \(Formatters.currency(price, code: currency))")
        }
        if let discount = item.discount, discount != 0 {
            parts.append(L("− %@ discount", Formatters.number(discount)))
        }
        return parts.isEmpty ? nil : parts.joined(separator: "  ")
    }

    private func keyValueRow(_ key: String, _ value: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: Theme.Spacing.md) {
            Text(L(key))
                .font(.footnote)
                .foregroundStyle(Theme.Colors.textSecondary)
                .frame(maxWidth: 140, alignment: .leading)
            Text(value)
                .font(.subheadline)
                .foregroundStyle(Theme.Colors.textPrimary)
                .frame(maxWidth: .infinity, alignment: .leading)
                .fixedSize(horizontal: false, vertical: true)
                .textSelection(.enabled)
        }
    }

    private func section<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            Text(L(title))
                .font(.caption.weight(.semibold))
                .foregroundStyle(Theme.Colors.textSecondary)
                .textCase(.uppercase)
            content()
        }
        .cardStyle()
    }

    /// Formats ISO-ish dates; leaves free text (e.g. "2026年10月") untouched.
    private static func displayDate(_ raw: String) -> String {
        Formatters.parseDate(raw) != nil ? Formatters.date(raw) : raw
    }
}
