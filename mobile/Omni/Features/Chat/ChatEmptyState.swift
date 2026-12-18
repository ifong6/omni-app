import SwiftUI

/// Shown before the first message: centered logo, greeting and quick-action chips.
struct ChatEmptyState: View {
    let displayName: String?
    let quickActions: [QuickAction]
    let quickActionsError: APIError?
    let selectedIntent: String?
    /// Pills are showing above the chat bar (action and/or job context).
    var hasTags = false
    var onSelect: (QuickAction) -> Void
    var onRetry: () -> Void

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    /// Staggered reveal on a fresh chat: 1 = logo, 2 = greeting, 3 = quick actions.
    @State private var shown = 0

    var body: some View {
        // Centered welcome: blue logo, greeting, then the quick actions wrapped
        // onto rows (no sideways scrolling).
        VStack(spacing: Theme.Spacing.lg) {
            OmniLogo(size: 34)
                .opacity(shown >= 1 ? 1 : 0)
                .scaleEffect(shown >= 1 ? 1 : 0.8)

            Text(greeting)
                .font(.system(size: 30, weight: .semibold, design: .serif))
                .tracking(-0.4)
                .foregroundStyle(Theme.Colors.textPrimary)
                .multilineTextAlignment(.center)
                .lineLimit(2)
                .minimumScaleFactor(0.8)
                .opacity(shown >= 2 ? 1 : 0)
                .offset(y: shown >= 2 ? 0 : 10)

            // Chips only when the chat bar has no pills; with an action or a job
            // already attached (e.g. from a job page) they'd just compete with it.
            if hasTags {
                EmptyView()
            } else if !quickActions.isEmpty {
                FlowLayout(spacing: 6, alignment: .center, preferredRows: 2) {
                    ForEach(quickActions) { action in
                        ReplyChip(
                            title: action.label,
                            systemImage: action.systemImage,
                            isSelected: action.intent != nil && action.intent == selectedIntent,
                            small: true
                        ) { onSelect(action) }
                    }
                }
                .padding(.top, Theme.Spacing.xs)
                .opacity(shown >= 3 ? 1 : 0)
                .offset(y: shown >= 3 ? 0 : 8)
            } else if quickActionsError != nil {
                Button("Couldn't load suggestions — Retry", systemImage: "arrow.clockwise", action: onRetry)
                    .font(.footnote)
                    .foregroundStyle(Theme.Colors.textSecondary)
            }
        }
        .frame(maxWidth: .infinity)
        .task { await reveal() }
    }

    /// Logo first, then the greeting, then the chips — once per fresh chat (the state
    /// survives tab switches, so coming back to an empty chat doesn't replay it).
    private func reveal() async {
        guard shown == 0 else { return }
        if reduceMotion { shown = 3; return }
        withAnimation(.smooth(duration: 0.5)) { shown = 1 }
        try? await Task.sleep(for: .milliseconds(350))
        withAnimation(.smooth(duration: 0.5)) { shown = 2 }
        try? await Task.sleep(for: .milliseconds(300))
        withAnimation(.smooth(duration: 0.45)) { shown = 3 }
    }

    private var greeting: String {
        let hour = Calendar.current.component(.hour, from: Date())
        let base = L((5..<12).contains(hour) ? "Good morning" : (12..<18).contains(hour) ? "Good afternoon" : "Good evening")
        if let name = displayName?.nonEmpty { return L("%@, %@", base, name.prefix(1).uppercased() + name.dropFirst()) }
        return base
    }
}

/// Wrapping horizontal layout for chips (centered rows).
struct FlowLayout: Layout {
    var spacing: CGFloat = 8
    var alignment: HorizontalAlignment = .center
    /// When set, first try to split the chips (in order) into this many evenly
    /// wide rows; falls back to normal wrapping if they don't fit.
    var preferredRows: Int? = nil

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let rows = arrange(width: proposal.width ?? .infinity, subviews: subviews)
        let height = rows.map(\.height).reduce(0, +) + spacing * CGFloat(max(rows.count - 1, 0))
        let width = rows.map(\.width).max() ?? 0
        return CGSize(width: proposal.width ?? width, height: height)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var y = bounds.minY
        for row in arrange(width: bounds.width, subviews: subviews) {
            var x = alignment == .leading ? bounds.minX : bounds.minX + (bounds.width - row.width) / 2
            for index in row.indices {
                let size = subviews[index].sizeThatFits(.unspecified)
                subviews[index].place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(size))
                x += size.width + spacing
            }
            y += row.height + spacing
        }
    }

    private struct Row { var indices: [Int] = []; var width: CGFloat = 0; var height: CGFloat = 0 }

    private func arrange(width: CGFloat, subviews: Subviews) -> [Row] {
        if preferredRows == 2, let rows = twoRows(width: width, subviews: subviews) { return rows }
        var rows: [Row] = []
        var current = Row()
        for index in subviews.indices {
            let size = subviews[index].sizeThatFits(.unspecified)
            let needed = current.indices.isEmpty ? size.width : current.width + spacing + size.width
            if needed > width, !current.indices.isEmpty {
                rows.append(current)
                current = Row()
            }
            current.width = current.indices.isEmpty ? size.width : current.width + spacing + size.width
            current.height = max(current.height, size.height)
            current.indices.append(index)
        }
        if !current.indices.isEmpty { rows.append(current) }
        return rows
    }

    /// The in-order split into two rows whose wider row is narrowest, or nil
    /// when even that row is wider than `width`.
    private func twoRows(width: CGFloat, subviews: Subviews) -> [Row]? {
        let sizes = subviews.map { $0.sizeThatFits(.unspecified) }
        guard sizes.count > 2 else { return nil }
        func row(_ range: Range<Int>) -> Row {
            Row(indices: Array(range),
                width: range.map { sizes[$0].width }.reduce(0, +) + spacing * CGFloat(range.count - 1),
                height: range.map { sizes[$0].height }.max() ?? 0)
        }
        let best = (1..<sizes.count)
            .map { [row(0..<$0), row($0..<sizes.count)] }
            .min { max($0[0].width, $0[1].width) < max($1[0].width, $1[1].width) }
        guard let best, max(best[0].width, best[1].width) <= width else { return nil }
        return best
    }
}
