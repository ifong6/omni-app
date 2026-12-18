import Foundation

/// A `multipart/form-data` body.
///
/// ```swift
/// var form = MultipartFormData()
/// form.addFile(name: "file", fileName: "statement.xlsx", mimeType: MultipartFormData.xlsxMimeType, data: bytes)
/// form.addField(name: "user_id", value: userId)
/// ```
struct MultipartFormData: Sendable {
    static let xlsxMimeType = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    static let xlsMimeType = "application/vnd.ms-excel"
    static let pdfMimeType = "application/pdf"

    struct Part: Sendable {
        var name: String
        var fileName: String?
        var mimeType: String?
        var data: Data
    }

    let boundary: String
    private(set) var parts: [Part] = []

    init(boundary: String = "omni-\(UUID().uuidString)") {
        self.boundary = boundary
    }

    var contentType: String { "multipart/form-data; boundary=\(boundary)" }

    mutating func addField(name: String, value: String) {
        parts.append(Part(name: name, fileName: nil, mimeType: nil, data: Data(value.utf8)))
    }

    mutating func addFile(name: String, fileName: String, mimeType: String, data: Data) {
        parts.append(Part(name: name, fileName: fileName, mimeType: mimeType, data: data))
    }

    /// Guesses a MIME type from a file extension.
    static func mimeType(forFileName fileName: String) -> String {
        switch (fileName as NSString).pathExtension.lowercased() {
        case "xlsx": return xlsxMimeType
        case "xls": return xlsMimeType
        case "pdf": return pdfMimeType
        case "png": return "image/png"
        case "jpg", "jpeg": return "image/jpeg"
        case "csv": return "text/csv"
        default: return "application/octet-stream"
        }
    }

    /// Encoded body bytes.
    func encoded() -> Data {
        var body = Data()
        let crlf = "\r\n"
        for part in parts {
            body.append(Data("--\(boundary)\(crlf)".utf8))
            var disposition = "Content-Disposition: form-data; name=\"\(Self.escape(part.name))\""
            if let fileName = part.fileName {
                disposition += "; filename=\"\(Self.escape(fileName))\""
            }
            body.append(Data("\(disposition)\(crlf)".utf8))
            if let mimeType = part.mimeType {
                body.append(Data("Content-Type: \(mimeType)\(crlf)".utf8))
            }
            body.append(Data(crlf.utf8))
            body.append(part.data)
            body.append(Data(crlf.utf8))
        }
        body.append(Data("--\(boundary)--\(crlf)".utf8))
        return body
    }

    private static func escape(_ value: String) -> String {
        value.replacingOccurrences(of: "\"", with: "%22").replacingOccurrences(of: "\r\n", with: " ")
    }
}
