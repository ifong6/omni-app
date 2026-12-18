import Foundation

// Lenient decoding helpers.
//
// The backend is Python (TinyDB rows, LLM-extracted values), so field types
// drift: `revision` arrives as "0" or 0, amounts as 4500 / 4500.0 / "4500",
// fields go missing or null. Models therefore implement `init(from:)` with
// these helpers, which never throw — a bad or missing field becomes `nil`
// (or the caller's default) instead of failing the whole response.

extension JSONDecoder {
    /// Shared decoder. No key strategy — models declare snake_case CodingKeys
    /// explicitly so `JSONValue` payloads keep their original keys.
    static var omni: JSONDecoder { JSONDecoder() }
}

extension JSONEncoder {
    /// Shared encoder. No key strategy (see `JSONDecoder.omni`).
    static var omni: JSONEncoder {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.withoutEscapingSlashes]
        return encoder
    }
}

/// Wraps a decode so one bad element doesn't fail a whole array.
private struct FailableDecodable<T: Decodable>: Decodable {
    let value: T?
    init(from decoder: Decoder) throws {
        value = try? T(from: decoder)
    }
}

extension KeyedDecodingContainer {
    /// Raw JSON at `key` (nil if missing). `.null` is returned as `nil`.
    func json(_ key: Key) -> JSONValue? {
        guard let value = try? decodeIfPresent(JSONValue.self, forKey: key) else { return nil }
        return value.isNull ? nil : value
    }

    /// String, or a number/bool rendered as a string.
    func lenientString(_ key: Key) -> String? {
        json(key)?.stringValue
    }

    /// Number, or a numeric string.
    func lenientDouble(_ key: Key) -> Double? {
        json(key)?.doubleValue
    }

    func lenientInt(_ key: Key) -> Int? {
        json(key)?.intValue
    }

    func lenientBool(_ key: Key) -> Bool? {
        json(key)?.boolValue
    }

    /// Any Decodable; `nil` when missing, null, or malformed.
    func lenient<T: Decodable>(_ type: T.Type, _ key: Key) -> T? {
        guard contains(key), (try? decodeNil(forKey: key)) == false else { return nil }
        return try? decode(T.self, forKey: key)
    }

    /// Array that skips malformed elements; `[]` when missing/null/not an array.
    func lenientArray<T: Decodable>(_ type: T.Type, _ key: Key) -> [T] {
        guard let items = try? decodeIfPresent([FailableDecodable<T>].self, forKey: key) else { return [] }
        return items.compactMap(\.value)
    }
}

/// A CodingKey usable for dynamic keys.
struct AnyCodingKey: CodingKey, Hashable {
    var stringValue: String
    var intValue: Int?
    init(_ string: String) { stringValue = string }
    init?(stringValue: String) { self.stringValue = stringValue }
    init?(intValue: Int) { self.stringValue = String(intValue); self.intValue = intValue }
}
