import SwiftUI

/// What to preview. OWNER of this folder: Wave 2 Agent E.
enum DocumentSource: Hashable, Identifiable {
    /// A document already in hand (chat attachment, or a converted render/template).
    case attached(AttachedDocument)
    /// Fetch `Endpoints.renderQuotation(quoNo:)` then render.
    case quotation(quoNo: String)
    /// Fetch `Endpoints.renderInvoice(invNo:)` then render. Read-only.
    case invoice(invNo: String)
    /// Fetch `Endpoints.renderReceipt(recNo:)` then render. Read-only.
    case receipt(recNo: String)
    /// Fetch `Endpoints.templatePreview(name:docType:)` then render with schema defaults.
    case template(name: String, docType: String)

    var id: String {
        switch self {
        case .attached(let doc): return "attached:\(doc.id)"
        case .quotation(let quoNo): return "quotation:\(quoNo)"
        case .invoice(let invNo): return "invoice:\(invNo)"
        case .receipt(let recNo): return "receipt:\(recNo)"
        case .template(let name, let docType): return "template:\(docType)/\(name)"
        }
    }

    var title: String {
        switch self {
        case .attached(let doc): return doc.name
        case .quotation(let quoNo): return quoNo
        case .invoice(let invNo): return invNo
        case .receipt(let recNo): return recNo
        case .template(let name, _): return name
        }
    }
}

/// A document resolved from a `DocumentSource`, ready to display.
struct LoadedDocument: Hashable {
    var title: String
    var docType: String
    var jsxCode: String?
    var props: JSONValue?
    var summary: DocumentSummary
    /// Saved quotations: its status (ACCEPTED = the client signed it back).
    var quotationStatus: QuotationStatus?

    var hasRenderableJSX: Bool {
        !(jsxCode ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }

    /// `<SignatureField>`s in the template, with any saved signatures.
    var signatures: [SignatureSlot] { SignatureSlot.slots(jsxCode: jsxCode, props: props) }

    init(attached doc: AttachedDocument) {
        title = doc.name
        docType = doc.docType
        jsxCode = doc.jsxCode
        props = doc.data
        summary = DocumentSummary(docType: doc.docType, props: doc.data ?? .object([:]))
        if summary.number == nil, doc.docType.lowercased() == "receipt" {
            summary.number = doc.id   // REC-… (the template itself only prints the invoice no.)
        }
    }

    init(rendered: RenderedQuotation) {
        let doc = rendered.asAttachedDocument
        title = doc.name
        docType = rendered.docType
        jsxCode = rendered.jsxCode
        props = rendered.data
        if let quotationData = rendered.quotationData {
            summary = DocumentSummary(quotation: quotationData, props: rendered.data)
        } else {
            summary = DocumentSummary(docType: rendered.docType, props: rendered.data ?? .object([:]))
        }
        if summary.number == nil, !rendered.quotationNo.isEmpty { summary.number = rendered.quotationNo }
        quotationStatus = rendered.quotationStatus.map { QuotationStatus(rawValue: $0) }
    }

    init(template: TemplatePreview, fallbackName: String) {
        var doc = template.asAttachedDocument
        if doc.name.isEmpty { doc.name = fallbackName }
        self.init(attached: doc)
    }
}

/// Full-screen document preview (WKWebView JSX renderer + native fallback + PDF share).
/// Present with `.sheet(item: $source) { DocumentPreviewSheet(source: $0) }`.
struct DocumentPreviewSheet: View {
    let source: DocumentSource
    /// Called after the quotation shown here was deleted (the sheet then closes).
    var onDeleted: (() -> Void)?

    @Environment(\.dismiss) private var dismiss
    @Environment(AppEnvironment.self) private var env

    private enum LoadState {
        case loading
        case loaded(LoadedDocument)
        case failed(APIError)
    }

    private enum Tab: String, CaseIterable, Identifiable {
        // Order = segment order: Summary on the left, Preview on the right.
        case summary = "Summary"
        case preview = "Preview"
        var id: String { rawValue }
    }

    @State private var state: LoadState = .loading
    @State private var tab: Tab = .summary   // opens on Summary
    @State private var renderController = DocumentRenderController()
    @State private var isExporting = false
    @State private var shareFile: ShareableFile?
    @State private var exportError: String?
    @State private var reloadToken = 0
    @State private var isEditing = false
    @State private var isEditingReceipt = false
    @State private var busySignatureKey: String?
    @State private var isMarkingClientSigned = false
    @State private var signingSlot: SignatureSlot?
    @State private var savedNotice: String?
    @State private var confirmDelete = false
    @State private var isDeleting = false

    init(source: DocumentSource, onDeleted: (() -> Void)? = nil) {
        self.source = source
        self.onDeleted = onDeleted
    }

    var body: some View {
        NavigationStack {
            content
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .sheet(isPresented: $isEditing) {
                    if case .loaded(let doc) = state {
                        QuotationEditSheet(
                            summary: doc.summary,
                            props: doc.props,
                            hiddenFieldKeys: Set(doc.signatures.map(\.dateKey)),
                            onSave: { await saveEdit($0) },
                            // Signing is on the summary; Edit only offers removing a signature.
                            signatures: doc.signatures.filter { $0.signsInApp && $0.isSigned },
                            busySignatureKey: busySignatureKey,
                            onSignature: { await saveSignature($0, image: $1) }
                        )
                    }
                }
                .sheet(item: $signingSlot) { slot in
                    SignaturePadSheet(slot: slot) { image in
                        await saveSignature(slot, image: image)
                    }
                }
                .sheet(isPresented: $isEditingReceipt) {
                    if case .loaded(let doc) = state, let recNo = editableRecNo {
                        ReceiptEditSheet(
                            receiptNo: recNo,
                            props: doc.props,
                            currency: doc.props?["currency"]?.stringValue ?? "MOP",
                            onSave: { await saveReceiptEdit($0) }
                        )
                    }
                }
                .omniScreenBackground()
                .navigationTitle(navigationTitle)
                #if os(iOS)
                .navigationBarTitleDisplayMode(.inline)
                #endif
                .toolbar { toolbar }
                .safeAreaInset(edge: .bottom) {
                    if let savedNotice {
                        Label(savedNotice, systemImage: "checkmark.circle.fill")
                            .font(.footnote.weight(.semibold))
                            .foregroundStyle(.white)
                            .padding(.horizontal, Theme.Spacing.lg)
                            .padding(.vertical, Theme.Spacing.sm)
                            .background(Theme.Colors.textPrimary.opacity(0.88), in: Capsule())
                            .padding(.bottom, Theme.Spacing.sm)
                            .transition(.move(edge: .bottom).combined(with: .opacity))
                    }
                    if let exportError {
                        ErrorBanner(message: exportError, dismiss: { self.exportError = nil })
                            .padding(.horizontal, Theme.Spacing.lg)
                            .padding(.bottom, Theme.Spacing.sm)
                    }
                }
        }
        .task(id: reloadToken) { await load() }
        .confirmationDialog(
            L("Delete %@?", editableQuoNo ?? L("this quotation")),
            isPresented: $confirmDelete,
            titleVisibility: .visible
        ) {
            Button("Delete Quotation", role: .destructive) { Task { await deleteQuotation() } }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("This permanently removes the quotation, including its edits and signatures. It can't be undone.")
        }
        .onChange(of: renderController.phase) { _, phase in
            // Render failure → fall back to the native summary automatically.
            if case .failed = phase, tab == .preview {
                withAnimation { tab = .summary }
            }
        }
        #if os(iOS)
        .sheet(item: $shareFile) { file in
            ActivityShareSheet(items: [file.url])
                .presentationDetents([.medium, .large])
                .ignoresSafeArea()
        }
        #endif
    }

    private var navigationTitle: String {
        if case .loaded(let doc) = state, !doc.title.isEmpty { return doc.title }
        return source.title.isEmpty ? "Preview" : source.title
    }

    // MARK: Content

    @ViewBuilder
    private var content: some View {
        switch state {
        case .loading:
            LoadingView("Loading document…")
        case .failed(let error):
            VStack(spacing: Theme.Spacing.lg) {
                EmptyStateView(
                    systemImage: error.isNotFound ? "doc.questionmark" : "exclamationmark.triangle",
                    title: error.isNotFound ? "Document not found" : "Couldn't load document",
                    message: error.localizedDescription,
                    actionTitle: "Try Again",
                    action: { reloadToken += 1 }
                )
            }
            .padding(Theme.Spacing.lg)
        case .loaded(let doc):
            loaded(doc)
        }
    }

    @ViewBuilder
    private func loaded(_ doc: LoadedDocument) -> some View {
        if doc.hasRenderableJSX, let jsx = doc.jsxCode {
            VStack(spacing: 0) {
                Picker("View", selection: $tab) {
                    ForEach(Tab.allCases) { Text(L($0.rawValue)).tag($0) }
                }
                .pickerStyle(.segmented)
                .padding(.horizontal, Theme.Spacing.lg)
                .padding(.vertical, Theme.Spacing.sm)

                ZStack {
                    // Keep the web view alive on the Summary tab so PDF export
                    // and switching back don't re-render.
                    previewPane(jsx: jsx, props: doc.props)
                        .opacity(tab == .preview ? 1 : 0)
                        .allowsHitTesting(tab == .preview)
                    if tab == .summary {
                        summaryView(
                            doc,
                            notice: renderController.errorMessage == nil ? nil : "The template preview couldn't be rendered, so a summary is shown instead.",
                            noticeDetail: renderController.errorMessage
                        )
                        .transition(.opacity)
                    }
                }
            }
        } else {
            summaryView(doc, notice: "No template preview is available for this document. Showing a summary instead.")
        }
    }

    /// Summary tab. Saved quotations get Edit (left) and Sign (right) at the bottom;
    /// receipts get Edit.
    private func summaryView(_ doc: LoadedDocument, notice: String?, noticeDetail: String? = nil) -> some View {
        let onEdit: (() -> Void)? = editableQuoNo != nil ? { isEditing = true }
            : editableRecNo != nil ? { isEditingReceipt = true } : nil
        let company = editableQuoNo == nil ? nil
            : doc.signatures.first { $0.signsInApp && !$0.isSigned } ?? doc.signatures.first(where: \.signsInApp)
        return NativeDocumentSummary(
            summary: doc.summary,
            notice: notice,
            noticeDetail: noticeDetail,
            onEdit: onEdit,
            companySignature: company,
            isSigning: company.map { busySignatureKey == $0.fieldKey } ?? false,
            onSignCompany: company.map { slot in { signingSlot = slot } },
            clientSigned: doc.quotationStatus == .accepted,
            isMarkingClientSigned: isMarkingClientSigned,
            onClientSigned: [.created, .issued].contains(doc.quotationStatus) ? { Task { await markClientSigned() } } : nil
        )
    }

    /// Quotation number when this document is a saved quotation (edits and
    /// signatures are stored on it); nil for templates and other documents.
    private var editableQuoNo: String? {
        guard case .loaded(let doc) = state, doc.docType.lowercased() == "quotation" else { return nil }
        switch source {
        case .quotation(let quoNo): return quoNo
        case .attached: return doc.summary.number.flatMap { $0.isEmpty ? nil : $0 }
        case .invoice, .receipt, .template: return nil
        }
    }

    private func previewPane(jsx: String, props: JSONValue?) -> some View {
        ZStack {
            JSXWebView(jsxCode: jsx, props: props, controller: renderController)
                .ignoresSafeArea(edges: .bottom)
            switch renderController.phase {
            case .idle, .loading:
                LoadingView("Rendering…")
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(Theme.Colors.background)
            case .failed:
                EmptyStateView(
                    systemImage: "doc.badge.exclamationmark",
                    title: "Preview unavailable",
                    message: "The template couldn't be rendered. Check the Summary tab for the document details."
                )
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(Theme.Colors.background)
            case .rendered:
                EmptyView()
            }
        }
    }

    // MARK: Toolbar

    @ToolbarContentBuilder
    private var toolbar: some ToolbarContent {
        ToolbarItem(placement: .cancellationAction) {
            Button("Done") { dismiss() }
        }
        if editableQuoNo != nil {
            ToolbarItem(placement: .primaryAction) {
                if isDeleting {
                    ProgressView()
                } else {
                    Button(role: .destructive) { confirmDelete = true } label: {
                        Label("Delete Quotation", systemImage: "trash")
                    }
                    .accessibilityIdentifier("document-delete")
                }
            }
        }
        ToolbarItem(placement: .primaryAction) {
            if isExporting {
                ProgressView()
            } else {
                Button {
                    Task { await sharePDF() }
                } label: {
                    Label("Share PDF", systemImage: "square.and.arrow.up")
                }
                .disabled(!canShare)
            }
        }
    }

    private var canShare: Bool {
        guard case .loaded(let doc) = state else { return false }
        if doc.hasRenderableJSX {
            // Rendered page, or a failed render with a non-empty summary to export instead.
            if renderController.isRendered { return true }
            if case .failed = renderController.phase { return !doc.summary.isEmpty }
            return false
        }
        return !doc.summary.isEmpty
    }

    // MARK: Actions

    private func load() async {
        state = .loading
        renderController.reset()
        exportError = nil
        do {
            let doc: LoadedDocument
            switch source {
            case .attached(let attached):
                doc = LoadedDocument(attached: attached)
            case .quotation(let quoNo):
                let response = try await env.api.send(Endpoints.renderQuotation(quoNo: quoNo))
                doc = LoadedDocument(rendered: response.document)
            case .invoice(let invNo):
                let response = try await env.api.send(Endpoints.renderInvoice(invNo: invNo))
                doc = LoadedDocument(attached: response.document)
            case .receipt(let recNo):
                let response = try await env.api.send(Endpoints.renderReceipt(recNo: recNo))
                doc = LoadedDocument(attached: response.document)
            case .template(let name, let docType):
                let preview = try await env.api.send(Endpoints.templatePreview(name: name, docType: docType))
                doc = LoadedDocument(template: preview, fallbackName: name)
            }
            tab = .summary   // always opens on Summary; Preview renders in the background
            state = .loaded(doc)
        } catch {
            let wrapped = APIError.wrap(error)
            if !wrapped.isCancellation { state = .failed(wrapped) }
        }
    }

    /// Receipt number when this document is a saved receipt (editable); nil otherwise.
    private var editableRecNo: String? {
        guard case .loaded(let doc) = state, doc.docType.lowercased() == "receipt" else { return nil }
        switch source {
        case .receipt(let recNo): return recNo
        case .attached(let attached): return attached.id.uppercased().hasPrefix("REC-") ? attached.id : nil
        default: return nil
        }
    }

    /// Saves a receipt edit and shows the re-rendered receipt. Returns an error message.
    private func saveReceiptEdit(_ edit: ReceiptEditRequest) async -> String? {
        guard let recNo = editableRecNo else { return L("This document can't be edited.") }
        do {
            let response = try await env.api.send(Endpoints.editReceipt(recNo: recNo, edit))
            state = .loaded(LoadedDocument(attached: response.document))
            let notice = L("Receipt updated")
            withAnimation { savedNotice = notice }
            Task {
                try? await Task.sleep(for: .seconds(2.5))
                withAnimation { if savedNotice == notice { savedNotice = nil } }
            }
            return nil
        } catch {
            return APIError.wrap(error).localizedDescription
        }
    }

    /// Saves an edit; the re-rendered document replaces the current one so the
    /// Preview tab (and the shared PDF) reflect it. Returns an error message.
    private func saveEdit(_ edit: QuotationEditRequest) async -> String? {
        guard let quoNo = editableQuoNo else { return L("This document can't be edited.") }
        do {
            let response = try await env.api.send(Endpoints.editQuotation(quoNo: quoNo, edit))
            apply(response.document, notice: L("Quotation updated"))
            return nil
        } catch {
            return APIError.wrap(error).localizedDescription
        }
    }

    /// Saves (PNG data URL) or clears (nil) a signature. Returns an error message.
    private func saveSignature(_ slot: SignatureSlot, image: String?) async -> String? {
        guard let quoNo = editableQuoNo else { return L("This document can't be signed here.") }
        busySignatureKey = slot.fieldKey
        defer { busySignatureKey = nil }
        do {
            let response = try await env.api.send(
                Endpoints.signQuotation(quoNo: quoNo, QuotationSignRequest(fieldKey: slot.fieldKey, image: image))
            )
            Haptics.success()
            apply(response.document, notice: L(image == nil ? "Signature removed" : "Signed — preview updated"))
            return nil
        } catch {
            let message = APIError.wrap(error).localizedDescription
            if image == nil { exportError = message }
            return message
        }
    }

    /// 「客戶已簽回」: the client signed the quotation back → ACCEPTED (the job goes 進行中).
    private func markClientSigned() async {
        guard let quoNo = editableQuoNo else { return }
        isMarkingClientSigned = true
        defer { isMarkingClientSigned = false }
        do {
            _ = try await env.api.send(Endpoints.updateQuotationStatus(quoNo: quoNo, to: .accepted))
            Haptics.success()
            let response = try await env.api.send(Endpoints.renderQuotation(quoNo: quoNo))
            apply(response.document, notice: L("Marked as signed back by the client"))
        } catch {
            let e = APIError.wrap(error)
            guard !e.isCancellation else { return }
            Haptics.error()
            exportError = e.localizedDescription
        }
    }

    private func apply(_ rendered: RenderedQuotation, notice: String) {
        var doc = LoadedDocument(rendered: rendered)
        if doc.title.isEmpty, case .loaded(let old) = state { doc.title = old.title }
        state = .loaded(doc)
        withAnimation { savedNotice = notice }
        Task {
            try? await Task.sleep(for: .seconds(2.5))
            withAnimation { if savedNotice == notice { savedNotice = nil } }
        }
    }

    private func deleteQuotation() async {
        guard let quoNo = editableQuoNo else { return }
        isDeleting = true
        defer { isDeleting = false }
        do {
            _ = try await env.api.send(Endpoints.deleteQuotation(quoNo: quoNo))
            Haptics.success()
            onDeleted?()
            dismiss()
        } catch {
            let e = APIError.wrap(error)
            guard !e.isCancellation else { return }
            Haptics.error()
            exportError = e.errorDescription ?? L("Couldn't delete %@.", quoNo)
        }
    }

    private func sharePDF() async {
        guard case .loaded(let doc) = state else { return }
        isExporting = true
        exportError = nil
        defer { isExporting = false }
        let fileName = doc.title.isEmpty ? source.title : doc.title
        do {
            let url: URL
            if doc.hasRenderableJSX, renderController.isRendered {
                url = try await PDFExporter.exportWebDocument(controller: renderController, fileName: fileName)
            } else {
                url = try PDFExporter.exportSummary(doc.summary, fileName: fileName)
            }
            Haptics.success()
            shareFile = ShareableFile(url: url)
        } catch {
            Haptics.error()
            exportError = error.localizedDescription
        }
    }
}

#if DEBUG
#Preview {
    DocumentPreviewSheet(source: .attached(AttachedDocument(
        id: "Q-1",
        name: "Q-1 Quotation",
        docType: "quotation",
        jsxCode: "const Template = ({ props }) => <div className=\"p-4\"><h1 className=\"text-2xl font-bold\">Quotation {props.quotation_number}</h1></div>;",
        data: .object([
            "quotation_number": .string("Q-1"),
            "customer_name": .string("ACME Ltd"),
            "items": .array([.object(["description": .string("Inspection"), "quantity": .number(1), "unit_price": .number(4500)])]),
        ])
    )))
    .omniEnvironment(.preview())
}
#endif
