import SwiftUI
import PhotosUI

/// Template library (Flask `GET /api/templates?doc_type=`) with "Upload a new
/// template": take a photo / pick a photo / pick a PDF or Excel file, then the
/// detect → confirm → build flow in `TemplateUploadSheet`.
/// Web ref: `frontend/src/pages/Library.jsx` (template tabs + uploader).
struct TemplatesLibraryView: View {
    @Environment(AppEnvironment.self) private var env

    private enum LoadState {
        case idle
        case loading
        case loaded([TemplateSummary])
        case failed(APIError)
    }

    @State private var kind: TemplateDocType = .quotation
    @State private var state: LoadState = .idle
    @State private var cache: [TemplateDocType: [TemplateSummary]] = [:]
    @State private var previewSource: DocumentSource?

    // Upload
    @State private var showCamera = false
    @State private var showPhotoPicker = false
    @State private var showFileImporter = false
    @State private var photoItem: PhotosPickerItem?
    @State private var uploadFile: TemplateUploadFile?
    @State private var uploadError: String?

    var body: some View {
        List {
            Section {
                Picker("Document type", selection: $kind) {
                    ForEach(TemplateDocType.libraryTypes) { Text($0.label).tag($0) }
                }
                .pickerStyle(.segmented)
                .listRowBackground(Color.clear)
                .listRowInsets(EdgeInsets())
            }

            if let uploadError {
                Section {
                    Label(uploadError, systemImage: "exclamationmark.triangle.fill")
                        .font(.footnote)
                        .foregroundStyle(Theme.Status.red)
                }
            }

            content
        }
        #if os(iOS)
        .listStyle(.insetGrouped)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .navigationTitle("Templates")
        .toolbar {
            // Upload a new template: top-right "+" menu.
            ToolbarItem(placement: .primaryAction) {
                Menu {
                    if CameraPicker.isAvailable {
                        Button("Take Photo", systemImage: "camera") { showCamera = true }
                    }
                    Button("Choose from Photos", systemImage: "photo.on.rectangle") { showPhotoPicker = true }
                    Button("Choose File (PDF or Excel)", systemImage: "folder") { showFileImporter = true }
                } label: {
                    Label("Upload a new template", systemImage: "plus")
                }
                .accessibilityIdentifier("upload-template")
            }
        }
        .task(id: kind) { await load(force: false) }
        #if DEBUG
        // UI tests: `-OmniTemplateUploadSample <path>` starts an upload with that file
        // (the system photo picker can't be driven reliably from UI tests).
        .task {
            if let path = UserDefaults.standard.string(forKey: "OmniTemplateUploadSample"), uploadFile == nil {
                let url = URL(fileURLWithPath: path)
                if ["jpg", "jpeg", "png", "heic"].contains(url.pathExtension.lowercased()),
                   let image = UIImage(contentsOfFile: path) {
                    startUpload(TemplateUploadFile.fromImage(image))
                } else {
                    startUpload(try? TemplateUploadFile.fromFile(url))
                }
            }
        }
        #endif
        .refreshable { await load(force: true) }
        .sheet(item: $previewSource) { DocumentPreviewSheet(source: $0) }
        // Upload: choose the source, then the detect → confirm → build sheet.
        .fullScreenCover(isPresented: $showCamera) {
            CameraPicker { image in startUpload(TemplateUploadFile.fromImage(image)) }
                .ignoresSafeArea()
        }
        .photosPicker(isPresented: $showPhotoPicker, selection: $photoItem, matching: .images)
        .onChange(of: photoItem) { _, item in
            guard let item else { return }
            photoItem = nil
            Task {
                if let data = try? await item.loadTransferable(type: Data.self), let image = UIImage(data: data) {
                    startUpload(TemplateUploadFile.fromImage(image))
                } else {
                    uploadError = L("Couldn't load that photo.")
                }
            }
        }
        .fileImporter(isPresented: $showFileImporter, allowedContentTypes: TemplateUploadFile.importableTypes) { result in
            switch result {
            case .success(let url):
                do { startUpload(try TemplateUploadFile.fromFile(url)) }
                catch { uploadError = error.localizedDescription }
            case .failure(let error):
                uploadError = error.localizedDescription
            }
        }
        .sheet(item: $uploadFile) { file in
            TemplateUploadSheet(file: file, docTypeHint: kind) { docType in
                // Show the new template's type and refresh it.
                if let docType, TemplateDocType.libraryTypes.contains(docType) { kind = docType }
                cache[kind] = nil
                Task { await load(force: true) }
            }
        }
    }

    private func startUpload(_ file: TemplateUploadFile?) {
        guard let file else {
            uploadError = L("Couldn't prepare that photo.")
            return
        }
        uploadError = nil
        uploadFile = file
    }

    @ViewBuilder
    private var content: some View {
        switch state {
        case .idle, .loading:
            Section {
                LoadingView("Loading templates…")
                    .frame(maxWidth: .infinity, minHeight: 160)
                    .listRowBackground(Color.clear)
            }
        case .failed(let error):
            Section {
                ErrorBanner(error: error, retry: { Task { await load(force: true) } })
                    .listRowBackground(Color.clear)
                    .listRowInsets(EdgeInsets())
            }
        case .loaded(let templates) where templates.isEmpty:
            Section {
                EmptyStateView(
                    systemImage: kind.systemImage,
                    title: L("No %@ templates", L(kind.label).lowercased()),
                    message: "Tap + to upload a sample document and create one."
                )
                .frame(maxWidth: .infinity)
                .listRowBackground(Color.clear)
            }
        case .loaded(let templates):
            Section {
                ForEach(templates) { template in
                    Button {
                        Haptics.tap()
                        previewSource = .template(name: template.name, docType: template.docType)
                    } label: {
                        TemplateRow(template: template, systemImage: kind.systemImage)
                    }
                    .buttonStyle(.plain)
                }
            } header: {
                Text(L(templates.count == 1 ? "%lld template" : "%lld templates", templates.count))
            } footer: {
                Text("Edit template layouts on desktop.")
            }
        }
    }

    private func load(force: Bool) async {
        let current = kind
        if !force, let cached = cache[current] {
            state = .loaded(cached)
            return
        }
        // Keep the list visible during pull-to-refresh.
        if case .loaded = state, force {
        } else {
            state = .loading
        }
        do {
            let templates = try await env.api.send(Endpoints.templates(docType: current)).templates
                .sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
            cache[current] = templates
            if kind == current { state = .loaded(templates) }
        } catch {
            let apiError = APIError.wrap(error)
            guard !apiError.isCancellation, kind == current else { return }
            state = .failed(apiError)
        }
    }
}

private struct TemplateRow: View {
    let template: TemplateSummary
    let systemImage: String

    var body: some View {
        HStack(spacing: Theme.Spacing.md) {
            Image(systemName: systemImage)
                .font(.body.weight(.semibold))
                .foregroundStyle(Theme.Colors.primary)
                .frame(width: 36, height: 36)
                .background(Theme.Colors.primarySoft, in: RoundedRectangle(cornerRadius: Theme.Radius.sm, style: .continuous))
            VStack(alignment: .leading, spacing: Theme.Spacing.xxs) {
                Text(template.name)
                    .font(.body.weight(.medium))
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(2)
                HStack(spacing: Theme.Spacing.xs) {
                    if template.size != nil {
                        Text(Formatters.fileSize(template.size))
                    }
                    if !template.hasJSX {
                        Text("· no preview")
                    }
                }
                .font(.caption)
                .foregroundStyle(Theme.Colors.textSecondary)
            }
            Spacer(minLength: 0)
            Image(systemName: "chevron.right")
                .font(.caption.weight(.semibold))
                .foregroundStyle(Theme.Colors.textTertiary)
        }
        .contentShape(Rectangle())
        .padding(.vertical, Theme.Spacing.xxs)
    }
}

#if DEBUG
#Preview {
    NavigationStack { TemplatesLibraryView() }
        .omniEnvironment(.preview())
}
#endif
