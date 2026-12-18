import SwiftUI

/// Home tab. OWNER: Wave 2 Agent A.
/// Greeting, "Ask Omni" field, yearly stats (`Endpoints.dashboardSummary(year:)`),
/// attention chips + latest job (from `Endpoints.dashboardJobs()`).
struct HomeView: View {
    @Environment(AppEnvironment.self) private var env
    @Environment(AppRouter.self) private var router
    @State private var model = HomeViewModel()
    @State private var sheetJob: DashboardJob?
    @State private var moreJobsExpanded = false
    @State private var pendingRoute: AppRoute?

    var body: some View {
        ScrollView {
            // Generous gaps between Overview / Needs your attention / Latest jobs.
            VStack(alignment: .leading, spacing: Theme.Spacing.xxl) {
                if let error = model.error {
                    ErrorBanner(
                        error: error,
                        retry: { Task { await model.loadAll(api: env.api) } },
                        dismiss: { model.dismissError() }
                    )
                }

                statsSection
                attentionSection
                latestJobSection
            }
            .padding(.horizontal, Theme.Spacing.lg)
            .padding(.top, Theme.Spacing.md)
            .padding(.bottom, Theme.Spacing.xl)
            .frame(maxWidth: 700)
            .frame(maxWidth: .infinity)
        }
        // Ask bar pinned to the bottom, directly above the tab bar (same placement
        // as the Omni chat composer); content scrolls underneath it.
        .safeAreaInset(edge: .bottom, spacing: 0) {
            AskOmniField()
            .frame(maxWidth: 700)
            .padding(.horizontal, 20)   // same side inset as the tab bar
            .padding(.top, Theme.Spacing.sm)
            .padding(.bottom, Theme.Spacing.sm)
        }
        .omniScreenBackground()
        .sheet(item: $sheetJob, onDismiss: openPendingRoute) { job in
            JobSectionSheet(job: job) { segment in
                pendingRoute = .job(id: job.id, segment: segment)
                sheetJob = nil   // push after the sheet is gone (onDismiss)
            }
        }
        .navigationTitle("Home")
        .historyMenuButton()
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .refreshable { await model.loadAll(api: env.api) }
        .task { await model.loadAll(api: env.api) }   // re-runs on reappear (e.g. back from a job)
        .onChange(of: model.year) {
            Task { await model.loadSummary(api: env.api) }
        }
    }

    // MARK: - Stats

    private var statsSection: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md + 2) {
            HStack(alignment: .firstTextBaseline) {
                Text("Overview")
                    .font(Theme.Fonts.sectionTitle)
                    .foregroundStyle(Theme.Colors.textPrimary)
                Spacer()
                YearMenu(year: $model.year, isLoading: model.isLoadingSummary && model.summary != nil)
            }
            VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
                // What every ↗/↘ % on the cards is compared against.
                HomeComparisonCaption(compare: model.summary?.compare, year: model.year)
                HomeStatsGrid(summary: model.summary, year: model.year)
            }
            .redacted(reason: model.summary == nil && model.isLoadingSummary ? .placeholder : [])
        }
    }

    // MARK: - Attention

    @ViewBuilder
    private var attentionSection: some View {
        if model.hasLoaded && model.jobsError == nil {
            VStack(alignment: .leading, spacing: Theme.Spacing.md + 2) {
                SectionHeader("Needs your attention")
                AttentionChips(
                    toSign: model.quotationsToSign,
                    toSend: model.quotationsToSend,
                    awaitingClient: model.awaitingClient
                ) {
                    router.openApprovals(.quotations)
                }
            }
        }
    }

    private func openPendingRoute() {
        guard let route = pendingRoute else { return }
        pendingRoute = nil
        router.homePath.append(route)
    }

    // MARK: - Latest job

    @ViewBuilder
    private var latestJobSection: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md + 2) {
            let more = Array(model.jobs.dropFirst().prefix(2))
            HStack(alignment: .firstTextBaseline) {
                SectionHeader(model.jobs.count > 1 ? "Latest jobs" : "Latest job")
                if !more.isEmpty {
                    // Expand / collapse toggle for the 2nd–3rd newest jobs.
                    Button {
                        Haptics.selection()
                        withAnimation(.snappy(duration: 0.3)) { moreJobsExpanded.toggle() }
                    } label: {
                        HStack(spacing: 4) {
                            Text(moreJobsExpanded ? L("Show less") : L("Show more"))
                            Image(systemName: "chevron.down")
                                .font(.caption.weight(.semibold))
                                .rotationEffect(.degrees(moreJobsExpanded ? 180 : 0))
                        }
                        .font(.subheadline.weight(.medium))
                        .foregroundStyle(Theme.Colors.primary)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .fixedSize()
                    .accessibilityIdentifier("toggle-more-jobs")
                }
            }
            if let job = model.latestJob {
                // Any job tapped → bottom sheet (Overview / Quotations / Invoices)
                // → job detail opened directly on that tab.
                // 2nd and 3rd newest jobs: collapsed as a card stack peeking under
                // the first card (tap to expand), expanded as compact rows.
                Button {
                    Haptics.tap()
                    sheetJob = job
                } label: {
                    LatestJobCard(job: job)
                }
                .buttonStyle(PressableButtonStyle())
                .background(alignment: .bottom) {
                    if !moreJobsExpanded && !more.isEmpty {
                        StackedCardPeek(count: more.count)
                    }
                }
                .padding(.bottom, !moreJobsExpanded && !more.isEmpty ? CGFloat(more.count) * 8 : 0)
                .overlay(alignment: .bottom) {
                    if !moreJobsExpanded && !more.isEmpty {
                        // Tap target over the peeking edges.
                        Color.clear
                            .frame(height: CGFloat(more.count) * 8 + 10)
                            .contentShape(Rectangle())
                            .onTapGesture {
                                Haptics.selection()
                                withAnimation(.snappy(duration: 0.3)) { moreJobsExpanded = true }
                            }
                            .accessibilityElement()
                            .accessibilityLabel(L("Show %lld more jobs", more.count))
                            .accessibilityAddTraits(.isButton)
                            .accessibilityIdentifier("expand-more-jobs")
                    }
                }

                if moreJobsExpanded && !more.isEmpty {
                    CompactJobList(jobs: more) { job in
                        Haptics.tap()
                        sheetJob = job
                    }
                    .transition(.move(edge: .top).combined(with: .opacity))
                }

                if model.jobs.count > 1 {
                    SeeAllJobsButton {
                        Haptics.tap()
                        router.selectedTab = .jobs
                    }
                }
            } else if model.isLoadingJobs && !model.hasLoaded {
                LatestJobPlaceholder()
            } else if model.jobsError == nil {
                NoJobsCard()
            }
        }
    }
}

/// Compact "Latest job" empty state: one row instead of the tall centered
/// EmptyStateView, so the home screen isn't dominated by an empty card.
private struct NoJobsCard: View {
    var body: some View {
        HStack(spacing: Theme.Spacing.md) {
            Image(systemName: "briefcase")
                .font(.system(size: 18, weight: .medium))
                .foregroundStyle(Theme.Colors.primary)
                .frame(width: 40, height: 40)
                .background(Theme.Colors.primarySoft, in: Circle())

            VStack(alignment: .leading, spacing: 2) {
                Text("No jobs yet")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textPrimary)
                Text("Create one to track quotations and invoices.")
                    .font(.caption)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .cardStyle()
    }
}

#if DEBUG
#Preview {
    NavigationStack { HomeView() }
        .omniEnvironment(.preview())
}
#endif
