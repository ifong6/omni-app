import Foundation

/// A recursive, lossless representation of arbitrary JSON.
///
/// Used wherever the backend returns free-form payloads (agent `result`,
/// template `data` props, schemas, reconciliation `issue_breakdown`, …).
///
/// IMPORTANT: object keys are preserved exactly as the server sent them.
/// That is why `JSONDecoder.omni` does NOT use `.convertFromSnakeCase` —
/// that strategy would also rewrite the keys inside `JSONValue.object`
/// (e.g. template props `customer_name` → `customerName`), breaking the
/// JSX renderer. Models declare explicit snake_case `CodingKeys` instead.
enum JSONValue: Codable, Hashable, Sendable {
    case string(String)
    case number(Double)
    case bool(Bool)
    case object([String: JSONValue])
    case array([JSONValue])
    case null

    // MARK: Codable

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if container.decodeNil() {
            self = .null
        } else if let value = try? container.decode(Bool.self) {
            self = .bool(value)
        } else if let value = try? container.decode(Double.self) {
            self = .number(value)
        } else if let value = try? container.decode(String.self) {
            self = .string(value)
        } else if let value = try? container.decode([JSONValue].self) {
            self = .array(value)
        } else if let value = try? container.decode([String: JSONValue].self) {
            self = .object(value)
        } else {
            throw DecodingError.dataCorruptedError(in: container, debugDescription: "Unsupported JSON value")
        }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case .string(let v): try container.encode(v)
        case .number(let v): try container.encode(v)
        case .bool(let v): try container.encode(v)
        case .object(let v): try container.encode(v)
        case .array(let v): try container.encode(v)
        case .null: try container.encodeNil()
        }
    }

    // MARK: Subscripts

    subscript(key: String) -> JSONValue? {
        if case .object(let dict) = self { return dict[key] }
        return nil
    }

    subscript(index: Int) -> JSONValue? {
        if case .array(let arr) = self, arr.indices.contains(index) { return arr[index] }
        return nil
    }

    // MARK: Accessors

    /// String form of scalars: strings as-is, numbers without a trailing `.0`
    /// when integral, bools as "true"/"false". `nil` for null/object/array.
    var stringValue: String? {
        switch self {
        case .string(let v): return v
        case .number(let v):
            if v.rounded() == v, abs(v) < 1e15 { return String(Int64(v)) }
            return String(v)
        case .bool(let v): return v ? "true" : "false"
        default: return nil
        }
    }

    /// Numbers, or strings that parse as numbers (e.g. "4500.00").
    var doubleValue: Double? {
        switch self {
        case .number(let v): return v
        case .string(let s): return Double(s.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: ",", with: ""))
        case .bool(let b): return b ? 1 : 0
        default: return nil
        }
    }

    var intValue: Int? {
        guard let d = doubleValue, d.isFinite else { return nil }
        return Int(d)
    }

    var boolValue: Bool? {
        switch self {
        case .bool(let b): return b
        case .number(let n): return n != 0
        case .string(let s):
            switch s.lowercased() {
            case "true", "yes", "1": return true
            case "false", "no", "0": return false
            default: return nil
            }
        default: return nil
        }
    }

    var objectValue: [String: JSONValue]? {
        if case .object(let v) = self { return v }
        return nil
    }

    var arrayValue: [JSONValue]? {
        if case .array(let v) = self { return v }
        return nil
    }

    var isNull: Bool {
        if case .null = self { return true }
        return false
    }

    /// JavaScript-style truthiness (used when porting frontend `a || b` logic).
    var isTruthy: Bool {
        switch self {
        case .null: return false
        case .bool(let b): return b
        case .number(let n): return n != 0 && !n.isNaN
        case .string(let s): return !s.isEmpty
        case .object, .array: return true
        }
    }

    // MARK: Foundation bridging

    /// Converts to Foundation types (`NSNull`, `String`, `Double`, `Bool`, `[String: Any]`, `[Any]`).
    var anyValue: Any {
        switch self {
        case .string(let v): return v
        case .number(let v): return v
        case .bool(let v): return v
        case .object(let v): return v.mapValues { $0.anyValue }
        case .array(let v): return v.map { $0.anyValue }
        case .null: return NSNull()
        }
    }

    /// Builds a JSONValue from `JSONSerialization` output.
    init(any value: Any?) {
        switch value {
        case nil, is NSNull: self = .null
        case let v as String: self = .string(v)
        case let v as NSNumber:
            // NSNumber bridges both Bool and numbers; distinguish via objCType.
            if CFGetTypeID(v) == CFBooleanGetTypeID() { self = .bool(v.boolValue) } else { self = .number(v.doubleValue) }
        case let v as [String: Any]: self = .object(v.mapValues { JSONValue(any: $0) })
        case let v as [Any]: self = .array(v.map { JSONValue(any: $0) })
        case let v?: self = .string(String(describing: v))
        }
    }

    /// Parses a JSON string. Returns `nil` when it isn't valid JSON.
    /// Accepts top-level scalars (e.g. `"\"hi\""`, `"123"`), like `JSON.parse`.
    static func parse(_ string: String) -> JSONValue? {
        guard let data = string.data(using: .utf8) else { return nil }
        return try? JSONDecoder().decode(JSONValue.self, from: data)
    }

    /// Serialized JSON text (compact by default). Mirrors `JSON.stringify`.
    func jsonString(pretty: Bool = false) -> String {
        let encoder = JSONEncoder()
        encoder.outputFormatting = pretty ? [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes] : [.withoutEscapingSlashes]
        guard let data = try? encoder.encode(self), let text = String(data: data, encoding: .utf8) else { return "null" }
        return text
    }

    /// Pretty-printed JSON, for debug/detail views.
    var prettyString: String { jsonString(pretty: true) }
}

// MARK: - Literals

extension JSONValue: ExpressibleByStringLiteral, ExpressibleByIntegerLiteral, ExpressibleByFloatLiteral,
    ExpressibleByBooleanLiteral, ExpressibleByArrayLiteral, ExpressibleByDictionaryLiteral, ExpressibleByNilLiteral {
    init(stringLiteral value: String) { self = .string(value) }
    init(integerLiteral value: Int) { self = .number(Double(value)) }
    init(floatLiteral value: Double) { self = .number(value) }
    init(booleanLiteral value: Bool) { self = .bool(value) }
    init(arrayLiteral elements: JSONValue...) { self = .array(elements) }
    init(dictionaryLiteral elements: (String, JSONValue)...) {
        self = .object(Dictionary(elements, uniquingKeysWith: { _, last in last }))
    }
    init(nilLiteral: ()) { self = .null }
}
