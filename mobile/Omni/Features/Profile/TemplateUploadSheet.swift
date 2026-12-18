import SwiftUI
import UIKit
import UniformTypeIdentifiers

// MARK: - File to upload

/// A sample document for a new template. Photos and images are wrapped in a
/// one-page PDF: the template pipeline renders page 1 of a PDF (or reads an
/// Excel sheet), so a raw JPEG can't go in directly.
struct TemplateUploadFile: Identifiable {
    let id = UUID()
    let fileName: String
    let mimeType: String
    let data: Data
    let thumbnail: UIImage?

    static func fromImage(_ image: UIImage, name: String = "Photo") -> TemplateUploadFile? {
        let scaled = image.downscaled(maxSide: 2200)
        guard let pdf = scaled.singlePagePDF() else { return nil }
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.dateFormat = "yyyy-MM-dd HHmm"
        let stamp = formatter.string(from: Date())
        return TemplateUploadFile(fileName: "\(name) \(stamp).pdf", mimeType: "application/pdf",
                                  data: pdf, thumbnail: scaled)
    }

    /// A picked file: PDF / Excel as-is, images converted to PDF.
    static func fromFile(_ url: URL) throws -> TemplateUploadFile {
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        let data = try Data(contentsOf: url)
        let ext = url.pathExtension.lowercased()
        switch ext {
        case "pdf":
            return TemplateUploadFile(fileName: url.lastPathComponent, mimeType: "application/pdf", data: data, thumbnail: nil)
        case "xlsx":
            return TemplateUploadFile(fileName: url.lastPathComponent,
                                      mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                      data: data, thumbnail: nil)
        default:
            if let image = UIImage(data: data),
               let file = fromImage(image, name: url.deletingPathExtension().lastPathComponent) {
                return file
            }
            throw NSError(domain: "Omni.TemplateUpload", code: 1, userInfo: [
                NSLocalizedDescriptionKey: "Choose a PDF, an Excel file (.xlsx) or a photo.",
            ])
        }
    }

    static let importableTypes: [UTType] = [.pdf, .image, UTType(filenameExtension: "xlsx") ?? .spreadsheet]
}

private extension UIImage {
    func downscaled(maxSide: CGFloat) -> UIImage {
        let longest = max(size.width, size.height)
        guard longest > maxSide else { return self }
        let scale = maxSide / longest
        let target = CGSize(width: size.width * scale, height: size.height * scale)
        let format = UIGraphicsImageRendererFormat.default()
        format.scale = 1
        return UIGraphicsImageRenderer(size: target, format: format).image { _ in draw(in: CGRect(origin: .zero, size: target)) }
    }

    /// One A4-proportioned page with the image fitted inside.
    func singlePagePDF() -> Data? {
        let page = CGRect(x: 0, y: 0, width: 595, height: 842)   // A4 in points
        let fit = min(page.width / size.width, page.height / size.height)
        let drawSize = CGSize(width: size.width * fit, height: size.height * fit)
        let origin = CGPoint(x: (page.width - drawSize.width) / 2, y: (page.height - drawSize.height) / 2)
        return UIGraphicsPDFRenderer(bounds: page).pdfData { context in
            context.beginPage()
            draw(in: CGRect(origin: origin, size: drawSize))
        }
    }
}

// MARK: - Camera

/// System camera (UIImagePickerController). Only offered when a camera exists.
struct CameraPicker: UIViewControllerRepresentable {
    var onImage: (UIImage) -> Void
    @Environment(\.dismiss) private var dismiss

    static var isAvailable: Bool { UIImagePickerController.isSourceTypeAvailable(.camera) }

    func makeUIViewController(context: Context) -> UIImagePickerController {
        let picker = UIImagePickerController()
        picker.sourceType = .camera
        picker.delegate = context.coordinator
        return picker
    }

    func updateUIViewController(_ uiViewController: UIImagePickerController, context: Context) {}

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    final class Coordinator: NSObject, UIImagePickerControllerDelegate, UINavigationControllerDelegate {
        let parent: CameraPicker
        init(_ parent: CameraPicker) { self.parent = parent }

        func imagePickerController(_ picker: UIImagePickerController,
                                   didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]) {
            if let image = info[.originalImage] as? UIImage { parent.onImage(image) }
            parent.dismiss()
        }

        func imagePickerControllerDidCancel(_ picker: UIImagePickerController) { parent.dismiss() }
    }
}

// MARK: - Upload sheet

/// Detect → confirm → build, like the web Library's uploader
/// (frontend/src/pages/Library.jsx + NumberingConfirmationModal + TemplatePipelineOverlay).
struct TemplateUploadSheet: View {
    let file: TemplateUploadFile
    /// The library tab the upload started from (a hint; the backend detects the type).
    let docTypeHint: TemplateDocType
    /// Called when the template is ready (or still building in the background).
    var onFinished: (_ docType: TemplateDocType?) -> Void

    @Environment(AppEnvironment.self) private var env
    @Environment(AuthService.self) private var auth
    @Environment(\.dismiss) private var dismiss

    private enum Stage {
        case analyzing
        case confirm(batchId: String, job: DetectedTemplateJob)
        case building(batchId: String, docType: String, step: String)
        case done(docType: String)
        case failed(String, canRetryDetect: Bool)
    }

    @State private var stage: Stage = .analyzing
    @State private var templateName = ""
    @State private var isSubmitting = false

    var body: some View {
        NavigationStack {
            content
                .navigationTitle("New template")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button(isBuilding ? "Close" : "Cancel") { close() }
                    }
                }
                .omniScreenBackground()
        }
        .interactiveDismissDisabled(isSubmitting)
        .task { await detect() }
    }

    private var isBuilding: Bool {
        if case .building = stage { return true }
        if case .done = stage { return true }
        return false
    }

    // MARK: Stages

    @ViewBuilder
    private var content: some View {
        switch stage {
        case .analyzing:
            statusView(
                icon: nil,
                title: "Reading your document…",
                message: "Finding the document type and its numbering. This can take up to a minute."
            )
        case .confirm(let batchId, let job):
            confirmForm(batchId: batchId, job: job)
        case .building(_, let docType, let step):
            statusView(
                icon: nil,
                title: L("Building your %@ template…", L(docType)),
                message: "\(Self.stepLabel(step))\n\nThis usually takes a few minutes. You can close this — the template keeps building and appears in the library when it's ready."
            )
        case .done(let docType):
            VStack(spacing: Theme.Spacing.lg) {
                statusView(icon: "checkmark.circle.fill", title: "Template ready",
                           message: L("“%@” is now in your %@ templates.", templateName, L(docType)))
                PrimaryButton("View templates", systemImage: "doc.text") {
                    onFinished(TemplateDocType(rawValue: docType))
                    dismiss()
                }
                .padding(.horizontal, Theme.Spacing.xl)
            }
        case .failed(let message, let canRetryDetect):
            VStack(spacing: Theme.Spacing.lg) {
                statusView(icon: "exclamationmark.triangle.fill", title: "Something went wrong", message: message)
                if canRetryDetect {
                    PrimaryButton("Try again", systemImage: "arrow.clockwise") {
                        Task { await detect() }
                    }
                    .padding(.horizontal, Theme.Spacing.xl)
                }
            }
        }
    }

    private func statusView(icon: String?, title: String, message: String) -> some View {
        VStack(spacing: Theme.Spacing.lg) {
            filePreview
            if let icon {
                Image(systemName: icon)
                    .font(.system(size: 40))
                    .foregroundStyle(icon.hasPrefix("checkmark") ? Theme.Status.green : Theme.Status.amber)
            } else {
                ProgressView().controlSize(.large)
            }
            Text(L(title))
                .font(.title3.weight(.semibold))
                .foregroundStyle(Theme.Colors.textPrimary)
                .multilineTextAlignment(.center)
            Text(L(message))
                .font(.subheadline)
                .foregroundStyle(Theme.Colors.textSecondary)
                .multilineTextAlignment(.center)
        }
        .padding(Theme.Spacing.xl)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private var filePreview: some View {
        HStack(spacing: Theme.Spacing.md) {
            if let thumb = file.thumbnail {
                Image(uiImage: thumb)
                    .resizable()
                    .scaledToFill()
                    .frame(width: 44, height: 56)
                    .clipShape(RoundedRectangle(cornerRadius: 6, style: .continuous))
            } else {
                Image(systemName: file.mimeType == "application/pdf" ? "doc.richtext" : "tablecells")
                    .font(.title2)
                    .foregroundStyle(Theme.Colors.primary)
                    .frame(width: 44, height: 56)
                    .background(Theme.Colors.primarySoft, in: RoundedRectangle(cornerRadius: 6, style: .continuous))
            }
            VStack(alignment: .leading, spacing: 2) {
                Text(file.fileName)
                    .font(.subheadline.weight(.medium))
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(2)
                Text(ByteCountFormatter.string(fromByteCount: Int64(file.data.count), countStyle: .file))
                    .font(.caption)
                    .foregroundStyle(Theme.Colors.textTertiary)
            }
            Spacer(minLength: 0)
        }
        .padding(Theme.Spacing.md)
        .cardStyle()
    }

    private func confirmForm(batchId: String, job: DetectedTemplateJob) -> some View {
        Form {
            Section {
                LabeledContent("Document type", value: L(job.detectedDocType.capitalized))
                LabeledContent("File", value: job.originalFilename ?? file.fileName)
            } header: {
                Text("Detected")
            }

            Section {
                TextField("Template name", text: $templateName)
                    .textInputAutocapitalization(.words)
                    .accessibilityIdentifier("template-name")
            } header: {
                Text("Template name")
            } footer: {
                Text("Shown in the template library and when Omni creates documents.")
            }

            Section {
                if let example = job.numberingExample {
                    LabeledContent("Number on the sample", value: example)
                }
                if let pattern = job.numberingPattern {
                    LabeledContent("Pattern", value: pattern)
                }
                if job.numberingExample == nil && job.numberingPattern == nil {
                    Text("No document number was found on the sample. Omni will use the default numbering.")
                        .font(.footnote)
                        .foregroundStyle(Theme.Colors.textSecondary)
                }
            } header: {
                Text("Numbering")
            } footer: {
                if let explanation = job.numberingExplanation { Text(explanation).lineLimit(4) }
            }

            Section {
                Button {
                    Task { await complete(batchId: batchId, job: job) }
                } label: {
                    HStack {
                        Spacer()
                        if isSubmitting { ProgressView().padding(.trailing, Theme.Spacing.sm) }
                        Text("Create template").font(.headline)
                        Spacer()
                    }
                }
                .disabled(isSubmitting || templateName.trimmingCharacters(in: .whitespaces).isEmpty)
                .accessibilityIdentifier("create-template")
            }
        }
        .scrollContentBackground(.hidden)
    }

    // MARK: Actions

    private func detect() async {
        stage = .analyzing
        do {
            let response = try await env.api.send(Endpoints.uploadTemplateDetect(
                fileName: file.fileName, mimeType: file.mimeType, data: file.data,
                userId: auth.currentUserId, docType: docTypeHint
            ))
            guard let job = response.jobs.first else {
                stage = .failed("The document couldn't be read.", canRetryDetect: true)
                return
            }
            templateName = job.suggestedTemplateName
            stage = .confirm(batchId: response.batchId, job: job)
        } catch {
            stage = .failed(L("Couldn't read the document.") + " " + APIError.wrap(error).localizedDescription, canRetryDetect: true)
        }
    }

    private func complete(batchId: String, job: DetectedTemplateJob) async {
        let name = templateName.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty else { return }
        isSubmitting = true
        defer { isSubmitting = false }
        do {
            _ = try await env.api.send(Endpoints.uploadTemplateComplete(TemplateCompleteRequest(
                batchId: batchId,
                jobs: [.init(jobId: job.jobId, templateName: name, numbering: job.numberingRule)]
            )))
            Haptics.success()
            stage = .building(batchId: batchId, docType: job.detectedDocType, step: "")
            await poll(batchId: batchId, docType: job.detectedDocType)
        } catch {
            stage = .failed(L("Couldn't start building the template.") + " " + APIError.wrap(error).localizedDescription, canRetryDetect: false)
        }
    }

    /// Polls every 3 s until the pipeline finishes (stops when the sheet closes).
    private func poll(batchId: String, docType: String) async {
        while !Task.isCancelled {
            try? await Task.sleep(for: .seconds(3))
            guard !Task.isCancelled else { return }
            guard let status = try? await env.api.send(Endpoints.uploadTemplateStatus(batchId: batchId)) else { continue }
            if status.isFinished {
                if status.isSuccess {
                    Haptics.success()
                    stage = .done(docType: docType)
                } else {
                    let reason = status.jobs.compactMap(\.error).first ?? "The template pipeline failed."
                    stage = .failed(reason, canRetryDetect: false)
                }
                return
            }
            stage = .building(batchId: batchId, docType: docType, step: status.jobs.first?.currentStep ?? "")
        }
    }

    private func close() {
        if case .building(_, let docType, _) = stage {
            onFinished(TemplateDocType(rawValue: docType))
        }
        dismiss()
    }

    /// Plain words for the pipeline's `current_step`.
    static func stepLabel(_ step: String) -> String {
        switch step {
        case "preprocess": return L("Preparing your document")
        case "parsing", "parsing_text", "parsing_layout": return L("Reading the layout and text")
        case "merge": return L("Building the template")
        case "validate": return L("Comparing it with your document")
        case "refine": return L("Fixing small differences")
        case "templatize": return L("Adding the fillable fields")
        case "": return L("Starting…")
        default: return step.replacingOccurrences(of: "_", with: " ").capitalized
        }
    }
}
