import Foundation

// FastAPI :8000 — backend/main_server.py (/agent/dashboard/*),
// shapes from backend/api/services/dashboard_service.py.

extension Endpoints {
    /// `GET /agent/dashboard/summary?year=` — Home stat cards (defaults to current year server-side).
    static func dashboardSummary(year: Int? = nil) -> Endpoint<HomeSummary> {
        Endpoint(
            service: .main, method: .get, path: "/agent/dashboard/summary",
            query: year.map { [URLQueryItem(name: "year", value: String($0))] } ?? []
        )
    }

    /// `GET /agent/dashboard/jobs` — all jobs with progress.
    static func dashboardJobs() -> Endpoint<DashboardJobsResponse> {
        Endpoint(service: .main, method: .get, path: "/agent/dashboard/jobs")
    }

    /// `GET /agent/dashboard/jobs/{id}` — 404 when missing.
    static func jobDetail(id: String) -> Endpoint<JobDetailResponse> {
        Endpoint(service: .main, method: .get, path: "/agent/dashboard/jobs/\(segment(id))")
    }

    /// `DELETE /agent/dashboard/jobs/{id}` — deletes the job and its quotations.
    static func deleteJob(id: String) -> Endpoint<DeleteJobResponse> {
        Endpoint(service: .main, method: .delete, path: "/agent/dashboard/jobs/\(segment(id))")
    }

    /// `GET /agent/dashboard/quotations` — one row per quotation, newest first.
    static func dashboardQuotations() -> Endpoint<DashboardQuotationsResponse> {
        Endpoint(service: .main, method: .get, path: "/agent/dashboard/quotations")
    }

    /// `DELETE /agent/dashboard/quotations/{quo_no}` — deletes the quotation (items, edits,
    /// signatures). 404 when missing; 409 while an invoice issued from it exists.
    static func deleteQuotation(quoNo: String) -> Endpoint<DeleteQuotationResponse> {
        Endpoint(service: .main, method: .delete, path: "/agent/dashboard/quotations/\(segment(quoNo))")
    }

    /// `PATCH /agent/dashboard/quotations/{quo_no}/status` — CREATED→ISSUED ("Mark as Sent"),
    /// ISSUED→ACCEPTED ("Mark as Signed"). Invalid transition → `APIError.http(400, detail)`.
    static func updateQuotationStatus(quoNo: String, to status: QuotationStatus) -> Endpoint<QuotationStatusUpdateResponse> {
        Endpoint(
            service: .main, method: .patch,
            path: "/agent/dashboard/quotations/\(segment(quoNo))/status",
            body: .json(QuotationStatusUpdateRequest(status: status.rawValue))
        )
    }

    /// `GET /agent/dashboard/quotations/{quo_no}/render` — filled template (JSX + props). 404 when missing.
    /// Rendering is server-side template work; allow a longer timeout.
    static func renderQuotation(quoNo: String) -> Endpoint<QuotationRenderResponse> {
        Endpoint(
            service: .main, method: .get,
            path: "/agent/dashboard/quotations/\(segment(quoNo))/render",
            timeout: 60
        )
    }

    /// `GET /agent/dashboard/invoices` — every invoice (Approvals › Invoices).
    static func dashboardInvoices() -> Endpoint<DashboardInvoicesResponse> {
        Endpoint(service: .main, method: .get, path: "/agent/dashboard/invoices")
    }

    /// `PATCH /agent/dashboard/invoices/{inv_no}/status` — CREATED ↔ ISSUED (sent to the client).
    static func updateInvoiceStatus(invNo: String, to status: String) -> Endpoint<InvoiceStatusUpdateResponse> {
        Endpoint(
            service: .main, method: .patch,
            path: "/agent/dashboard/invoices/\(segment(invNo))/status",
            body: .json(InvoiceStatusUpdateRequest(status: status))
        )
    }

    /// `GET /agent/dashboard/receipts` — every receipt (Approvals › Receipts).
    static func dashboardReceipts() -> Endpoint<DashboardReceiptsResponse> {
        Endpoint(service: .main, method: .get, path: "/agent/dashboard/receipts")
    }

    /// `PATCH /agent/dashboard/receipts/{rec_no}/status` — CREATED ↔ ISSUED (given to the client).
    static func updateReceiptStatus(recNo: String, to status: String) -> Endpoint<InvoiceStatusUpdateResponse> {
        Endpoint(
            service: .main, method: .patch,
            path: "/agent/dashboard/receipts/\(segment(recNo))/status",
            body: .json(InvoiceStatusUpdateRequest(status: status))
        )
    }

    /// `PUT /agent/dashboard/receipts/{rec_no}` — edit a receipt; returns the re-rendered receipt.
    static func editReceipt(recNo: String, _ edit: ReceiptEditRequest) -> Endpoint<InvoiceRenderResponse> {
        Endpoint(
            service: .main, method: .put,
            path: "/agent/dashboard/receipts/\(segment(recNo))",
            body: .json(edit),
            timeout: 60
        )
    }

    /// `GET /agent/dashboard/receipts/{rec_no}/render` — filled receipt template, shaped like a chat attachment.
    static func renderReceipt(recNo: String) -> Endpoint<InvoiceRenderResponse> {
        Endpoint(
            service: .main, method: .get,
            path: "/agent/dashboard/receipts/\(segment(recNo))/render",
            timeout: 60
        )
    }

    /// `GET /agent/dashboard/invoices/{inv_no}/render` — filled invoice template, shaped like
    /// a chat attachment. 404 when missing.
    static func renderInvoice(invNo: String) -> Endpoint<InvoiceRenderResponse> {
        Endpoint(
            service: .main, method: .get,
            path: "/agent/dashboard/invoices/\(segment(invNo))/render",
            timeout: 60
        )
    }

    /// `PUT /agent/dashboard/quotations/{quo_no}` — edit client/project/date/items
    /// and template fields (remarks, company details). Returns the re-rendered document.
    static func editQuotation(quoNo: String, _ edit: QuotationEditRequest) -> Endpoint<QuotationRenderResponse> {
        Endpoint(
            service: .main, method: .put,
            path: "/agent/dashboard/quotations/\(segment(quoNo))",
            body: .json(edit),
            timeout: 60
        )
    }

    /// `PUT /agent/dashboard/quotations/{quo_no}/signature` — save (PNG data URL) or
    /// clear (`image: nil`) one signature. Returns the re-rendered document.
    static func signQuotation(quoNo: String, _ request: QuotationSignRequest) -> Endpoint<QuotationRenderResponse> {
        Endpoint(
            service: .main, method: .put,
            path: "/agent/dashboard/quotations/\(segment(quoNo))/signature",
            body: .json(request),
            timeout: 60
        )
    }
}
