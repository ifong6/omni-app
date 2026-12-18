import SwiftUI

/// Dashboard stat tile: icon, title, big value, optional subtitle and trend pill.
///
/// ```swift
/// StatCard(title: "Jobs", value: "12", subtitle: "3 pending",
///          systemImage: "briefcase.fill", tint: Theme.Status.blue,
///          trend: .init(summary.jobs.trend))
/// ```
struct StatCard: View {
    struct Trend: Hashable {
        var value: Double
        var isUp: Bool
        /// Shown after the percentage, e.g. "vs last year".
        var caption: String? = "vs last year"
        /// When true, "up" is bad (red) — e.g. overdue %.
        var invertColors: Bool = false

        init(value: Double, isUp: Bool, caption: String? = "vs last year", invertColors: Bool = false) {
            self.value = value
            self.isUp = isUp
            self.caption = caption
            self.invertColors = invertColors
        }

        init(_ trend: SummaryTrend, caption: String? = "vs last year", invertColors: Bool = false) {
            self.init(value: trend.value, isUp: trend.isUp, caption: caption, invertColors: invertColors)
        }
    }

    let title: String
    let value: String
    var subtitle: String? = nil
    var systemImage: String
    var tint: Color = Theme.Colors.primary
    /// Coloured icon badge (what the card stands for); nil = plain tinted glyph.
    var hue: IconHue? = nil
    var trend: Trend? = nil

    init(title: String, value: String, subtitle: String? = nil, systemImage: String, tint: Color = Theme.Colors.primary,
         hue: IconHue? = nil, trend: Trend? = nil) {
        self.title = title
        self.value = value
        self.subtitle = subtitle
        self.systemImage = systemImage
        self.tint = tint
        self.hue = hue
        self.trend = trend
    }

    var body: some View {
        // Compact layout: icon + title + trend share one row.
        VStack(alignment: .leading, spacing: 3) {
            HStack(spacing: Theme.Spacing.xs + 2) {
                if let hue {
                    IconBadge(systemName: systemImage, hue: hue, size: 22)
                } else {
                    Image(systemName: systemImage)
                        .font(.system(size: 13, weight: .semibold))
                        .foregroundStyle(tint)
                        .frame(width: 18, height: 22)
                }
                Text(L(title))
                    .font(.footnote)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)   // shrink rather than truncate next to the trend pill
                Spacer(minLength: 0)
                if let trend { trendPill(trend) }
            }
            Text(value)
                .font(.system(.headline, design: .rounded).weight(.bold))
                .foregroundStyle(Theme.Colors.textPrimary)
                .lineLimit(1)
                .minimumScaleFactor(0.6)
                .contentTransition(.numericText())
            if let subtitle {
                Text(L(subtitle))
                    .font(.caption)
                    .foregroundStyle(Theme.Colors.textTertiary)
                    .lineLimit(1)
            }
        }
        // Compact tile so the Home overview leaves room for "Latest job".
        .padding(.horizontal, Theme.Spacing.md)
        .padding(.vertical, 11)
        .cardStyle(padding: 0)
        .accessibilityElement(children: .combine)
    }

    private func trendPill(_ trend: Trend) -> some View {
        let good = trend.invertColors ? !trend.isUp : trend.isUp
        let color = trend.value == 0 ? Theme.Status.gray : (good ? Theme.Status.green : Theme.Status.red)
        return HStack(spacing: 2) {
            Image(systemName: trend.isUp ? "arrow.up.right" : "arrow.down.right")
                .font(.system(size: 9, weight: .bold))
            Text("\(Int(trend.value.rounded()))%")
                .font(.caption2.weight(.semibold))
        }
        .foregroundStyle(color)
        .padding(.horizontal, 6)
        .padding(.vertical, 3)
        .background(color.opacity(0.12), in: Capsule())
        .fixedSize()   // never wrap "100%" onto two lines
        .accessibilityLabel("\(trend.isUp ? L("Up") : L("Down")) \(Int(trend.value.rounded())) percent \(trend.caption ?? "")")
    }
}
