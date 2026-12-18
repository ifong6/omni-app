import Foundation

/// Namespace for typed endpoint factories. One file per area:
/// `Endpoints+Agent`, `Endpoints+Dashboard`, `Endpoints+Reconcile`, `Endpoints+Templates`.
///
/// ```swift
/// let summary = try await env.api.send(Endpoints.dashboardSummary(year: 2026))
/// ```
enum Endpoints {}

extension Endpoints {
    /// Percent-encodes one path segment (see `Endpoint.encodePath`).
    static func segment(_ value: String) -> String {
        Endpoint<EmptyResponse>.encodePath(value)
    }
}
