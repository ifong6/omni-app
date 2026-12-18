import SwiftUI

/// Profile → Language: an iPhone-style list of app languages with a checkmark.
/// Separate from the Voice → Speech Language used for dictation.
struct LanguageSettingsView: View {
    @Environment(AppSettings.self) private var settings

    var body: some View {
        List {
            Section {
                ForEach(AppLanguage.allCases) { language in
                    Button {
                        guard settings.appLanguage != language else { return }
                        Haptics.selection()
                        settings.appLanguage = language
                    } label: {
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(verbatim: language.nativeName)
                                    .foregroundStyle(Theme.Colors.textPrimary)
                                Text(L(language.nameKey))
                                    .font(.subheadline)
                                    .foregroundStyle(Theme.Colors.textSecondary)
                            }
                            Spacer()
                            if settings.appLanguage == language {
                                Image(systemName: "checkmark")
                                    .font(.body.weight(.semibold))
                                    .foregroundStyle(Theme.Colors.primary)
                            }
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("language-\(language.rawValue)")
                    .accessibilityAddTraits(settings.appLanguage == language ? .isSelected : [])
                }
            } header: {
                Text("App Language")
            } footer: {
                Text("Omni's replies follow the language you write in.")
            }
        }
        #if os(iOS)
        .listStyle(.insetGrouped)
        #endif
        .navigationTitle("Language")
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
    }
}
