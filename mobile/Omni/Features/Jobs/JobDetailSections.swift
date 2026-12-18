import SwiftUI

// Job detail building blocks. OWNER: Wave 2 Agent A.

// MARK: - Header

struct JobHeaderCard: View {
    let detail: JobDetail
    let stage: JobStage
    /// Tapping the client name jumps to the contact card (nil = not tappable).
    var onClientTap: (() -> Void)? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            VStack(alignment: .leading, spacing: Theme.Spacing.xs) {
                // The tag carries the job's progress (Pending → Quoted → Invoiced →
                // Paid → Received); the job number is already the navigation title.
                StatusBadge(text: tag.label, tone: tag.tone, systemImage: tag.icon, size: .small)
                    .padding(.bottom, Theme.Spacing.sm)   // clear gap before the job name
                Text(detail.displayTitle)
                    .font(.title2.weight(.bold))
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
                metaLine
            }
            if let created = detail.createdDate {
                Divider()
                HStack(spacing: Theme.Spacing.sm) {
                    Image(systemName: "clock")
                        .foregroundStyle(Theme.Colors.textTertiary)
                    Text("Created")
                        .foregroundStyle(Theme.Colors.textSecondary)
                    Spacer(minLength: Theme.Spacing.sm)
                    Text(Formatters.date(created))
                        .foregroundStyle(Theme.Colors.textPrimary)
                }
                .font(.footnote.weight(.medium))
                .accessibilityElement(children: .combine)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .cardStyle()
    }

    /// 🏢 Client under the name (tappable → contact card).
    @ViewBuilder
    private var metaLine: some View {
        if let client = detail.company?.name?.nonEmpty {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Image(systemName: "building.2")
                if let onClientTap {
                    Button(action: onClientTap) { Text(client) }
                        .buttonStyle(.plain)
                        .accessibilityHint("Shows contact details")
                } else {
                    Text(client)
                }
            }
            .font(.subheadline)
            .foregroundStyle(Theme.Colors.textSecondary)
        }
    }

    /// Job status tag. A quotation counts as "Quoted" once it's been sent to the
    /// client (ISSUED / ACCEPTED); a draft keeps the job Pending.
    private var tag: (label: String, tone: StatusTone, icon: String) {
        switch detail.status {
        case .cancelled: return (L("Cancelled"), .neutral, "xmark.circle")
        case .completed: return (L("Completed"), .success, "checkmark.seal")
        default: break
        }
        let sent = detail.quotations.contains { $0.status == .issued || $0.status == .accepted }
        switch stage {
        case .received: return (L("Received"), .success, "checkmark.seal")
        case .paid: return (L("Paid"), .success, "checkmark.circle")
        case .invoiced: return (L("Invoiced"), .info, "doc.plaintext")
        case .quoted where sent: return (L("Quoted"), .info, "paperplane")
        default: return (L("Pending"), .warning, "clock.arrow.circlepath")
        }
    }
}

// MARK: - Totals

struct JobTotalsGrid: View {
    let currency: String
    let quoted: Double
    let invoiced: Double
    let paid: Double
    let outstanding: Double

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            Text("OUTSTANDING")
                .font(.caption.weight(.semibold))
                .tracking(0.6)
                .foregroundStyle(Theme.Colors.textSecondary)

            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(currency)
                    .font(.headline)
                    .foregroundStyle(Theme.Colors.textSecondary)
                Text(Self.amount(outstanding, decimals: 2))
                    .font(.system(size: 32, weight: .bold).monospacedDigit())
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
            }

            // Caption on the left, collected % on the right, bar underneath.
            HStack(alignment: .firstTextBaseline) {
                Text(caption)
                    .font(.footnote)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .lineLimit(2)
                Spacer(minLength: Theme.Spacing.sm)
                if let percent {
                    Text("\(percent)%")
                        .font(.footnote.weight(.semibold).monospacedDigit())
                        .foregroundStyle(Self.receivedColor)
                }
            }

            bar

            Divider()

            HStack(alignment: .top, spacing: 0) {
                column("Received", paid, Self.receivedColor)
                Divider()
                column("Invoiced", invoiced, Self.invoicedColor)
                // No "Quoted" column: the caption above already reads "… / 報價 50,000".
            }
            .fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .cardStyle()
        .accessibilityElement(children: .combine)
    }

    /// Money in: green. Invoiced but not received: lighter green (billed, on its way —
    /// not a negative). Quoted, not invoiced yet: light grey track.
    static let receivedColor = Theme.Status.green
    static let invoicedColor = Tokens.dataProgressInvoiced
    static let quotedColor = Tokens.dataProgressQuoted

    /// Received | invoiced-not-received | quoted-not-invoiced, as shares of the quote.
    private var bar: some View {
        let base = max(quoted, invoiced, paid)
        let received = min(paid, base)
        let billed = max(min(invoiced, base) - received, 0)
        let rest = max(base - received - billed, 0)
        return GeometryReader { geo in
            HStack(spacing: 2) {
                if base <= 0 {
                    Capsule().fill(Self.quotedColor)
                } else {
                    let w = geo.size.width - 4
                    segment(Self.receivedColor, received / base * w)
                    segment(Self.invoicedColor, billed / base * w)
                    segment(Self.quotedColor, rest / base * w)
                }
            }
        }
        .frame(height: 8)
        .clipShape(Capsule())
    }

    @ViewBuilder
    private func segment(_ color: Color, _ width: CGFloat) -> some View {
        if width > 0.5 { Rectangle().fill(color).frame(width: width) }
    }

    private var caption: String {
        guard quoted > 0 else { return L("No quotation yet") }
        return L("%@ %@ of %@ quoted collected", currency, Self.amount(paid, decimals: 0), Self.amount(quoted, decimals: 0))
    }

    /// Share of the quote collected; nil before there is a quotation.
    private var percent: Int? {
        quoted > 0 ? Int((paid / quoted * 100).rounded()) : nil
    }

    private func column(_ title: String, _ value: Double, _ color: Color) -> some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.xs) {
            HStack(spacing: 6) {
                RoundedRectangle(cornerRadius: 2).fill(color).frame(width: 9, height: 9)
                Text(L(title))
                    .font(.footnote)
                    .foregroundStyle(Theme.Colors.textSecondary)
            }
            Text(Self.amount(value, decimals: 0))
                .font(.headline.monospacedDigit())
                .foregroundStyle(Theme.Colors.textPrimary)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.leading, title == "Received" ? 0 : Theme.Spacing.md)
    }

    static func amount(_ value: Double, decimals: Int) -> String {
        value.formatted(.number.precision(.fractionLength(decimals)))
    }
}

// MARK: - Activity

/// A job's quotation / invoice history, newest first: created, items added or
/// changed, sent, signed, deleted … with the document total after each change.
struct JobHistoryList: View {
    let events: [JobHistoryEvent]
    let fallbackCurrency: String
    /// Opens a quotation that still exists (nil → rows aren't tappable).
    var onOpenQuotation: ((String) -> Void)? = nil
    var openableQuoNos: Set<String> = []
    /// Opens an invoice that still exists (nil → invoice rows aren't tappable).
    var onOpenInvoice: ((String) -> Void)? = nil
    var openableInvNos: Set<String> = []
    /// Opens a receipt that still exists (nil → receipt rows aren't tappable).
    var onOpenReceipt: ((String) -> Void)? = nil
    var openableRecNos: Set<String> = []

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(events.enumerated()), id: \.element.id) { index, event in
                if index > 0 { Divider().padding(.leading, 32 + Theme.Spacing.md) }   // under the text, past the icon
                if let onOpenQuotation, event.isQuotation, openableQuoNos.contains(event.docNo) {
                    Button { onOpenQuotation(event.docNo) } label: { row(event) }
                        .buttonStyle(.plain)
                        .accessibilityHint("Opens the quotation")
                } else if let onOpenInvoice, event.isInvoice, openableInvNos.contains(event.docNo) {
                    Button { onOpenInvoice(event.docNo) } label: { row(event) }
                        .buttonStyle(.plain)
                        .accessibilityHint("Opens the invoice")
                        .accessibilityIdentifier("invoice-history-row")
                } else if let onOpenReceipt, event.isReceipt, openableRecNos.contains(event.docNo) {
                    Button { onOpenReceipt(event.docNo) } label: { row(event) }
                        .buttonStyle(.plain)
                        .accessibilityHint("Opens the receipt")
                        .accessibilityIdentifier("receipt-history-row")
                } else {
                    row(event)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, Theme.Spacing.lg)
        .padding(.vertical, Theme.Spacing.xs)
        .cardStyle(padding: 0)
    }

    /// Same icon as the job sheet's Quotations / Invoices / Receipts rows.
    static func icon(_ e: JobHistoryEvent) -> String {
        if e.isPayable { return "arrow.up.right.square" }   // money out to a vendor
        let segment: JobDetailViewModel.Segment = e.isReceipt ? .receipts : e.isInvoice ? .invoices : .quotations
        return segment.systemImage
    }

    private func row(_ event: JobHistoryEvent) -> some View {
        HStack(alignment: .top, spacing: Theme.Spacing.md) {
            Image(systemName: Self.icon(event))
                .font(.body.weight(.semibold))
                .foregroundStyle(Theme.Colors.primary)
                .frame(width: 32, height: 32)
                .background(Theme.Colors.primarySoft, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                Text(Self.title(event))
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textPrimary)
                Text([event.docNo, event.date.map(Self.when)].compactMap { $0 }.joined(separator: " · "))
                    .font(.footnote)
                    .foregroundStyle(Theme.Colors.textSecondary)
                if let detail = Self.detail(event) {
                    Text(detail)
                        .font(.footnote)
                        .foregroundStyle(Theme.Colors.textTertiary)
                        .lineLimit(2)
                }
            }
            Spacer(minLength: Theme.Spacing.sm)
            if event.kind != "deleted", let total = event.total {
                Text("\(JobTotalsGrid.amount(total, decimals: 0)) \(event.currency?.nonEmpty ?? fallbackCurrency)")
                    .font(.subheadline.weight(.semibold).monospacedDigit())
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(1)
            }
        }
        .padding(.vertical, Theme.Spacing.md)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }

    /// "Dec 9, 1:08 PM" (year only when it isn't this year).
    static func when(_ date: Date) -> String {
        let thisYear = Calendar.current.isDate(date, equalTo: Date(), toGranularity: .year)
        let day: Date.FormatStyle = thisYear ? .dateTime.month(.abbreviated).day()
                                             : .dateTime.month(.abbreviated).day().year()
        let locale = AppLanguage.current.locale
        let time = date.formatted(Date.FormatStyle(date: .omitted, time: .shortened).locale(locale))
        return "\(date.formatted(day.locale(locale))), \(time)"
    }

    static func title(_ e: JobHistoryEvent) -> String {
        let quotation = e.isQuotation
        if e.isPayable {
            return e.kind == "paid" ? L("Paid to vendor") : L("Vendor bill recorded")
        }
        if e.isReceipt {
            switch e.kind {
            case "created": return L("Payment received")
            case "signed": return L("Signed")
            case "deleted": return L("Receipt deleted")
            case "status": return (e.detail ?? "").uppercased() == "ISSUED" ? L("Receipt sent") : L("Back to draft")
            default: return L("Updated")
            }
        }
        switch e.kind {
        case "created": return L(quotation ? "Quotation created" : "Invoice created")
        case "items_added": return e.count == 1 ? L("Item added") : L("%lld items added", e.count)
        case "item_changed": return e.count == 1 ? L("Item updated") : L("%lld items updated", e.count)
        case "client_changed": return L("Client details updated")
        case "edited": return L("Edited in the app")
        case "signed": return L("Signed")
        case "unsigned": return L("Signature removed")
        case "deleted": return L(quotation ? "Quotation deleted" : "Invoice deleted")
        case "status":
            switch (e.detail ?? "").uppercased() {
            case "ISSUED": return L("Marked as sent")
            case "ACCEPTED": return L("Accepted")
            case "REJECTED": return L("Rejected")
            case "EXPIRED": return L("Expired")
            case "CREATED": return L("Back to draft")
            default: return L("Status changed")
            }
        default: return L("Updated")
        }
    }

    /// Item names for item rows; counts for "created".
    static func detail(_ e: JobHistoryEvent) -> String? {
        if e.isReceipt { return nil }   // a payment has no items; amount and receipt no. are on the row
        if e.isPayable { return e.detail?.nonEmpty }   // the vendor's name
        switch e.kind {
        case "created": return e.count > 0 ? L(e.count == 1 ? "%lld item" : "%lld items", e.count) : nil
        case "items_added", "item_changed": return e.detail?.nonEmpty
        default: return nil
        }
    }
}

// MARK: - Company / info

/// How to reach the client. The client's name is in the header, so it isn't
/// repeated; the card is hidden when there are no contact details.
struct JobCompanyCard: View {
    let company: JobCompany?

    static func hasContact(_ c: JobCompany?) -> Bool {
        guard let c else { return false }
        return [c.contactName, c.phone, c.email, c.address].contains { $0?.nonEmpty != nil }
    }

    var body: some View {
        if let company, Self.hasContact(company) {
            VStack(alignment: .leading, spacing: Theme.Spacing.sm + 2) {
                Text("Contact")
                    .font(Theme.Fonts.sectionTitle)
                    .foregroundStyle(Theme.Colors.textPrimary)
                VStack(alignment: .leading, spacing: Theme.Spacing.sm + 2) {
                    InfoRow(icon: "person", label: "Contact person", value: company.contactName)
                    InfoRow(icon: "phone", label: "Phone", value: company.phone, link: company.phone.flatMap(Self.telURL))
                    InfoRow(icon: "envelope", label: "Email", value: company.email,
                            link: company.email?.nonEmpty.flatMap { URL(string: "mailto:\($0)") })
                    InfoRow(icon: "mappin.and.ellipse", label: "Address", value: company.address)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .cardStyle(padding: Theme.Spacing.md + 2)
        }
    }

    private static func telURL(_ phone: String) -> URL? {
        let digits = phone.filter { $0.isNumber || $0 == "+" }
        return digits.isEmpty ? nil : URL(string: "tel:\(digits)")
    }
}

struct JobInfoCard: View {
    let detail: JobDetail

    static func hasContent(_ d: JobDetail) -> Bool {
        Formatters.parseDate(d.startDate) != nil || d.notes?.nonEmpty != nil
    }

    var body: some View {
        // "Created" is the header card's footer; this card only shows when there's more.
        let start = Formatters.parseDate(detail.startDate)
        let notes = detail.notes?.nonEmpty
        if start != nil || notes != nil {
            VStack(alignment: .leading, spacing: Theme.Spacing.sm + 2) {
                Text("Details")
                    .font(Theme.Fonts.sectionTitle)
                    .foregroundStyle(Theme.Colors.textPrimary)
                InfoRow(icon: "calendar", label: "Start date", value: start.map(Formatters.date))
                InfoRow(icon: "note.text", label: "Notes", value: notes)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .cardStyle(padding: Theme.Spacing.md + 2)
        }
    }
}

/// Icon + caption label + value; hidden when value is blank.
struct InfoRow: View {
    let icon: String
    let label: String
    let value: String?
    var link: URL? = nil

    var body: some View {
        if let value = value?.nonEmpty {
            HStack(alignment: .firstTextBaseline, spacing: Theme.Spacing.md) {
                Image(systemName: icon)
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textTertiary)
                    .frame(width: 20)
                VStack(alignment: .leading, spacing: Theme.Spacing.xxs) {
                    Text(L(label))
                        .font(.caption)
                        .foregroundStyle(Theme.Colors.textSecondary)
                    if let link {
                        Link(value, destination: link)
                            .font(.subheadline)
                            .tint(Theme.Colors.primary)
                    } else {
                        Text(value)
                            .font(.subheadline)
                            .foregroundStyle(Theme.Colors.textPrimary)
                            .textSelection(.enabled)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                Spacer(minLength: 0)
            }
            .accessibilityElement(children: .combine)
        }
    }
}


// MARK: - Profit (vendor side)

/// 理論毛利潤 (invoiced − vendor bills) and 已實現毛利潤 (received − paid to vendors).
/// Sits under the money card on the job's Overview; the vendor bills follow as their own cards
/// (VendorBillCards.swift).
struct JobProfitCard: View {
    let currency: String
    let ledger: JobLedger
    let payables: [JobPayable]

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            Text("GROSS PROFIT")
                .font(.caption.weight(.semibold))
                .tracking(0.6)
                .foregroundStyle(Theme.Colors.textSecondary)

            HStack(alignment: .top, spacing: 0) {
                profit("Theoretical", ledger.grossProfit, base: ledger.receivable,
                       note: L("Invoiced − vendor costs"))
                Divider()
                profit("Realised", ledger.realizedProfit, base: ledger.received,
                       note: L("Received − paid to vendors"))
                    .padding(.leading, Theme.Spacing.md)
            }
            .fixedSize(horizontal: false, vertical: true)

            // Vendor costs but no invoice yet: the negative figure is "client not billed yet",
            // not a loss — profit only counts once the client is invoiced.
            if ledger.receivable <= 0.005 && ledger.payable > 0.005 {
                Label("Not invoiced yet — profit counts once you invoice the client.", systemImage: "info.circle")
                    .font(.footnote)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .fixedSize(horizontal: false, vertical: true)
            }

            if payables.isEmpty {
                Text("No vendor bills. Tell Omni when a vendor bills you for this job.")
                    .font(.footnote)
                    .foregroundStyle(Theme.Colors.textSecondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .cardStyle()
    }

    private func profit(_ title: String, _ value: Double, base: Double, note: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(L(title))
                .font(.footnote)
                .foregroundStyle(Theme.Colors.textSecondary)
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                Text(JobTotalsGrid.amount(value, decimals: 0))
                    .font(.title3.weight(.bold).monospacedDigit())
                    .foregroundStyle(value < 0 ? Theme.Status.red : Theme.Colors.textPrimary)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
                if base > 0 {
                    Text("\(Int((value / base * 100).rounded()))%")
                        .font(.caption.weight(.semibold).monospacedDigit())
                        .foregroundStyle(Theme.Colors.textSecondary)
                }
            }
            Text(note)
                .font(.caption2)
                .foregroundStyle(Theme.Colors.textTertiary)
                .lineLimit(1)
                .minimumScaleFactor(0.8)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }

}
