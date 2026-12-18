import SwiftUI

/// Rolling microphone loudness for the dictation waveform. `SpeechRecognizer`
/// feeds it from the audio tap; the newest sample is last. Kept separate from
/// the recognizer so only the waveform re-renders ~16×/s, not the composer.
@MainActor
@Observable
final class AudioLevelMeter {
    /// Samples kept (one per bar / dot slot across the waveform).
    static let capacity = 48
    /// Seconds per sample — the waveform scrolls one slot per interval.
    static let interval: TimeInterval = 0.06

    private(set) var samples: [Float] = []
    private(set) var lastPushAt = Date()
    @ObservationIgnored private var pending: Float = 0

    /// Audio-tap level (0…1). Buffers arrive every ~20 ms; the loudest one per
    /// interval becomes the next sample.
    func ingest(_ level: Float) {
        pending = max(pending, level)
        let now = Date()
        guard now.timeIntervalSince(lastPushAt) >= Self.interval else { return }
        samples.append(pending)
        if samples.count > Self.capacity { samples.removeFirst(samples.count - Self.capacity) }
        pending = 0
        lastPushAt = now
    }

    func reset() {
        samples = []
        pending = 0
        lastPushAt = Date()
    }

    /// RMS loudness of a buffer mapped to 0…1 (-50 dB → 0, -10 dB → 1).
    nonisolated static func level(of samples: UnsafePointer<Float>, count: Int) -> Float {
        guard count > 0 else { return 0 }
        var sum: Float = 0
        for i in 0..<count { sum += samples[i] * samples[i] }
        let rms = (sum / Float(count)).squareRoot()
        guard rms > 0 else { return 0 }
        let db = 20 * log10(rms)
        return min(1, max(0, (db + 50) / 40))
    }
}

/// Scrolling waveform while dictating: a dotted line when quiet, bars that
/// grow with your voice. Newest sample on the right, scrolling left.
struct DictationWaveform: View {
    var meter: AudioLevelMeter

    /// Below this level a slot draws as a dot (silence / background noise).
    private let quietLevel: Float = 0.12

    var body: some View {
        TimelineView(.animation) { timeline in
            Canvas { context, size in
                draw(in: &context, size: size, now: timeline.date)
            }
        }
        .accessibilityElement()
        .accessibilityLabel("Recording")
        .accessibilityIdentifier("dictation-waveform")
    }

    private func draw(in context: inout GraphicsContext, size: CGSize, now: Date) {
        let capacity = AudioLevelMeter.capacity
        let step = size.width / CGFloat(capacity)
        let midY = size.height / 2
        let samples = meter.samples
        // Glide left between samples so the scroll looks continuous.
        let phase = min(1, now.timeIntervalSince(meter.lastPushAt) / AudioLevelMeter.interval)
        let ink = GraphicsContext.Shading.color(Theme.Colors.textPrimary)
        let dot = GraphicsContext.Shading.color(Theme.Colors.textTertiary)

        // age 0 = newest sample, drawn at the right edge.
        for age in 0...capacity {
            let x = size.width - step / 2 - (CGFloat(age) + CGFloat(phase)) * step
            guard x >= step / 4 else { break }
            let index = samples.count - 1 - age
            let level = index >= 0 ? samples[index] : 0
            if level < quietLevel {
                let d: CGFloat = 3
                context.fill(Path(ellipseIn: CGRect(x: x - d / 2, y: midY - d / 2, width: d, height: d)), with: dot)
            } else {
                let height = max(6, CGFloat(level) * size.height)
                let width = min(3.5, step * 0.6)
                let rect = CGRect(x: x - width / 2, y: midY - height / 2, width: width, height: height)
                context.fill(Path(roundedRect: rect, cornerRadius: width / 2), with: ink)
            }
        }
    }
}
