import SwiftUI

/// Design tokens. Colours come from the OKLCH token file
/// (mobile/design-tokens/tokens.oklch.json → Tokens.generated.swift, see
/// oklch-uiux-design-tokens.md); these names map the app onto its semantic roles.
/// Components use `Theme.*` / `Tokens.*`, never raw hex.
enum Theme {
    /// Every token follows the iPhone's Light / Dark setting.
    enum Colors {
        /// Brand blue #2B5BC8 (the Omni logo, exact in light) — tint, primary buttons, selection.
        static let primary = Tokens.accentPrimary
        /// Pressed state / gradient end (brand L − 0.10).
        static let primaryDark = Tokens.accentStrong
        /// Lighter brand step — highlights, gradient start.
        static let accent = Tokens.accentHighlight
        /// Soft brand fill for chips / selected rows / soft buttons.
        static let primarySoft = Tokens.accentSubtle
        /// Screen background (canvas), every screen incl. Omni chat.
        static let background = Tokens.surfaceCanvas
        /// Card / list-row surface — a tonal step above the canvas (no hairline needed).
        static let card = Tokens.surfaceCard
        /// Sheets, menus, popovers.
        static let elevated = Tokens.surfaceElevated
        /// The Omni logo blue — Omni tab, "See all jobs".
        static let logoBlue = Tokens.accentPrimary
        /// Inputs, chips and tags inside a card.
        static let surfaceMuted = Tokens.surfaceSunken
        static let textPrimary = Tokens.textPrimary
        static let textSecondary = Tokens.textSecondary
        /// Quietest text (numbers, captions, chevrons) — still AA 4.5:1 on every surface.
        static let textTertiary = Tokens.textMuted
        /// Hairlines where a line is really needed (dividers, unselected chip outlines).
        static let border = Tokens.borderSubtle
        /// 1px outline on every card and tile (with a light shadow).
        static let cardBorder = Tokens.borderCard
        /// Omni working (live tool steps, thinking dots): a calmer teal, so it never reads
        /// as something to tap — brand blue stays for the user's actions.
        static let aiWorking = Tokens.aiAccent
        /// Soft panel behind Omni's live steps / thinking dots.
        static let aiWorkingFill = Tokens.aiSubtle
        /// Agent chat bubble.
        static let agentBubble = card
        /// User chat bubble.
        static let userBubble = primary

        /// Brand gradient for hero headers / Omni affordances.
        static let brandGradient = LinearGradient(
            colors: [Tokens.accentHighlight, Tokens.accentPrimary, Tokens.accentStrong],
            startPoint: .topLeading, endPoint: .bottomTrailing
        )
    }

    /// Status palette — one lightness for every hue (tokens status-*), so no status
    /// shouts over another; each reaches 4.5:1 as text on a card. Use via `StatusTone.color`.
    enum Status {
        static let blue = Tokens.statusInfo
        static let green = Tokens.statusPositive
        static let amber = Tokens.statusWarning
        static let red = Tokens.statusDanger
        static let gray = Tokens.statusNeutral
    }

    enum Radius {
        static let sm: CGFloat = 8
        static let md: CGFloat = 12
        static let lg: CGFloat = 16
        static let xl: CGFloat = 22
        static let pill: CGFloat = 999
    }

    enum Spacing {
        static let xxs: CGFloat = 2
        static let xs: CGFloat = 4
        static let sm: CGFloat = 8
        static let md: CGFloat = 12
        static let lg: CGFloat = 16
        static let xl: CGFloat = 24
        static let xxl: CGFloat = 32
    }

    enum Shadow {
        /// Soft in light mode; stronger in dark, where cards separate by fill more than shadow.
        /// Light now that every card has an outline: the border defines the edge, the shadow just lifts it.
        static let color = Color(light: 0x000000, lightOpacity: 0.04, dark: 0x000000, darkOpacity: 0.30)
        static let radius: CGFloat = 8
        static let y: CGFloat = 2
    }

    enum Fonts {
        /// Big numbers on stat cards.
        static let statValue = Font.system(.title2, design: .rounded).weight(.bold)
        static let sectionTitle = Font.headline
        static let caption = Font.caption
        static let mono = Font.system(.footnote, design: .monospaced)
    }
}

extension Color {
    /// `Color(hex: 0x7B52AE)` (sRGB, opaque).
    init(hex: UInt32, opacity: Double = 1) {
        self.init(
            .sRGB,
            red: Double((hex >> 16) & 0xFF) / 255,
            green: Double((hex >> 8) & 0xFF) / 255,
            blue: Double(hex & 0xFF) / 255,
            opacity: opacity
        )
    }
}

extension Color {
    /// A colour that follows the iPhone's Light / Dark appearance.
    init(light: UInt32, lightOpacity: Double = 1, dark: UInt32, darkOpacity: Double = 1) {
        #if canImport(UIKit)
        func ui(_ hex: UInt32, _ alpha: Double) -> UIColor {
            UIColor(red: CGFloat((hex >> 16) & 0xFF) / 255,
                    green: CGFloat((hex >> 8) & 0xFF) / 255,
                    blue: CGFloat(hex & 0xFF) / 255,
                    alpha: CGFloat(alpha))
        }
        let lightColor = ui(light, lightOpacity)
        let darkColor = ui(dark, darkOpacity)
        self.init(uiColor: UIColor { $0.userInterfaceStyle == .dark ? darkColor : lightColor })
        #else
        self.init(hex: light, opacity: lightOpacity)
        #endif
    }
}

extension ShapeStyle where Self == Color {
    /// `.foregroundStyle(.omniPrimary)`
    static var omniPrimary: Color { Theme.Colors.primary }
    static var omniSecondaryText: Color { Theme.Colors.textSecondary }
}
