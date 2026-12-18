import Foundation

/// Build-time secrets injected into Info.plist from `Config/Secrets.xcconfig`
/// (see `Config/Secrets.example.xcconfig`). Both are optional — when missing,
/// `isSupabaseConfigured` is false and the app runs in auth-bypass mode.
enum Secrets {
    /// e.g. `https://xyz.supabase.co`
    static var supabaseURL: URL? {
        guard let raw = value(for: "SUPABASE_URL") else { return nil }
        return URL(string: raw)
    }

    static var supabaseAnonKey: String? {
        value(for: "SUPABASE_ANON_KEY")
    }

    static var isSupabaseConfigured: Bool {
        supabaseURL != nil && supabaseAnonKey != nil
    }

    private static func value(for key: String) -> String? {
        guard let raw = Bundle.main.object(forInfoDictionaryKey: key) as? String else { return nil }
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        // Unresolved build variables look like "$(SUPABASE_URL)".
        guard !trimmed.isEmpty, !trimmed.hasPrefix("$(") else { return nil }
        return trimmed
    }
}
