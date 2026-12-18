import SwiftUI

/// The Omni chat bar, shared by the Omni tab's composer and Home's "Ask Omni"
/// bar: a rounded multiline field with a mic (empty) / send (has text) button.
///
/// Dictation is handled here: the mic turns the field into a recording bar —
/// ✗ discard · live waveform · ■ stop (the backend transcribes; the text goes
/// into the field to review) · send right away.
struct ChatInputBar: View {
    @Binding var text: String
    var placeholder: String
    var speech: SpeechRecognizer
    var focus: FocusState<Bool>.Binding
    /// A request is running: the send buttons are disabled.
    var isBusy = false
    /// Called to send `text` (non-empty). The owner clears it.
    var onSend: () -> Void
    /// When set, a + button on the left opens these actions as a menu.
    var quickActions: [QuickAction] = []
    var onQuickAction: ((QuickAction) -> Void)? = nil

    @Environment(AppSettings.self) private var settings
    @Environment(AppEnvironment.self) private var env

    /// Circle buttons are 34pt with the same inset on every side, and the bar's
    /// corner radius = button radius + inset, so the curves are concentric.
    static let button: CGFloat = 34
    static let inset: CGFloat = 5
    static let radius: CGFloat = button / 2 + inset

    private var hasText: Bool { !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            if let error = speech.errorMessage {
                SpeechErrorBanner(message: error) { speech.errorMessage = nil }
            }
            if speech.isActive {
                recordingBar
            } else {
                field
            }
        }
    }

    // MARK: Field

    private var field: some View {
        HStack(alignment: .bottom, spacing: Theme.Spacing.sm) {
            if let onQuickAction, !quickActions.isEmpty {
                plusMenu(onQuickAction)
                    .padding(.leading, Self.inset)
                    .padding(.bottom, Self.inset)
            }
            TextField(L(placeholder), text: $text, axis: .vertical)
                .lineLimit(1...5)
                .focused(focus)
                .submitLabel(.return)
                .padding(.vertical, 10)
                // One line = exactly button + 2 × inset tall, text centered.
                .frame(minHeight: Self.button + Self.inset * 2)
                .padding(.leading, onQuickAction == nil || quickActions.isEmpty ? Theme.Spacing.lg : 0)

            Group {
                if hasText {
                    sendButton(action: onSend)
                } else {
                    CircleIconButton(
                        systemImage: "mic.fill",
                        fill: Theme.Colors.surfaceMuted,
                        foreground: Theme.Colors.textSecondary,
                        accessibility: L("Dictate"),
                        action: startDictation
                    )
                }
            }
            .padding(.trailing, Self.inset)
            .padding(.bottom, Self.inset)
        }
        .barGlass(in: RoundedRectangle(cornerRadius: Self.radius, style: .continuous))
        .contentShape(RoundedRectangle(cornerRadius: Self.radius, style: .continuous))
        .onTapGesture { focus.wrappedValue = true }
    }

    /// ✗ · waveform · ■ · send — replaces the field while dictating.
    private var recordingBar: some View {
        HStack(spacing: Theme.Spacing.sm) {
            CircleIconButton(
                systemImage: "xmark",
                fill: Theme.Colors.surfaceMuted,
                foreground: Theme.Colors.textPrimary,
                accessibility: L("Cancel recording"),
                action: cancelDictation
            )
            if speech.state == .transcribing {
                // Server fallback: the recording is being turned into text.
                HStack(spacing: Theme.Spacing.sm) {
                    ProgressView().controlSize(.small)
                    Text("Transcribing…")
                        .font(.subheadline)
                        .foregroundStyle(Theme.Colors.textSecondary)
                }
                .frame(maxWidth: .infinity, minHeight: 26)
                .accessibilityIdentifier("dictation-transcribing")
            } else {
                DictationWaveform(meter: speech.meter)
                    .frame(height: 26)
                    .padding(.horizontal, Theme.Spacing.xs)
            }
            CircleIconButton(
                systemImage: "stop.fill",
                fill: Theme.Colors.surfaceMuted,
                foreground: Theme.Colors.textPrimary,
                accessibility: L("Stop recording"),
                action: finishDictation
            )
            .disabled(speech.state != .recording)
            sendButton(action: sendDictation)
                .disabled(speech.state != .recording)
        }
        .padding(.horizontal, Self.inset)
        .padding(.vertical, Self.inset)
        .barGlass(in: RoundedRectangle(cornerRadius: Self.radius, style: .continuous))
        .transition(.opacity)
    }

    private func plusMenu(_ onSelect: @escaping (QuickAction) -> Void) -> some View {
        Menu {
            ForEach(quickActions) { action in
                Button(action.label, systemImage: action.systemImage) { onSelect(action) }
            }
        } label: {
            Image(systemName: "plus")
                .font(.system(size: 15, weight: .bold))   // same as the mic button
                .foregroundStyle(Theme.Colors.textPrimary)
                .frame(width: 34, height: 34)
                .background(Theme.Colors.surfaceMuted, in: Circle())
                .contentShape(Circle())
        }
        .accessibilityLabel("Actions")
        .accessibilityIdentifier("composer-plus")
    }

    private func sendButton(action: @escaping () -> Void) -> some View {
        CircleIconButton(
            systemImage: "arrow.right",
            fill: isBusy ? Theme.Colors.textTertiary : Theme.Colors.primary,
            accessibility: L("Send"),
            action: action
        )
        .disabled(isBusy)
    }

    // MARK: Dictation

    private func startDictation() {
        Haptics.selection()
        focus.wrappedValue = false
        let api = env.api
        Task {
            await speech.start(
                localeId: settings.speechLocale,
                transcriber: { wav, locale in
                    try await api.send(Endpoints.transcribe(wav: wav, locale: locale)).text
                }
            )
        }
    }

    private func finishDictation() {
        Haptics.tap()
        Task { useTranscript(await speech.finish()) }
    }

    /// Send straight from the recording bar (no review step).
    private func sendDictation() {
        Task {
            useTranscript(await speech.finish())
            if hasText { onSend() }
        }
    }

    private func cancelDictation() {
        Haptics.selection()
        speech.cancel()
    }

    /// Appends dictated text to the field and focuses it so the user can edit and send.
    private func useTranscript(_ dictated: String) {
        guard !dictated.isEmpty else { return }
        let base = text.trimmingCharacters(in: .whitespacesAndNewlines)
        text = base.isEmpty ? dictated : base + " " + dictated
        focus.wrappedValue = true
    }
}
