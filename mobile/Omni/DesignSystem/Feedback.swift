import SwiftUI

/// Centered empty state with optional action.
///
/// ```swift
/// EmptyStateView(systemImage: "briefcase", title: "No jobs yet",
///                message: "Ask Omni to create your first job.",
///                actionTitle: "New Job") { router.openChat(intent: "job:create") }
/// ```
struct EmptyStateView: View {
    let systemImage: String
    let title: String
    var message: String? = nil
    var actionTitle: String? = nil
    var action: (() -> Void)? = nil
    /// Icon color (light circle uses the same hue).
    var tint: Color = Theme.Colors.primary

    init(systemImage: String, title: String, message: String? = nil, actionTitle: String? = nil,
         tint: Color = Theme.Colors.primary, action: (() -> Void)? = nil) {
        self.systemImage = systemImage
        self.tint = tint
        self.title = title
        self.message = message
        self.actionTitle = actionTitle
        self.action = action
    }

    var body: some View {
        VStack(spacing: Theme.Spacing.md) {
            Image(systemName: systemImage)
                .font(.system(size: 30, weight: .medium))
                .foregroundStyle(tint)
                .frame(width: 64, height: 64)
                .background(tint.opacity(0.10), in: Circle())
            Text(L(title))
                .font(.headline)
                .foregroundStyle(Theme.Colors.textPrimary)
                .multilineTextAlignment(.center)
            if let message {
                Text(L(message))
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .multilineTextAlignment(.center)
            }
            if let actionTitle, let action {
                PrimaryButton(actionTitle, style: .tinted, fullWidth: false, action: action)
                    .padding(.top, Theme.Spacing.xs)
            }
        }
        .padding(Theme.Spacing.xl)
        .frame(maxWidth: .infinity)
    }
}

/// Inline error card with optional Retry.
///
/// ```swift
/// if let error { ErrorBanner(error: error) { Task { await load() } } }
/// ```
struct ErrorBanner: View {
    let message: String
    var retry: (() -> Void)? = nil
    var dismiss: (() -> Void)? = nil

    init(message: String, retry: (() -> Void)? = nil, dismiss: (() -> Void)? = nil) {
        self.message = message
        self.retry = retry
        self.dismiss = dismiss
    }

    /// Uses `error.localizedDescription` (APIError descriptions are user-friendly).
    init(error: Error, retry: (() -> Void)? = nil, dismiss: (() -> Void)? = nil) {
        self.init(message: error.localizedDescription, retry: retry, dismiss: dismiss)
    }

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Spacing.md) {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundStyle(Theme.Status.red)
                .font(.system(size: 16, weight: .semibold))
                .padding(.top, 1)
            Text(L(message))
                .font(.subheadline)
                .foregroundStyle(Theme.Colors.textPrimary)
                .frame(maxWidth: .infinity, alignment: .leading)
                .fixedSize(horizontal: false, vertical: true)
            VStack(spacing: Theme.Spacing.xs) {
                if let dismiss {
                    Button(action: dismiss) {
                        Image(systemName: "xmark").font(.caption.weight(.bold))
                    }
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .accessibilityLabel("Dismiss")
                }
                if let retry {
                    Button("Retry", action: retry)
                        .font(.subheadline.weight(.semibold))
                        .tint(Theme.Colors.primary)
                }
            }
        }
        .padding(Theme.Spacing.md)
        .background(Theme.Status.red.opacity(0.08), in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous)
                .stroke(Theme.Status.red.opacity(0.25), lineWidth: 1)
        )
    }
}

/// Centered spinner with an optional message.
struct LoadingView: View {
    var message: String? = nil

    init(_ message: String? = nil) {
        self.message = message
    }

    var body: some View {
        VStack(spacing: Theme.Spacing.md) {
            ProgressView()
                .controlSize(.large)
                .tint(Theme.Colors.primary)
            if let message {
                Text(L(message))
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textSecondary)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .padding(Theme.Spacing.xl)
    }
}
