import SwiftUI

/// Floating composer (like the web `/chat`): status chips on top, then the
/// shared `ChatInputBar` (field, mic / send, dictation recording bar).
struct ChatComposer: View {
    @Bindable var chat: ChatStore
    var speech: SpeechRecognizer
    var focus: FocusState<Bool>.Binding
    var onSend: () -> Void
    /// Runs a quick action picked from the + menu.
    var onQuickAction: ((QuickAction) -> Void)? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            statusChips
            ChatInputBar(
                text: $chat.draft,
                placeholder: placeholder,
                speech: speech,
                focus: focus,
                isBusy: chat.isLoading,
                onSend: onSend,
                quickActions: chat.quickActions,
                onQuickAction: onQuickAction
            )
        }
        .padding(.horizontal, 20)   // same side inset as the tab bar
        .padding(.top, Theme.Spacing.xs)
        .padding(.bottom, Theme.Spacing.sm)
        .animation(.snappy(duration: 0.25), value: chat.pendingIntent)
        .animation(.snappy(duration: 0.25), value: chat.financeContext)
        .animation(.snappy(duration: 0.25), value: chat.isWaitingForFeedback)
        .animation(.snappy(duration: 0.25), value: chat.coach)
    }

    // MARK: Status chips

    @ViewBuilder
    private var statusChips: some View {
        let context = chat.financeContext?.nilIfEmpty
        if chat.pendingIntent != nil || context != nil || chat.isWaitingForFeedback || chat.coach != nil {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: Theme.Spacing.sm) {
                    if let coach = chat.coach {
                        // Coach mode: messages go to the coach about this card; ✕ goes back to Omni.
                        ComposerPill(
                            title: L("Coach · %@", coach.title),
                            systemImage: "sparkles",
                            tint: Theme.Colors.aiWorking,
                            onClear: { chat.endCoach() }
                        )
                    }
                    if chat.isWaitingForFeedback {
                        ComposerPill(
                            title: "Waiting for your reply",
                            systemImage: "hourglass",
                            tint: Theme.Status.amber
                        )
                    }
                    if let intent = chat.pendingIntent {
                        ComposerPill(
                            title: Self.intentLabel(intent, quickActions: chat.quickActions),
                            systemImage: "bolt.fill",
                            tint: Theme.Colors.logoBlue,
                            onClear: { chat.clearPendingIntent() }
                        )
                    }
                    if let context {
                        ComposerPill(
                            title: Self.contextLabel(context),
                            systemImage: "briefcase.fill",
                            tint: Theme.Status.blue,
                            onClear: { chat.clearFinanceContext() }
                        )
                    }
                }
                .padding(.horizontal, Theme.Spacing.xs)
            }
            .transition(.move(edge: .bottom).combined(with: .opacity))
        }
    }

    // MARK: Field

    private var placeholder: String {
        // The live quick-action hint wins over one saved with an older chat.
        if let intent = chat.pendingIntent,
           let hint = chat.quickActions.first(where: { $0.intent == intent })?.placeholder { return hint }
        if let hint = chat.composerPlaceholder { return hint }
        if chat.coach != nil { return L("Ask about this card…") }
        if chat.isWaitingForFeedback { return L("Reply to Omni…") }
        return L("Ask Omni anything…")
    }

    // MARK: Labels

    static func intentLabel(_ intent: String, quickActions: [QuickAction]) -> String {
        if let action = quickActions.first(where: { $0.intent == intent }) { return action.label }
        let parts = intent.split(separator: ":").map { $0.replacingOccurrences(of: "_", with: " ") }
        guard parts.count == 2 else { return intent.capitalized }
        return "\(parts[1].capitalized) \(parts[0])"
    }

    static func contextLabel(_ context: FinanceContext) -> String {
        if let job = context.activeJobNo?.nonEmpty { return L("About job %@", job) }
        if let quo = context.activeQuoNo?.nonEmpty { return L("About quotation %@", quo) }
        return L("Context")
    }
}

// MARK: - Pieces

struct ComposerPill: View {
    let title: String
    let systemImage: String
    let tint: Color
    var onClear: (() -> Void)? = nil

    var body: some View {
        HStack(spacing: 6) {
            Image(systemName: systemImage)
                .font(.caption2.weight(.bold))
            Text(L(title))
                .font(.footnote.weight(.semibold))
                .lineLimit(1)
            if let onClear {
                Button(action: onClear) {
                    Image(systemName: "xmark")
                        .font(.caption2.weight(.bold))
                        .padding(4)
                        .contentShape(Circle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(L("Clear %@", title))
            }
        }
        .foregroundStyle(tint)
        .padding(.leading, 10)
        .padding(.trailing, onClear == nil ? 10 : 4)
        .padding(.vertical, 5)
        .background(tint.opacity(0.12), in: Capsule())
        .background(Theme.Colors.card, in: Capsule())
    }
}

struct CircleIconButton: View {
    let systemImage: String
    var fill: Color
    var foreground: Color = .white
    let accessibility: String
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Image(systemName: systemImage)
                .font(.system(size: 15, weight: .bold))
                .foregroundStyle(foreground)
                .frame(width: 34, height: 34)
                .background(fill, in: Circle())
                .contentShape(Circle())
        }
        .buttonStyle(PressableButtonStyle())
        .accessibilityLabel(L(accessibility))
    }
}

struct SpeechErrorBanner: View {
    let message: String
    var onDismiss: () -> Void

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Spacing.sm) {
            Image(systemName: "mic.slash.fill")
                .foregroundStyle(Theme.Status.amber)
            Text(L(message))
                .font(.footnote)
                .foregroundStyle(Theme.Colors.textPrimary)
                .frame(maxWidth: .infinity, alignment: .leading)
            Button(action: onDismiss) {
                Image(systemName: "xmark").font(.caption.weight(.bold))
            }
            .buttonStyle(.plain)
            .foregroundStyle(Theme.Colors.textSecondary)
            .accessibilityLabel("Dismiss")
        }
        .padding(Theme.Spacing.md)
        .background(Theme.Status.amber.opacity(0.12), in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
        .background(Theme.Colors.card, in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
    }
}
