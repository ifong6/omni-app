import SwiftUI

/// Omni chat tab. OWNER: Wave 2 Agent B.
///
/// Transcript (user / agent / confirmation / error bubbles, document cards),
/// greeting + quick-action chips when empty, and a floating composer with
/// dictation. Requests run in tasks owned by `ChatStore`, so leaving the tab
/// never cancels them. Lives inside `MainTabView`'s NavigationStack.
struct ChatView: View {
    @Environment(ChatStore.self) private var chat
    @Environment(AppRouter.self) private var router
    @Environment(AuthService.self) private var auth

    @State private var speech = SpeechRecognizer()
    @State private var previewSource: DocumentSource?
    @State private var handledFocusRequest = 0
    @FocusState private var composerFocused: Bool

    private let bottomAnchor = "chat-bottom"

    var body: some View {
        transcript
            .background(ChatColors.chatBackground.ignoresSafeArea())
            .safeAreaInset(edge: .bottom, spacing: 0) {
                ChatComposer(
                    chat: chat,
                    speech: speech,
                    focus: $composerFocused,
                    onSend: send,
                    onQuickAction: selectQuickAction
                )
                .background(alignment: .bottom) {
                    // Fade the transcript under the floating composer.
                    LinearGradient(
                        colors: [ChatColors.chatBackground.opacity(0), ChatColors.chatBackground],
                        startPoint: .top, endPoint: .center
                    )
                    .ignoresSafeArea(edges: .bottom)
                    .allowsHitTesting(false)
                }
            }
            // A new chat (from another screen or the drawer's ✎): rise from the bottom while
            // fading in — 0.6 s with a smooth, no-bounce slow-down, so it settles instead of snapping.
            .opacity(router.chatEntrance ? 0 : 1)
            .offset(y: router.chatEntrance ? 80 : 0)
            .onChange(of: router.chatEntrance, initial: true) { _, entering in
                guard entering else { return }
                DispatchQueue.main.async {
                    withAnimation(.smooth(duration: 0.6)) { router.chatEntrance = false }
                }
            }
            .navigationTitle("")
            .toolbar(.visible, for: .navigationBar)
            #if os(iOS)
            .navigationBarTitleDisplayMode(.inline)
            .toolbarBackground(ChatColors.chatBackground, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            #endif
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    HistoryMenuButton {
                        speech.stop()
                        composerFocused = false
                    }
                }
                // New conversation lives in the Omnigence drawer (✎, bottom right).
            }
            .sheet(item: $previewSource) { DocumentPreviewSheet(source: $0) }
            .task {
                if chat.quickActions.isEmpty { await chat.loadQuickActions() }
            }
            #if DEBUG
            // Screenshots: `-OmniStartTab omni -OmniAsk "<question>"` asks once on launch (simctl can't type).
            .task {
                if let question = UserDefaults.standard.string(forKey: "OmniAsk"), chat.messages.isEmpty {
                    chat.submit(question)
                }
            }
            #endif
            .onAppear { focusIfRequested() }
            .onChange(of: router.chatFocusRequest) { _, _ in focusIfRequested() }
            // Entering coach mode (「繼續問」): put the cursor in the composer.
            .onChange(of: chat.coach) { _, coach in
                if coach != nil { DispatchQueue.main.async { composerFocused = true } }
            }
            .onDisappear { speech.stop() }
    }

    // MARK: - Transcript

    private var transcript: some View {
        ScrollViewReader { proxy in
            ScrollView {
                if chat.messages.isEmpty && !chat.isLoading {
                    ChatEmptyState(
                        displayName: auth.displayName == "Guest" ? nil : auth.displayName,
                        quickActions: chat.quickActions,
                        quickActionsError: chat.quickActionsError,
                        selectedIntent: chat.pendingIntent,
                        hasTags: chat.pendingIntent != nil || chat.financeContext?.nilIfEmpty != nil,
                        onSelect: selectQuickAction,
                        onRetry: { Task { await chat.loadQuickActions() } }
                    )
                    .padding(.horizontal, Theme.Spacing.sm)   // room for two rows of chips
                    .padding(.vertical, Theme.Spacing.xl)
                    // Fill the visible area so the welcome sits in the middle of the screen.
                    .containerRelativeFrame(.vertical, alignment: .center)
                } else {
                    // Plain VStack, not Lazy: a LazyVStack can render blank after the
                    // keyboard + tab-bar resize jumps the scroll position.
                    VStack(alignment: .leading, spacing: Theme.Spacing.md) {
                        ForEach(chat.messages) { message in
                            ChatMessageRow(
                                message: message,
                                onOpenDocument: { previewSource = .attached($0) },
                                onConfirm: confirm,
                                onCancel: { chat.cancel(messageId: $0.id) },
                                onRetry: { chat.retry(messageId: $0.id) },
                                onAction: selectQuickAction,
                                selectedIntent: chat.pendingIntent
                            )
                            .id(message.id)
                            .transition(.asymmetric(insertion: .move(edge: .bottom).combined(with: .opacity), removal: .opacity))
                        }
                        if chat.isLoading {
                            TypingIndicatorRow(startedAt: chat.loadingStartedAt, steps: chat.liveSteps)
                                .transition(.opacity)
                        }
                        Color.clear.frame(height: 1).id(bottomAnchor)
                    }
                    .padding(.horizontal, Theme.Spacing.lg)
                    .padding(.top, Theme.Spacing.md)
                    .animation(.snappy(duration: 0.25), value: chat.messages.count)
                    .animation(.snappy(duration: 0.25), value: chat.isLoading)
                }
            }
            .scrollDismissesKeyboard(.interactively)
            // Tap anywhere in the transcript to put the keyboard away. Simultaneous, so
            // buttons, links and chips inside the messages still get their tap.
            .simultaneousGesture(TapGesture().onEnded { composerFocused = false })
            .defaultScrollAnchor(.bottom)
            .onAppear { scrollToBottom(proxy, animated: false) }
            .onChange(of: chat.messages.count) { _, _ in scrollToBottom(proxy) }
            .onChange(of: chat.isLoading) { _, _ in scrollToBottom(proxy) }
            .onChange(of: chat.liveSteps.count) { _, _ in scrollToBottom(proxy) }
            .onChange(of: composerFocused) { _, focused in
                guard focused else { return }
                // Wait for the keyboard (and the tab bar hiding) to finish moving.
                Task { @MainActor in
                    try? await Task.sleep(for: .milliseconds(350))
                    scrollToBottom(proxy)
                }
            }
        }
    }

    private func scrollToBottom(_ proxy: ScrollViewProxy, animated: Bool = true) {
        guard !chat.messages.isEmpty || chat.isLoading else { return }
        if animated {
            withAnimation(.snappy(duration: 0.3)) { proxy.scrollTo(bottomAnchor, anchor: .bottom) }
        } else {
            proxy.scrollTo(bottomAnchor, anchor: .bottom)
        }
    }

    // MARK: - Actions

    private func send() {
        if speech.isRecording { speech.stop() }
        guard !chat.isLoading else { return }
        Haptics.tap()
        chat.submit(chat.draft)
    }

    private func selectQuickAction(_ action: QuickAction) {
        if action.intent == nil, let route = action.route {
            router.handle(path: route)   // e.g. Reconcile → Approvals › Reconciliation
            return
        }
        chat.submitQuickAction(action)
        // Next run loop, so the transcript's tap-to-dismiss doesn't undo it.
        if action.intent != nil { DispatchQueue.main.async { composerFocused = true } }
    }

    private func confirm(_ message: ChatMessage) {
        guard let action = chat.confirm(messageId: message.id) else { return }
        Haptics.success()
        router.handle(uiAction: action)
    }

    /// Focuses the composer once per `router.openChat` call (Home/Jobs → Omni).
    private func focusIfRequested() {
        let request = router.chatFocusRequest
        guard request != handledFocusRequest else { return }
        handledFocusRequest = request
        Task { @MainActor in
            // Let the tab switch settle before raising the keyboard.
            try? await Task.sleep(for: .milliseconds(350))
            composerFocused = true
        }
    }
}

#if DEBUG
#Preview {
    NavigationStack { ChatView() }
        .omniEnvironment(.preview())
}
#endif

private extension ToolbarContent {
    /// Drops the iOS 26 glass capsule behind a toolbar item (plain title text).
    @ToolbarContentBuilder
    func plainToolbarItem() -> some ToolbarContent {
        if #available(iOS 26.0, *) {
            self.sharedBackgroundVisibility(.hidden)
        } else {
            self
        }
    }
}
