import AVFoundation
import Foundation

/// Keeps the dictation audio as 16 kHz mono 16-bit PCM so it can be sent to the
/// backend (`POST /agent/transcribe`) when Apple's recognizer can't run.
///
/// Fed from the audio tap (audio thread); read on the main actor. All state is
/// behind a lock. ~32 KB per second; capped at `maxSeconds`.
final class DictationAudioRecorder: @unchecked Sendable {
    static let sampleRate: Double = 16_000
    static let maxSeconds: Double = 180

    private let lock = NSLock()
    private var pcm = Data()
    private var converter: AVAudioConverter?
    private var converterInput: AVAudioFormat?
    private let outputFormat = AVAudioFormat(
        commonFormat: .pcmFormatInt16, sampleRate: DictationAudioRecorder.sampleRate,
        channels: 1, interleaved: true
    )!

    private var maxBytes: Int { Int(Self.sampleRate * Self.maxSeconds) * 2 }

    func reset() {
        lock.lock(); defer { lock.unlock() }
        pcm = Data()
        converter = nil
        converterInput = nil
    }

    /// Seconds of audio kept so far.
    var duration: TimeInterval {
        lock.lock(); defer { lock.unlock() }
        return Double(pcm.count / 2) / Self.sampleRate
    }

    /// Converts one tap buffer (any rate / channel count) and appends it.
    func append(_ buffer: AVAudioPCMBuffer) {
        lock.lock(); defer { lock.unlock() }
        guard pcm.count < maxBytes, buffer.frameLength > 0 else { return }
        if converterInput != buffer.format {
            converter = AVAudioConverter(from: buffer.format, to: outputFormat)
            converterInput = buffer.format
        }
        guard let converter else { return }
        let ratio = outputFormat.sampleRate / buffer.format.sampleRate
        let capacity = AVAudioFrameCount((Double(buffer.frameLength) * ratio).rounded(.up)) + 32
        guard let out = AVAudioPCMBuffer(pcmFormat: outputFormat, frameCapacity: capacity) else { return }

        var fed = false
        var error: NSError?
        let status = converter.convert(to: out, error: &error) { _, inputStatus in
            if fed {
                inputStatus.pointee = .noDataNow
                return nil
            }
            fed = true
            inputStatus.pointee = .haveData
            return buffer
        }
        guard status != .error, out.frameLength > 0, let samples = out.int16ChannelData?[0] else { return }
        let bytes = Int(out.frameLength) * 2
        pcm.append(UnsafeBufferPointer(start: samples, count: Int(out.frameLength)).withMemoryRebound(to: UInt8.self) {
            Data(buffer: $0)
        }.prefix(min(bytes, maxBytes - pcm.count)))
    }

    /// The recording as a WAV file (nil when nothing was captured).
    func wavData() -> Data? {
        lock.lock(); defer { lock.unlock() }
        guard !pcm.isEmpty else { return nil }
        var wav = Data()
        let rate = UInt32(Self.sampleRate)
        func put<T: FixedWidthInteger>(_ value: T) {
            withUnsafeBytes(of: value.littleEndian) { wav.append(contentsOf: $0) }
        }
        wav.append(contentsOf: Array("RIFF".utf8)); put(UInt32(36 + pcm.count))
        wav.append(contentsOf: Array("WAVE".utf8))
        wav.append(contentsOf: Array("fmt ".utf8)); put(UInt32(16))
        put(UInt16(1)); put(UInt16(1))                 // PCM, mono
        put(rate); put(rate * 2)                       // sample rate, byte rate
        put(UInt16(2)); put(UInt16(16))                // block align, bits per sample
        wav.append(contentsOf: Array("data".utf8)); put(UInt32(pcm.count))
        wav.append(pcm)
        return wav
    }
}
