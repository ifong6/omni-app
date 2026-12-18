import SwiftUI

// Home building blocks. OWNER: Wave 2 Agent A.

// MARK: - Ask Omni

/// The Omni chat bar outside the Omni tab (Home, job page) — the same
/// `ChatInputBar` (+ menu, mic, dictation, send). Sending or picking an action
/// opens Omni (it slides up and fades in) and runs it there.
struct AskOmniField: View {
    /// Job / quotation the question is about (job page).
    var context: FinanceContext? = nil
    var placeholder = "Ask Omni anything…"

    @Environment(AppRouter.self) private var router
    @Environment(ChatStore.self) private var chat
    @State private var text = ""
    @State private var speech = SpeechRecognizer()
    @FocusState private var focused: Bool

    var body: some View {
        ChatInputBar(
            text: $text,
            placeholder: placeholder,
            speech: speech,
            focus: $focused,
            onSend: submit,
            quickActions: chat.quickActions,
            onQuickAction: { router.runQuickAction($0, context: context) }
        )
        .onDisappear { speech.stop() }
        .task { if chat.quickActions.isEmpty { await chat.loadQuickActions() } }
    }

    private func submit() {
        let value = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty else { return }
        text = ""
        focused = false
        Haptics.tap()
        router.sendToChat(value, context: context)
    }
}

// MARK: - Year menu

struct YearMenu: View {
    @Binding var year: Int
    var isLoading = false

    var body: some View {
        Menu {
            Picker("Year", selection: $year) {
                ForEach(HomeViewModel.availableYears, id: \.self) { y in
                    Text(verbatim: "\(y)").tag(y)
                }
            }
        } label: {
            HStack(spacing: Theme.Spacing.xs) {
                if isLoading { ProgressView().controlSize(.mini) }
                Text(verbatim: "\(year)")
                Image(systemName: "chevron.up.chevron.down").font(.caption2.weight(.semibold))
            }
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(Theme.Colors.textPrimary)
            .padding(.horizontal, Theme.Spacing.md)
            .padding(.vertical, 6)
            .background(Theme.Colors.card, in: Capsule())
            .shadow(color: Theme.Shadow.color, radius: Theme.Shadow.radius, x: 0, y: Theme.Shadow.y)
        }
        .accessibilityLabel(L("Year %lld", year))
    }
}

// MARK: - Stats grid

struct HomeStatsGrid: View {
    let summary: HomeSummary?
    let year: Int
    @Environment(\.dynamicTypeSize) private var dynamicType

    private var columns: [GridItem] {
        let count = dynamicType.isAccessibilitySize ? 1 : 2
        return Array(repeating: GridItem(.flexible(), spacing: Theme.Spacing.sm + 2, alignment: .top), count: count)
    }

    var body: some View {
        let s = summary
        let vsPrior = s?.compare.map(Self.comparisonText) ?? L("vs %lld", year - 1)
        LazyVGrid(columns: columns, spacing: Theme.Spacing.sm + 2) {
            StatCard(
                title: "Jobs",
                value: Formatters.number(Double(s?.jobs.total ?? 0)),
                subtitle: L("%lld active · %lld pending", s?.jobs.active ?? 0, s?.jobs.pending ?? 0),
                systemImage: "briefcase.fill",
                tint: Theme.Colors.textPrimary,
                hue: .teal,
                trend: s.map { .init($0.jobs.trend, caption: Self.withPrevious(vsPrior, $0.jobs.trend)) }
            )
            StatCard(
                title: "Quotations",
                value: Formatters.number(Double(s?.quotations.total ?? 0)),
                subtitle: L("%lld to sign · %lld to send", s?.quotations.toSign ?? 0, s?.quotations.toSend ?? 0),
                systemImage: "doc.text.fill",
                tint: Theme.Colors.textPrimary,
                hue: .blue,
                trend: s.map { .init($0.quotations.trend, caption: Self.withPrevious(vsPrior, $0.quotations.trend)) }
            )
            StatCard(
                title: "Invoices",
                value: Formatters.number(Double(s?.invoices.total ?? 0)),
                subtitle: L("%lld pending · %lld overdue", s?.invoices.pending ?? 0, s?.invoices.overdue ?? 0),
                systemImage: "doc.plaintext.fill",
                tint: Theme.Colors.textPrimary,
                hue: .orange,
                trend: s.map { .init($0.invoices.trend, caption: Self.withPrevious(vsPrior, $0.invoices.trend)) }
            )
            StatCard(
                title: "Revenue",
                value: Formatters.compactCurrency(s?.revenue.total ?? 0, code: s?.revenue.currency ?? "MOP"),
                subtitle: year == HomeViewModel.currentYear ? "Year to date" : "Annual total",
                systemImage: "chart.line.uptrend.xyaxis",
                tint: Theme.Colors.textPrimary,
                hue: .green,
                trend: s.map {
                    .init($0.revenue.trend, caption: Self.withPrevious(vsPrior, $0.revenue.trend, currency: $0.revenue.currency))
                }
            )
        }
    }
}

extension HomeStatsGrid {
    /// VoiceOver: "對比 2025 年同期（…）: 4" — the comparison and last year's value.
    static func withPrevious(_ caption: String, _ trend: SummaryTrend, currency: String? = nil) -> String {
        guard let previous = trend.previous else { return caption }
        let value = currency.map { Formatters.compactCurrency(previous, code: $0) } ?? Formatters.number(previous)
        return "\(caption): \(value)"
    }

    /// "對比 2025 年同期" / "對比 2024 年全年".
    static func comparisonText(_ compare: SummaryComparison) -> String {
        compare.samePeriod ? L("vs %@ same period", String(compare.year)) : L("vs all of %@", String(compare.year))
    }
}

/// One line above the Home cards saying what every ↗/↘ % is compared against.
struct HomeComparisonCaption: View {
    let compare: SummaryComparison?
    let year: Int

    var body: some View {
        HStack(spacing: 5) {
            Image(systemName: "arrow.left.arrow.right")
                .font(.caption2.weight(.semibold))
            Text(compare.map(HomeStatsGrid.comparisonText) ?? L("vs %lld", year - 1))
                .font(.caption)
                .lineLimit(1)
                .minimumScaleFactor(0.8)
        }
        .foregroundStyle(Theme.Colors.textSecondary)
        .accessibilityLabel(L("Percentages compare with: %@", compare.map(HomeStatsGrid.comparisonText) ?? String(year - 1)))
    }
}

// MARK: - Attention chips

struct AttentionChips: View {
    /// Quotations by their next step, in order: we sign → send → the client signs back.
    let toSign: Int
    let toSend: Int
    let awaitingClient: Int
    let onSelect: () -> Void

    var body: some View {
        if toSign == 0 && toSend == 0 && awaitingClient == 0 {
            HStack(spacing: Theme.Spacing.sm) {
                Image(systemName: "checkmark.seal.fill").foregroundStyle(Theme.Status.green)
                Text("You're all caught up.")
                    .foregroundStyle(Theme.Colors.textSecondary)
            }
            .font(.subheadline)
            .frame(maxWidth: .infinity, alignment: .leading)
            .cardStyle(padding: Theme.Spacing.md)
        } else {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: Theme.Spacing.sm) {
                    // Quotation steps are blue (IconHue); waiting on the client is amber.
                    if toSign > 0 {
                        ChipButton("To sign", systemImage: "signature", tint: IconHue.blue.glyph,
                                   count: toSign, action: onSelect)
                    }
                    if toSend > 0 {
                        ChipButton("To send", systemImage: "paperplane.fill", tint: IconHue.blue.glyph,
                                   count: toSend, action: onSelect)
                    }
                    if awaitingClient > 0 {
                        ChipButton("Awaiting client", systemImage: "hourglass", tint: Theme.Status.amber,
                                   count: awaitingClient, action: onSelect)
                    }
                }
                .padding(.vertical, 2)
            }
            .scrollClipDisabled()
        }
    }
}

// MARK: - Latest job

struct LatestJobCard: View {
    let job: DashboardJob

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md + 2) {
            VStack(alignment: .leading, spacing: Theme.Spacing.sm + 2) {
                VStack(alignment: .leading, spacing: Theme.Spacing.xxs) {
                    Text(job.displayTitle)
                        .font(.headline)
                        .foregroundStyle(Theme.Colors.textPrimary)
                        .multilineTextAlignment(.leading)
                        .lineLimit(2)
                    // job no · client ←→ age
                    HStack(spacing: Theme.Spacing.sm) {
                        Text([job.jobNo, job.client?.nonEmpty].compactMap { $0 }.joined(separator: " · "))
                            .foregroundStyle(Theme.Colors.textSecondary)
                            .lineLimit(1)
                        Spacer(minLength: Theme.Spacing.sm)
                        if let date = job.createdDate {
                            Text(Formatters.relative(date))
                                .foregroundStyle(Theme.Colors.textTertiary)
                                .lineLimit(1)
                        }
                    }
                    .font(.footnote)
                }
            }

            ProgressStepper(stage: job.progress.stage, style: .bar)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .cardStyle()
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
        .accessibilityHint("Shows Overview, Quotations and Invoices for this job")
    }
}

/// Jobs after the latest one, collapsed into one card of compact rows
/// (title, job no · client, status icon). Tapping a row → `onSelect`.
struct CompactJobList: View {
    let jobs: [DashboardJob]
    let onSelect: (DashboardJob) -> Void

    var body: some View {
        VStack(spacing: 0) {
            ForEach(Array(jobs.enumerated()), id: \.element.id) { index, job in
                if index > 0 { Divider().padding(.leading, Theme.Spacing.lg) }
                Button { onSelect(job) } label: { row(job) }
                    .buttonStyle(.plain)
                    .accessibilityHint("Shows Overview, Quotations and Invoices for this job")
            }
        }
        .cardStyle(padding: 0)
    }

    private func row(_ job: DashboardJob) -> some View {
        let status = JobDisplayStatus(job: job)
        return HStack(spacing: Theme.Spacing.md) {
            VStack(alignment: .leading, spacing: 2) {
                Text(job.displayTitle)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(1)
                Text([job.jobNo, job.client?.nonEmpty].compactMap { $0 }.joined(separator: " · "))
                    .font(.caption)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .lineLimit(1)
            }
            Spacer(minLength: Theme.Spacing.sm)
            // Labelled tag, not a bare icon — the in-progress arrows alone read as "refresh".
            StatusBadge(text: status.label, tone: status.tone, size: .small)
                .fixedSize()
            Image(systemName: "chevron.right")
                .font(.caption.weight(.semibold))
                .foregroundStyle(Theme.Colors.textTertiary)
        }
        .padding(.horizontal, Theme.Spacing.lg)
        .padding(.vertical, Theme.Spacing.md)
        .contentShape(Rectangle())
    }
}

/// The edges of `count` cards stacked behind a card (notification-stack look):
/// each layer a bit narrower and lower, so the collapsed jobs peek out below.
struct StackedCardPeek: View {
    let count: Int

    var body: some View {
        ZStack(alignment: .bottom) {
            ForEach((1...max(count, 1)).reversed(), id: \.self) { layer in
                RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous)
                    .fill(layer == 1 ? Theme.Colors.card : Theme.Colors.surfaceMuted)
                    .overlay(
                        RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous)
                            .strokeBorder(Theme.Colors.border.opacity(0.9), lineWidth: 0.75)
                    )
                    .shadow(color: Theme.Shadow.color, radius: 4, x: 0, y: 2)
                    .frame(height: 40)
                    .padding(.horizontal, CGFloat(layer) * 12)
                    .offset(y: CGFloat(layer) * 8)
            }
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

/// "See all jobs" — full-width button under the latest jobs; opens the Jobs tab.
/// No total: how many jobs exist in the system isn't something the owner acts on.
struct SeeAllJobsButton: View {
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: Theme.Spacing.xs) {
                Text("See all jobs")
                Image(systemName: "arrow.right")
                    .font(.footnote.weight(.semibold))
            }
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(.white)
            .frame(maxWidth: .infinity)
            .padding(.vertical, Theme.Spacing.md)
            .background(Theme.Colors.logoBlue, in: Capsule())
            .contentShape(Capsule())
        }
        .buttonStyle(PressableButtonStyle())
        .accessibilityIdentifier("see-all-jobs")
    }
}

struct LatestJobPlaceholder: View {
    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            Text("Loading latest job title").font(.headline)
            Text("JOB-00-00 · Client").font(.footnote)
            ProgressStepper(stage: .none, style: .compact)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .cardStyle()
        .redacted(reason: .placeholder)
    }
}
