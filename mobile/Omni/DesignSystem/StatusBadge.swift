import SwiftUI

/// Small capsule badge for a status.
///
/// ```swift
/// StatusBadge(status: quotation.status)            // any StringStatus
/// StatusBadge(text: "AI fixable", tone: .accent, systemImage: "sparkles")
/// ```
struct StatusBadge: View {
    enum Size { case small, regular }

    let text: String
    let tone: StatusTone
    var systemImage: String? = nil
    var size: Size = .regular

    init(text: String, tone: StatusTone, systemImage: String? = nil, size: Size = .regular) {
        self.text = text
        self.tone = tone
        self.systemImage = systemImage
        self.size = size
    }

    init<S: StringStatus>(status: S, systemImage: String? = nil, size: Size = .regular) {
        self.init(text: status.label, tone: status.tone, systemImage: systemImage, size: size)
    }

    var body: some View {
        HStack(spacing: size == .small ? 4 : 5) {
            if let systemImage {
                Image(systemName: systemImage)
                    .font(.system(size: size == .small ? 10 : 12, weight: .semibold))
            } else {
                Circle()
                    .fill(tone.color)
                    .frame(width: size == .small ? 5 : 6, height: size == .small ? 5 : 6)
            }
            Text(L(text))
                .font(size == .small ? .caption.weight(.semibold) : .footnote.weight(.semibold))
                .lineLimit(1)
        }
        .foregroundStyle(tone.color)
        .padding(.horizontal, size == .small ? 8 : 10)
        .padding(.vertical, size == .small ? 3 : 5)
        .background(tone.color.opacity(0.12), in: Capsule())
        .fixedSize()
        .accessibilityElement(children: .combine)
        .accessibilityLabel(L(text))
    }
}
