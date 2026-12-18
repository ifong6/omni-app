import SwiftUI

/// Lightweight Markdown for agent replies.
///
/// `Text(AttributedString(markdown:))` only renders inline syntax well, so lines
/// are grouped into blocks first: headings, bullet / numbered list items, code
/// fences and paragraphs. Inline syntax (bold, italic, code, links) is parsed per
/// block with a plain-text fallback when parsing fails.
struct MarkdownText: View {
    let source: String
    var foreground: Color = Theme.Colors.textPrimary

    var body: some View {
        let blocks = Self.parse(source)
        VStack(alignment: .leading, spacing: Theme.Spacing.sm) {
            ForEach(Array(blocks.enumerated()), id: \.offset) { _, block in
                view(for: block)
            }
        }
    }

    @ViewBuilder
    private func view(for block: Block) -> some View {
        switch block {
        case .heading(let level, let text):
            Text(Self.inline(text))
                .font(level <= 1 ? .title3.weight(.bold) : level == 2 ? .headline : .subheadline.weight(.semibold))
                .foregroundStyle(foreground)
        case .bullet(let marker, let text, let indent):
            HStack(alignment: .firstTextBaseline, spacing: Theme.Spacing.xs) {
                Text(marker)
                    .foregroundStyle(foreground.opacity(0.7))
                    .monospacedDigit()
                Text(Self.inline(text))
                    .foregroundStyle(foreground)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            .padding(.leading, CGFloat(indent) * 12)
        case .code(let text):
            ScrollView(.horizontal, showsIndicators: false) {
                Text(text)
                    .font(Theme.Fonts.mono)
                    .foregroundStyle(foreground)
                    .padding(Theme.Spacing.sm)
            }
            .background(Color.primary.opacity(0.06), in: RoundedRectangle(cornerRadius: Theme.Radius.sm))
        case .paragraph(let text):
            Text(Self.inline(text))
                .foregroundStyle(foreground)
                .frame(maxWidth: .infinity, alignment: .leading)
        case .rule:
            Divider()
        }
    }

    // MARK: - Parsing

    enum Block: Equatable {
        case heading(level: Int, text: String)
        case bullet(marker: String, text: String, indent: Int)
        case code(String)
        case paragraph(String)
        case rule
    }

    static func inline(_ text: String) -> AttributedString {
        let options = AttributedString.MarkdownParsingOptions(
            allowsExtendedAttributes: false,
            interpretedSyntax: .inlineOnlyPreservingWhitespace,
            failurePolicy: .returnPartiallyParsedIfPossible
        )
        return (try? AttributedString(markdown: text, options: options)) ?? AttributedString(text)
    }

    static func parse(_ source: String) -> [Block] {
        var blocks: [Block] = []
        var paragraph: [String] = []
        var code: [String]?

        func flushParagraph() {
            let text = paragraph.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
            if !text.isEmpty { blocks.append(.paragraph(text)) }
            paragraph = []
        }

        for rawLine in source.replacingOccurrences(of: "\r\n", with: "\n").components(separatedBy: "\n") {
            let trimmed = rawLine.trimmingCharacters(in: .whitespaces)

            if trimmed.hasPrefix("```") {
                if let lines = code {
                    blocks.append(.code(lines.joined(separator: "\n")))
                    code = nil
                } else {
                    flushParagraph()
                    code = []
                }
                continue
            }
            if code != nil {
                code?.append(rawLine)
                continue
            }
            if trimmed.isEmpty {
                flushParagraph()
                continue
            }
            if trimmed == "---" || trimmed == "***" || trimmed == "___" {
                flushParagraph()
                blocks.append(.rule)
                continue
            }
            if trimmed.hasPrefix("#") {
                let level = trimmed.prefix(while: { $0 == "#" }).count
                let rest = trimmed.dropFirst(level)
                if level <= 6, rest.first == " " {
                    flushParagraph()
                    blocks.append(.heading(level: level, text: rest.trimmingCharacters(in: .whitespaces)))
                    continue
                }
            }

            let indent = rawLine.prefix(while: { $0 == " " }).count / 2
            if let first = trimmed.first, "-*+•".contains(first), trimmed.dropFirst().first == " " {
                flushParagraph()
                blocks.append(.bullet(marker: "•", text: String(trimmed.dropFirst(2)), indent: indent))
                continue
            }
            let digits = trimmed.prefix(while: \.isNumber)
            if !digits.isEmpty, digits.count <= 3 {
                let rest = trimmed.dropFirst(digits.count)
                if let sep = rest.first, sep == "." || sep == ")", rest.dropFirst().first == " " {
                    flushParagraph()
                    blocks.append(.bullet(marker: "\(digits).", text: String(rest.dropFirst(2)), indent: indent))
                    continue
                }
            }
            paragraph.append(rawLine)
        }
        if let lines = code { blocks.append(.code(lines.joined(separator: "\n"))) }
        flushParagraph()
        return blocks
    }
}
