import Foundation
import Observation

/// Job detail state. OWNER: Wave 2 Agent A.
@MainActor @Observable final class JobDetailViewModel {
    enum Segment: String, CaseIterable, Identifiable, Hashable {
        case overview, quotations, invoices, receipts
        var id: String { rawValue }
        var title: String {
            switch self {
            case .overview: return L("All")
            case .quotations: return L("Quotations")
            case .invoices: return L("Invoices")
            case .receipts: return L("Receipts")
            }
        }
        var systemImage: String {
            switch self {
            case .overview: return "square.grid.2x2"
            case .quotations: return "doc.text"
            case .invoices: return "doc.plaintext"
            case .receipts: return "banknote"
            }
        }
    }

    let jobId: String
    private(set) var detail: JobDetail?
    private(set) var isLoading = false
    private(set) var hasLoaded = false
    private(set) var notFound = false
    private(set) var isDeleting = false
    /// quo_no values with a status PATCH in flight.
    private(set) var updatingQuoNos: Set<String> = []
    var error: APIError?
    var segment: Segment = .overview

    init(jobId: String, segment: Segment = .overview) {
        self.jobId = jobId
        self.segment = segment
    }

    // MARK: Derived

    /// Latest revision per quo_no, newest issue date first.
    var quotations: [JobQuotation] {
        guard let detail else { return [] }
        var latest: [String: JobQuotation] = [:]
        var order: [String] = []
        for q in detail.quotations {
            if let existing = latest[q.quoNo] {
                if q.revisionNo > existing.revisionNo { latest[q.quoNo] = q }
            } else {
                latest[q.quoNo] = q
                order.append(q.quoNo)
            }
        }
        return order.compactMap { latest[$0] }
            .enumerated()
            .sorted { a, b in
                let da = a.element.dateIssued ?? "", db = b.element.dateIssued ?? ""
                return da == db ? a.offset < b.offset : da > db
            }
            .map(\.element)
    }

    var latestQuotation: JobQuotation? { quotations.first }

    var invoices: [JobInvoice] { detail?.invoices ?? [] }
    var receipts: [JobReceipt] { detail?.receipts ?? [] }

    var currency: String {
        quotations.lazy.compactMap { $0.currency?.nonEmpty }.first
            ?? invoices.lazy.compactMap { $0.currency?.nonEmpty }.first
            ?? "MOP"
    }

    var quotedTotal: Double { quotations.reduce(0) { $0 + ($1.totalAmount ?? 0) } }
    var invoicedTotal: Double { invoices.reduce(0) { $0 + ($1.totalAmount ?? 0) } }
    var paidTotal: Double { invoices.reduce(0) { $0 + Self.paidAmount($1) } }
    var outstandingTotal: Double { max(0, invoicedTotal - paidTotal) }

    /// "Ask Omni about this job" context: job no + latest quotation.
    var financeContext: FinanceContext? {
        guard let detail else { return nil }
        return FinanceContext(activeJobNo: detail.jobNo, activeQuoNo: latestQuotation?.quoNo).nilIfEmpty
    }

    static func paidAmount(_ invoice: JobInvoice) -> Double {
        invoice.payments.reduce(0) { $0 + paymentAmount($1) }
    }

    static func paymentAmount(_ payment: JSONValue) -> Double {
        payment["amount"]?.doubleValue ?? payment["paid_amount"]?.doubleValue ?? 0
    }

    // MARK: Loading

    func load(api: APIClient) async {
        isLoading = true
        defer { isLoading = false }
        do {
            detail = try await api.send(Endpoints.jobDetail(id: jobId)).job
            error = nil
            notFound = false
            hasLoaded = true
        } catch {
            let e = APIError.wrap(error)
            guard !e.isCancellation else { return }
            hasLoaded = true
            if e.isNotFound {
                notFound = true
                detail = nil
            } else {
                self.error = e
            }
        }
    }

    // MARK: Mutations

    /// CREATED → ISSUED ("Mark as Sent"), ISSUED → ACCEPTED ("Mark as Signed").
    /// Optimistic: flips the badge immediately, reverts on failure, reloads on success.
    func advanceStatus(of quotation: JobQuotation, api: APIClient) async {
        guard let next = quotation.status.nextStatus, !updatingQuoNos.contains(quotation.quoNo) else { return }
        let previous = quotation.status
        Haptics.impact()
        setStatus(next, quoNo: quotation.quoNo)
        updatingQuoNos.insert(quotation.quoNo)
        defer { updatingQuoNos.remove(quotation.quoNo) }
        do {
            let response = try await api.send(Endpoints.updateQuotationStatus(quoNo: quotation.quoNo, to: next))
            if case .unknown = response.status {} else { setStatus(response.status, quoNo: quotation.quoNo) }
            Haptics.success()
            await load(api: api)
        } catch {
            let e = APIError.wrap(error)
            setStatus(previous, quoNo: quotation.quoNo)
            if !e.isCancellation {
                self.error = e
                Haptics.error()
            }
        }
    }

    private func setStatus(_ status: QuotationStatus, quoNo: String) {
        guard var d = detail else { return }
        for i in d.quotations.indices where d.quotations[i].quoNo == quoNo {
            d.quotations[i].status = status
        }
        detail = d
    }

    /// Returns true when the job was deleted (caller pops).
    func delete(api: APIClient) async -> Bool {
        isDeleting = true
        defer { isDeleting = false }
        do {
            _ = try await api.send(Endpoints.deleteJob(id: jobId))
            Haptics.success()
            return true
        } catch {
            let e = APIError.wrap(error)
            if !e.isCancellation {
                self.error = e
                Haptics.error()
            }
            return false
        }
    }
}
