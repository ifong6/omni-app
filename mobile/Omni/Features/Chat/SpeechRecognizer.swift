import Foundation
import Observation
import AVFoundation

/// Dictation for the chat bar: record the user's voice, then transcribe it on
/// the backend (`POST /agent/transcribe`, model `DICTATION_STT_MODEL`).
///
/// While recording, an `AVAudioEngine` tap feeds the waveform meter and a
/// 16 kHz mono recording. `finish()` (■) uploads the recording and returns the
/// text for the caller to drop into the draft; `cancel()` (✗) discards it.
/// There is no on-device recognizer: the backend model is far more accurate
/// for Cantonese / mixed Chinese-English.
@MainActor
@Observable
final class SpeechRecognizer {
    enum State: Equatable {
        case idle
        case requestingPermission
        case recording
        /// The recording is being transcribed by the backend.
        case transcribing
    }

    /// Audio upload → text (the backend call), supplied by the view.
    /// `locale` is the app's speech locale (e.g. "zh-HK"); it picks the script.
    typealias Transcriber = @MainActor (_ wav: Data, _ locale: String) async throws -> String

    private(set) var state: State = .idle
    /// User-presentable problem (microphone off, no input, transcription failed…).
    var errorMessage: String?
    /// Microphone loudness for the composer's waveform.
    @ObservationIgnored let meter = AudioLevelMeter()

    var isRecording: Bool { state == .recording }
    /// Recording, transcribing or waiting on the permission prompt — the recording bar shows.
    var isActive: Bool { state != .idle }

    @ObservationIgnored private var engine: AVAudioEngine?
    @ObservationIgnored private let recorder = DictationAudioRecorder()
    @ObservationIgnored private var localeId = ""
    @ObservationIgnored private var transcriber: Transcriber?
    /// Bumped per dictation so a transcription that finishes after ✗ is ignored.
    @ObservationIgnored private var generation = 0

    // MARK: - Public

    func start(localeId: String, transcriber: @escaping Transcriber) async {
        guard state == .idle else { return }
        errorMessage = nil
        meter.reset()
        recorder.reset()
        self.localeId = localeId
        self.transcriber = transcriber
        state = .requestingPermission

        guard await Self.requestMicrophonePermission() else {
            state = .idle
            errorMessage = L("Microphone access is turned off for Omni. Enable it in Settings › Privacy & Security › Microphone.")
            return
        }
        // Cancelled while the permission prompt was up.
        guard state == .requestingPermission else { return }

        do {
            try startAudio()
            state = .recording
        } catch {
            teardownAudio()
            state = .idle
            errorMessage = "Couldn't start dictation: \(error.localizedDescription)"
        }
    }

    /// ■ — stop, upload the recording and return the text (trimmed; may be empty).
    func finish() async -> String {
        guard state == .recording else {
            if state != .transcribing { end() }
            return ""
        }
        let myGeneration = generation
        let wav = recorder.wavData()
        let duration = recorder.duration
        let transcriber = self.transcriber
        teardownAudio()   // stop the mic; keep the recording
        state = .transcribing
        guard let wav, duration >= 0.3, let transcriber else {
            end()
            // Never close silently: no audio reached the app (mic muted,
            // disconnected, or — in the Simulator — a Bluetooth headset).
            errorMessage = L("I didn't catch any audio. Check that your microphone is connected and try again.")
            return ""
        }
        do {
            let text = try await transcriber(wav, localeId)
            guard generation == myGeneration else { return "" }   // ✗ tapped meanwhile
            end()
            return text.trimmingCharacters(in: .whitespacesAndNewlines)
        } catch {
            guard generation == myGeneration else { return "" }
            end()
            errorMessage = "Couldn't transcribe the recording: \(error.localizedDescription)"
            return ""
        }
    }

    /// ✗ — stop and discard (also abandons a running transcription).
    func cancel() { end() }

    /// Stops without using the recording (leaving the tab, starting a new chat…).
    func stop() { end() }

    private func end() {
        guard state != .idle else { return }
        generation += 1
        teardownAudio()
        state = .idle
        transcriber = nil
    }

    // MARK: - Audio

    private func startAudio() throws {
        #if os(iOS)
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(.record, mode: .measurement, options: .duckOthers)
        try session.setActive(true, options: .notifyOthersOnDeactivation)
        #endif

        let engine = AVAudioEngine()
        let input = engine.inputNode
        let format = input.outputFormat(forBus: 0)
        // No usable input (no mic, or it's held by a call): installTap would
        // raise an Objective-C exception and crash, so fail politely instead.
        guard format.sampleRate > 0, format.channelCount > 0 else {
            throw NSError(domain: "Omni.Dictation", code: 1, userInfo: [
                NSLocalizedDescriptionKey: "No microphone input is available.",
            ])
        }
        input.installTap(onBus: 0, bufferSize: 1024, format: format,
                         block: Self.makeTap(recorder: recorder, meter: meter))
        engine.prepare()
        try engine.start()
        self.engine = engine
    }

    private func teardownAudio() {
        if let engine {
            engine.inputNode.removeTap(onBus: 0)
            if engine.isRunning { engine.stop() }
        }
        engine = nil
        #if os(iOS)
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        #endif
    }

    // MARK: - Nonisolated callbacks (run on the audio thread)

    private nonisolated static func makeTap(recorder: DictationAudioRecorder, meter: AudioLevelMeter) -> AVAudioNodeTapBlock {
        return { buffer, _ in
            recorder.append(buffer)
            guard let channel = buffer.floatChannelData?[0] else { return }
            let level = AudioLevelMeter.level(of: channel, count: Int(buffer.frameLength))
            Task { @MainActor in meter.ingest(level) }
        }
    }

    private nonisolated static func requestMicrophonePermission() async -> Bool {
        #if os(iOS)
        return await AVAudioApplication.requestRecordPermission()
        #else
        return await AVCaptureDevice.requestAccess(for: .audio)
        #endif
    }
}
