import Foundation

// Flask :5001 — backend/api/controllers/template_controller.py (blueprint prefix /api).
// Errors come back as `{"error": "..."}` → `APIError.http`.

extension Endpoints {
    /// `GET /api/templates?doc_type=` — template files in template_storage/{doc_type}.
    static func templates(docType: TemplateDocType = .quotation) -> Endpoint<TemplatesResponse> {
        Endpoint(service: .flask, method: .get, path: "/api/templates",
                 query: [URLQueryItem(name: "doc_type", value: docType.rawValue)])
    }

    /// `GET /api/templates/{name}/preview?doc_type=` — JSX + schema + layout adjustments.
    /// `name` is the file stem (may contain spaces / CJK; encoded here).
    static func templatePreview(name: String, docType: String) -> Endpoint<TemplatePreview> {
        Endpoint(service: .flask, method: .get,
                 path: "/api/templates/\(segment(name))/preview",
                 query: [URLQueryItem(name: "doc_type", value: docType)])
    }

    // MARK: New template upload (backend/feature/batch_upload/routes.py)

    /// `POST /api/upload/detect` — sample document in; detected doc type,
    /// numbering pattern and a suggested template name out. Can take ~10–60 s.
    static func uploadTemplateDetect(
        fileName: String, mimeType: String, data: Data, userId: String, docType: TemplateDocType
    ) -> Endpoint<TemplateDetectResponse> {
        var form = MultipartFormData()
        form.addFile(name: "files[]", fileName: fileName, mimeType: mimeType, data: data)
        form.addField(name: "user_id", value: userId)
        form.addField(name: "doc_type", value: docType.rawValue)
        form.addField(name: "template_source_index", value: "0")
        return Endpoint(service: .flask, method: .post, path: "/api/upload/detect",
                        body: .multipart(form), timeout: RequestTimeout.upload)
    }

    /// `POST /api/upload/complete` — confirm the name / numbering; starts the template pipeline.
    static func uploadTemplateComplete(_ request: TemplateCompleteRequest) -> Endpoint<EmptyResponse> {
        Endpoint(service: .flask, method: .post, path: "/api/upload/complete", body: .json(request))
    }

    /// `GET /api/upload/status/{batch_id}` — pipeline progress.
    static func uploadTemplateStatus(batchId: String) -> Endpoint<TemplateBatchStatus> {
        Endpoint(service: .flask, method: .get, path: "/api/upload/status/\(segment(batchId))")
    }

    /// `GET /api/health` on :5001.
    static func flaskHealth() -> Endpoint<JSONValue> {
        Endpoint(service: .flask, method: .get, path: "/api/health", timeout: 5)
    }
}
