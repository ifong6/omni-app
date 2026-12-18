import Foundation

// Template library models (Flask :5001).
// Source of truth: backend/api/controllers/template_controller.py

/// Document types the template endpoints accept (`?doc_type=`).
enum TemplateDocType: String, CaseIterable, Codable, Sendable, Identifiable {
    case quotation, invoice, receipt, purchase, others

    var id: String { rawValue }
    var label: String { L(rawValue.capitalized) }   // "Quotation" -> 報價單 (Localizable.xcstrings)

    /// The tabs the template library shows (purchase / others aren't used).
    static let libraryTypes: [TemplateDocType] = [.quotation, .invoice, .receipt]

    var systemImage: String {
        switch self {
        case .quotation: return "doc.text"
        case .invoice: return "doc.richtext"
        case .receipt: return "doc.plaintext"
        case .purchase: return "cart"
        case .others: return "doc"
        }
    }
}

/// `GET /api/templates?doc_type=` → `{"templates": [...]}`.
struct TemplatesResponse: Decodable, Sendable {
    var templates: [TemplateSummary]

    enum CodingKeys: String, CodingKey { case templates }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        templates = c.lenientArray(TemplateSummary.self, .templates)
    }
}

struct TemplateSummary: Codable, Hashable, Sendable, Identifiable {
    /// File stem (same as `name`).
    var id: String
    /// File stem — pass to `Endpoints.templatePreview(name:docType:)`.
    var name: String
    var docType: String
    /// Bytes.
    var size: Int?
    var jsxPath: String?
    var htmlPath: String?

    enum CodingKeys: String, CodingKey {
        case id, name
        case docType = "doc_type"
        case size
        case jsxPath = "jsx_path"
        case htmlPath = "html_path"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let name = c.lenientString(.name) ?? c.lenientString(.id) ?? ""
        self.name = name
        id = c.lenientString(.id) ?? name
        docType = c.lenientString(.docType) ?? "quotation"
        size = c.lenientInt(.size)
        jsxPath = c.lenientString(.jsxPath)
        htmlPath = c.lenientString(.htmlPath)
    }

    var hasJSX: Bool { jsxPath != nil }
}

/// `GET /api/templates/{name}/preview?doc_type=`.
/// Render `jsx` with props = schema defaults (see `defaultProps`).
struct TemplatePreview: Codable, Hashable, Sendable {
    var jsx: String?
    var layoutHtml: String?
    /// JSON Schema; `properties.*.default` hold the sample props.
    var schema: JSONValue?
    /// `{ "<data-layout-id>": {dx, dy} }`
    var layoutAdjustments: JSONValue?
    var docType: String
    var templateName: String

    enum CodingKeys: String, CodingKey {
        case jsx
        case layoutHtml = "layout_html"
        case schema
        case layoutAdjustments = "layout_adjustments"
        case docType = "doc_type"
        case templateName = "template_name"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        jsx = c.lenientString(.jsx)
        layoutHtml = c.lenientString(.layoutHtml)
        schema = c.json(.schema)
        layoutAdjustments = c.json(.layoutAdjustments)
        docType = c.lenientString(.docType) ?? "quotation"
        templateName = c.lenientString(.templateName) ?? ""
    }

    /// Props from `schema.properties.*.default` (mirrors frontend `extractDefaults`).
    var defaultProps: JSONValue {
        var props: [String: JSONValue] = [:]
        for (key, prop) in schema?["properties"]?.objectValue ?? [:] {
            if let value = prop["default"] { props[key] = value }
        }
        return .object(props)
    }

    /// As an `AttachedDocument` for the shared document renderer.
    var asAttachedDocument: AttachedDocument {
        AttachedDocument(id: templateName, name: templateName, docType: docType, jsxCode: jsx, data: defaultProps)
    }
}
