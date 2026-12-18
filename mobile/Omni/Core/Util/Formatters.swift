import Foundation

/// Shared formatting helpers. All are main-thread-safe (formatters are
/// created per call or are immutable after setup).
enum Formatters {
    // MARK: Currency

    /// "MOP 1,234.00". `currency` defaults to MOP; nil amount → "—".
    static func currency(_ amount: Double?, code: String? = "MOP") -> String {
        guard let amount, amount.isFinite else { return "—" }
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.minimumFractionDigits = 2
        formatter.maximumFractionDigits = 2
        formatter.usesGroupingSeparator = true
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.groupingSeparator = ","
        formatter.decimalSeparator = "."
        let number = formatter.string(from: NSNumber(value: amount)) ?? String(format: "%.2f", amount)
        let code = (code?.nonEmpty ?? "MOP").uppercased()
        return "\(code) \(number)"
    }

    /// Compact amount for stat cards: "MOP 12.3K", "MOP 1.2M".
    static func compactCurrency(_ amount: Double?, code: String? = "MOP") -> String {
        guard let amount, amount.isFinite else { return "—" }
        let code = (code?.nonEmpty ?? "MOP").uppercased()
        let absValue = abs(amount)
        let sign = amount < 0 ? "-" : ""
        switch absValue {
        case 1_000_000...: return "\(code) \(sign)\(trimmed(absValue / 1_000_000))M"
        case 10_000...: return "\(code) \(sign)\(trimmed(absValue / 1_000))K"
        default: return currency(amount, code: code)
        }
    }

    private static func trimmed(_ value: Double) -> String {
        let text = String(format: "%.1f", value)
        return text.hasSuffix(".0") ? String(text.dropLast(2)) : text
    }

    /// Plain number: integral → "3", otherwise up to 2 decimals.
    static func number(_ value: Double?) -> String {
        guard let value, value.isFinite else { return "—" }
        if value.rounded() == value { return String(Int64(value)) }
        return String(format: "%.2f", value)
    }

    /// "42%" from 0…100.
    static func percent(_ value: Double) -> String {
        "\(Int(value.rounded()))%"
    }

    // MARK: Dates

    // Date formatters are thread-safe for parsing once configured.
    nonisolated(unsafe) private static let isoFractional: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return f
    }()

    // Date formatters are thread-safe for parsing once configured.
    nonisolated(unsafe) private static let isoPlain: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime]
        return f
    }()

    /// Timezone-less date-times are UTC: the backend stores record timestamps
    /// with `datetime.utcnow().isoformat()` ("2026-12-08T19:43:58.225231"; newer
    /// records carry "+00:00"). Reading them as local time put new jobs hours
    /// in the future ("in 7 hr.").
    private static let utcDateTimePatterns = [
        "yyyy-MM-dd'T'HH:mm:ss.SSSSSS",
        "yyyy-MM-dd'T'HH:mm:ss.SSS",
        "yyyy-MM-dd'T'HH:mm:ss",
        "yyyy-MM-dd HH:mm:ss.SSSSSS",
        "yyyy-MM-dd HH:mm:ss",
        "yyyy-MM-dd'T'HH:mm",
    ]

    /// Date-only values (quotation / invoice dates) are calendar days: local.
    private static let localDatePatterns = [
        "yyyy-MM-dd",
        "yyyy/MM/dd",
        "dd/MM/yyyy",
    ]

    private static let localFormatters: [DateFormatter] =
        utcDateTimePatterns.map { formatter($0, timeZone: TimeZone(identifier: "UTC")!) }
        + localDatePatterns.map { formatter($0, timeZone: .current) }

    private static func formatter(_ pattern: String, timeZone: TimeZone) -> DateFormatter {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.timeZone = timeZone
        f.dateFormat = pattern
        return f
    }

    /// Tolerant date parser: ISO 8601 with/without fractional seconds and
    /// timezone, "yyyy-MM-dd", "yyyy-MM-dd HH:mm:ss". `nil` if unparseable.
    static func parseDate(_ string: String?) -> Date? {
        guard let raw = string?.trimmingCharacters(in: .whitespacesAndNewlines), !raw.isEmpty else { return nil }
        if let d = isoFractional.date(from: raw) ?? isoPlain.date(from: raw) { return d }
        // Python can emit >3 fractional digits with a timezone; trim to milliseconds and retry.
        if let normalized = normalizeFraction(raw), let d = isoFractional.date(from: normalized) { return d }
        for formatter in localFormatters {
            if let d = formatter.date(from: raw) { return d }
        }
        return nil
    }

    private static func normalizeFraction(_ raw: String) -> String? {
        guard let dot = raw.firstIndex(of: ".") else { return nil }
        let afterDot = raw[raw.index(after: dot)...]
        let digits = afterDot.prefix { $0.isNumber }
        guard digits.count > 3 else { return nil }
        let rest = afterDot.dropFirst(digits.count)
        guard !rest.isEmpty else { return nil }
        return String(raw[..<dot]) + "." + String(digits.prefix(3)) + rest
    }

    /// "11 Oct 2026". Falls back to the raw string when unparseable, "—" when nil.
    static func date(_ string: String?) -> String {
        guard let string, !string.isEmpty else { return "—" }
        guard let d = parseDate(string) else { return string }
        return date(d)
    }

    static func date(_ date: Date) -> String {
        date.formatted(.dateTime.day().month(.abbreviated).year().locale(AppLanguage.current.locale))
    }

    /// "11 Oct 2026, 17:27".
    static func dateTime(_ date: Date) -> String {
        date.formatted(.dateTime.day().month(.abbreviated).year().hour().minute().locale(AppLanguage.current.locale))
    }

    /// "3 days ago" / "in 2 hours".
    static func relative(_ date: Date, now: Date = Date()) -> String {
        let f = RelativeDateTimeFormatter()
        f.locale = AppLanguage.current.locale
        f.unitsStyle = .short
        return f.localizedString(for: date, relativeTo: now)
    }

    /// "21h ago" (narrow units, for compact cards).
    static func relativeNarrow(_ date: Date, now: Date = Date()) -> String {
        let f = RelativeDateTimeFormatter()
        f.locale = AppLanguage.current.locale
        f.unitsStyle = .abbreviated
        return f.localizedString(for: date, relativeTo: now)
    }

    static func relative(_ string: String?) -> String {
        guard let d = parseDate(string) else { return string ?? "—" }
        return relative(d)
    }

    /// Bytes → "12 KB".
    static func fileSize(_ bytes: Int?) -> String {
        guard let bytes else { return "—" }
        return ByteCountFormatter.string(fromByteCount: Int64(bytes), countStyle: .file)
    }
}
