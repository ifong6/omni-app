import SwiftUI

/// White rounded card: 1px outline + a light shadow.
struct CardModifier: ViewModifier {
    var padding: CGFloat = Theme.Spacing.lg
    var cornerRadius: CGFloat = Theme.Radius.lg

    func body(content: Content) -> some View {
        content
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.Colors.card, in: RoundedRectangle(cornerRadius: cornerRadius, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: cornerRadius, style: .continuous)
                .strokeBorder(Theme.Colors.cardBorder, lineWidth: 1))
            .shadow(color: Theme.Shadow.color, radius: Theme.Shadow.radius, x: 0, y: Theme.Shadow.y)
    }
}

extension View {
    /// Wraps the view in a card: `.cardStyle()` / `.cardStyle(padding: 12)`.
    func cardStyle(padding: CGFloat = Theme.Spacing.lg, cornerRadius: CGFloat = Theme.Radius.lg) -> some View {
        modifier(CardModifier(padding: padding, cornerRadius: cornerRadius))
    }

    /// Standard screen background (#F5F6FA) extending under safe areas.
    func omniScreenBackground() -> some View {
        background(Theme.Colors.background.ignoresSafeArea())
    }
}

/// Section title row with an optional trailing action ("See all").
struct SectionHeader: View {
    let title: String
    var actionTitle: String? = nil
    var action: (() -> Void)? = nil

    init(_ title: String, actionTitle: String? = nil, action: (() -> Void)? = nil) {
        self.title = title
        self.actionTitle = actionTitle
        self.action = action
    }

    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(L(title))
                .font(Theme.Fonts.sectionTitle)
                .foregroundStyle(Theme.Colors.textPrimary)
            Spacer()
            if let actionTitle, let action {
                Button(L(actionTitle), action: action)
                    .font(.subheadline.weight(.medium))
                    .tint(Theme.Colors.primary)
            }
        }
    }
}
