import SwiftUI

// MARK: - Vendor bills on a job page
//
// One bill: a card whose single status line changes with its state (paid / part-paid / overdue / not
// due). Two or more bills: a job summary first (尚欠, one bar, a row per bill); a row's › opens that
// bill's card. 記錄付款 opens Omni with 「已付 <vendor> <balance> 」 in the input box.

/// What a bill's card leads with.
enum VendorBillState {
    case paid, partial, overdue(days: Int), notDue

    init(_ bill: JobPayable, today: Date = Date()) {
        if bill.isPaid { self = .paid; return }
        if let due = Formatters.parseDate(bill.dueDate) {
            let cal = Calendar.current
            let days = cal.dateComponents([.day], from: cal.startOfDay(for: due), to: cal.startOfDay(for: today)).day ?? 0
            if days > 0 { self = .overdue(days: days); return }
        }
        self = bill.paid > 0.005 ? .partial : .notDue
    }

    var pill: String {
        switch self {
        case .paid: return L("Paid in full")
        case .partial: return L("Part paid")
        case .overdue(let days): return L("%lld days overdue", days)
        case .notDue: return L("Not due")
        }
    }

    var tint: Color {
        switch self {
        case .paid: return Theme.Status.green
        case .partial: return Theme.Status.amber
        case .overdue: return Theme.Status.red
        case .notDue: return Theme.Colors.textSecondary
        }
    }
}

enum VendorBillFormat {
    /// 12月3日 / 3 Dec — the year only when it isn't this year.
    static func shortDate(_ iso: String?) -> String? {
        guard let date = Formatters.parseDate(iso) else { return nil }
        let locale = AppLanguage.current.locale
        let sameYear = Calendar.current.component(.year, from: date) == Calendar.current.component(.year, from: Date())
        return sameYear ? date.formatted(.dateTime.month().day().locale(locale))
                        : date.formatted(.dateTime.year().month().day().locale(locale))
    }

    static func amount(_ value: Double) -> String { JobTotalsGrid.amount(value, decimals: 0) }

    static func method(_ raw: String?) -> String? {
        switch raw {
        case "cheque": return L("cheque")
        case "transfer": return L("bank transfer")
        case "interbank": return L("interbank transfer")
        case "cash": return L("cash")
        default: return nil
        }
    }

    /// 「天眼航拍 · 濠庭都會」 — the job's place (the part of its title before "-").
    static func place(_ jobTitle: String?) -> String? {
        guard let t = jobTitle?.nonEmpty else { return nil }
        return t.split(separator: "-", maxSplits: 1).first.map(String.init) ?? t
    }
}

/// One vendor bill.
struct VendorBillCard: View {
    let bill: JobPayable
    let currency: String
    let jobTitle: String?
    let recordPayment: (JobPayable) -> Void
    var framed = true
    @State private var showDetails = false

    private var state: VendorBillState { VendorBillState(bill) }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            header
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(currency).font(.subheadline.weight(.semibold)).foregroundStyle(Theme.Colors.textSecondary)
                Text(VendorBillFormat.amount(bill.amount))
                    .font(.system(size: 30, weight: .bold, design: .rounded).monospacedDigit())
                    .foregroundStyle(Theme.Colors.textPrimary)
            }
            statusLine
            if let meta = metaLine {
                Text(meta).font(.caption).foregroundStyle(Theme.Colors.textSecondary)
            }
            if showDetails { details }
            Divider()
            actions
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .modifier(OptionalCard(on: framed))
        .animation(.snappy, value: showDetails)
    }

    private var header: some View {
        HStack(alignment: .top, spacing: Theme.Spacing.sm) {
            VStack(alignment: .leading, spacing: 3) {
                Text(bill.vendorName ?? bill.payNo)
                    .font(.headline)
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(2)
                let sub = [bill.description?.nonEmpty, VendorBillFormat.place(jobTitle)].compactMap { $0 }
                if !sub.isEmpty {
                    Text(sub.joined(separator: " · "))
                        .font(.caption)
                        .foregroundStyle(Theme.Colors.textSecondary)
                        .lineLimit(2)
                }
            }
            Spacer(minLength: Theme.Spacing.sm)
            Text(state.pill)
                .font(.caption.weight(.semibold))
                .foregroundStyle(state.tint)
                .padding(.horizontal, 8)
                .padding(.vertical, 3)
                .background(state.tint.opacity(0.14), in: Capsule())
                .fixedSize()
        }
    }

    /// The one line that matters for this state.
    @ViewBuilder private var statusLine: some View {
        switch state {
        case .paid:
            Label {
                Text(paidLine)
            } icon: {
                Image(systemName: "checkmark").foregroundStyle(Theme.Status.green)
            }
            .font(.subheadline)
            .foregroundStyle(Theme.Colors.textPrimary)
        case .partial, .overdue where bill.paid > 0.005:
            VStack(alignment: .leading, spacing: 6) {
                ProgressBar(fraction: bill.amount > 0 ? bill.paid / bill.amount : 0)
                HStack {
                    Text(L("Paid %@", VendorBillFormat.amount(bill.paid)))
                        .foregroundStyle(Theme.Colors.textPrimary)
                    Spacer()
                    Text(L("Owed %@", VendorBillFormat.amount(bill.balance)))
                        .fontWeight(.semibold)
                        .foregroundStyle(Theme.Status.amber)
                }
                .font(.subheadline.monospacedDigit())
            }
        case .overdue, .notDue:
            Label {
                Text(dueLine + " · " + L("No payment recorded"))
            } icon: {
                Image(systemName: "clock").foregroundStyle(state.tint)
            }
            .font(.subheadline)
            .foregroundStyle(Theme.Colors.textPrimary)
        }
    }

    private var lastPayment: VendorPayment? { bill.payments.max { ($0.date ?? "") < ($1.date ?? "") } }

    private var paidLine: String {
        let when = VendorBillFormat.shortDate(lastPayment?.date)
        let how = VendorBillFormat.method(lastPayment?.method)
        switch (when, how) {
        case let (w?, h?): return L("paid.on.by %@ %@", w, h)
        case let (w?, nil): return L("paid.on %@", w)
        default: return L("Paid in full")
        }
    }

    private var dueLine: String {
        VendorBillFormat.shortDate(bill.dueDate).map { L("due.on %@", $0) } ?? L("No deadline")
    }

    /// Paid: when it was billed. Part-paid: due date + billed. Unpaid: billed (the due date is in the line).
    private var metaLine: String? {
        let billed = VendorBillFormat.shortDate(bill.date).map { L("billed.on %@", $0) }
        switch state {
        case .partial: return [VendorBillFormat.shortDate(bill.dueDate).map { L("due.on %@", $0) }, billed]
                .compactMap { $0 }.joined(separator: " · ").nonEmpty
        case .overdue where bill.paid > 0.005:
            return [dueLine, billed].compactMap { $0 }.joined(separator: " · ")
        default: return billed
        }
    }

    private var actions: some View {
        HStack(spacing: Theme.Spacing.sm) {
            if !bill.isPaid {
                Button { Haptics.tap(); recordPayment(bill) } label: {
                    Text("Record vendor payment").frame(maxWidth: .infinity)
                }
                .buttonStyle(VendorButtonStyle(primary: true))
            }
            Button { Haptics.tap(); showDetails.toggle() } label: {
                Text(showDetails ? L("Hide bill") : L("View bill"))
                    .frame(maxWidth: bill.isPaid ? .infinity : nil)
            }
            .buttonStyle(VendorButtonStyle(primary: false))
        }
    }

    /// The bill record: number, dates and each payment made on it.
    private var details: some View {
        VStack(alignment: .leading, spacing: 8) {
            detailRow(L("Bill no."), bill.payNo)
            if let billed = VendorBillFormat.shortDate(bill.date) { detailRow(L("Billed"), billed) }
            if let due = VendorBillFormat.shortDate(bill.dueDate) { detailRow(L("Deadline"), due) }
            ForEach(Array(bill.payments.enumerated()), id: \.offset) { _, p in
                let how = [VendorBillFormat.method(p.method), p.checkNumber.map { "#\($0)" }].compactMap { $0 }
                detailRow(L("Paid %@", VendorBillFormat.shortDate(p.date) ?? ""),
                          "\(currency) \(VendorBillFormat.amount(p.amount))" + (how.isEmpty ? "" : " · " + how.joined(separator: " ")))
            }
        }
        .font(.caption)
        .padding(Theme.Spacing.md)
        .background(Theme.Colors.surfaceMuted, in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
        .transition(.opacity)
    }

    private func detailRow(_ label: String, _ value: String) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(label).foregroundStyle(Theme.Colors.textSecondary)
            Spacer()
            Text(value).foregroundStyle(Theme.Colors.textPrimary).monospacedDigit().multilineTextAlignment(.trailing)
        }
    }
}

/// Two or more vendor bills: what is still owed on the job, then one row per bill (› opens its card).
struct VendorBillsSummaryCard: View {
    let bills: [JobPayable]
    let currency: String
    let jobTitle: String?
    let recordPayment: (JobPayable) -> Void
    @State private var opened: JobPayable?

    private var total: Double { bills.reduce(0) { $0 + $1.amount } }
    private var paid: Double { bills.reduce(0) { $0 + $1.paid } }
    private var owed: Double { bills.reduce(0) { $0 + $1.balance } }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            VStack(alignment: .leading, spacing: 3) {
                Text(VendorBillFormat.place(jobTitle) ?? L("Vendor bills"))
                    .font(.headline)
                    .foregroundStyle(Theme.Colors.textPrimary)
                Text(L("Vendor costs · %lld bills", bills.count))
                    .font(.caption)
                    .foregroundStyle(Theme.Colors.textSecondary)
            }
            VStack(alignment: .leading, spacing: 2) {
                Text(owed > 0.005 ? L("Owed") : L("All paid"))
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(owed > 0.005 ? Theme.Status.amber : Theme.Status.green)
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    Text(currency).font(.subheadline.weight(.semibold)).foregroundStyle(Theme.Colors.textSecondary)
                    Text(VendorBillFormat.amount(owed > 0.005 ? owed : total))
                        .font(.system(size: 30, weight: .bold, design: .rounded).monospacedDigit())
                        .foregroundStyle(Theme.Colors.textPrimary)
                }
            }
            VStack(alignment: .leading, spacing: 6) {
                ProgressBar(fraction: total > 0 ? paid / total : 0)
                HStack {
                    Text(L("Paid %@", VendorBillFormat.amount(paid)))
                    Spacer()
                    Text(L("Total %@", VendorBillFormat.amount(total)))
                }
                .font(.subheadline.monospacedDigit())
                .foregroundStyle(Theme.Colors.textPrimary)
            }
            VStack(spacing: 0) {
                ForEach(bills) { bill in
                    Divider()
                    Button { Haptics.tap(); opened = bill } label: { row(bill) }
                        .buttonStyle(.plain)
                        .accessibilityHint(L("Opens details"))
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .cardStyle()
        .sheet(item: $opened) { bill in
            ScrollView {
                VendorBillCard(bill: bill, currency: currency, jobTitle: jobTitle, recordPayment: { b in
                    opened = nil
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { recordPayment(b) }
                }, framed: false)
                .padding(Theme.Spacing.lg)
                .padding(.top, Theme.Spacing.md)
            }
            .background(Theme.Colors.card)
            .presentationDetents([.medium, .large])
            .presentationDragIndicator(.visible)
        }
    }

    private func row(_ bill: JobPayable) -> some View {
        let state = VendorBillState(bill)
        return HStack(spacing: Theme.Spacing.sm) {
            VStack(alignment: .leading, spacing: 3) {
                Text(bill.vendorName ?? bill.payNo)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(1)
                if let what = bill.description?.nonEmpty {
                    Text(what).font(.caption).foregroundStyle(Theme.Colors.textSecondary).lineLimit(1)
                }
            }
            Spacer(minLength: Theme.Spacing.sm)
            VStack(alignment: .trailing, spacing: 3) {
                Text(VendorBillFormat.amount(bill.amount))
                    .font(.subheadline.weight(.semibold).monospacedDigit())
                    .foregroundStyle(Theme.Colors.textPrimary)
                Text(state.pill).font(.caption.weight(.semibold)).foregroundStyle(state.tint)
            }
            Image(systemName: "chevron.right")
                .font(.caption.weight(.semibold))
                .foregroundStyle(Theme.Colors.textTertiary)
        }
        .padding(.vertical, 12)
        .contentShape(Rectangle())
    }
}

/// The job page's vendor section: one bill → its card; two or more → the summary.
struct VendorBillsSection: View {
    let bills: [JobPayable]
    let currency: String
    let jobTitle: String?
    let recordPayment: (JobPayable) -> Void

    var body: some View {
        if bills.count == 1, let bill = bills.first {
            VendorBillCard(bill: bill, currency: currency, jobTitle: jobTitle, recordPayment: recordPayment)
        } else if bills.count > 1 {
            VendorBillsSummaryCard(bills: bills, currency: currency, jobTitle: jobTitle, recordPayment: recordPayment)
        }
    }
}

private struct ProgressBar: View {
    let fraction: Double

    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.Colors.surfaceMuted)
                Capsule().fill(Theme.Status.green)
                    .frame(width: max(fraction > 0 ? 6 : 0, geo.size.width * min(1, max(0, fraction))))
            }
        }
        .frame(height: 6)
        .accessibilityHidden(true)
    }
}

private struct VendorButtonStyle: ButtonStyle {
    let primary: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(primary ? Color.white : Theme.Colors.textPrimary)
            .padding(.horizontal, Theme.Spacing.lg)
            .frame(height: 46)
            .background(primary ? Theme.Colors.primary : Theme.Colors.surfaceMuted,
                        in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
            .opacity(configuration.isPressed ? 0.8 : 1)
    }
}

private struct OptionalCard: ViewModifier {
    let on: Bool
    func body(content: Content) -> some View {
        if on { content.cardStyle() } else { content }
    }
}
