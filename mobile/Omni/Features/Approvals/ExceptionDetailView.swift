import SwiftUI

/// One exception: transaction, explanation, bank-vs-ledger diff and action buttons.
/// Web ref: finance-reconciliation/components/ExceptionDetail.tsx.
struct ExceptionDetailView: View {
    let exceptionId: String

    @Environment(AppEnvironment.self) private var env
    @Environment(ReconciliationStore.self) private var store

    @State private var exception: ReconcileException?
    @State private var diff: ExceptionDiff?
    @State private var diffUnavailable = false
    @State private var loadError: APIError?
    @State private var pendingAction: PendingExceptionAction?

    var body: some View {
        Group {
            if let exception {
                detail(exception)
            } else if let loadError {
                ScrollView {
                    VStack(spacing: Theme.Spacing.lg) {
                        ErrorBanner(error: loadError, retry: { Task { await load() } })
                        if loadError.isNotFound {
                            EmptyStateView(systemImage: "questionmark.folder", title: "Exception not found",
                                           message: "It may belong to a run that's no longer on the server.")
                        }
                    }
                    .padding(Theme.Spacing.lg)
                }
            } else {
                LoadingView("Loading exception…")
            }
        }
        .omniScreenBackground()
        .navigationTitle(exception?.issueType.label ?? L("Exception"))
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
        .task { if exception == nil { await load() } }
        .refreshable { await load() }
        .sheet(item: $pendingAction) { pending in
            ExceptionActionSheet(pending: pending) { note in
                let ok = await store.perform(pending.action, on: pending.exceptionIds, reasoning: note, env: env)
                await load()
                return ok
            }
        }
    }

    // MARK: Content

    private func detail(_ exception: ReconcileException) -> some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Theme.Spacing.lg) {
                if let message = store.bannerMessage {
                    ErrorBanner(message: message, dismiss: { store.bannerMessage = nil })
                }
                headerCard(exception)
                if let tx = exception.transaction { transactionCard(tx) }
                explanationCard(exception)
                diffCard
                if exception.auditAction?.nonEmpty != nil { auditCard(exception) }
            }
            .padding(Theme.Spacing.lg)
        }
        .safeAreaInset(edge: .bottom) {
            if !exception.status.allowedActions.isEmpty { actionBar(exception) }
        }
    }

    private func headerCard(_ exception: ReconcileException) -> some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            HStack(spacing: Theme.Spacing.sm) {
                Image(systemName: exception.issueType.systemImage)
                    .font(.system(size: 18, weight: .semibold))
                    .foregroundStyle(exception.issueType.color)
                    .frame(width: 40, height: 40)
                    .background(exception.issueType.color.opacity(0.12), in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
                VStack(alignment: .leading, spacing: 2) {
                    Text(exception.issueType.label)
                        .font(.headline)
                        .foregroundStyle(Theme.Colors.textPrimary)
                    Text(exception.id)
                        .font(Theme.Fonts.mono)
                        .foregroundStyle(Theme.Colors.textTertiary)
                        .lineLimit(1)
                        .truncationMode(.middle)
                }
                Spacer(minLength: 0)
                StatusBadge(status: exception.status)
            }
            if let amount = exception.transaction?.amount {
                Text(Formatters.currency(amount))
                    .font(Theme.Fonts.statValue)
                    .foregroundStyle(amount < 0 ? Theme.Status.red : Theme.Colors.textPrimary)
            }
            if exception.aiFixable {
                StatusBadge(text: "AI fixable", tone: .accent, systemImage: "sparkles")
            }
        }
        .cardStyle()
    }

    private func transactionCard(_ tx: ReconcileTransaction) -> some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            SectionHeader("Transaction")
            ApprovalKeyValueRow(key: "Date", value: tx.date.map { Formatters.date($0) })
            ApprovalKeyValueRow(key: "Amount", value: Formatters.currency(tx.amount))
            ApprovalKeyValueRow(key: "Description", value: tx.description)
            ApprovalKeyValueRow(key: "Counterparty", value: tx.counterparty)
            ApprovalKeyValueRow(key: "Type", value: tx.transactionType.map { ExceptionStatus.humanize($0) })
            ApprovalKeyValueRow(key: "Source", value: tx.source.map { $0.lowercased() == "excel" ? "Ledger" : $0.capitalized })
            ApprovalKeyValueRow(key: "Category", value: tx.category)
            ApprovalKeyValueRow(key: "Remarks", value: tx.remarks)
        }
        .cardStyle()
    }

    private func explanationCard(_ exception: ReconcileException) -> some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            SectionHeader("Why it was flagged")
            Text(exception.explanation.nonEmpty ?? L("No explanation provided."))
                .font(.subheadline)
                .foregroundStyle(Theme.Colors.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
            if let suggestion = exception.suggestedAction?.nonEmpty {
                HStack(alignment: .top, spacing: Theme.Spacing.sm) {
                    Image(systemName: "lightbulb.fill").foregroundStyle(Theme.Status.amber)
                    Text(suggestion)
                        .font(.subheadline)
                        .foregroundStyle(Theme.Colors.textPrimary)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .padding(Theme.Spacing.md)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Theme.Status.amber.opacity(0.08), in: RoundedRectangle(cornerRadius: Theme.Radius.md, style: .continuous))
            }
        }
        .cardStyle()
    }

    @ViewBuilder
    private var diffCard: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.md) {
            HStack {
                SectionHeader("Bank vs ledger")
                if let diff { StatusBadge(status: diff.overallStatus, size: .small) }
            }
            if let diff, !diff.fields.isEmpty {
                ForEach(diff.fields) { field in
                    DiffFieldRow(field: field)
                    if field.id != diff.fields.last?.id { Divider() }
                }
            } else if diffUnavailable || diff != nil {
                Text("No field comparison available for this exception.")
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textSecondary)
            } else {
                ProgressView().frame(maxWidth: .infinity)
            }
        }
        .cardStyle()
    }

    private func auditCard(_ exception: ReconcileException) -> some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            SectionHeader("Last action")
            ApprovalKeyValueRow(key: "Action", value: exception.auditAction.map { ExceptionStatus.humanize($0) })
            ApprovalKeyValueRow(key: "By", value: exception.auditedBy)
            ApprovalKeyValueRow(key: "When", value: exception.auditedAt.flatMap { Formatters.parseDate($0) }.map { Formatters.dateTime($0) })
            ApprovalKeyValueRow(key: "Note", value: exception.auditReasoning)
        }
        .cardStyle()
    }

    private func actionBar(_ exception: ReconcileException) -> some View {
        let actions = exception.status.allowedActions
        return VStack(spacing: Theme.Spacing.sm) {
            if actions.contains(.approve) {
                PrimaryButton(ExceptionAction.approve.label, systemImage: ExceptionAction.approve.systemImage) {
                    pendingAction = PendingExceptionAction(action: .approve, exceptions: [exception])
                }
            }
            HStack(spacing: Theme.Spacing.sm) {
                ForEach(actions.filter { $0 != .approve }) { action in
                    PrimaryButton(action.label, systemImage: action.systemImage,
                                  style: action == .reject ? .destructive : .outline) {
                        pendingAction = PendingExceptionAction(action: action, exceptions: [exception])
                    }
                }
            }
        }
        .padding(.horizontal, Theme.Spacing.lg)
        .padding(.vertical, Theme.Spacing.md)
        .background(.bar)
    }

    // MARK: Networking

    private func load() async {
        do {
            exception = try await env.api.send(Endpoints.reconcileException(id: exceptionId))
            loadError = nil
        } catch {
            let e = APIError.wrap(error)
            if !e.isCancellation { loadError = e }
            return
        }
        do {
            diff = try await env.api.send(Endpoints.reconcileExceptionDiff(id: exceptionId))
            diffUnavailable = false
        } catch {
            let e = APIError.wrap(error)
            if !e.isCancellation { diffUnavailable = true }
        }
    }
}

// MARK: - Rows

private struct DiffFieldRow: View {
    let field: FieldDiff

    var body: some View {
        VStack(alignment: .leading, spacing: Theme.Spacing.xs) {
            HStack {
                Text(ExceptionStatus.humanize(field.fieldName))
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.Colors.textPrimary)
                Spacer()
                StatusBadge(status: field.status, size: .small)
            }
            HStack(alignment: .top, spacing: Theme.Spacing.sm) {
                column("Bank", field.bankValue)
                column("Ledger", field.excelValue)
            }
            if let note = field.note.nonEmpty {
                Text(note)
                    .font(.caption)
                    .foregroundStyle(Theme.Colors.textSecondary)
            }
        }
    }

    private func column(_ title: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title.uppercased())
                .font(.caption2.weight(.semibold))
                .foregroundStyle(Theme.Colors.textTertiary)
            Text(value.nonEmpty ?? "—")
                .font(.footnote)
                .foregroundStyle(field.status == .match ? Theme.Colors.textPrimary : field.status.color)
                .fixedSize(horizontal: false, vertical: true)
                .textSelection(.enabled)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(Theme.Spacing.sm)
        .background(Theme.Colors.surfaceMuted, in: RoundedRectangle(cornerRadius: Theme.Radius.sm, style: .continuous))
    }
}

/// "Key ........ value" row; hidden when value is empty.
struct ApprovalKeyValueRow: View {
    let key: String
    let value: String?

    var body: some View {
        if let value = value?.nonEmpty {
            HStack(alignment: .firstTextBaseline, spacing: Theme.Spacing.md) {
                Text(L(key))
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textSecondary)
                    .frame(width: 104, alignment: .leading)
                Text(value)
                    .font(.subheadline)
                    .foregroundStyle(Theme.Colors.textPrimary)
                    .frame(maxWidth: .infinity, alignment: .trailing)
                    .multilineTextAlignment(.trailing)
                    .textSelection(.enabled)
            }
        }
    }
}
