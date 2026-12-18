import SwiftUI
import Charts
#if canImport(UIKit)
import UIKit
#elseif canImport(AppKit)
import AppKit
#endif

// MARK: - Row

/// One transcript row: dispatches on `ChatMessage.role`.
struct ChatMessageRow: View {
    let message: ChatMessage
    var onOpenDocument: (AttachedDocument) -> Void
    var onConfirm: (ChatMessage) -> Void
    var onCancel: (ChatMessage) -> Void
    var onRetry: (ChatMessage) -> Void
    /// Tapped an action chip under a reply (arms its intent; user types which items).
    var onAction: (QuickAction) -> Void = { _ in }
    /// Pending intent, to highlight the armed chip.
    var selectedIntent: String? = nil

    var body: some View {
        switch message.role {
        case .user:
            UserBubble(message: message)
        case .agent:
            AgentRow {
                // Every finished reply keeps its steps, collapsed ("N steps" — tap to review), report answers too.
                if let steps = message.steps, !steps.isEmpty { StepsSummary(steps: steps) }
                if message.report == nil, let reply = message.insight, reply.isCoachReply, reply.isSupported {
                    InsightCard(insight: reply, base: reply.spec)        // the coach answering in coach mode
                } else {
                    AgentBubble(text: message.content)
                }
                if let report = message.report, report.isSupported {
                    ReportCard(report: report)
                    if report.insightLens != nil { InsightStrip(message: message, report: report) }
                }
                if let doc = message.attachedDocument {
                    DocumentCard(document: doc) { onOpenDocument(doc) }
                }
                if let actions = message.actions, !actions.isEmpty {
                    ActionChipRow(actions: actions, selectedIntent: selectedIntent, onSelect: onAction)
                }
            }
        case .confirmation:
            AgentRow {
                if let steps = message.steps, !steps.isEmpty { StepsSummary(steps: steps) }
                ConfirmationBubble(
                    message: message,
                    onConfirm: { onConfirm(message) },
                    onCancel: { onCancel(message) }
                )
                if let doc = message.attachedDocument {
                    DocumentCard(document: doc) { onOpenDocument(doc) }
                }
            }
        case .error:
            AgentRow {
                ErrorBubble(message: message) { onRetry(message) }
            }
        }
    }
}

// MARK: - Layout helpers

/// Small avatar on its own line, then full-width agent content with no bubble
/// (customer-service chat style).
struct AgentRow<Content: View>: View {
    @ViewBuilder var content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            OmniAvatar(size: 24)
            VStack(alignment: .leading, spacing: Theme.Spacing.md) {
                content
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// The blue Omni burst (from the app icon), transparent background.
struct OmniLogo: View {
    var size: CGFloat = 28

    var body: some View {
        Image("OmniLogo")
            .resizable()
            .interpolation(.high)
            .scaledToFit()
            .frame(width: size, height: size)
            .accessibilityHidden(true)
    }
}

struct OmniAvatar: View {
    var size: CGFloat = 28

    var body: some View {
        OmniLogo(size: size)
    }
}

enum ChatColors {
    /// Grey fills (user messages, typing dots) a step darker than the
    /// #F5F6FA chat background so they still read as bubbles.
    static let agentBubble = Tokens.surfaceBubbleAgent
    static let userBubble = Tokens.surfaceBubbleUser
    static let chatBackground = Theme.Colors.background
    /// Quick-reply chip fill + text.
    static let chipFill = Theme.Colors.logoBlue.opacity(0.09)
    static let chipText = Theme.Colors.logoBlue
}

enum Clipboard {
    @MainActor
    static func copy(_ text: String) {
        #if canImport(UIKit)
        UIPasteboard.general.string = text
        #elseif canImport(AppKit)
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
        #endif
        Haptics.success()
    }
}

// MARK: - Bubbles

struct UserBubble: View {
    let message: ChatMessage

    var body: some View {
        HStack {
            Spacer(minLength: 56)
            Text(message.content)
                .foregroundStyle(Theme.Colors.textPrimary)
                .textSelection(.enabled)
                .padding(.horizontal, 16)
                .padding(.vertical, 10)
                .background(ChatColors.userBubble, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
                .shadow(color: .black.opacity(0.08), radius: 2, y: 1)
                .contextMenu {
                    Button("Copy", systemImage: "doc.on.doc") { Clipboard.copy(message.content) }
                }
        }
    }
}

struct AgentBubble: View {
    let text: String

    var body: some View {
        MarkdownText(source: text.isEmpty ? "…" : text)
            .foregroundStyle(Theme.Colors.textPrimary)
            .textSelection(.enabled)
            .frame(maxWidth: .infinity, alignment: .leading)
            .contextMenu {
                Button("Copy", systemImage: "doc.on.doc") { Clipboard.copy(text) }
            }
    }
}

/// Rounded bubble with a tighter corner on the speaker's side.
struct BubbleShape: Shape {
    let isUser: Bool

    func path(in rect: CGRect) -> Path {
        let big: CGFloat = 18
        let small: CGFloat = 6
        let radii = RectangleCornerRadii(
            topLeading: isUser ? big : small,
            bottomLeading: big,
            bottomTrailing: isUser ? small : big,
            topTrailing: big
        )
        return UnevenRoundedRectangle(cornerRadii: radii, style: .continuous).path(in: rect)
    }
}

// MARK: - Confirmation

/// Agent reply carrying a `ui_action`.
/// - `template_upload`: desktop-only → note + Dismiss.
/// - `navigate`: Confirm (→ router) / Cancel.
/// - anything else: Dismiss.
struct ConfirmationBubble: View {
    let message: ChatMessage
    var onConfirm: () -> Void
    var onCancel: () -> Void

    private var kind: UIAction.Kind? { message.uiAction?.kind }
    private var state: ChatMessage.ConfirmationState { message.confirmationState ?? .pending }

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            if !message.content.isEmpty {
                MarkdownText(source: message.content)
                    .textSelection(.enabled)
            }

            if case .templateUpload = kind {
                Label("Template creation is available on the desktop app.", systemImage: "desktopcomputer")
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textSecondary)
            }

            switch state {
            case .pending:
                actions
            case .confirmed:
                Label("Confirmed", systemImage: "checkmark.circle.fill")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Theme.Status.green)
            case .cancelled:
                Label(isNavigate ? "Cancelled" : "Dismissed", systemImage: "xmark.circle")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textTertiary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .contextMenu {
            Button("Copy", systemImage: "doc.on.doc") { Clipboard.copy(message.content) }
        }
    }

    private var kindPath: String {
        if case .navigate(let path) = kind { return path }
        return ""
    }

    private var isNavigate: Bool {
        if case .navigate = kind { return true }
        return false
    }

    @ViewBuilder
    private var actions: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            if isNavigate {
                ReplyChip(title: Self.destinationLabel(kindPath), action: onConfirm)
                ReplyChip(title: "Not now", action: onCancel)
            } else {
                ReplyChip(title: "Dismiss", action: onCancel)
            }
        }
    }

    static func destinationLabel(_ path: String) -> String {
        let lower = path.lowercased()
        if lower.contains("/dashboard/jobs/") { return L("Open job details") }
        if lower.hasPrefix("/dashboard") || lower.hasPrefix("/jobs") { return L("Open Jobs") }
        if lower.contains("reconcil") { return L("Open Approvals › Reconciliation") }
        if lower.contains("quotation") || lower.hasPrefix("/approvals") { return L("Open Approvals › Quotations") }
        if lower.hasPrefix("/profile") || lower.hasPrefix("/settings") { return L("Open Profile") }
        if lower == "/" || lower.hasPrefix("/home") { return L("Open Home") }
        return L("Open %@", path)
    }
}

// MARK: - Document card

struct DocumentCard: View {
    let document: AttachedDocument
    var onOpen: () -> Void

    var body: some View {
        Button(action: onOpen) {
            HStack(spacing: Theme.Spacing.md) {
                RoundedRectangle(cornerRadius: Theme.Radius.sm, style: .continuous)
                    .fill(Theme.Colors.primarySoft)
                    .frame(width: 40, height: 48)
                    .overlay {
                        Image(systemName: "doc.richtext")
                            .font(.title3)
                            .foregroundStyle(Theme.Colors.primary)
                    }
                VStack(alignment: .leading, spacing: 2) {
                    Text(document.name.nonEmpty ?? L("Document"))
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(Theme.Colors.textPrimary)
                        .lineLimit(2)
                        .multilineTextAlignment(.leading)
                    Text(L(document.docType.nonEmpty?.capitalized ?? "Document"))
                        .font(.caption)
                        .foregroundStyle(Theme.Colors.textSecondary)
                }
                Spacer(minLength: 0)
            }
            .padding(Theme.Spacing.md)
            .background(Theme.Colors.card, in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous)
                    .strokeBorder(Theme.Colors.border, lineWidth: 1)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(PressableButtonStyle())
        .accessibilityLabel(L("Preview %@", document.name))
    }
}

// MARK: - Error

struct ErrorBubble: View {
    let message: ChatMessage
    var onRetry: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            Label {
                Text(message.content)
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .textSelection(.enabled)
            } icon: {
                Image(systemName: "exclamationmark.triangle.fill")
                    .foregroundStyle(Theme.Status.red)
            }
            .font(.subheadline)

            Button("Retry", systemImage: "arrow.clockwise", action: onRetry)
                .buttonStyle(.bordered)
                .tint(Theme.Status.red)
                .controlSize(.small)
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.Status.red.opacity(0.08), in: RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous))
        .contextMenu {
            Button("Copy", systemImage: "doc.on.doc") { Clipboard.copy(message.content) }
        }
    }
}

// MARK: - Action chips under a reply

/// Compact chips in one sideways-scrolling row (bleeds to the screen edges).
struct ActionChipRow: View {
    let actions: [QuickAction]
    var selectedIntent: String?
    var onSelect: (QuickAction) -> Void

    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: Theme.Spacing.sm) {
                ForEach(actions) { action in
                    ReplyChip(
                        title: action.label,
                        systemImage: action.systemImage,
                        isSelected: action.intent != nil && action.intent == selectedIntent,
                        compact: true
                    ) { onSelect(action) }
                }
            }
            .padding(.horizontal, Theme.Spacing.lg)
        }
        .padding(.horizontal, -Theme.Spacing.lg)
    }
}

// MARK: - Quick-reply chip

/// Tinted capsule reply option, stacked vertically under an agent message.
struct ReplyChip: View {
    let title: String
    var systemImage: String? = nil
    var isSelected = false
    /// Smaller text + padding, for rows of wrapped suggestion chips.
    var compact = false
    /// Smallest size (footnote text), so a set of chips fits in two rows.
    var small = false
    let action: () -> Void

    var body: some View {
        Button {
            Haptics.selection()
            action()
        } label: {
            HStack(spacing: small ? 4 : compact ? 5 : 6) {
                if let systemImage {
                    Image(systemName: systemImage)
                        .font((small ? Font.caption2 : compact ? Font.caption : Font.subheadline).weight(.semibold))
                }
                Text(L(title))
                    .lineLimit(compact || small ? 1 : nil)
                    .multilineTextAlignment(.leading)
            }
            .font(small ? .footnote.weight(.medium) : compact ? .subheadline.weight(.medium) : .body)
            .foregroundStyle(isSelected ? .white : ChatColors.chipText)
            .padding(.horizontal, small ? 10 : compact ? 12 : 18)
            .padding(.vertical, small ? 7 : compact ? 7 : 10)
            .background(isSelected ? Theme.Colors.logoBlue : ChatColors.chipFill, in: Capsule())
            .contentShape(Capsule())
        }
        .buttonStyle(PressableButtonStyle())
    }
}

// MARK: - Thinking (live steps)

/// Shown while a request runs: the streamed steps with their type icons (the
/// current one spins), or typing dots until the first step arrives.
struct TypingIndicatorRow: View {
    /// When the request started; after ~20 s a "still working" label appears.
    let startedAt: Date?
    var steps: [AgentStep] = []

    var body: some View {
        AgentRow {
            TimelineView(.periodic(from: .now, by: 1)) { context in
                VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
                    if steps.isEmpty {
                        TypingDots()
                            .padding(.horizontal, 14)
                            .padding(.vertical, 13)
                            .background(Theme.Colors.aiWorkingFill, in: Capsule())
                    } else {
                        // Omni's live work sits on its own calm teal panel (not a reply bubble).
                        StepList(steps: steps, currentIndex: steps.count - 1)
                            .animation(.snappy(duration: 0.25), value: steps)
                            .padding(.horizontal, 12)
                            .padding(.vertical, 10)
                            .background(Theme.Colors.aiWorkingFill,
                                        in: RoundedRectangle(cornerRadius: 14, style: .continuous))
                    }
                    if let startedAt, context.date.timeIntervalSince(startedAt) >= 20 {
                        Text("Omni is still working…")
                            .font(.caption)
                            .foregroundStyle(Theme.Colors.textSecondary)
                            .transition(.opacity)
                    }
                }
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(steps.last.map { L("Omni is working: %@", $0.label) } ?? L("Omni is typing"))
    }
}

/// Icon + label rows. `currentIndex` (if any) shows a spinner instead of its icon.
struct StepList: View {
    let steps: [AgentStep]
    var currentIndex: Int? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            ForEach(Array(steps.enumerated()), id: \.offset) { index, step in
                StepLine(step: step, isCurrent: index == currentIndex)
                    .transition(.move(edge: .top).combined(with: .opacity))
            }
        }
    }
}

struct StepLine: View {
    let step: AgentStep
    var isCurrent = false

    var body: some View {
        HStack(spacing: 10) {
            Group {
                if isCurrent {
                    ProgressView()
                        .controlSize(.small)
                        .tint(Theme.Colors.aiWorking)
                } else {
                    StepIcon(icon: step.iconKind)
                }
            }
            .frame(width: 18, height: 18)
            Text(step.label)
                .font(.subheadline)
                .foregroundStyle(isCurrent ? Theme.Colors.textPrimary : Theme.Colors.textSecondary)
        }
    }
}

/// eye = reading, dot = thought, wrench = tool (omni-staged.yaml `step_types`).
struct StepIcon: View {
    let icon: AgentStep.Icon

    var body: some View {
        switch icon {
        case .eye:
            Image(systemName: "eye").font(.system(size: 13, weight: .medium))
                .foregroundStyle(Theme.Colors.aiWorking)
        case .tool:
            Image(systemName: "wrench.and.screwdriver").font(.system(size: 13, weight: .medium))
                .foregroundStyle(Theme.Colors.aiWorking)
        case .dot:
            Circle().fill(Theme.Colors.aiWorking.opacity(0.7)).frame(width: 6, height: 6)
        }
    }
}

/// Collapsed "N steps" line above a finished reply; tap to see them.
struct StepsSummary: View {
    let steps: [AgentStep]
    @State private var expanded = false

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Button {
                withAnimation(.snappy(duration: 0.2)) { expanded.toggle() }
            } label: {
                HStack(spacing: 4) {
                    Image(systemName: "checkmark.circle")
                        .foregroundStyle(Theme.Colors.aiWorking)
                    Text(L(steps.count == 1 ? "%lld step" : "%lld steps", steps.count))
                    Image(systemName: "chevron.down")
                        .font(.caption2.weight(.semibold))
                        .rotationEffect(.degrees(expanded ? 180 : 0))
                }
                .font(.caption.weight(.medium))
                .foregroundStyle(Theme.Colors.textSecondary)
            }
            .buttonStyle(.plain)
            if expanded {
                StepList(steps: steps)
                    .padding(.leading, 2)
                    .transition(.opacity)
            }
        }
    }
}

struct TypingDots: View {
    @State private var animating = false

    var body: some View {
        HStack(spacing: 5) {
            ForEach(0..<3, id: \.self) { index in
                Circle()
                    .fill(Theme.Colors.aiWorking)
                    .frame(width: 7, height: 7)
                    .scaleEffect(animating ? 1 : 0.55)
                    .opacity(animating ? 1 : 0.4)
                    .animation(
                        .easeInOut(duration: 0.55).repeatForever().delay(Double(index) * 0.18),
                        value: animating
                    )
            }
        }
        .onAppear { animating = true }
    }
}


// MARK: - Report cards (cards: section of omni-staged.yaml)

/// Colours for the card vocabulary (`tone`, `level`) — the YAML never sets colours.
/// Blue stays for what can be tapped; data uses neutral ink, status colours and the age ramp.
enum CardPalette {
    static func tone(_ tone: String?) -> Color {
        switch tone {
        case "positive": return Theme.Status.green
        case "critical": return Theme.Status.red
        case "caution": return Theme.Status.amber
        default: return Theme.Colors.textSecondary
        }
    }

    /// Age ramp (validated: one warm hue, monotone lightness, light end ≥ 2:1); 0 = not due, grey.
    static func level(_ level: Int?) -> Color {
        switch level ?? 0 {
        case 1: return Tokens.dataAge1
        case 2: return Tokens.dataAge2
        case 3: return Tokens.dataAge3
        case 4: return Tokens.dataAge4
        default: return Tokens.dataAge0
        }
    }

    static let ink = Theme.Colors.textSecondary.opacity(0.55)
}

/// One card under a report answer; `type` picks the layout. Buttons run instantly
/// (`spec` → /agent/report-card) or fill the input box (`mode: arm`).
struct ReportCard: View {
    let report: ReportBlock
    @Environment(ChatStore.self) private var chat

    var body: some View {
        Group {
            switch report.type {
            case "metric": MetricCardView(card: report, run: run)
            case "breakdown":
                if report.variant == "aging" { AgingCardView(card: report, run: run) }
                else { BreakdownCardView(card: report, run: run) }
            default: ListCardView(card: report, run: run)
            }
        }
        .padding(20)
        .background(Theme.Colors.card, in: RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous).stroke(Theme.Colors.border, lineWidth: 0.5))
        .accessibilityElement(children: .contain)
    }

    private func run(_ action: CardRun) {
        Haptics.tap()
        switch action {
        case .spec(let spec, let label):
            Task { await chat.runCard(base: report.spec, spec: spec, label: label) }
        case .arm(let prefill):
            chat.arm(prefill)
        }
    }
}

enum CardRun {
    case spec(JSONValue?, String)
    case arm(String)

    static func from(_ a: ReportBlock.Action) -> CardRun? {
        if a.mode == "arm" { return .arm(a.prefill ?? "") }
        if a.spec != nil { return .spec(a.spec, a.label) }
        return nil
    }
}

// MARK: Insight strip

/// The coach's strip under a report card (`POST /agent/report-insight`). A quiet "分析中…" line while it's on
/// its way; if nothing comes back (nothing worth saying, or it failed) nothing shows — the card already
/// answers the question.
struct InsightStrip: View {
    let message: ChatMessage
    let report: ReportBlock
    @Environment(ChatStore.self) private var chat

    var body: some View {
        if let insight = message.insight, insight.isSupported {
            InsightCard(insight: insight, base: report.spec, cardTitle: report.title)
        } else if chat.insightLoading.contains(message.id) {
            HStack(spacing: 6) {
                Image(systemName: "sparkles")
                Text(L("Analysing…"))
            }
            .font(.footnote)
            .foregroundStyle(Theme.Colors.textSecondary)
            .padding(.horizontal, 4)
        }
    }
}

/// The coach's block — the strip's insight or a coach-mode reply: what it means (or the answer), a
/// calculation table, the paths (each a choice and its likely effect; a chip when the app can do it), the
/// coach's question, and 「繼續問」 to talk it through in coach mode. Soft AI tint, apart from the computed
/// card above it; its chips are all soft, so the card keeps the one filled (primary) chip.
struct InsightCard: View {
    let insight: InsightBlock
    let base: JSONValue?
    var cardTitle: String? = nil
    @Environment(ChatStore.self) private var chat

    private var cardSpec: JSONValue? { insight.spec ?? base }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 6) {
                Image(systemName: "sparkles")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Theme.Colors.aiWorking)
                Text(insight.title ?? L("Insight"))
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textSecondary)
                Spacer(minLength: 0)
            }
            Text(insight.mainText)
                .font(.subheadline)
                .foregroundStyle(Theme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
                .textSelection(.enabled)
            if let table = insight.breakdown, !table.rows.isEmpty {
                BreakdownTable(table: table)
            }
            if !insight.options.isEmpty {
                VStack(alignment: .leading, spacing: 10) {
                    ForEach(Array(insight.options.enumerated()), id: \.offset) { _, option in
                        OptionRow(option: option, run: run)
                    }
                }
            }
            if !insight.ask.isEmpty {
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    Image(systemName: "questionmark.bubble")
                        .font(.footnote)
                        .foregroundStyle(Theme.Colors.aiWorking)
                    Text(insight.ask)
                        .font(.subheadline)
                        .foregroundStyle(Theme.Colors.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            if cardSpec != nil, chat.coach?.spec != cardSpec {
                Button {
                    Haptics.tap()
                    chat.startCoach(spec: cardSpec, title: cardTitle)
                } label: {
                    Label(L("Ask the coach"), systemImage: "bubble.left.and.text.bubble.right")
                        .font(.footnote.weight(.semibold))
                        .foregroundStyle(Theme.Colors.aiWorking)
                        .padding(.horizontal, 14)
                        .padding(.vertical, 9)
                        .background(Theme.Colors.card, in: Capsule())
                }
                .buttonStyle(.plain)
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.Colors.aiWorkingFill, in: RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous))
        .accessibilityElement(children: .contain)
    }

    private func run(_ action: CardRun) {
        Haptics.tap()
        switch action {
        case .spec(let spec, let label):
            Task { await chat.runCard(base: cardSpec, spec: spec, label: label) }
        case .arm(let prefill):
            chat.arm(prefill)
        }
    }
}

/// One path: the sentence, and a soft chip under it when the app can do exactly this path.
private struct OptionRow: View {
    let option: InsightBlock.Option
    let run: (CardRun) -> Void

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Circle()
                .fill(Theme.Colors.aiWorking)
                .frame(width: 5, height: 5)
                .alignmentGuide(.firstTextBaseline) { d in d[.bottom] + 4 }
            VStack(alignment: .leading, spacing: 6) {
                Text(option.text)
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
                if let action = option.action, let step = CardRun.from(action) {
                    Button { run(step) } label: {
                        Text(action.label)
                            .font(.footnote.weight(.semibold))
                            .foregroundStyle(Theme.Colors.primary)
                            .padding(.horizontal, 12)
                            .padding(.vertical, 7)
                            .background(Theme.Colors.primarySoft, in: Capsule())
                    }
                    .buttonStyle(.plain)
                }
            }
        }
    }
}

/// A calculation table (label · calc · amount): how a figure is worked out; the last row is the result.
private struct BreakdownTable: View {
    let table: InsightBlock.Breakdown

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if !table.title.isEmpty {
                Text(table.title)
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textSecondary)
            }
            VStack(spacing: 0) {
                ForEach(Array(table.rows.enumerated()), id: \.offset) { i, row in
                    let last = i == table.rows.count - 1
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        VStack(alignment: .leading, spacing: 1) {
                            Text(row.label)
                                .font(.footnote.weight(last ? .semibold : .regular))
                                .foregroundStyle(Theme.Colors.textPrimary)
                            if let calc = row.calc, !calc.isEmpty {
                                Text(calc)
                                    .font(.caption2)
                                    .foregroundStyle(Theme.Colors.textSecondary)
                            }
                        }
                        Spacer(minLength: 8)
                        Text(row.amount)
                            .font(.footnote.weight(.semibold))
                            .monospacedDigit()
                            .foregroundStyle(Theme.Colors.textPrimary)
                    }
                    .padding(.vertical, 7)
                    if !last { Divider() }
                }
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 2)
            .background(Theme.Colors.card, in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
        }
        .accessibilityElement(children: .combine)
    }
}

// MARK: Shared pieces

private struct CardHeader<Trailing: View>: View {
    let title: String
    var subtitle: String?
    @ViewBuilder var trailing: () -> Trailing

    var body: some View {
        HStack(alignment: .top) {
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textSecondary)
                if let subtitle, !subtitle.isEmpty {
                    Text(subtitle).font(.caption).foregroundStyle(Theme.Colors.textSecondary)
                }
            }
            Spacer(minLength: Theme.Spacing.sm)
            trailing()
        }
    }
}

/// The hero figure: currency once, the shortened number (萬), then the exact one.
private struct CardHero: View {
    let card: ReportBlock

    var body: some View {
        if let hero = card.hero {
            VStack(alignment: .leading, spacing: 4) {
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    if let currency = card.currency {
                        Text(currency)
                            .font(.system(.title3, design: .rounded).weight(.semibold))
                            .foregroundStyle(Theme.Colors.textSecondary)
                    }
                    Text(hero.text)
                        .font(.system(size: 34, weight: .bold, design: .rounded).monospacedDigit())
                        .foregroundStyle(Theme.Colors.textPrimary)
                        .minimumScaleFactor(0.7)
                        .lineLimit(1)
                }
                if let sub = hero.sub {
                    HStack(spacing: 6) {
                        if let tone = hero.tone {
                            Image(systemName: tone == "critical" ? "exclamationmark.circle.fill" : "checkmark.circle.fill")
                                .foregroundStyle(tone == "critical" ? CardPalette.level(3) : Theme.Status.green)
                        }
                        Text(sub).foregroundStyle(Theme.Colors.textPrimary)
                    }
                    .font(.subheadline.weight(.medium))
                }
            }
        }
    }
}

/// The hero, then one line under it: the exact figure · the ratio (毛利率 / 佔收入) and the change badge.
private struct CardHeroBlock: View {
    let card: ReportBlock

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            CardHero(card: card)
            let bits = [card.hero?.exact, card.ratio.map { "\($0.label) \($0.text)" }].compactMap { $0 }
            if !bits.isEmpty || card.delta != nil {
                HStack(spacing: 6) {
                    if !bits.isEmpty {
                        Text(bits.joined(separator: " · "))
                            .font(.subheadline.monospacedDigit())
                            .foregroundStyle(Theme.Colors.textSecondary)
                    }
                    if let delta = card.delta { DeltaBadge(delta: delta) }
                }
            }
        }
    }
}

/// A breakdown row's change, inline and small: "↑45%" (tinted by tone), or plain text when the
/// % would mislead ("去年 $4,200") or there was nothing before ("去年無").
private struct RowDelta: View {
    let delta: ReportBlock.Delta

    var body: some View {
        if delta.basis == nil {
            HStack(spacing: 2) {
                Image(systemName: delta.direction == "up" ? "arrow.up" : delta.direction == "down" ? "arrow.down" : "equal")
                    .font(.system(size: 8, weight: .bold))
                Text(delta.text ?? "").monospacedDigit()
            }
            .foregroundStyle(CardPalette.tone(delta.tone))
            .accessibilityLabel("\(delta.direction == "down" ? "−" : "+")\(delta.text ?? "") \(delta.vs ?? "")")
        } else {
            Text(delta.text ?? "").foregroundStyle(Theme.Colors.textSecondary)
        }
    }
}

private struct DeltaBadge: View {
    let delta: ReportBlock.Delta

    var body: some View {
        let tint = CardPalette.tone(delta.tone)
        let arrow = delta.direction == "up" ? "arrow.up.right" : delta.direction == "down" ? "arrow.down.right" : "equal"
        HStack(spacing: 3) {
            if delta.basis == "amount" {
                // The earlier figure was tiny, so a % would mislead: "上一期 MOP 7,400".
                if let vs = delta.vs { Text(vs) }
            } else {
                if let vs = delta.vs { Text(L("vs %@", vs)) }
                Image(systemName: arrow).font(.system(size: 9, weight: .bold))
            }
            Text(delta.text ?? "").monospacedDigit()
        }
        .font(.caption.weight(.semibold))
        .foregroundStyle(tint)
        .padding(.horizontal, 8)
        .padding(.vertical, 3)
        .background(tint.opacity(0.12), in: Capsule())
        .fixedSize()
    }
}

/// The card's period menu (今個月 / 今季 / 今年 / 去年): picking one re-runs the same card for that period.
private struct CardPeriodMenu: View {
    let card: ReportBlock
    let run: (CardRun) -> Void

    var body: some View {
        if !card.periodChips.isEmpty {
            Menu {
                ForEach(card.periodChips, id: \.label) { chip in
                    Button {
                        if chip.selected != true { run(.spec(chip.spec, chip.label)) }
                    } label: {
                        if chip.selected == true { Label(chip.label, systemImage: "checkmark") } else { Text(chip.label) }
                    }
                }
            } label: {
                HStack(spacing: 4) {
                    Text(card.periodChips.first { $0.selected == true }?.label ?? card.period?.label ?? "")
                    Image(systemName: "chevron.down").font(.caption2.weight(.bold))
                }
                .font(.footnote.weight(.semibold))
                .foregroundStyle(Theme.Colors.primary)
                .padding(.horizontal, 12)
                .padding(.vertical, 7)
                .background(Theme.Colors.primarySoft, in: Capsule())
            }
        }
    }
}

/// Up to 3 chips; the first is the primary one (filled) unless `filledFirst` is off.
private struct CardChips: View {
    let actions: [ReportBlock.Action]
    let run: (CardRun) -> Void
    var filledFirst: Bool = true

    var body: some View {
        let items = actions.compactMap { a in CardRun.from(a).map { (a, $0) } }
        if !items.isEmpty {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(Array(items.enumerated()), id: \.offset) { i, item in
                        Button { run(item.1) } label: {
                            Text(item.0.label)
                                .font(.footnote.weight(.semibold))
                                .foregroundStyle(i == 0 && filledFirst ? Color.white : Theme.Colors.primary)
                                .padding(.horizontal, 14)
                                .padding(.vertical, 9)
                                .background(i == 0 && filledFirst ? Theme.Colors.primary : Theme.Colors.primarySoft,
                                            in: Capsule())
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
        }
    }
}

/// "截至 12/15 13:43 · 來自 10 張發票" — where the numbers came from; a tap opens those records.
private struct CardFooter: View {
    let footer: ReportBlock.Footer?
    let run: (CardRun) -> Void

    var body: some View {
        if let footer {
            Button {
                if footer.spec != nil { run(.spec(footer.spec, footer.text)) }
            } label: {
                HStack(spacing: 4) {
                    Image(systemName: "clock").font(.caption2)
                    Text(footer.text)
                    if footer.spec != nil { Image(systemName: "chevron.right").font(.caption2.weight(.semibold)) }
                }
                .font(.caption)
                .foregroundStyle(footer.spec != nil ? Theme.Colors.primary : Theme.Colors.textSecondary)
            }
            .buttonStyle(.plain)
            .disabled(footer.spec == nil)
        }
    }
}

private struct CardNote: View {
    let note: String?

    var body: some View {
        if let note {
            Label { Text(note) } icon: { Image(systemName: "info.circle") }
                .font(.caption)
                .foregroundStyle(Theme.Colors.textSecondary)
        }
    }
}

// MARK: metric

struct MetricCardView: View {
    let card: ReportBlock
    let run: (CardRun) -> Void

    private var maxComponent: Double { max(1, card.components.map { abs($0.value) }.max() ?? 1) }

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            CardHeader(title: card.title, subtitle: card.period?.range) { CardPeriodMenu(card: card, run: run) }
            CardHeroBlock(card: card)
            if !card.components.isEmpty { components }
            if let points = card.chart?.points, points.count > 1 {
                ReportChart(points: points, isLine: card.chart?.kind == "line")
            } else if card.sparkline.count > 2 {
                sparkline
            }
            CardNote(note: card.note)
            CardChips(actions: card.actions, run: run)
            CardFooter(footer: card.footer, run: run)
        }
    }

    private var components: some View {
        VStack(alignment: .leading, spacing: 12) {
            ForEach(Array(card.components.enumerated()), id: \.offset) { _, c in
                let result = c.role == "result"
                HStack(spacing: 10) {
                    Text(c.label)
                        .font(.subheadline.weight(result ? .semibold : .regular))
                        .foregroundStyle(result ? Theme.Colors.textPrimary : Theme.Colors.textSecondary)
                        .frame(width: 96, alignment: .leading)
                        .lineLimit(1)
                        .minimumScaleFactor(0.8)
                    GeometryReader { geo in
                        Capsule()
                            .fill(result ? CardPalette.tone(c.tone) : c.role == "out" ? CardPalette.ink.opacity(0.6) : CardPalette.ink)
                            .frame(width: max(4, geo.size.width * abs(c.value) / maxComponent))
                    }
                    .frame(height: 8)
                    Text(c.text ?? "")
                        .font(.subheadline.weight(result ? .semibold : .regular).monospacedDigit())
                        .foregroundStyle(Theme.Colors.textPrimary)
                        .frame(minWidth: 84, alignment: .trailing)
                }
                .accessibilityElement(children: .combine)
            }
        }
    }

    private var sparkline: some View {
        let top = max(1, card.sparkline.map { abs($0.value) }.max() ?? 1)
        return VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .bottom, spacing: 3) {
                ForEach(Array(card.sparkline.enumerated()), id: \.offset) { i, p in
                    RoundedRectangle(cornerRadius: 2, style: .continuous)
                        .fill(i == card.sparkline.count - 1 ? Theme.Colors.textPrimary.opacity(0.75) : CardPalette.ink.opacity(0.6))
                        .frame(height: max(3, 34 * abs(p.value) / top))
                        .frame(maxWidth: .infinity)
                        .accessibilityLabel("\(p.label) \(p.text ?? "")")
                }
            }
            .frame(height: 34, alignment: .bottom)
            HStack {
                Text(monthLabel(card.sparkline.first?.label))
                Spacer()
                Text(monthLabel(card.sparkline.last?.label))
            }
            .font(.caption2)
            .foregroundStyle(Theme.Colors.textSecondary)
        }
    }

    private func monthLabel(_ label: String?) -> String {
        guard let label, label.count == 7, let m = Int(label.suffix(2)), (1...12).contains(m) else { return label ?? "" }
        return AppLanguage.current == .english ? Calendar.current.shortMonthSymbols[m - 1] : "\(m)月"
    }
}

// MARK: breakdown

struct BreakdownCardView: View {
    let card: ReportBlock
    let run: (CardRun) -> Void
    @State private var expanded = false
    @State private var sheetRow: ReportBlock.Row?

    /// The top rows (and the one the sentence names); the rest only once 「其他 N 個」 is tapped.
    private var rows: [ReportBlock.Row] { expanded ? card.rows : card.rows.filter { $0.folded != true } }

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            CardHeader(title: card.title, subtitle: card.period?.range) { CardPeriodMenu(card: card, run: run) }
            CardHeroBlock(card: card)
            VStack(spacing: 0) {
                ForEach(Array(rows.enumerated()), id: \.offset) { i, row in
                    if i > 0 { Divider() }
                    BreakdownRow(row: row, opensSheet: card.rowTap == "sheet" && !(row.items ?? []).isEmpty) {
                        Haptics.tap()
                        sheetRow = row
                    }
                }
                if let fold = card.fold {
                    Divider()
                    Button {
                        Haptics.tap()
                        withAnimation(.snappy(duration: 0.25)) { expanded.toggle() }
                    } label: {
                        HStack(spacing: Theme.Spacing.sm) {
                            Text(expanded ? L("Show less") : fold.label).font(.subheadline)
                            Spacer()
                            if !expanded {
                                Text(fold.text ?? "").font(.subheadline.monospacedDigit())
                            }
                            Image(systemName: "chevron.down")
                                .font(.caption.weight(.semibold))
                                .rotationEffect(.degrees(expanded ? 180 : 0))
                        }
                        .foregroundStyle(Theme.Colors.textSecondary)
                        .padding(.vertical, 10)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                }
            }
            CardNote(note: card.note)
            CardChips(actions: card.actions, run: run)
            CardFooter(footer: card.footer, run: run)
        }
        .sheet(item: $sheetRow) { row in
            RowSheet(row: row, currency: card.currency) { r in
                sheetRow = nil
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { run(r) }
            }
            .presentationDetents([.medium, .large])
            .presentationDragIndicator(.visible)
        }
    }
}

/// One breakdown row, two lines: name over 「10 個工程」 on the left; amount over its change on the
/// right, so the changes read down as one column. No bar, no 佔 X% (both repeat the amount).
private struct BreakdownRow: View {
    let row: ReportBlock.Row
    let opensSheet: Bool
    let open: () -> Void

    var body: some View {
        Button(action: open) {
            HStack(alignment: .center, spacing: Theme.Spacing.sm) {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(alignment: .firstTextBaseline, spacing: Theme.Spacing.sm) {
                        Text(row.title)
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(Theme.Colors.textPrimary)
                            .lineLimit(1)
                        Spacer(minLength: Theme.Spacing.sm)
                        Text(row.text ?? "")
                            .font(.subheadline.weight(.semibold).monospacedDigit())
                            .foregroundStyle(Theme.Colors.textPrimary)
                            .fixedSize()
                    }
                    let bits = [row.sub, row.note].compactMap { $0 }
                    if !bits.isEmpty || row.delta != nil {
                        HStack(alignment: .firstTextBaseline, spacing: Theme.Spacing.sm) {
                            Text(bits.joined(separator: " · ")).lineLimit(1)
                            Spacer(minLength: Theme.Spacing.sm)
                            if let delta = row.delta { RowDelta(delta: delta).fixedSize() }
                        }
                        .font(.caption.monospacedDigit())
                        .foregroundStyle(Theme.Colors.textSecondary)
                    }
                }
                if opensSheet {
                    Image(systemName: "chevron.right")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(Theme.Colors.textTertiary)
                }
            }
            .padding(.vertical, 10)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(!opensSheet)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(opensSheet ? .isButton : [])
        .accessibilityHint(opensSheet ? L("Opens details") : "")
    }
}

// MARK: breakdown · aging

struct AgingCardView: View {
    let card: ReportBlock
    let run: (CardRun) -> Void
    @State private var filter: String?
    @State private var sheetRow: ReportBlock.Row?

    private var segmentIndex: Int? { filter.flatMap { f in card.segments.firstIndex { $0.id == f } } }
    private var rows: [ReportBlock.Row] {
        guard let i = segmentIndex else { return card.rows }
        return card.rows.filter { ($0.levels ?? []).indices.contains(i) && ($0.levels ?? [])[i] > 0 }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            CardHeader(title: card.title, subtitle: card.period?.range) { EmptyView() }
            CardHero(card: card)
            if !card.segments.isEmpty { segments }
            VStack(spacing: 0) {
                ForEach(Array(rows.enumerated()), id: \.element.title) { i, row in
                    if i > 0 { Divider() }
                    rowView(row)
                }
                if filter == nil, let fold = card.fold {
                    Divider()
                    HStack {
                        Text(fold.label).font(.subheadline).foregroundStyle(Theme.Colors.textSecondary)
                        Spacer()
                        Text(fold.text ?? "").font(.subheadline.monospacedDigit()).foregroundStyle(Theme.Colors.textSecondary)
                    }
                    .padding(.vertical, 10)
                }
            }
            CardNote(note: card.note)
            CardChips(actions: card.actions, run: run)
            CardFooter(footer: card.footer, run: run)
        }
        .sheet(item: $sheetRow) { row in
            RowSheet(row: row, currency: card.currency) { r in
                sheetRow = nil
                // Let the sheet close before the input box / next reply takes over.
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { run(r) }
            }
            .presentationDetents([.medium, .large])
            .presentationDragIndicator(.visible)
        }
    }

    private var segments: some View {
        let total = max(1, card.segments.reduce(0) { $0 + $1.value })
        let shown = card.segments.filter { $0.value > 0 }
        return VStack(alignment: .leading, spacing: 12) {
            GeometryReader { geo in
                let gaps = CGFloat(max(0, shown.count - 1)) * 2
                HStack(spacing: 2) {
                    ForEach(shown) { s in
                        Rectangle()
                            .fill(CardPalette.level(s.level))
                            .opacity(filter == nil || filter == s.id ? 1 : 0.25)
                            .frame(width: max(6, (geo.size.width - gaps) * s.value / total))
                    }
                }
                .clipShape(Capsule())
            }
            .frame(height: 12)
            // Only the ages that hold money, same as the bar (an empty 「逾期 1–30 日 0」 says
            // nothing). Colours come from each age's level, so hiding one never repaints the rest.
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(shown) { s in legendChip(s) }
                }
            }
        }
    }

    /// Tap = filter the rows to that age (tap again to clear).
    private func legendChip(_ s: ReportBlock.Segment) -> some View {
        let selected = filter == s.id
        let empty = s.value <= 0
        return Button {
            Haptics.tap()
            withAnimation(.snappy) { filter = selected ? nil : s.id }
        } label: {
            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 5) {
                    Circle().fill(CardPalette.level(s.level)).frame(width: 8, height: 8)
                    Text(s.label).font(.caption).foregroundStyle(Theme.Colors.textSecondary)
                }
                Text(s.text ?? "")
                    .font(.subheadline.weight(.semibold).monospacedDigit())
                    .foregroundStyle(empty ? Theme.Colors.textSecondary : Theme.Colors.textPrimary)
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 8)
            .background(selected ? Theme.Colors.primarySoft : Theme.Colors.surfaceMuted,
                        in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous)
                .stroke(selected ? Theme.Colors.primary : .clear, lineWidth: 1.5))
        }
        .buttonStyle(.plain)
        .disabled(empty)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }

    private func rowView(_ row: ReportBlock.Row) -> some View {
        AgingRow(row: row, opensSheet: card.rowTap == "sheet",
                 swipeAction: card.rowSwipe == "first_row_action" ? row.actions?.first : nil,
                 open: { open(row) }, run: run) { miniBar(row) }
    }

    /// Tap: the row's sheet (its bills + actions); without one, straight to its records.
    private func open(_ row: ReportBlock.Row) {
        Haptics.tap()
        if card.rowTap == "sheet" { sheetRow = row } else if row.spec != nil { run(.spec(row.spec, row.title)) }
    }

    /// How this row's balance splits across the age groups (length = `bar`, colour = how old).
    private func miniBar(_ row: ReportBlock.Row) -> some View {
        let parts = Array(zip(card.segments, row.levels ?? [])).filter { $0.1 > 0 }
        let value = max(1, row.value ?? 1)
        return GeometryReader { geo in
            let width = max(8, geo.size.width * (row.bar ?? 0))
            let gaps = CGFloat(max(0, parts.count - 1)) * 2
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.Colors.surfaceMuted)
                HStack(spacing: 2) {
                    ForEach(Array(parts.enumerated()), id: \.offset) { _, part in
                        Rectangle()
                            .fill(CardPalette.level(part.0.level))
                            .frame(width: max(3, (width - gaps) * part.1 / value))
                    }
                }
                .frame(width: width, alignment: .leading)
                .clipShape(Capsule())
            }
        }
        .frame(height: 6)
    }
}

/// One aging row: the whole row opens its sheet (grey › as the cue). Swipe left for the first row action.
private struct AgingRow<Bar: View>: View {
    let row: ReportBlock.Row
    let opensSheet: Bool
    let swipeAction: ReportBlock.Action?
    let open: () -> Void
    let run: (CardRun) -> Void
    @ViewBuilder var bar: () -> Bar
    @State private var offset: CGFloat = 0
    private let reveal: CGFloat = 104

    var body: some View {
        ZStack(alignment: .trailing) {
            if let swipeAction, offset < 0 {
                Button {
                    withAnimation(.snappy) { offset = 0 }
                    if let r = CardRun.from(swipeAction) { run(r) }
                } label: {
                    Text(swipeAction.label)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(.white)
                        .frame(width: reveal - 8)
                        .frame(maxHeight: .infinity)
                        .background(Theme.Colors.primary, in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
                }
                .buttonStyle(.plain)
                .padding(.vertical, 6)
                .transition(.opacity)
            }
            Button {
                if offset != 0 { withAnimation(.snappy) { offset = 0 } } else { open() }
            } label: {
                HStack(alignment: .center, spacing: Theme.Spacing.sm) {
                    VStack(alignment: .leading, spacing: 8) {
                        HStack(alignment: .center, spacing: Theme.Spacing.sm) {
                            VStack(alignment: .leading, spacing: 3) {
                                Text(row.title)
                                    .font(.subheadline.weight(.semibold))
                                    .foregroundStyle(Theme.Colors.textPrimary)
                                    .lineLimit(1)
                                Text([row.sub, row.meta].compactMap { $0 }.joined(separator: " · "))
                                    .font(.caption)
                                    .foregroundStyle(row.metaTone == "critical" ? CardPalette.level(4) : Theme.Colors.textSecondary)
                            }
                            Spacer(minLength: Theme.Spacing.sm)
                            Text(row.text ?? "")
                                .font(.subheadline.weight(.semibold).monospacedDigit())
                                .foregroundStyle(Theme.Colors.textPrimary)
                        }
                        // Only when this row's balance spans 2+ age groups (mini_bar: split_only).
                        if row.bar != nil { bar() }
                    }
                    if opensSheet {
                        Image(systemName: "chevron.right")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(Theme.Colors.textTertiary)
                    }
                }
                .padding(.vertical, 10)
                .contentShape(Rectangle())
                .background(Theme.Colors.card)
            }
            .buttonStyle(.plain)
            .offset(x: offset)
            .simultaneousGesture(swipeAction == nil ? nil : DragGesture(minimumDistance: 24)
                .onChanged { g in
                    guard abs(g.translation.width) > abs(g.translation.height) * 1.5 else { return }
                    offset = min(0, max(-reveal, g.translation.width + (offset <= -reveal ? -reveal : 0)))
                }
                .onEnded { g in
                    withAnimation(.snappy) { offset = g.translation.width < -reveal / 2 ? -reveal : 0 }
                })
        }
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isButton)
        .accessibilityHint(opensSheet ? L("Opens details") : "")
        .accessibilityActions {
            ForEach(Array((row.actions ?? []).enumerated()), id: \.offset) { _, a in
                if let r = CardRun.from(a) { Button(a.label) { run(r) } }
            }
        }
    }
}

/// A row's sheet: its total, then each record (aging: each bill with its age dot; breakdown: each payment /
/// receipt), then the row actions.
private struct RowSheet: View {
    let row: ReportBlock.Row
    let currency: String?
    let run: (CardRun) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 6) {
                Text(row.title)
                    .font(.headline)
                    .foregroundStyle(Theme.Colors.textPrimary)
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    if let currency { Text(currency).font(.subheadline.weight(.semibold)).foregroundStyle(Theme.Colors.textSecondary) }
                    Text(row.text ?? "").font(.system(.title2, design: .rounded).weight(.bold).monospacedDigit())
                }
                // Aging: 「3 張單 · 最舊逾期 112 日」. Breakdown: 「8 個工程」 and the change vs last year.
                HStack(spacing: 4) {
                    let bits = [row.sub, row.meta ?? row.note].compactMap { $0 }
                    if !bits.isEmpty { Text(bits.joined(separator: " · ")) }
                    if let delta = row.delta {
                        if !bits.isEmpty { Text("·") }
                        if delta.basis == nil, let vs = delta.vs { Text(L("vs %@", vs)) }   // 較去年 ↑13%
                        RowDelta(delta: delta)
                    }
                }
                .font(.caption)
                .foregroundStyle(row.metaTone == "critical" ? CardPalette.level(4) : Theme.Colors.textSecondary)
            }
            .padding(.horizontal, Theme.Spacing.lg)
            .padding(.top, Theme.Spacing.xl)
            .padding(.bottom, Theme.Spacing.md)

            ScrollView {
                VStack(spacing: 0) {
                    ForEach(Array((row.items ?? []).enumerated()), id: \.offset) { i, item in
                        if i > 0 { Divider() }
                        HStack(alignment: .center, spacing: Theme.Spacing.sm) {
                            if let level = item.level { Circle().fill(CardPalette.level(level)).frame(width: 8, height: 8) }
                            VStack(alignment: .leading, spacing: 3) {
                                Text(item.title)
                                    .font(.subheadline)
                                    .foregroundStyle(Theme.Colors.textPrimary)
                                    .lineLimit(2)
                                Text([item.sub, item.meta].compactMap { $0 }.joined(separator: " · "))
                                    .font(.caption)
                                    .foregroundStyle(Theme.Colors.textSecondary)
                            }
                            Spacer(minLength: Theme.Spacing.sm)
                            Text(item.text ?? "")
                                .font(.subheadline.weight(.semibold).monospacedDigit())
                                .foregroundStyle(Theme.Colors.textPrimary)
                        }
                        .padding(.vertical, 12)
                    }
                }
                .padding(.horizontal, Theme.Spacing.lg)
            }

            let actions = (row.actions ?? []).compactMap { a in CardRun.from(a).map { (a.label, $0) } }
            if !actions.isEmpty {
                VStack(spacing: Theme.Spacing.sm) {
                    ForEach(Array(actions.enumerated()), id: \.offset) { i, pair in
                        Button { Haptics.tap(); run(pair.1) } label: {
                            Text(pair.0)
                                .font(.body.weight(.semibold))
                                .foregroundStyle(i == 0 ? Color.white : Theme.Colors.primary)
                                .frame(maxWidth: .infinity)
                                .frame(height: 50)
                                .background(i == 0 ? Theme.Colors.primary : Theme.Colors.primarySoft,
                                            in: RoundedRectangle(cornerRadius: Theme.Radius.lg, style: .continuous))
                        }
                        .buttonStyle(PressableButtonStyle())
                    }
                }
                .padding(Theme.Spacing.lg)
            }
        }
        .background(Theme.Colors.background)
    }
}

// MARK: list

struct ListCardView: View {
    let card: ReportBlock
    let run: (CardRun) -> Void
    @State private var shown: Int = 0
    @State private var showSheet = false

    private var limit: Int { shown == 0 ? (card.rowsShow ?? 8) : shown }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            CardHeader(title: card.title, subtitle: card.period?.range) {
                if card.rows.count > 1 {
                    Button { showSheet = true } label: {
                        Image(systemName: "line.3.horizontal.decrease.circle")
                            .font(.title3)
                            .foregroundStyle(Theme.Colors.primary)
                    }
                    .accessibilityLabel(L("Filter"))
                }
            }
            if card.hero?.exact != nil || card.currency != nil { CardHero(card: card) }
            VStack(spacing: 0) {
                ForEach(Array(card.rows.prefix(limit).enumerated()), id: \.offset) { i, row in
                    if i > 0 { Divider() }
                    CardListRow(row: row, number: card.numbered == true ? i + 1 : nil)
                }
            }
            if card.rows.count > limit {
                Button {
                    withAnimation(.snappy) { shown = limit + (card.more?.step ?? 20) }
                } label: {
                    HStack(spacing: 4) {
                        Text(card.more?.label ?? L("Show more"))
                        Image(systemName: "chevron.down").font(.caption2.weight(.bold))
                    }
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Theme.Colors.primary)
                    .frame(maxWidth: .infinity, minHeight: 40)
                    .background(Theme.Colors.primarySoft, in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
                }
                .buttonStyle(.plain)
            }
            CardChips(actions: card.actions, run: run)
            CardFooter(footer: card.footer, run: run)
        }
        .sheet(isPresented: $showSheet) { ListSheet(card: card) }
    }
}

/// A record: name first, number small after; status pill and the amount on the right.
private struct CardListRow: View {
    let row: ReportBlock.Row
    var number: Int?

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            if let number {
                Text("\(number)")
                    .font(.caption.monospacedDigit())
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .frame(minWidth: 16, alignment: .trailing)
                    .padding(.top, 2)
            }
            VStack(alignment: .leading, spacing: 3) {
                Text(row.title)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .lineLimit(2)
                if let sub = row.sub {
                    Text(sub).font(.caption).foregroundStyle(Theme.Colors.textSecondary).lineLimit(1)
                }
            }
            Spacer(minLength: Theme.Spacing.sm)
            VStack(alignment: .trailing, spacing: 4) {
                if let text = row.text {
                    Text(text)
                        .font(.subheadline.weight(.semibold).monospacedDigit())
                        .foregroundStyle(Theme.Colors.textPrimary)
                }
                HStack(spacing: 6) {
                    if let meta = row.meta {
                        Text(meta).font(.caption).foregroundStyle(Theme.Colors.textSecondary)
                    }
                    if let pill = row.pill {
                        Text(pill.text)
                            .font(.caption2.weight(.semibold))
                            .foregroundStyle(CardPalette.tone(pill.tone))
                            .padding(.horizontal, 7)
                            .padding(.vertical, 2)
                            .background(CardPalette.tone(pill.tone).opacity(0.12), in: Capsule())
                    }
                }
                .fixedSize()
            }
        }
        .padding(.vertical, 10)
        .accessibilityElement(children: .combine)
    }
}

/// Every record of a list card, with 完成 top left and sort / filters top right.
struct ListSheet: View {
    let card: ReportBlock
    @Environment(\.dismiss) private var dismiss

    enum SortOrder: String { case original, newest, oldest, largest, smallest }
    enum DateRange: String { case all, within30, from30to90, over90 }
    enum AmountRange: String { case all, under10k, from10to30k, over30k }

    @State private var sort: SortOrder = .original
    @State private var dateRange: DateRange = .all
    @State private var amountRange: AmountRange = .all
    @State private var pill: String?

    private static let isoDay: DateFormatter = {
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd"
        return f
    }()

    private var hasDates: Bool { card.rows.contains { $0.date != nil } }
    private var hasAmounts: Bool { card.rows.contains { $0.value != nil } }
    private var pills: [ReportBlock.Pill] {
        var seen = Set<String>()
        return card.rows.compactMap(\.pill).filter { seen.insert($0.text).inserted }
    }
    private var isFiltered: Bool { sort != .original || dateRange != .all || amountRange != .all || pill != nil }

    private var rows: [ReportBlock.Row] {
        let today = Calendar.current.startOfDay(for: Date())
        let kept = card.rows.filter { r in
            if let pill, r.pill?.text != pill { return false }
            if dateRange != .all {
                guard let d = r.date.flatMap({ Self.isoDay.date(from: $0) }) else { return false }
                let days = Calendar.current.dateComponents([.day], from: d, to: today).day ?? 0
                switch dateRange {
                case .within30: if days >= 30 { return false }
                case .from30to90: if days < 30 || days > 90 { return false }
                case .over90: if days <= 90 { return false }
                case .all: break
                }
            }
            if amountRange != .all {
                guard let a = r.value else { return false }
                switch amountRange {
                case .under10k: if a >= 10_000 { return false }
                case .from10to30k: if a < 10_000 || a > 30_000 { return false }
                case .over30k: if a <= 30_000 { return false }
                case .all: break
                }
            }
            return true
        }
        switch sort {
        case .original: return kept
        case .newest: return kept.sorted { ($0.date ?? "") > ($1.date ?? "") }
        case .oldest: return kept.sorted { ($0.date ?? "~") < ($1.date ?? "~") }
        case .largest: return kept.sorted { ($0.value ?? 0) > ($1.value ?? 0) }
        case .smallest: return kept.sorted { ($0.value ?? 0) < ($1.value ?? 0) }
        }
    }

    private var header: String {
        let shown = rows
        let count = L("%lld records", shown.count)
        guard hasAmounts else { return count }
        let sum = shown.reduce(0) { $0 + ($1.value ?? 0) }
        return "\(card.currency.map { "\($0) $" } ?? "")\(sum.formatted(.number.precision(.fractionLength(0)))) · \(count)"
    }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    let shown = rows
                    if shown.isEmpty {
                        Text(L("No records match")).font(.subheadline).foregroundStyle(Theme.Colors.textSecondary)
                    }
                    ForEach(Array(shown.enumerated()), id: \.offset) { _, row in CardListRow(row: row) }
                } header: {
                    Text(header).font(.headline.monospacedDigit()).foregroundStyle(Theme.Colors.textPrimary).textCase(nil)
                }
            }
            .navigationTitle(card.title)
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Done") { dismiss() } }
                ToolbarItem(placement: .primaryAction) { filterMenu }
            }
        }
    }

    private var filterMenu: some View {
        Menu {
            Picker(L("Sort"), selection: $sort) {
                Text(L("Default order")).tag(SortOrder.original)
                if hasDates {
                    Text(L("Newest first")).tag(SortOrder.newest)
                    Text(L("Oldest first")).tag(SortOrder.oldest)
                }
                if hasAmounts {
                    Text(L("Largest amount first")).tag(SortOrder.largest)
                    Text(L("Smallest amount first")).tag(SortOrder.smallest)
                }
            }
            .pickerStyle(.inline)
            if pills.count > 1 {
                Picker(L("Status"), selection: $pill) {
                    Text(L("All")).tag(String?.none)
                    ForEach(pills, id: \.text) { Text($0.text).tag(String?.some($0.text)) }
                }
                .pickerStyle(.menu)
            }
            if hasDates {
                Picker(L("Date"), selection: $dateRange) {
                    Text(L("All dates")).tag(DateRange.all)
                    Text(L("Within 30 days")).tag(DateRange.within30)
                    Text(L("30–90 days ago")).tag(DateRange.from30to90)
                    Text(L("Over 90 days ago")).tag(DateRange.over90)
                }
                .pickerStyle(.menu)
            }
            if hasAmounts {
                Picker(L("Amount"), selection: $amountRange) {
                    Text(L("Any amount")).tag(AmountRange.all)
                    Text(L("Under %@", "10,000")).tag(AmountRange.under10k)
                    Text("10,000 – 30,000").tag(AmountRange.from10to30k)
                    Text(L("Over %@", "30,000")).tag(AmountRange.over30k)
                }
                .pickerStyle(.menu)
            }
            if isFiltered {
                Button(L("Clear filters"), role: .destructive) {
                    sort = .original; dateRange = .all; amountRange = .all; pill = nil
                }
            }
        } label: {
            Image(systemName: isFiltered ? "line.3.horizontal.decrease.circle.fill" : "line.3.horizontal.decrease.circle")
        }
        .accessibilityLabel(L("Filter"))
    }
}

/// Bars (or a line for long series) in the dataviz house style: one blue series,
/// capped bars with rounded tops, hairline horizontal grid only, one direct label
/// (the peak), and tap / drag to read any point. Axis labels are short:
/// "2026-03" → "3月" / "Mar", "2026 Q2" → "Q2" when every point is in one year.
struct ReportChart: View {
    let points: [ReportBlock.Point]
    var isLine: Bool = false
    @State private var selected: String?

    private var sameYear: Bool {
        Set(points.map { String($0.label.prefix(4)) }).count == 1
    }

    private func short(_ label: String) -> String {
        if let m = label.wholeMatch(of: /(\d{4})-(\d{2})/), let month = Int(m.2) {
            var cal = Calendar(identifier: .gregorian)
            cal.locale = AppLanguage.current.locale
            let names = cal.shortMonthSymbols
            let name = names.indices.contains(month - 1) ? names[month - 1] : String(month)
            return sameYear ? name : "\(m.1.suffix(2))/\(m.2)"
        }
        if sameYear, let q = label.wholeMatch(of: /\d{4} (Q\d)/) { return String(q.1) }
        return label
    }

    private func axis(_ v: Double) -> String {
        let a = abs(v)
        if a >= 1_000_000 { return String(format: a >= 10_000_000 ? "%.0fM" : "%.1fM", v / 1_000_000) }
        if a >= 1_000 { return String(format: "%.0fK", v / 1_000) }
        return String(format: "%.0f", v)
    }

    /// The point a label rides on: the selected one, else the peak.
    private var focus: ReportBlock.Point? {
        if let selected, let p = points.first(where: { short($0.label) == selected }) { return p }
        return points.max { $0.value < $1.value }
    }

    private var blue: Color { Theme.Colors.primary }

    var body: some View {
        Chart {
            ForEach(points) { p in
                let x = short(p.label)
                let dim = selected != nil && selected != x
                if isLine {
                    AreaMark(x: .value("Period", x), y: .value("Value", p.value))
                        .foregroundStyle(blue.opacity(0.10))
                        .interpolationMethod(.monotone)
                    LineMark(x: .value("Period", x), y: .value("Value", p.value))
                        .foregroundStyle(blue)
                        .lineStyle(StrokeStyle(lineWidth: 2, lineCap: .round, lineJoin: .round))
                        .interpolationMethod(.monotone)
                } else {
                    BarMark(x: .value("Period", x), y: .value("Value", p.value), width: .fixed(barWidth))
                        .foregroundStyle(blue.opacity(dim ? 0.3 : 1))
                        .clipShape(UnevenRoundedRectangle(topLeadingRadius: 4, topTrailingRadius: 4, style: .continuous))
                        // Only the focused bar (selected, else the peak) carries its value.
                        .annotation(position: .top, spacing: 4, overflowResolution: .init(x: .fit(to: .chart), y: .disabled)) {
                            if focus?.id == p.id { callout(p) }
                        }
                }
            }
            if let f = focus {
                let x = short(f.label)
                if isLine {
                    // Ring the point in the card colour so it reads over the line.
                    PointMark(x: .value("Period", x), y: .value("Value", f.value))
                        .foregroundStyle(Theme.Colors.card)
                        .symbolSize(130)
                    PointMark(x: .value("Period", x), y: .value("Value", f.value))
                        .foregroundStyle(blue)
                        .symbolSize(60)
                        .annotation(position: .top, spacing: 6, overflowResolution: .init(x: .fit(to: .chart), y: .disabled)) {
                            callout(f)
                        }
                }
                if selected != nil {
                    RuleMark(x: .value("Period", x))
                        .foregroundStyle(Theme.Colors.border)
                        .lineStyle(StrokeStyle(lineWidth: 1))
                        .zIndex(-1)
                }
            }
        }
        .chartXSelection(value: $selected)
        .chartYAxis {
            AxisMarks(position: .leading, values: .automatic(desiredCount: 4)) { value in
                AxisGridLine(stroke: StrokeStyle(lineWidth: 0.5))
                    .foregroundStyle(Theme.Colors.border)
                AxisValueLabel {
                    if let v = value.as(Double.self) {
                        Text(axis(v))
                            .font(.caption2.monospacedDigit())
                            .foregroundStyle(Theme.Colors.textTertiary)
                    }
                }
            }
        }
        .chartXAxis {
            AxisMarks { value in
                // Long series: only every few labels (xTicks), so they never collide.
                if let label = value.as(String.self), xTicks.contains(label) {
                    AxisValueLabel(collisionResolution: .disabled) {
                        Text(label)
                            .font(.caption2)
                            .foregroundStyle(Theme.Colors.textSecondary)
                            .fixedSize()
                    }
                }
            }
        }
        // Headroom above the peak for its label (padding the plot would shift the bars off the grid).
        .chartYScale(domain: 0...yTop)
        .frame(height: 190)
        .sensoryFeedback(.selection, trigger: selected)
        .accessibilityLabel(points.map { "\($0.label) \($0.text ?? String($0.value))" }.joined(separator: ", "))
    }

    /// At most ~6 axis labels, evenly spaced and always the latest, so long series stay legible.
    private var xTicks: [String] {
        let labels = points.map { short($0.label) }
        guard labels.count > 8 else { return labels }
        let step = Int((Double(labels.count) / 6).rounded(.up))
        var picks = stride(from: labels.count - 1, through: 0, by: -step).map { labels[$0] }
        picks.reverse()
        return picks
    }

    private var yTop: Double {
        let peak = points.map(\.value).max() ?? 0
        return peak > 0 ? peak * 1.18 : 1
    }

    /// Bars stay thin and leave air between them; fewer points get wider bars, capped at 22 pt.
    private var barWidth: CGFloat {
        let n = max(points.count, 1)
        return min(22, max(8, 260 / CGFloat(n) - 8))
    }

    private func callout(_ p: ReportBlock.Point) -> some View {
        let text = p.text ?? axis(p.value)
        return VStack(spacing: 0) {
            if selected != nil {
                Text(short(p.label))
                    .font(.caption2)
                    .foregroundStyle(Theme.Colors.textSecondary)
            }
            Text(text)
                .font(.caption.weight(.semibold).monospacedDigit())
                .foregroundStyle(Theme.Colors.textPrimary)
        }
        .padding(.horizontal, selected != nil ? 8 : 0)
        .padding(.vertical, selected != nil ? 4 : 0)
        .background {
            if selected != nil {
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .fill(Theme.Colors.card)
                    .shadow(color: .black.opacity(0.08), radius: 6, y: 2)
            }
        }
        .fixedSize()
    }
}

