import Foundation

// New-template upload (Flask :5001, backend/feature/batch_upload/routes.py).
// Same three stages as the web Library page (frontend/src/pages/Library.jsx):
//   1. POST /api/upload/detect    file → detected doc type, numbering, suggested name
//   2. POST /api/upload/complete  confirm name (+ numbering) → template pipeline starts
//   3. GET  /api/upload/status/{batch_id}  poll until completed / failed

/// `POST /api/upload/detect` → `{batch_id, jobs: [...], errors?}`.
struct TemplateDetectResponse: Decodable, Sendable {
    var batchId: String
    var jobs: [DetectedTemplateJob]

    enum CodingKeys: String, CodingKey { case batchId = "batch_id", jobs }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        batchId = try c.decode(String.self, forKey: .batchId)
        jobs = c.lenientArray(DetectedTemplateJob.self, .jobs)
    }
}

struct DetectedTemplateJob: Decodable, Sendable, Hashable {
    var jobId: String
    var detectedDocType: String
    var suggestedTemplateName: String
    var originalFilename: String?
    /// `{field_key: rule}` — each rule has `format_pattern`, `example_value`,
    /// `segments`, `explanation`. Passed back unchanged on confirm.
    var detectedNumbering: [String: JSONValue]

    enum CodingKeys: String, CodingKey {
        case jobId = "job_id", detectedDocType = "detected_doc_type"
        case suggestedTemplateName = "suggested_template_name"
        case originalFilename = "original_filename", detectedNumbering = "detected_numbering"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        jobId = try c.decode(String.self, forKey: .jobId)
        detectedDocType = (try? c.decode(String.self, forKey: .detectedDocType)) ?? "quotation"
        suggestedTemplateName = (try? c.decode(String.self, forKey: .suggestedTemplateName)) ?? ""
        originalFilename = try? c.decode(String.self, forKey: .originalFilename)
        detectedNumbering = (try? c.decode([String: JSONValue].self, forKey: .detectedNumbering)) ?? [:]
    }

    /// The first numbering rule (what the web confirms), if any.
    var numberingRule: JSONValue? {
        detectedNumbering.sorted { $0.key < $1.key }.lazy.map(\.value).first { $0 != .null }
    }

    /// e.g. "Q-JCP-26-01-1" (the number found on the sample).
    var numberingExample: String? { numberingRule?["example_value"]?.stringValue?.nonEmpty }
    /// e.g. "Q-{job_ref}-{year}-{sequence:2d}".
    var numberingPattern: String? { numberingRule?["format_pattern"]?.stringValue?.nonEmpty }
    var numberingExplanation: String? { numberingRule?["explanation"]?.stringValue?.nonEmpty }
}

/// `POST /api/upload/complete` body.
struct TemplateCompleteRequest: Encodable, Sendable {
    struct Job: Encodable, Sendable {
        var jobId: String
        var templateName: String
        var numbering: JSONValue?

        enum CodingKeys: String, CodingKey {
            case jobId = "job_id", templateName = "template_name", numbering
        }
    }

    var batchId: String
    var jobs: [Job]

    enum CodingKeys: String, CodingKey { case batchId = "batch_id", jobs }
}

/// `GET /api/upload/status/{batch_id}`.
struct TemplateBatchStatus: Decodable, Sendable {
    struct Job: Decodable, Sendable {
        var jobId: String
        var docType: String?
        var status: String
        var currentStep: String?
        var error: String?

        enum CodingKeys: String, CodingKey {
            case jobId = "job_id", docType = "doc_type", status, currentStep = "current_step", error
        }
    }

    var status: String
    var jobs: [Job]

    enum CodingKeys: String, CodingKey { case status, jobs }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        status = (try? c.decode(String.self, forKey: .status)) ?? "running"
        jobs = c.lenientArray(Job.self, .jobs)
    }

    var isFinished: Bool { ["completed", "completed_with_errors", "failed"].contains(status) }
    var isSuccess: Bool { status == "completed" }
}
