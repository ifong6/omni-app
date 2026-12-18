import SwiftUI

/// What an icon stands for — the same colour everywhere in the app (tokens icon-*):
/// blue = quotations, teal = jobs / work, orange = invoices & bills, green = money
/// received, amber = needs attention, red = overdue only, slate = overviews / lists.
enum IconHue: Hashable, Sendable {
    case blue, teal, orange, green, amber, red, slate

    var glyph: Color {
        switch self {
        case .blue: return Tokens.iconBlue
        case .teal: return Tokens.iconTeal
        case .orange: return Tokens.iconOrange
        case .green: return Tokens.iconGreen
        case .amber: return Tokens.iconAmber
        case .red: return Tokens.iconRed
        case .slate: return Tokens.iconSlate
        }
    }

    var chip: Color {
        switch self {
        case .blue: return Tokens.iconBlueChip
        case .teal: return Tokens.iconTealChip
        case .orange: return Tokens.iconOrangeChip
        case .green: return Tokens.iconGreenChip
        case .amber: return Tokens.iconAmberChip
        case .red: return Tokens.iconRedChip
        case .slate: return Tokens.iconSlateChip
        }
    }
}

/// A coloured icon on a soft tinted rounded square (Settings-app style).
struct IconBadge: View {
    let systemName: String
    let hue: IconHue
    var size: CGFloat = 28

    var body: some View {
        Image(systemName: systemName)
            .font(.system(size: size * 0.5, weight: .semibold))
            .foregroundStyle(hue.glyph)
            .frame(width: size, height: size)
            .background(hue.chip, in: RoundedRectangle(cornerRadius: size * 0.28, style: .continuous))
            .accessibilityHidden(true)
    }
}
