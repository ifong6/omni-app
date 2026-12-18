import SwiftUI
import WebKit

/// Produces shareable PDF files for previewed documents.
@MainActor enum PDFExporter {
    enum ExportError: LocalizedError {
        case notReady
        case emptyOutput
        case renderFailed

        var errorDescription: String? {
            switch self {
            case .notReady: return "The document preview isn't ready yet."
            case .emptyOutput: return "The PDF came out empty."
            case .renderFailed: return "Couldn't create the PDF."
            }
        }
    }

    /// PDF of the rendered JSX page (`WKWebView.pdf`). Temporarily switches the
    /// page to "export mode" (white sheet, no gutters/shadow).
    static func exportWebDocument(controller: DocumentRenderController, fileName: String) async throws -> URL {
        guard controller.isRendered, let webView = controller.webView else { throw ExportError.notReady }
        await controller.run("window.OmniRenderer && window.OmniRenderer.setExportMode(true)")
        // Let the class change lay out before capturing.
        try? await Task.sleep(for: .milliseconds(120))
        let result: Result<Data, Error>
        do {
            result = .success(try await webView.pdf(configuration: WKPDFConfiguration()))
        } catch {
            result = .failure(error)
        }
        await controller.run("window.OmniRenderer && window.OmniRenderer.setExportMode(false)")
        let data = try result.get()
        guard !data.isEmpty else { throw ExportError.emptyOutput }
        return try write(data, fileName: fileName)
    }

    /// PDF of the native summary (used when there's no renderable template).
    /// Single page at A4 width (595pt), height fitted to content.
    static func exportSummary(_ summary: DocumentSummary, fileName: String) throws -> URL {
        let pageWidth: CGFloat = 595
        let content = DocumentSummaryContent(summary: summary)
            .padding(24)
            .frame(width: pageWidth)
            .background(Theme.Colors.background)
            .environment(\.colorScheme, .light)
        let renderer = ImageRenderer(content: content)
        renderer.proposedSize = ProposedViewSize(width: pageWidth, height: nil)

        let data = NSMutableData()
        var failed = false
        renderer.render { size, draw in
            var box = CGRect(origin: .zero, size: size)
            guard let consumer = CGDataConsumer(data: data as CFMutableData),
                  let context = CGContext(consumer: consumer, mediaBox: &box, nil) else {
                failed = true
                return
            }
            context.beginPDFPage(nil)
            draw(context)
            context.endPDFPage()
            context.closePDF()
        }
        guard !failed, data.length > 0 else { throw ExportError.renderFailed }
        return try write(data as Data, fileName: fileName)
    }

    /// Writes to `tmp/OmniDocuments/<name>.pdf` (overwrites).
    private static func write(_ data: Data, fileName: String) throws -> URL {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent("OmniDocuments", isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let url = directory.appendingPathComponent(sanitizedFileName(fileName)).appendingPathExtension("pdf")
        try data.write(to: url, options: .atomic)
        return url
    }

    static func sanitizedFileName(_ name: String) -> String {
        let invalid = CharacterSet(charactersIn: "/\\:?%*|\"<>\n\r\t")
        let cleaned = name.components(separatedBy: invalid).joined(separator: "-")
            .trimmingCharacters(in: .whitespacesAndNewlines.union(CharacterSet(charactersIn: ".")))
        let base = cleaned.isEmpty ? "Document" : cleaned
        return String(base.prefix(120))
    }
}

/// A file ready to hand to the share sheet.
struct ShareableFile: Identifiable, Hashable {
    let url: URL
    var id: URL { url }
}

#if os(iOS)
/// UIActivityViewController wrapper.
struct ActivityShareSheet: UIViewControllerRepresentable {
    let items: [Any]

    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: items, applicationActivities: nil)
    }

    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}
#endif
