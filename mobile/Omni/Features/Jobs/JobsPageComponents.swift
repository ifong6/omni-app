import SwiftUI

// Pieces of the 工作 tab (jobs-page-redesign.md §4). Colours: grey means "nothing to do
// yet"; colour only where someone needs to act. Blue stays the brand blue.

/// Status text / dot colours per tone (§2.3).
enum JobTone {
    static func text(_ tone: String?) -> Color {
        switch tone {
        case "critical": return Tokens.statusDanger
        case "caution": return Tokens.statusWarning
        case "info": return Theme.Colors.primary
        default: return Theme.Colors.textSecondary
        }
    }

    static func dot(_ tone: String?) -> Color {
        switch tone {
        case "critical": return Tokens.statusDanger
        case "caution": return Tokens.statusWarning
        case "info": return Theme.Colors.primary
        default: return Theme.Colors.textTertiary
        }
    }

    static let positive = Tokens.statusPositive
}

// MARK: - Group header

struct JobsGroupHeader: View {
    let group: JobsPageGroup

    /// Same as the Approvals tab: title with a quiet count capsule; month sections
    /// (已完成) also show their total on the right.
    var body: some View {
        if let label = group.label {
            HStack {
                ApprovalSectionHeader(title: label, count: group.count)
                    .accessibilityAddTraits(.isHeader)
                Spacer()
                if let total = group.totalText {
                    Text(total)
                        .font(.caption.monospacedDigit())
                        .foregroundStyle(Theme.Colors.textSecondary)
                }
            }
            .textCase(nil)
        }
    }
}

// MARK: - Row (one anatomy wherever jobs are listed)

struct JobPageRow: View {
    let item: JobsPageItem
    var isDeleting = false

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(item.project)
                .font(.body.weight(.semibold))
                .foregroundStyle(Theme.Colors.textPrimary)
                .lineLimit(2)
                .frame(maxWidth: .infinity, alignment: .leading)

            HStack(spacing: 4) {
                Text([item.client, item.jobNo].compactMap { $0?.nonEmpty }.joined(separator: " · "))
                    .font(.footnote)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .lineLimit(1)
                if item.isPriorYear {
                    Text("Earlier year")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(Theme.Colors.textSecondary)
                        .padding(.horizontal, 6)
                        .padding(.vertical, 1)
                        .background(Theme.Colors.surfaceMuted, in: RoundedRectangle(cornerRadius: 6))
                        .fixedSize()
                }
            }

            HStack(alignment: .firstTextBaseline, spacing: Theme.Spacing.sm) {
                status
                Spacer(minLength: Theme.Spacing.sm)
                if isDeleting {
                    ProgressView().controlSize(.small)
                } else if let amount = item.amount {
                    HStack(alignment: .firstTextBaseline, spacing: 4) {
                        if item.amountIsDraft {
                            Text("Draft").font(.caption).foregroundStyle(Theme.Colors.textTertiary)
                        }
                        Text(amount.formatted(.number.precision(.fractionLength(0))))
                            .font(.subheadline.weight(.semibold).monospacedDigit())
                            .foregroundStyle(Theme.Colors.textPrimary)
                    }
                    .fixedSize()
                }
            }

            // Its own reason, so the stage line stays about the client side.
            if let vendor = item.vendorOverdue {
                HStack(spacing: 6) {
                    Circle().fill(JobTone.dot("critical")).frame(width: 7, height: 7)
                    Text(vendor)
                        .font(.footnote.weight(.semibold))
                        .foregroundStyle(JobTone.text("critical"))
                        .lineLimit(1)
                }
            }
        }
        .padding(.vertical, 6)
        .opacity(isDeleting ? 0.5 : 1)
        .accessibilityElement(children: .combine)
    }

    @ViewBuilder
    private var status: some View {
        if item.pageStage == .closed {
            Text(item.stageDetail ?? item.stageLabel)
                .font(.footnote)
                .foregroundStyle(Theme.Colors.textSecondary)
        } else {
            HStack(spacing: 6) {
                Circle().fill(JobTone.dot(item.tone)).frame(width: 7, height: 7)
                Text([item.stageLabel, item.stageDetail].compactMap { $0?.nonEmpty }.joined(separator: " · "))
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(JobTone.text(item.tone))
                    .lineLimit(1)
            }
        }
    }

    static var placeholder: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("Loading job title placeholder").font(.body.weight(.semibold))
            Text("Client name · JCP-00-00-0").font(.footnote)
            Text("Stage · 0 days").font(.footnote)
        }
        .padding(.vertical, 6)
        .redacted(reason: .placeholder)
    }
}
