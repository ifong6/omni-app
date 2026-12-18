import SwiftUI

/// App button.
///
/// ```swift
/// PrimaryButton("Mark as Sent", systemImage: "paperplane.fill", isLoading: busy) { ... }
/// PrimaryButton("Reject", style: .destructive) { ... }
/// PrimaryButton("Preview", style: .tinted, fullWidth: false) { ... }
/// ```
struct PrimaryButton: View {
    enum Style {
        /// Solid brand blue, white text.
        case filled
        /// Light blue fill, blue text.
        case tinted
        /// White with border, dark text.
        case outline
        /// Solid red.
        case destructive
        /// Solid Omni logo blue, white text (Omni actions).
        case omni
    }

    let title: String
    var systemImage: String? = nil
    var style: Style = .filled
    var isLoading: Bool = false
    var fullWidth: Bool = true
    let action: () -> Void

    @Environment(\.isEnabled) private var isEnabled

    init(_ title: String, systemImage: String? = nil, style: Style = .filled, isLoading: Bool = false, fullWidth: Bool = true, action: @escaping () -> Void) {
        self.title = title
        self.systemImage = systemImage
        self.style = style
        self.isLoading = isLoading
        self.fullWidth = fullWidth
        self.action = action
    }

    var body: some View {
        Button {
            guard !isLoading else { return }
            Haptics.tap()
            action()
        } label: {
            HStack(spacing: Theme.Spacing.sm) {
                if isLoading {
                    ProgressView().tint(foreground)
                } else if let systemImage {
                    Image(systemName: systemImage)
                }
                Text(L(title)).lineLimit(1).minimumScaleFactor(0.75)
            }
            .font(.body.weight(.semibold))
            .foregroundStyle(foreground)
            .padding(.horizontal, Theme.Spacing.lg)
            .frame(maxWidth: fullWidth ? .infinity : nil, minHeight: 48)
            .background(background, in: RoundedRectangle(cornerRadius: cornerRadius, style: .continuous))
            .overlay {
                if style == .outline {
                    RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous)
                        .stroke(Theme.Colors.border, lineWidth: 1)
                }
            }
            .opacity(isEnabled ? 1 : 0.5)
            .contentShape(Rectangle())
        }
        .buttonStyle(PressableButtonStyle())
        .disabled(isLoading)
    }

    /// `.omni` buttons are pills (48pt tall → radius 24).
    private var cornerRadius: CGFloat { style == .omni ? 24 : Theme.Radius.md }

    private var foreground: Color {
        switch style {
        case .filled, .destructive, .omni: return .white
        case .tinted: return Theme.Colors.primary
        case .outline: return Theme.Colors.textPrimary
        }
    }

    private var background: Color {
        switch style {
        case .filled: return Theme.Colors.primary
        case .tinted: return Theme.Colors.primarySoft
        case .outline: return Theme.Colors.card
        case .destructive: return Theme.Status.red
        case .omni: return Theme.Colors.logoBlue
        }
    }
}

/// Rounded chip (quick actions, filters, attention chips).
///
/// ```swift
/// ChipButton("Create quotation", systemImage: "doc.text") { ... }
/// ChipButton("Open", isSelected: filter == .open) { filter = .open }
/// ChipButton("2 to send", systemImage: "paperplane", tint: Theme.Status.blue, count: 2) { ... }
/// ```
struct ChipButton: View {
    let title: String
    var systemImage: String? = nil
    var isSelected: Bool = false
    var tint: Color = Theme.Colors.primary
    var count: Int? = nil
    let action: () -> Void

    init(_ title: String, systemImage: String? = nil, isSelected: Bool = false, tint: Color = Theme.Colors.primary, count: Int? = nil, action: @escaping () -> Void) {
        self.title = title
        self.systemImage = systemImage
        self.isSelected = isSelected
        self.tint = tint
        self.count = count
        self.action = action
    }

    var body: some View {
        Button {
            Haptics.selection()
            action()
        } label: {
            HStack(spacing: 6) {
                if let systemImage {
                    Image(systemName: systemImage).font(.system(size: 12, weight: .semibold))
                }
                Text(L(title))
                    .font(.subheadline.weight(.medium))
                    .lineLimit(1)
                if let count {
                    Text("\(count)")
                        .font(.caption2.weight(.bold))
                        .foregroundStyle(isSelected ? tint : .white)
                        .padding(.horizontal, 6)
                        .padding(.vertical, 2)
                        .background(isSelected ? Color.white : tint, in: Capsule())
                }
            }
            .foregroundStyle(isSelected ? Color.white : tint)
            .padding(.horizontal, Theme.Spacing.md)
            .padding(.vertical, Theme.Spacing.sm)
            .background(isSelected ? tint : Theme.Colors.card, in: Capsule())
            .overlay(Capsule().stroke(isSelected ? Color.clear : tint.opacity(0.25), lineWidth: 1))
            .contentShape(Capsule())
        }
        .buttonStyle(PressableButtonStyle())
    }
}

/// Subtle scale-down on press.
struct PressableButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.97 : 1)
            .opacity(configuration.isPressed ? 0.9 : 1)
            .animation(.easeOut(duration: 0.15), value: configuration.isPressed)
    }
}
