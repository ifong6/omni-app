import SwiftUI
#if canImport(PencilKit)
import PencilKit
#endif

// MARK: - Model

/// One `<SignatureField fieldKey="…" label="…" />` in a template, with the
/// signature currently saved in `props.signature_map[fieldKey]`.
struct SignatureSlot: Hashable, Identifiable, Sendable {
    var id: String { fieldKey }
    var fieldKey: String
    var label: String
    /// `props["<fieldKey>_date"]`, filled by the backend when signed.
    var dateKey: String { "\(fieldKey)_date" }
    var date: String?
    /// PNG data URL, nil when unsigned.
    var imageDataURL: String?

    var isSigned: Bool { imageDataURL != nil }

    /// Only the company representative signs in the app; the customer signs
    /// the printed / sent copy. Matches backend quotation_document_service.
    var signsInApp: Bool {
        let text = (fieldKey + " " + label).lowercased()
        return text.contains("company") || label.contains("公司")
    }

    /// Slots in template order, with saved signatures from `props`.
    static func slots(jsxCode: String?, props: JSONValue?) -> [SignatureSlot] {
        guard let jsx = jsxCode, !jsx.isEmpty else { return [] }
        let object = props?.objectValue ?? [:]
        let saved = object["signature_map"]?.objectValue ?? [:]
        var seen = Set<String>()
        var slots: [SignatureSlot] = []
        for tag in matches(#"<SignatureField\b[^>]*>"#, in: jsx) {
            guard let key = attribute("fieldKey", in: tag), seen.insert(key).inserted else { continue }
            let label = attribute("label", in: tag) ?? DocumentSummary.label(for: key)
            let image = saved[key]?.stringValue.flatMap { $0.hasPrefix("data:image") ? $0 : nil }
            let date = DocumentSummary.clean(object["\(key)_date"]?.stringValue)
            slots.append(SignatureSlot(fieldKey: key, label: label, date: date, imageDataURL: image))
        }
        return slots
    }

    /// `fieldKey="x"`, `fieldKey='x'` or `fieldKey={"x"}`.
    private static func attribute(_ name: String, in tag: String) -> String? {
        let pattern = name + #"\s*=\s*\{?\s*["']([^"']+)["']"#
        guard let regex = try? NSRegularExpression(pattern: pattern),
              let m = regex.firstMatch(in: tag, range: NSRange(tag.startIndex..., in: tag)),
              let r = Range(m.range(at: 1), in: tag) else { return nil }
        return String(tag[r])
    }

    private static func matches(_ pattern: String, in text: String) -> [String] {
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return [] }
        return regex.matches(in: text, range: NSRange(text.startIndex..., in: text)).compactMap {
            Range($0.range, in: text).map { String(text[$0]) }
        }
    }

    #if canImport(UIKit)
    var image: UIImage? {
        guard let url = imageDataURL, let comma = url.firstIndex(of: ",") else { return nil }
        return Data(base64Encoded: String(url[url.index(after: comma)...])).flatMap(UIImage.init(data:))
    }
    #endif
}

// MARK: - Summary card

/// "Signatures" card at the bottom of the Summary tab: one row per signature
/// field in the template, each with a Sign button (Re-sign / Clear once signed).
struct SignatureCard: View {
    let slots: [SignatureSlot]
    var busyKey: String?
    let onSign: (SignatureSlot) -> Void
    let onClear: (SignatureSlot) -> Void
    /// Rows only (no header / card) — for a Form section, e.g. Edit Quotation.
    var embedded = false
    /// Offer "Sign again" on a signed slot (off where signing happens elsewhere).
    var allowsResign = true

    var body: some View {
        if embedded {
            ForEach(slots) { slot in row(slot) }
        } else {
            VStack(alignment: .leading, spacing: Theme.Spacing.md) {
                Label("Signatures", systemImage: "signature")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .textCase(.uppercase)

                ForEach(Array(slots.enumerated()), id: \.element.id) { index, slot in
                    if index > 0 { Divider().overlay(Theme.Colors.border) }
                    row(slot)
                }
            }
            .cardStyle()
        }
    }

    private func row(_ slot: SignatureSlot) -> some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            HStack(alignment: .center, spacing: Theme.Spacing.md) {
                VStack(alignment: .leading, spacing: Theme.Spacing.xxs) {
                    Text(slot.label)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(Theme.Colors.textPrimary)
                    statusLine(slot)
                }
                .frame(maxWidth: .infinity, alignment: .leading)

                if busyKey == slot.fieldKey {
                    ProgressView()
                } else if slot.isSigned {
                    Menu {
                        if allowsResign {
                            Button { onSign(slot) } label: { Label("Sign again", systemImage: "pencil.and.scribble") }
                        }
                        Button(role: .destructive) { onClear(slot) } label: { Label("Remove signature", systemImage: "trash") }
                    } label: {
                        Image(systemName: "ellipsis")
                            .font(.subheadline.weight(.semibold))
                            .frame(width: 34, height: 34)
                            .background(Theme.Colors.surfaceMuted, in: Circle())
                    }
                    .accessibilityLabel(L("Signature options for %@", L(slot.label)))
                    .accessibilityIdentifier("signature-menu-\(slot.fieldKey)")
                } else {
                    Button { onSign(slot) } label: {
                        Label("Sign", systemImage: "signature")
                            .font(.subheadline.weight(.semibold))
                            .padding(.horizontal, Theme.Spacing.md)
                            .padding(.vertical, Theme.Spacing.sm - 1)
                            .foregroundStyle(.white)
                            .background(Theme.Colors.primary, in: Capsule())
                    }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("signature-sign-\(slot.fieldKey)")
                }
            }
            #if canImport(UIKit)
            if let image = slot.image {
                Image(uiImage: image)
                    .resizable()
                    .scaledToFit()
                    .frame(maxWidth: .infinity, maxHeight: 72)
                    .padding(Theme.Spacing.sm)
                    .background(Color.white, in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous).stroke(Theme.Colors.border))
                    .accessibilityLabel(L("%@ signature", L(slot.label)))
            }
            #endif
        }
    }

    @ViewBuilder
    private func statusLine(_ slot: SignatureSlot) -> some View {
        if slot.isSigned {
            Label(slot.date.map { L("Signed · %@", Formatters.parseDate($0) != nil ? Formatters.date($0) : $0) } ?? L("Signed"),
                  systemImage: "checkmark.seal.fill")
                .font(.caption)
                .foregroundStyle(Theme.Status.green)
        } else {
            Text("Not signed yet")
                .font(.caption)
                .foregroundStyle(Theme.Colors.textTertiary)
        }
    }
}

// MARK: - Signature pad

/// Sheet with a drawing pad. `onSave` receives a PNG data URL (black ink on a
/// transparent background, cropped to the strokes).
struct SignaturePadSheet: View {
    let slot: SignatureSlot
    let onSave: (String) async -> String?

    @Environment(\.dismiss) private var dismiss
    #if canImport(PencilKit)
    @State private var drawing = PKDrawing()
    #endif
    @State private var isSaving = false
    @State private var error: String?

    private var isEmpty: Bool {
        #if canImport(PencilKit)
        drawing.strokes.isEmpty
        #else
        true
        #endif
    }

    var body: some View {
        NavigationStack {
            VStack(alignment: .leading, spacing: Theme.Spacing.md) {
                Text("Sign inside the box with your finger or Apple Pencil.")
                    .font(.footnote)
                    .foregroundStyle(Theme.Colors.textSecondary)

                ZStack(alignment: .bottomLeading) {
                    #if canImport(PencilKit)
                    SignatureCanvas(drawing: $drawing)
                    #endif
                    // Signing line + hint (not part of the exported image).
                    VStack(alignment: .leading, spacing: Theme.Spacing.xs) {
                        Rectangle().fill(Theme.Colors.border).frame(height: 1)
                        Text(slot.label)
                            .font(.caption)
                            .foregroundStyle(Theme.Colors.textTertiary)
                    }
                    .padding(.horizontal, Theme.Spacing.lg)
                    .padding(.bottom, Theme.Spacing.md)
                    .allowsHitTesting(false)
                }
                .frame(height: 220)
                .background(Color.white, in: RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous))
                .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous))
                .overlay(RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous).stroke(Theme.Colors.border))
                .accessibilityElement(children: .contain)
                .accessibilityIdentifier("signature-pad")

                HStack {
                    Button {
                        #if canImport(PencilKit)
                        drawing = PKDrawing()
                        #endif
                    } label: {
                        Label("Clear", systemImage: "arrow.counterclockwise")
                            .font(.subheadline)
                    }
                    .disabled(isEmpty || isSaving)
                    Spacer()
                    Text(Formatters.date(Date()))
                        .font(.footnote)
                        .foregroundStyle(Theme.Colors.textSecondary)
                }

                if let error {
                    ErrorBanner(message: error, dismiss: { self.error = nil })
                }
                Spacer(minLength: 0)
            }
            .padding(Theme.Spacing.lg)
            .omniScreenBackground()
            .navigationTitle(slot.label)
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
                            .disabled(isEmpty)
                            .accessibilityIdentifier("signature-save")
                    }
                }
            }
            .interactiveDismissDisabled(!isEmpty || isSaving)
        }
        .presentationDetents([.medium])
    }

    private func save() async {
        #if canImport(PencilKit)
        guard let dataURL = Self.pngDataURL(drawing) else {
            error = L("Couldn't read the signature. Please try again.")
            return
        }
        isSaving = true
        defer { isSaving = false }
        if let failure = await onSave(dataURL) {
            error = failure
        } else {
            dismiss()
        }
        #endif
    }

    #if canImport(PencilKit)
    /// Strokes cropped with a small margin, rendered in light mode so the ink stays black.
    static func pngDataURL(_ drawing: PKDrawing) -> String? {
        guard !drawing.strokes.isEmpty else { return nil }
        let rect = drawing.bounds.insetBy(dx: -12, dy: -12)
        var image: UIImage?
        UITraitCollection(userInterfaceStyle: .light).performAsCurrent {
            image = drawing.image(from: rect, scale: 2)
        }
        guard let png = image?.pngData() else { return nil }
        return "data:image/png;base64," + png.base64EncodedString()
    }
    #endif
}

#if canImport(PencilKit)
/// PKCanvasView with a black pen; accepts finger and pencil input.
private struct SignatureCanvas: UIViewRepresentable {
    @Binding var drawing: PKDrawing

    func makeCoordinator() -> Coordinator { Coordinator(drawing: $drawing) }

    func makeUIView(context: Context) -> PKCanvasView {
        let canvas = PKCanvasView()
        canvas.drawingPolicy = .anyInput
        canvas.tool = PKInkingTool(.pen, color: .black, width: 3)
        canvas.backgroundColor = .clear
        canvas.isOpaque = false
        canvas.overrideUserInterfaceStyle = .light
        canvas.isScrollEnabled = false
        canvas.drawing = drawing
        canvas.delegate = context.coordinator
        return canvas
    }

    func updateUIView(_ canvas: PKCanvasView, context: Context) {
        if canvas.drawing != drawing { canvas.drawing = drawing }
    }

    final class Coordinator: NSObject, PKCanvasViewDelegate {
        var drawing: Binding<PKDrawing>
        init(drawing: Binding<PKDrawing>) { self.drawing = drawing }

        func canvasViewDrawingDidChange(_ canvasView: PKCanvasView) {
            drawing.wrappedValue = canvasView.drawing
        }
    }
}
#endif
