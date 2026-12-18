import SwiftUI

/// An action the user picked (swipe, context menu, detail button or bulk bar) that
/// still needs confirmation + an optional reasoning note.
struct PendingExceptionAction: Identifiable {
    let id = UUID()
    let action: ExceptionAction
    let exceptions: [ReconcileException]

    var exceptionIds: [String] { exceptions.map(\.id) }

    var title: String {
        exceptions.count == 1
            ? L("%@ exception", action.label)
            : L("%@ %lld exceptions", action.label, exceptions.count)
    }
}

/// Confirmation sheet with an optional note → POST …/exceptions/{id}/action (or bulk-actions).
/// `onConfirm` performs the request; the sheet dismisses when it returns (errors surface
/// on the presenting screen).
struct ExceptionActionSheet: View {
    let pending: PendingExceptionAction
    let onConfirm: (String) async -> Bool

    @Environment(\.dismiss) private var dismiss
    @State private var note = ""
    @State private var isSubmitting = false
    @FocusState private var noteFocused: Bool

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    if pending.exceptions.count == 1, let exception = pending.exceptions.first {
                        ExceptionRow(exception: exception)
                    } else {
                        HStack {
                            Image(systemName: pending.action.systemImage)
                                .foregroundStyle(pending.action.tone.color)
                            Text(L("%lld exceptions selected", pending.exceptions.count))
                                .font(.subheadline.weight(.medium))
                            Spacer()
                            let total = pending.exceptions.reduce(0) { $0 + ($1.transaction?.amount ?? 0) }
                            Text(Formatters.currency(total))
                                .font(.subheadline.monospacedDigit())
                                .foregroundStyle(Theme.Colors.textSecondary)
                        }
                    }
                }

                Section {
                    TextField(L(placeholder), text: $note, axis: .vertical)
                        .lineLimit(3...6)
                        .focused($noteFocused)
                } header: {
                    Text("Note (optional)")
                } footer: {
                    Text("Saved to the audit log with your action.")
                }

                Section {
                    PrimaryButton(pending.action.label, systemImage: pending.action.systemImage,
                                  style: pending.action == .reject ? .destructive : .filled,
                                  isLoading: isSubmitting) {
                        submit()
                    }
                    .listRowInsets(EdgeInsets())
                    .listRowBackground(Color.clear)
                }
            }
            .navigationTitle(pending.title)
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                        .disabled(isSubmitting)
                }
            }
            .interactiveDismissDisabled(isSubmitting)
        }
        .presentationDetents([.medium, .large])
    }

    private var placeholder: String {
        switch pending.action {
        case .approve: return L("e.g. Bank fee confirmed with statement")
        case .reject: return L("Why is this not valid?")
        case .escalate: return L("What needs a second look?")
        case .requestDocs: return L("Which documents are missing?")
        }
    }

    private func submit() {
        guard !isSubmitting else { return }
        noteFocused = false
        isSubmitting = true
        Task {
            _ = await onConfirm(note)
            isSubmitting = false
            dismiss()
        }
    }
}
