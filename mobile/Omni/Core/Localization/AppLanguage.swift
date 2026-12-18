import Foundation
import ObjectiveC

/// The app's display language, chosen in Profile → Language (separate from
/// the dictation language). Translations live in `Resources/Localizable.xcstrings`.
///
/// Switching is live: `Bundle.main` lookups are redirected to the chosen
/// `.lproj`, the root view gets the matching `\.locale` and is rebuilt.
enum AppLanguage: String, CaseIterable, Identifiable, Sendable {
    case english = "en"
    case traditionalChinese = "zh-Hant"
    case simplifiedChinese = "zh-Hans"

    var id: String { rawValue }

    /// The language's own name, as iOS lists it ("繁體中文").
    var nativeName: String {
        switch self {
        case .english: return "English"
        case .traditionalChinese: return "繁體中文"
        case .simplifiedChinese: return "简体中文"
        }
    }

    /// English key for the name in the current language ("Traditional Chinese").
    var nameKey: String {
        switch self {
        case .english: return "English"
        case .traditionalChinese: return "Traditional Chinese"
        case .simplifiedChinese: return "Simplified Chinese"
        }
    }

    /// Locale for formatting dates and relative times.
    var locale: Locale {
        switch self {
        case .english: return Locale(identifier: "en")
        case .traditionalChinese: return Locale(identifier: "zh-Hant")
        case .simplifiedChinese: return Locale(identifier: "zh-Hans")
        }
    }

    /// Best match for the device's preferred languages (used until the user picks one).
    static var systemDefault: AppLanguage {
        for raw in Locale.preferredLanguages {
            let id = raw.lowercased()
            if id.hasPrefix("zh-hans") || id.hasPrefix("zh-cn") || id.hasPrefix("zh-sg") { return .simplifiedChinese }
            if id.hasPrefix("zh") { return .traditionalChinese }
            if id.hasPrefix("en") { return .english }
        }
        return .english
    }

    // MARK: Active language

    /// The language in effect. Set through `apply(_:)` (by `AppSettings`).
    nonisolated(unsafe) private(set) static var current: AppLanguage = .english
    nonisolated(unsafe) fileprivate static var bundle: Bundle?

    /// Redirects `Bundle.main` string lookups to `language`.
    static func apply(_ language: AppLanguage) {
        current = language
        if !swizzled {
            object_setClass(Bundle.main, LanguageBundle.self)
            swizzled = true
        }
        bundle = Bundle.main.path(forResource: language.rawValue, ofType: "lproj").flatMap(Bundle.init(path:))
    }

    nonisolated(unsafe) private static var swizzled = false
}

/// `Bundle.main`'s class after `AppLanguage.apply`: answers string lookups from
/// the chosen language's `.lproj`, falling back to the normal lookup.
private final class LanguageBundle: Bundle, @unchecked Sendable {
    override func localizedString(forKey key: String, value: String?, table tableName: String?) -> String {
        if let bundle = AppLanguage.bundle {
            return bundle.localizedString(forKey: key, value: value, table: tableName)
        }
        return super.localizedString(forKey: key, value: value, table: tableName)
    }
}

/// `key` in the app's language — for strings not passed straight to `Text`
/// (model labels, helper parameters, alerts built from `String`s).
func L(_ key: String) -> String {
    Bundle.main.localizedString(forKey: key, value: key, table: nil)
}

/// Formatted lookup: `L("%lld items added", count)`.
func L(_ format: String, _ args: CVarArg...) -> String {
    String(format: L(format), locale: AppLanguage.current.locale, arguments: args)
}
