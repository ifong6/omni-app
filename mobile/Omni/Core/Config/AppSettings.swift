import Foundation
import Observation

/// User-editable settings, persisted in `UserDefaults`.
///
/// On the simulator `127.0.0.1` reaches the Mac's backend. A physical device
/// defaults to the Mac's LAN IP (`devMacHost`); change it there if the Mac's
/// address changes, or override it in Profile → Server Settings. The servers
/// must listen on all interfaces (`startb.sh` does, BIND_HOST=0.0.0.0).
@MainActor
@Observable
final class AppSettings {
    /// The Mac running the backend, as seen from the iPhone on the same Wi-Fi.
    static let devMacHost = "10.0.0.192"
    #if targetEnvironment(simulator)
    static let defaultHost = "127.0.0.1"
    #else
    static let defaultHost = devMacHost
    #endif
    static let defaultMainBaseURL = "http://\(defaultHost):8000"
    static let defaultFlaskBaseURL = "http://\(defaultHost):5001"
    static let defaultVoiceBaseURL = "http://\(defaultHost):8010"
    static let defaultSpeechLocale = "zh-HK"

    /// Speech locales offered in Profile.
    static let supportedSpeechLocales: [(id: String, name: String)] = [
        ("zh-HK", "Cantonese (Hong Kong)"),
        ("en-US", "English (US)"),
        ("zh-CN", "Mandarin (Simplified)"),
        ("zh-TW", "Mandarin (Traditional)"),
    ]

    private enum Keys {
        static let mainBaseURL = "omni.settings.mainBaseURL"
        static let flaskBaseURL = "omni.settings.flaskBaseURL"
        static let voiceBaseURL = "omni.settings.voiceBaseURL"
        static let authBypass = "omni.settings.authBypass"
        static let devUserId = "omni.settings.devUserId"
        static let speechLocale = "omni.settings.speechLocale"
        static let appLanguage = "omni.settings.appLanguage"
        static let lastRunId = "omni.settings.lastRunId"
    }

    @ObservationIgnored private let defaults: UserDefaults

    /// FastAPI orchestrator / dashboard / reconciliation (`:8000`).
    var mainBaseURL: String { didSet { defaults.set(mainBaseURL, forKey: Keys.mainBaseURL) } }
    /// Flask legacy API — templates (`:5001`).
    var flaskBaseURL: String { didSet { defaults.set(flaskBaseURL, forKey: Keys.flaskBaseURL) } }
    /// Voice agent (`:8010`).
    var voiceBaseURL: String { didSet { defaults.set(voiceBaseURL, forKey: Keys.voiceBaseURL) } }
    /// Skip Supabase login (matches web `AUTH_BYPASS=true`). Default `true`.
    var authBypass: Bool { didSet { defaults.set(authBypass, forKey: Keys.authBypass) } }
    /// Stable per-install UUID used as `user_id` while auth is bypassed.
    private(set) var devUserId: String
    /// BCP-47 locale for on-device dictation (`zh-HK` / `en-US`).
    var speechLocale: String { didSet { defaults.set(speechLocale, forKey: Keys.speechLocale) } }
    /// App display language (Profile → Language). Follows the device until chosen.
    var appLanguage: AppLanguage {
        didSet {
            defaults.set(appLanguage.rawValue, forKey: Keys.appLanguage)
            AppLanguage.apply(appLanguage)
        }
    }
    /// Last reconciliation run (from seed-demo). Cleared when the backend returns 404.
    var lastRunId: String? {
        didSet {
            if let lastRunId { defaults.set(lastRunId, forKey: Keys.lastRunId) } else { defaults.removeObject(forKey: Keys.lastRunId) }
        }
    }

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        mainBaseURL = Self.saved(defaults, Keys.mainBaseURL) ?? Self.defaultMainBaseURL
        flaskBaseURL = Self.saved(defaults, Keys.flaskBaseURL) ?? Self.defaultFlaskBaseURL
        voiceBaseURL = Self.saved(defaults, Keys.voiceBaseURL) ?? Self.defaultVoiceBaseURL
        authBypass = defaults.object(forKey: Keys.authBypass) as? Bool ?? true
        speechLocale = defaults.string(forKey: Keys.speechLocale) ?? Self.defaultSpeechLocale
        let language = defaults.string(forKey: Keys.appLanguage).flatMap(AppLanguage.init(rawValue:)) ?? .systemDefault
        appLanguage = language
        AppLanguage.apply(language)
        lastRunId = defaults.string(forKey: Keys.lastRunId)
        if let existing = defaults.string(forKey: Keys.devUserId), !existing.isEmpty {
            devUserId = existing
        } else {
            let generated = UUID().uuidString.lowercased()
            defaults.set(generated, forKey: Keys.devUserId)
            devUserId = generated
        }
    }

    /// Base URL string for `service`.
    func baseURL(for service: Service) -> String {
        switch service {
        case .main: return mainBaseURL
        case .flask: return flaskBaseURL
        case .voice: return voiceBaseURL
        }
    }

    func setBaseURL(_ value: String, for service: Service) {
        let trimmed = value.trimmingCharacters(in: .whitespacesAndNewlines)
        switch service {
        case .main: mainBaseURL = trimmed
        case .flask: flaskBaseURL = trimmed
        case .voice: voiceBaseURL = trimmed
        }
    }

    static func defaultBaseURL(for service: Service) -> String {
        switch service {
        case .main: return defaultMainBaseURL
        case .flask: return defaultFlaskBaseURL
        case .voice: return defaultVoiceBaseURL
        }
    }

    /// A saved server URL. On a phone, a saved 127.0.0.1 / localhost (left from
    /// an older build) can never reach the Mac, so it falls back to the default.
    private static func saved(_ defaults: UserDefaults, _ key: String) -> String? {
        guard let url = defaults.string(forKey: key), !url.isEmpty else { return nil }
        #if !targetEnvironment(simulator)
        if url.contains("127.0.0.1") || url.contains("localhost") { return nil }
        #endif
        return url
    }

    /// Sets all three URLs to `host` with the default ports (e.g. "192.168.1.20").
    func applyHost(_ host: String) {
        let clean = host.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty else { return }
        mainBaseURL = "http://\(clean):8000"
        flaskBaseURL = "http://\(clean):5001"
        voiceBaseURL = "http://\(clean):8010"
    }

    /// Replaces the dev user id with a fresh UUID. Takes effect immediately
    /// (`AuthService.currentUserId` reads it live while auth is bypassed).
    func regenerateDevUserId() {
        let generated = UUID().uuidString.lowercased()
        defaults.set(generated, forKey: Keys.devUserId)
        devUserId = generated
    }

    /// Restores default server URLs (keeps devUserId and other settings).
    func resetServerURLs() {
        mainBaseURL = Self.defaultMainBaseURL
        flaskBaseURL = Self.defaultFlaskBaseURL
        voiceBaseURL = Self.defaultVoiceBaseURL
    }
}
