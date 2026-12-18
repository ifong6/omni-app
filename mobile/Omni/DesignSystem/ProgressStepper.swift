import SwiftUI

/// Job pipeline stepper: Quoted → Invoiced → Paid → Received.
///
/// ```swift
/// ProgressStepper(stage: job.progress.stage)                    // compact 4-dot row (list rows)
/// ProgressStepper(stage: detail.stage, style: .large)           // labelled (job detail header)
/// ProgressStepper(stage: job.progress.stage, style: .bar)       // full-width bar, step names under it (cards)
/// ```
struct ProgressStepper: View {
    enum Style { case compact, large, bar }

    let stage: JobStage
    var style: Style = .compact

    init(stage: JobStage, style: Style = .compact) {
        self.stage = stage
        self.style = style
    }

    var body: some View {
        switch style {
        case .compact: compact
        case .large: large
        case .bar: bar
        }
    }

    /// Full-width segmented bar, each segment labelled with its step name
    /// (Quoted / Invoiced / Paid / Received) — fills the card's width.
    private var bar: some View {
        HStack(alignment: .top, spacing: Theme.Spacing.sm + 2) {
            ForEach(JobStage.steps, id: \.self) { step in
                let done = isDone(step)
                VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
                    Capsule()
                        .fill(done ? Theme.Colors.primary : Theme.Colors.border)
                        .frame(height: 6)
                    Text(step.label)
                        .font(.caption.weight(step == stage ? .semibold : .regular))
                        .foregroundStyle(done ? Theme.Colors.primary : Theme.Colors.textTertiary)
                        .lineLimit(1)
                        .minimumScaleFactor(0.8)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Progress: \(stage.label)")
    }

    private func isDone(_ step: JobStage) -> Bool { stage >= step }

    private var compact: some View {
        HStack(spacing: 4) {
            ForEach(JobStage.steps, id: \.self) { step in
                Capsule()
                    .fill(isDone(step) ? Theme.Colors.primary : Theme.Colors.border)
                    .frame(width: 14, height: 5)
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Progress: \(stage.label)")
    }

    private var large: some View {
        HStack(alignment: .top, spacing: 0) {
            ForEach(Array(JobStage.steps.enumerated()), id: \.element) { index, step in
                VStack(spacing: 6) {
                    HStack(spacing: 0) {
                        connector(visible: index > 0, done: isDone(step))
                        ZStack {
                            Circle()
                                .fill(isDone(step) ? Theme.Colors.primary : Theme.Colors.card)
                                .overlay(Circle().stroke(isDone(step) ? Theme.Colors.primary : Theme.Colors.border, lineWidth: 2))
                                .frame(width: 26, height: 26)
                            if isDone(step) {
                                Image(systemName: "checkmark")
                                    .font(.system(size: 11, weight: .bold))
                                    .foregroundStyle(.white)
                            } else {
                                Text("\(index + 1)")
                                    .font(.caption2.weight(.semibold))
                                    .foregroundStyle(Theme.Colors.textTertiary)
                            }
                        }
                        connector(visible: index < JobStage.steps.count - 1, done: isDone(JobStage.steps[min(index + 1, JobStage.steps.count - 1)]))
                    }
                    Text(step.label)
                        .font(.caption2.weight(isDone(step) ? .semibold : .regular))
                        .foregroundStyle(isDone(step) ? Theme.Colors.textPrimary : Theme.Colors.textSecondary)
                }
                .frame(maxWidth: .infinity)
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Progress: \(stage.label)")
    }

    private func connector(visible: Bool, done: Bool) -> some View {
        Rectangle()
            .fill(visible ? (done ? Theme.Colors.primary : Theme.Colors.border) : Color.clear)
            .frame(height: 2)
            .frame(maxWidth: .infinity)
    }
}
