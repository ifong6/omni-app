import SwiftUI
import WebKit

/// Render state shared between `JSXWebView` and its host (preview sheet).
/// Also the handle used for PDF export (it keeps a weak ref to the web view).
@MainActor @Observable final class DocumentRenderController {
    enum Phase: Equatable {
        case idle
        case loading
        case rendered
        case failed(String)
    }

    private(set) var phase: Phase = .idle
    /// CSS-pixel height of the rendered page (informational).
    private(set) var contentHeight: CGFloat = 0

    @ObservationIgnored weak var webView: WKWebView?

    var isRendered: Bool { phase == .rendered }

    var errorMessage: String? {
        if case .failed(let message) = phase { return message }
        return nil
    }

    func setPhase(_ phase: Phase) {
        // A late "error" after "rendered" (e.g. a React effect throwing) still wins;
        // a late "rendered" never overrides a failure.
        if case .failed = self.phase, phase == .rendered { return }
        self.phase = phase
    }

    func setContentHeight(_ height: CGFloat) {
        if height > 0 { contentHeight = height }
    }

    func reset() {
        phase = .idle
        contentHeight = 0
    }

    /// Runs `js` and waits for completion (result ignored).
    func run(_ js: String) async {
        guard let webView else { return }
        await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
            webView.evaluateJavaScript(js) { _, _ in continuation.resume() }
        }
    }
}

/// WKWebView that renders template JSX via the bundled `DocumentRenderer.html`
/// (React 18 UMD + sucrase, Tailwind Play CDN when online).
///
/// The page is laid out at a fixed ~A4 width (viewport width=840) so WebKit
/// scales it to the phone width; pinch-zoom is allowed.
struct JSXWebView {
    let jsxCode: String
    /// Template props (keys preserved). Merged with placeholder props in JS,
    /// exactly like the web `JsxPreview`.
    let props: JSONValue?
    let controller: DocumentRenderController

    @MainActor func makeCoordinator() -> JSXWebViewCoordinator {
        JSXWebViewCoordinator(controller: controller)
    }
}

#if os(iOS)
extension JSXWebView: UIViewRepresentable {
    func makeUIView(context: Context) -> WKWebView {
        let webView = context.coordinator.makeWebView()
        webView.isOpaque = false
        // Grey "desk" around the white page; darker in dark mode (the page itself stays paper-white).
        webView.backgroundColor = UIColor { $0.userInterfaceStyle == .dark
            ? UIColor(red: 0x2A / 255, green: 0x2B / 255, blue: 0x30 / 255, alpha: 1)
            : UIColor(red: 0xE8 / 255, green: 0xE8 / 255, blue: 0xE8 / 255, alpha: 1) }
        webView.scrollView.backgroundColor = webView.backgroundColor
        webView.scrollView.contentInsetAdjustmentBehavior = .automatic
        webView.scrollView.minimumZoomScale = 0.25
        webView.scrollView.maximumZoomScale = 5
        context.coordinator.load(jsxCode: jsxCode, props: props)
        return webView
    }

    func updateUIView(_ webView: WKWebView, context: Context) {
        context.coordinator.update(jsxCode: jsxCode, props: props)
    }

    static func dismantleUIView(_ webView: WKWebView, coordinator: JSXWebViewCoordinator) {
        coordinator.tearDown(webView)
    }
}
#elseif os(macOS)
extension JSXWebView: NSViewRepresentable {
    func makeNSView(context: Context) -> WKWebView {
        let webView = context.coordinator.makeWebView()
        context.coordinator.load(jsxCode: jsxCode, props: props)
        return webView
    }

    func updateNSView(_ webView: WKWebView, context: Context) {
        context.coordinator.update(jsxCode: jsxCode, props: props)
    }

    static func dismantleNSView(_ webView: WKWebView, coordinator: JSXWebViewCoordinator) {
        coordinator.tearDown(webView)
    }
}
#endif

// MARK: - Coordinator

@MainActor final class JSXWebViewCoordinator: NSObject, WKNavigationDelegate {
    static let messageHandlerName = "renderer"
    /// No "rendered"/"error" message within this window after page load → failure.
    private static let renderTimeout: Duration = .seconds(15)

    private let controller: DocumentRenderController
    private weak var webView: WKWebView?
    private var pageLoaded = false
    private var payload: (jsxCode: String, props: JSONValue?)?
    private var renderedKey: String?
    private var timeoutTask: Task<Void, Never>?

    init(controller: DocumentRenderController) {
        self.controller = controller
    }

    func makeWebView() -> WKWebView {
        let configuration = WKWebViewConfiguration()
        let contentController = WKUserContentController()
        contentController.add(WeakScriptMessageHandler(target: self), name: Self.messageHandlerName)
        for script in RendererResources.vendorScripts() {
            contentController.addUserScript(
                WKUserScript(source: script, injectionTime: .atDocumentEnd, forMainFrameOnly: true)
            )
        }
        configuration.userContentController = contentController
        #if os(iOS)
        configuration.dataDetectorTypes = []
        configuration.allowsInlineMediaPlayback = false
        #endif

        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = self
        #if DEBUG
        if #available(iOS 16.4, macOS 13.3, *) { webView.isInspectable = true }
        #endif
        self.webView = webView
        controller.webView = webView
        return webView
    }

    func load(jsxCode: String, props: JSONValue?) {
        payload = (jsxCode, props)
        controller.setPhase(.loading)
        guard let webView else { return }
        guard let pageURL = RendererResources.pageURL, RendererResources.hasVendorScripts else {
            controller.setPhase(.failed("Renderer resources are missing from the app bundle."))
            return
        }
        webView.loadFileURL(pageURL, allowingReadAccessTo: pageURL.deletingLastPathComponent())
    }

    func update(jsxCode: String, props: JSONValue?) {
        let key = Self.key(jsxCode: jsxCode, props: props)
        guard key != renderedKey else { return }
        payload = (jsxCode, props)
        if pageLoaded { render() }
    }

    func tearDown(_ webView: WKWebView) {
        timeoutTask?.cancel()
        webView.stopLoading()
        webView.navigationDelegate = nil
        webView.configuration.userContentController.removeScriptMessageHandler(forName: Self.messageHandlerName)
    }

    // MARK: Rendering

    private func render() {
        guard let webView, let payload else { return }
        renderedKey = Self.key(jsxCode: payload.jsxCode, props: payload.props)
        controller.setPhase(.loading)

        let message: JSONValue = .object([
            "jsxCode": .string(payload.jsxCode),
            "props": payload.props ?? .object([:]),
        ])
        // Double-encode: the payload JSON becomes a JS string literal, parsed in-page.
        // Avoids any escaping issues with backticks, `</script>`, U+2028, etc.
        let payloadJSON = message.jsonString(pretty: false)
        guard let literalData = try? JSONEncoder().encode(payloadJSON),
              let literal = String(data: literalData, encoding: .utf8) else {
            controller.setPhase(.failed("Couldn't encode the document for rendering."))
            return
        }
        let js = """
        (function () {
          if (!window.OmniRenderer) { throw new Error('Renderer page did not initialize'); }
          window.OmniRenderer.render(JSON.parse(\(literal)));
        })();
        """
        webView.evaluateJavaScript(js) { [weak self] _, error in
            guard let error else { return }
            MainActor.assumeIsolated {
                self?.controller.setPhase(.failed(error.localizedDescription))
            }
        }
        startTimeout()
    }

    private func startTimeout() {
        timeoutTask?.cancel()
        timeoutTask = Task { @MainActor [weak self] in
            try? await Task.sleep(for: Self.renderTimeout)
            guard !Task.isCancelled, let self else { return }
            if self.controller.phase == .loading {
                self.controller.setPhase(.failed("The document took too long to render."))
            }
        }
    }

    func handle(_ body: Any) {
        guard let dict = body as? [String: Any] else { return }
        let type = dict["type"] as? String ?? ""
        let message = dict["message"] as? String ?? ""
        if let height = dict["height"] as? Double {
            controller.setContentHeight(CGFloat(height))
        } else if let height = dict["height"] as? Int {
            controller.setContentHeight(CGFloat(height))
        }
        switch type {
        case "rendered":
            timeoutTask?.cancel()
            controller.setPhase(.rendered)
        case "error":
            timeoutTask?.cancel()
            controller.setPhase(.failed(message.isEmpty ? "The template failed to render." : message))
        default:
            break // "resize"
        }
    }

    private static func key(jsxCode: String, props: JSONValue?) -> String {
        "\(jsxCode.hashValue):\(props?.hashValue ?? 0)"
    }

    // MARK: WKNavigationDelegate

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        pageLoaded = true
        render()
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        controller.setPhase(.failed(error.localizedDescription))
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        controller.setPhase(.failed(error.localizedDescription))
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        pageLoaded = false
        renderedKey = nil
        controller.setPhase(.failed("The preview stopped unexpectedly."))
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void
    ) {
        // Only the bundled page may load in the frame; never navigate away
        // (e.g. a stray <a href> in a template).
        let url = navigationAction.request.url
        let isMainFrame = navigationAction.targetFrame?.isMainFrame ?? true
        if isMainFrame, let url, !url.isFileURL, url.scheme != "about" {
            decisionHandler(.cancel)
        } else {
            decisionHandler(.allow)
        }
    }
}

/// Breaks the WKUserContentController → handler retain cycle.
@MainActor private final class WeakScriptMessageHandler: NSObject, WKScriptMessageHandler {
    weak var target: JSXWebViewCoordinator?

    init(target: JSXWebViewCoordinator) {
        self.target = target
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        target?.handle(message.body)
    }
}

// MARK: - Bundle resources

@MainActor enum RendererResources {
    private static let vendorFiles = ["react.production.min", "react-dom.production.min", "sucrase.browser.min"]

    static var pageURL: URL? {
        Bundle.main.url(forResource: "DocumentRenderer", withExtension: "html")
            ?? Bundle.main.url(forResource: "DocumentRenderer", withExtension: "html", subdirectory: "Resources")
    }

    private static func url(for name: String) -> URL? {
        Bundle.main.url(forResource: name, withExtension: "js")
            ?? Bundle.main.url(forResource: name, withExtension: "js", subdirectory: "vendor")
            ?? Bundle.main.url(forResource: name, withExtension: "js", subdirectory: "Resources/vendor")
    }

    static var hasVendorScripts: Bool { vendorScripts().count == vendorFiles.count }

    private static var cache: [String]?

    /// React, ReactDOM, sucrase sources in load order (cached after first read).
    static func vendorScripts() -> [String] {
        if let cache { return cache }
        let scripts = vendorFiles.compactMap { name -> String? in
            guard let url = url(for: name) else { return nil }
            return try? String(contentsOf: url, encoding: .utf8)
        }
        if scripts.count == vendorFiles.count { cache = scripts }
        return scripts
    }
}
