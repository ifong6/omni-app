import SwiftUI

/// Bottom sheet shown when a job card is tapped: pick which part of the job to
/// open (Overview / Quotations / Invoices / Receipts). The job detail then opens directly
/// on that tab.
struct JobSectionSheet: View {
    let job: DashboardJob
    let onSelect: (JobDetailViewModel.Segment) -> Void

    /// Measured content height, so every row fits (more segments, larger text sizes).
    @State private var contentHeight: CGFloat = 340

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            VStack(alignment: .leading, spacing: Theme.Spacing.xxs) {
                Text(job.displayTitle)
                    .font(.headline)
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(2)
                Text([job.jobNo, job.client?.nonEmpty].compactMap { $0 }.joined(separator: " · "))
                    .font(.footnote)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .lineLimit(1)
            }
            .padding(.horizontal, Theme.Spacing.xs)

            VStack(spacing: 0) {
                ForEach(Array(JobDetailViewModel.Segment.allCases.enumerated()), id: \.element) { index, segment in
                    if index > 0 { Divider().padding(.leading, 52) }
                    row(segment)
                }
            }
            .background(Theme.Colors.card, in: RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous))
        }
        .padding(.horizontal, Theme.Spacing.lg)
        .padding(.top, Theme.Spacing.xl)
        .padding(.bottom, Theme.Spacing.md)
        .fixedSize(horizontal: false, vertical: true)
        .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { contentHeight = $0 }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
        .background(Theme.Colors.background)
        .presentationDetents([.height(contentHeight)])
        .presentationDragIndicator(.visible)
        .presentationCornerRadius(28)
    }

    private func row(_ segment: JobDetailViewModel.Segment) -> some View {
        Button {
            Haptics.selection()
            onSelect(segment)
        } label: {
            HStack(spacing: Theme.Spacing.md) {
                Image(systemName: segment.systemImage)
                    .font(.body.weight(.semibold))
                    .foregroundStyle(Theme.Colors.primary)
                    .frame(width: 32, height: 32)
                    .background(Theme.Colors.primarySoft, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                Text(segment.title)
                    .font(.body.weight(.medium))
                    .foregroundStyle(Theme.Colors.textPrimary)
                Spacer()
                if let count = count(for: segment) {
                    Text("\(count)")
                        .font(.subheadline)
                        .foregroundStyle(Theme.Colors.textSecondary)
                }
                Image(systemName: "chevron.right")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textTertiary)
            }
            .padding(.horizontal, Theme.Spacing.md)
            .padding(.vertical, Theme.Spacing.md)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("job-section-\(segment.rawValue)")
    }

    private func count(for segment: JobDetailViewModel.Segment) -> Int? {
        switch segment {
        case .overview: return nil
        case .quotations: return job.progress.quotationCount
        case .invoices: return job.progress.invoiceCount
        case .receipts: return job.progress.receiptCount
        }
    }
}
