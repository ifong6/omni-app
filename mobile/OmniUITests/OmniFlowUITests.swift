import XCTest

/// Walks the main mobile flows against a running backend and saves screenshots.
/// Set SCREENSHOT_DIR (host path) to choose where PNGs land.
private extension XCUIElement {
    /// Waits for a segment / tab to become selected.
    func waitForSelected(timeout: TimeInterval = 5) -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if isSelected { return true }
            usleep(200_000)
        }
        return isSelected
    }
}

final class OmniFlowUITests: XCTestCase {
    private var shotDir: String {
        ProcessInfo.processInfo.environment["SCREENSHOT_DIR"] ?? NSTemporaryDirectory()
    }

    override func setUp() {
        continueAfterFailure = true
    }

    /// A navigation bar titled with any of `titles` (the app may run in English or Chinese).
    private func navBar(_ app: XCUIApplication, _ titles: String..., timeout: TimeInterval = 5) -> Bool {
        let predicate = NSPredicate(format: "identifier IN %@", titles)
        return app.navigationBars.matching(predicate).firstMatch.waitForExistence(timeout: timeout)
    }

    private func shot(_ name: String) {
        let png = XCUIScreen.main.screenshot().pngRepresentation
        try? png.write(to: URL(fileURLWithPath: shotDir).appendingPathComponent("\(name).png"))
        let attachment = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    private func launch(tab: String) -> XCUIApplication {
        let app = XCUIApplication()
        app.launchArguments = ["-OmniStartTab", tab]
        app.launch()
        return app
    }

    /// Approvals › Invoices: the new invoice is listed under "To send" with Mark as Sent;
    /// tapping the row opens it. Read-only (doesn't mark it sent).
    func test19_InvoiceApprovals() {
        let app = XCUIApplication()
        app.launchArguments = ["-OmniStartTab", "approvals", "-omni.settings.appLanguage", "en"]
        app.launch()
        let segment = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Invoices'")).firstMatch
        XCTAssertTrue(segment.waitForExistence(timeout: 10), "Invoices segment")
        sleep(2)   // the segment titles gain their counts once loaded; tap after that
        segment.tap()
        XCTAssertTrue(segment.waitForSelected(), "Invoices selected")
        let row = app.descendants(matching: .any)["invoice-approval-row"].firstMatch
        guard row.waitForExistence(timeout: 10) else {
            XCTAssertTrue(app.staticTexts["All caught up"].exists, "list or empty state")
            return
        }
        XCTAssertTrue(app.buttons["invoice-mark-sent"].exists || app.buttons["invoice-record-payment"].exists,
                      "row action")
        sleep(1)
        shot("20-approvals-invoices")
        app.staticTexts.containing(NSPredicate(format: "label BEGINSWITH 'INV-'")).firstMatch.tap()
        XCTAssertTrue(app.buttons["Summary"].firstMatch.waitForExistence(timeout: 15), "invoice opened")
        app.buttons["Done"].firstMatch.tap()
    }

    /// Approvals › Receipts lists receipts to send; Job › Receipts lists payments and each
    /// row opens its receipt. Read-only (doesn't mark anything sent).
    func test20_ReceiptsTabAndActivity() {
        let app = XCUIApplication()
        app.launchArguments = ["-OmniStartTab", "approvals", "-omni.settings.appLanguage", "en"]
        app.launch()
        let segment = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Receipts'")).firstMatch
        XCTAssertTrue(segment.waitForExistence(timeout: 10), "Receipts segment")
        sleep(2)   // the segment titles gain their counts once loaded; tap after that
        segment.tap()
        XCTAssertTrue(segment.waitForSelected(), "Receipts selected")
        let row = app.descendants(matching: .any)["receipt-approval-row"].firstMatch
        if row.waitForExistence(timeout: 10) {
            XCTAssertTrue(app.buttons["receipt-mark-sent"].exists, "Mark as Sent")
            sleep(1)
            shot("21-approvals-receipts")
            app.staticTexts.containing(NSPredicate(format: "label BEGINSWITH 'REC-'")).firstMatch.tap()
            XCTAssertTrue(app.buttons["Summary"].firstMatch.waitForExistence(timeout: 15), "receipt opened")
            sleep(2)
            shot("22-receipt-document")
            app.buttons["Done"].firstMatch.tap()
        } else {
            shot("21-approvals-receipts-empty")
            XCTAssertTrue(app.staticTexts["All caught up"].exists, "list or empty state")
        }

        // Job page › Receipts.
        let jobs = XCUIApplication()
        jobs.launchArguments = ["-OmniStartTab", "jobs", "-omni.settings.appLanguage", "en"]
        jobs.launch()
        let job = jobs.staticTexts.containing(NSPredicate(format: "label CONTAINS 'JICP-26-01-1'")).firstMatch
        XCTAssertTrue(job.waitForExistence(timeout: 15), "job row")
        job.tap()
        sleep(2)
        jobs.buttons.containing(NSPredicate(format: "label BEGINSWITH 'Receipts'")).firstMatch.tap()
        sleep(1)
        shot("23-job-receipts")
        let history = jobs.buttons["receipt-history-row"].firstMatch
        guard history.waitForExistence(timeout: 5) else { return }   // no receipts for this job
        history.tap()
        XCTAssertTrue(jobs.buttons["Summary"].firstMatch.waitForExistence(timeout: 15), "receipt opened from activity")
        jobs.buttons["Done"].firstMatch.tap()
    }

    /// A receipt's Summary has Edit Receipt with the payment-detail fields. Cancels — nothing saved.
    func test21_EditReceiptForm() {
        let app = XCUIApplication()
        app.launchArguments = ["-OmniStartTab", "approvals", "-omni.settings.appLanguage", "en"]
        app.launch()
        let segment = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Receipts'")).firstMatch
        XCTAssertTrue(segment.waitForExistence(timeout: 10), "Receipts segment")
        sleep(2)
        segment.tap()
        let receipt = app.staticTexts.containing(NSPredicate(format: "label BEGINSWITH 'REC-'")).firstMatch
        guard receipt.waitForExistence(timeout: 10) else { return }   // no receipts to send right now
        receipt.tap()
        let edit = app.buttons["summary-edit"]
        XCTAssertTrue(edit.waitForExistence(timeout: 15), "Edit Receipt button")
        edit.tap()
        XCTAssertTrue(app.textFields["receipt-edit-bank"].waitForExistence(timeout: 5), "bank field")
        XCTAssertTrue(app.textFields["receipt-edit-cheque"].exists, "cheque / transfer field")
        XCTAssertTrue(app.textFields["receipt-edit-amount"].exists, "amount field")
        sleep(1)
        shot("24-edit-receipt")
        app.buttons["Cancel"].firstMatch.tap()
    }

    /// Job › Invoices: tapping an invoice row opens the invoice document. Read-only.
    func test18_InvoiceRowOpensDocument() {
        let app = XCUIApplication()
        app.launchArguments = ["-OmniStartTab", "jobs", "-omni.settings.appLanguage", "en"]
        app.launch()
        let job = app.staticTexts.containing(NSPredicate(format: "label CONTAINS 'JICP-26-01-1'")).firstMatch
        XCTAssertTrue(job.waitForExistence(timeout: 15), "job row")
        job.tap()
        sleep(2)
        app.buttons.containing(NSPredicate(format: "label BEGINSWITH 'Invoices'")).firstMatch.tap()
        let row = app.buttons["invoice-history-row"].firstMatch
        guard row.waitForExistence(timeout: 5) else { return }   // job has no invoice right now
        shot("13-job-invoices")
        row.tap()
        XCTAssertTrue(app.buttons["Summary"].firstMatch.waitForExistence(timeout: 15), "invoice opened")
        XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label BEGINSWITH 'INV-'")).firstMatch
                        .waitForExistence(timeout: 5), "invoice number shown")
        sleep(2)
        shot("14-invoice-document")
        app.buttons["Done"].firstMatch.tap()
    }

    /// Job › Quotations shows the quotation's data; tapping the card opens the
    /// document (sending / signing are in Approvals). Read-only.
    func test1_JobQuotationOpensDocument() {
        let app = launch(tab: "jobs")
        let row = app.staticTexts.containing(NSPredicate(format: "label CONTAINS 'JICP-26-01-1'")).firstMatch
        XCTAssertTrue(row.waitForExistence(timeout: 15), "job row")
        row.tap()
        sleep(2)
        app.buttons.containing(NSPredicate(format: "label BEGINSWITH 'Quotations'")).firstMatch.tap()
        sleep(2)
        shot("11-job-quotations")
        XCTAssertFalse(app.buttons["Mark as Sent"].exists, "no approval actions on the job page")

        let card = app.buttons.containing(NSPredicate(format: "label CONTAINS 'Q-JICP-26-01-1'")).firstMatch
        guard card.waitForExistence(timeout: 5) else { return }   // job has no quotation right now
        card.tap()
        XCTAssertTrue(app.buttons["Summary"].firstMatch.waitForExistence(timeout: 10), "document opened")
        sleep(1)
        shot("12-quotation-document")
        app.buttons["Done"].firstMatch.tap()
    }

    func test2_ChatRoundTrip() {
        let app = launch(tab: "omni")
        let field = app.textFields.firstMatch.exists ? app.textFields.firstMatch : app.textViews.firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 10), "composer")
        field.tap()
        field.typeText("What jobs do I have right now?")
        shot("20-chat-typed")
        app.buttons["Send"].firstMatch.tap()
        sleep(1)
        shot("21-chat-thinking")
        sleep(3)
        shot("21b-chat-thinking")
        // The finished reply carries a collapsed "N steps" summary.
        _ = app.buttons.containing(NSPredicate(format: "label CONTAINS[c] 'steps'")).firstMatch.waitForExistence(timeout: 180)
        sleep(1)
        shot("22-chat-reply")
        let summary = app.buttons.containing(NSPredicate(format: "label CONTAINS[c] 'steps'")).allElementsBoundByIndex.last
        summary?.tap()
        sleep(1)
        shot("23-chat-steps-expanded")
    }

    /// Business-numbers answers (report:query): a chart card and a table card in chat.
    func test22_ReportCards() {
        let app = XCUIApplication()
        app.launchArguments = ["-OmniStartTab", "omni", "-omni.settings.appLanguage", "en"]
        app.launch()
        for (i, question) in ["Revenue by quarter this year", "Monthly revenue from January 2025 to now"].enumerated() {
            let field = app.textFields.firstMatch.exists ? app.textFields.firstMatch : app.textViews.firstMatch
            XCTAssertTrue(field.waitForExistence(timeout: 10), "composer")
            field.tap()
            field.typeText(question)
            app.buttons["Send"].firstMatch.tap()
            // Wait for this reply's "N steps" summary (one per answer).
            let summaries = app.buttons.containing(NSPredicate(format: "label CONTAINS[c] 'steps'"))
            let deadline = Date().addingTimeInterval(180)
            while summaries.count < i + 1 && Date() < deadline { sleep(1) }
            sleep(2)
            app.swipeUp()
            sleep(1)
            shot("30-report-\(i)")
        }
    }

    /// Job › Overview shows the profit card (vendor bills, 理論 / 已實現毛利潤).
    func test23_JobProfitCard() {
        for lang in ["en", "zh-Hant"] {
            let app = XCUIApplication()
            app.launchArguments = ["-OmniStartTab", "jobs", "-omni.settings.appLanguage", lang]
            app.launch()
            let search = app.searchFields.firstMatch
            XCTAssertTrue(search.waitForExistence(timeout: 15), "search")
            search.tap()
            search.typeText("JICP-26-25-1")
            let row = app.staticTexts.containing(NSPredicate(format: "label CONTAINS 'JICP-26-25-1'")).firstMatch
            XCTAssertTrue(row.waitForExistence(timeout: 10), "job row")
            row.tap()
            sleep(2)
            let card = app.staticTexts[lang == "en" ? "GROSS PROFIT" : "毛利潤"]
            for _ in 0..<4 where !card.isHittable { app.swipeUp(velocity: .slow) }
            shot("40-job-profit-top-\(lang)")
            app.swipeUp(velocity: .slow)
            sleep(1)
            shot("40-job-profit-\(lang)")
        }
    }

    /// Reconcile the demo statement: vendor payments clear, an unrecorded one needs review,
    /// and the vendor bills still unpaid are listed. Needs RECONCILE_SAMPLE (host path).
    func test24_ReconcileVendorPayments() {
        guard let sample = ProcessInfo.processInfo.environment["RECONCILE_SAMPLE"] else { return }
        let app = XCUIApplication()
        app.launchArguments = ["-OmniStartTab", "reconciliation", "-omni.settings.appLanguage", "zh-Hant",
                               "-OmniReconcileSample", sample]
        app.launch()
        let go = app.buttons.containing(NSPredicate(format: "label CONTAINS '筆交易' OR label CONTAINS 'transactions'")).firstMatch
        XCTAssertTrue(go.waitForExistence(timeout: 180), "parsed")
        go.tap()
        XCTAssertTrue(app.staticTexts["客戶欠款"].waitForExistence(timeout: 120), "result")
        let done = app.staticTexts["未付供應商"]
        sleep(1)
        shot("50-recon-top")
        for _ in 0..<6 where !done.isHittable { app.swipeUp(velocity: .slow) }
        sleep(1)
        shot("51-recon-vendors")
        let vendorSection = app.staticTexts["供應商付款未記錄"]
        for _ in 0..<8 where !vendorSection.isHittable { app.swipeUp(velocity: .slow) }
        sleep(1)
        shot("52-recon-vendor-rows")
    }

    func test4_PickJobAction() {
        let app = launch(tab: "omni")
        let field = app.textFields.firstMatch.exists ? app.textFields.firstMatch : app.textViews.firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 10), "composer")
        field.tap()
        field.typeText("Show my active jobs")
        app.buttons["Send"].firstMatch.tap()
        let chip = app.buttons["New quotation"].firstMatch
        XCTAssertTrue(chip.waitForExistence(timeout: 180), "action chips")
        sleep(1)
        shot("40-job-list-actions")
        chip.tap()
        sleep(1)
        field.tap()
        field.typeText("1")
        shot("41-armed-typed")
        app.buttons["Send"].firstMatch.tap()
        _ = app.staticTexts.containing(NSPredicate(format: "label CONTAINS[c] 'quotation'")).firstMatch.waitForExistence(timeout: 5)
        let deadline = Date().addingTimeInterval(180)
        while Date() < deadline, app.buttons.containing(NSPredicate(format: "label CONTAINS[c] 'steps'")).count < 2 { sleep(3) }
        sleep(1)
        shot("42-picked-reply")
    }

    func test5_LatestJobSheet() {
        let app = launch(tab: "home")
        let card = app.buttons.containing(NSPredicate(format: "label CONTAINS 'JICP-'")).firstMatch
        XCTAssertTrue(card.waitForExistence(timeout: 15))
        shot("50-home")
        card.tap()
        let quotations = app.buttons["job-section-quotations"]
        XCTAssertTrue(quotations.waitForExistence(timeout: 5))
        sleep(1)
        shot("51-job-sheet")
        // Every row fits: the last one (Receipts) is fully on screen, under the title.
        let receipts = app.buttons["job-section-receipts"]
        XCTAssertTrue(receipts.isHittable)
        XCTAssertLessThanOrEqual(receipts.frame.maxY, app.windows.firstMatch.frame.maxY)
        quotations.tap()
        XCTAssertTrue(app.navigationBars.containing(NSPredicate(format: "identifier BEGINSWITH 'JICP-'")).firstMatch
            .waitForExistence(timeout: 10))
        shot("52-opened-on-quotations")
    }

    func test6_JobOverviewFits() {
        let app = launch(tab: "jobs")
        let row = app.descendants(matching: .any).containing(NSPredicate(format: "label CONTAINS 'JICP-26-01-1'")).element(boundBy: 0)
        XCTAssertTrue(row.waitForExistence(timeout: 15))
        sleep(1)
        shot("59-jobs-list")
        app.staticTexts.containing(NSPredicate(format: "label CONTAINS 'JICP-26-01-1'")).firstMatch.tap()
        XCTAssertTrue(app.descendants(matching: .any).containing(NSPredicate(format: "label CONTAINS 'Created' OR label CONTAINS '建立於'")).firstMatch.waitForExistence(timeout: 10))
        sleep(1)
        shot("60-job-overview")
        app.swipeUp()
        sleep(1)
        shot("61-job-activity")
    }

    func test7_LatestJobsStack() {
        let app = launch(tab: "home")
        let seeAll = app.buttons["see-all-jobs"]
        XCTAssertTrue(seeAll.waitForExistence(timeout: 15))
        app.swipeUp()
        sleep(1)
        shot("70-collapsed")
        let expand = app.buttons["expand-more-jobs"]
        XCTAssertTrue(expand.waitForExistence(timeout: 5))
        expand.tap()
        sleep(1)
        app.swipeUp()
        sleep(1)
        shot("71-expanded")
        seeAll.tap()
        XCTAssertTrue(navBar(app, "Jobs", "工作"))
        shot("72-jobs-tab")
    }

    /// Signing lives in Edit Quotation (below Details), not on Summary. Read-only:
    /// opens the editor, checks the Sign button, cancels.
    func test8_EditQuotationHasSigning() {
        let app = launch(tab: "jobs")
        let row = app.staticTexts.containing(NSPredicate(format: "label CONTAINS 'JICP-26-01-1'")).firstMatch
        XCTAssertTrue(row.waitForExistence(timeout: 15), "job row")
        row.tap()
        sleep(2)
        app.buttons.containing(NSPredicate(format: "label BEGINSWITH 'Quotations'")).firstMatch.tap()
        let entry = app.buttons.containing(NSPredicate(format: "label CONTAINS 'Q-JICP-26-01-1'")).firstMatch
        guard entry.waitForExistence(timeout: 5) else { return }   // job has no quotation right now
        entry.tap()
        XCTAssertTrue(app.buttons["Summary"].firstMatch.waitForExistence(timeout: 10), "document opened")
        sleep(2)
        XCTAssertFalse(app.buttons["signature-sign-company_signature"].exists, "no signing on Summary")
        shot("80-summary")

        let edit = app.buttons["summary-edit"]
        XCTAssertTrue(edit.waitForExistence(timeout: 5), "Edit Quotation button")
        edit.tap()
        XCTAssertTrue(app.buttons["edit-save"].waitForExistence(timeout: 5), "edit form")
        let sign = app.buttons["signature-sign-company_signature"]
        let menu = app.buttons["signature-menu-company_signature"]
        for _ in 0..<8 where !(sign.exists && sign.isHittable) && !(menu.exists && menu.isHittable) { app.swipeUp() }
        XCTAssertTrue(sign.exists || menu.exists, "signing in Edit Quotation")
        sleep(1)
        shot("81-edit-signatures")
        app.buttons["Cancel"].firstMatch.tap()
    }

    func test3_ReconciliationDemoRun() {
        let app = launch(tab: "approvals")
        app.buttons["Reconciliation"].firstMatch.tap()
        sleep(2)
        shot("30-recon-empty")
        let load = app.buttons["Load demo run"].firstMatch
        if load.waitForExistence(timeout: 5) { load.tap() }
        sleep(4)
        shot("31-recon-exceptions")
        let row = app.cells.firstMatch.exists ? app.cells.firstMatch : app.staticTexts.containing(NSPredicate(format: "label CONTAINS[c] 'fee' OR label CONTAINS[c] 'missing'")).firstMatch
        if row.waitForExistence(timeout: 5) {
            row.tap()
            sleep(3)
            shot("32-recon-detail")
        }
    }

    /// New conversation via the Omnigence drawer's ✎ button.
    private func startNewConversation(_ app: XCUIApplication) {
        let history = app.buttons["chat-history"].firstMatch
        XCTAssertTrue(history.waitForExistence(timeout: 10), "history button")
        history.tap()
        let newChat = app.buttons["drawer-new-conversation"].firstMatch
        XCTAssertTrue(newChat.waitForExistence(timeout: 5), "drawer new-conversation button")
        newChat.tap()
        sleep(1)
    }

    func test9_ChatHistory() {
        let app = launch(tab: "omni")
        // Start from a fresh conversation so the user's current chat is never touched.
        startNewConversation(app)
        let field = app.textFields.firstMatch.exists ? app.textFields.firstMatch : app.textViews.firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 10), "composer")
        field.tap()
        field.typeText("Hello, history check")
        app.buttons["Send"].firstMatch.tap()
        _ = app.buttons.containing(NSPredicate(format: "label CONTAINS[c] 'steps'")).firstMatch.waitForExistence(timeout: 180)
        sleep(1)
        shot("90-chat-before-new")

        startNewConversation(app)
        shot("91-chat-new")

        app.buttons["chat-history"].firstMatch.tap()
        let row = app.buttons.containing(NSPredicate(format: "label CONTAINS[c] 'history check'")).firstMatch
        XCTAssertTrue(row.waitForExistence(timeout: 5), "history row")
        sleep(1)
        shot("92-history-sheet")
        row.tap()
        sleep(1)
        XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label CONTAINS[c] 'history check'")).firstMatch.waitForExistence(timeout: 5), "restored")
        shot("93-chat-restored")
    }

    /// Typing in the Omni composer must keep the transcript on screen (keyboard up,
    /// custom tab bar hidden).
    func test13_KeyboardKeepsTranscript() {
        let app = launch(tab: "omni")
        let field = app.textFields.firstMatch.exists ? app.textFields.firstMatch : app.textViews.firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 10), "composer")
        sleep(1)
        shot("130-before-typing")
        field.tap()
        sleep(1)
        shot("131-focused")
        field.typeText("x")
        sleep(1)
        shot("132-typing")
        field.typeText(XCUIKeyboardKey.delete.rawValue)   // leave the user's draft as it was
    }

    /// With no jobs, "Show my active jobs" offers a "New job" chip that arms job:create.
    func test11_EmptyJobsOffersNewJob() {
        let app = launch(tab: "omni")
        let field = app.textFields.firstMatch.exists ? app.textFields.firstMatch : app.textViews.firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 10), "composer")
        field.tap()
        field.typeText("Show my active jobs")
        app.buttons["Send"].firstMatch.tap()
        let chip = app.buttons.containing(NSPredicate(format: "label CONTAINS[c] 'New job'")).firstMatch
        XCTAssertTrue(chip.waitForExistence(timeout: 180), "New job chip")
        sleep(1)
        shot("96-empty-jobs-chip")
        chip.tap()
        sleep(1)
        shot("97-new-job-armed")
    }

    /// Dictation: mic → recording bar (✗ · waveform · ■ · send) → ✗ back to the mic.
    func test12_DictationControls() {
        let app = launch(tab: "omni")
        let mic = app.buttons["Dictate"].firstMatch
        XCTAssertTrue(mic.waitForExistence(timeout: 10), "mic")
        mic.tap()
        // Speech / microphone permission prompts (first run only).
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        for _ in 0..<2 {
            for label in ["Allow", "OK"] where springboard.buttons[label].waitForExistence(timeout: 3) {
                springboard.buttons[label].firstMatch.tap()
                break
            }
        }
        // Recognizer running (real device): the recording bar stays until ✗.
        // Recognizer failing (e.g. the Simulator): the bar closes WITH a reason.
        let done = app.buttons["Stop recording"].firstMatch
        let reason = app.staticTexts.containing(NSPredicate(format: "label CONTAINS[c] 'speech recognition' OR label CONTAINS[c] 'dictation'")).firstMatch
        let deadline = Date().addingTimeInterval(10)
        while !done.exists && !reason.exists && Date() < deadline { usleep(200_000) }
        shot("98-dictation-listening")
        if done.exists {
            XCTAssertTrue(app.otherElements["dictation-waveform"].firstMatch.exists, "waveform")
            sleep(3)
            XCTAssertTrue(done.exists || reason.exists, "bar closed without saying why")
            if done.exists { app.buttons["Cancel recording"].firstMatch.tap() }
        } else {
            XCTAssertTrue(reason.exists, "bar closed without saying why")
        }
        XCTAssertTrue(mic.waitForExistence(timeout: 5), "mic back")
        shot("99-dictation-cancelled")
    }

    /// Home's chat bar is the Omni tab's: mic when empty → recording bar; text → send → Omni tab.
    func test14_HomeChatBar() {
        let app = launch(tab: "home")
        let mic = app.buttons["Dictate"].firstMatch
        XCTAssertTrue(mic.waitForExistence(timeout: 10), "mic on Home")
        sleep(1)
        shot("85-home-chatbar")
        mic.tap()
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        for _ in 0..<2 {
            for label in ["Allow", "OK"] where springboard.buttons[label].waitForExistence(timeout: 3) {
                springboard.buttons[label].firstMatch.tap()
                break
            }
        }
        // Without a microphone (e.g. a Mac with no input device) the app shows
        // a message instead of the recording bar — it must not crash.
        let noMic = app.staticTexts.containing(NSPredicate(format: "label CONTAINS[c] 'microphone' OR label CONTAINS[c] 'speech recognition' OR label CONTAINS[c] 'dictation'")).firstMatch
        let recording = app.buttons["Stop recording"].firstMatch
        let deadline = Date().addingTimeInterval(10)
        while !recording.exists && !noMic.exists && Date() < deadline { usleep(200_000) }
        XCTAssertTrue(recording.exists || noMic.exists, "recording bar or a reason it can't record")
        shot("86-home-recording")
        if recording.exists { app.buttons["Cancel recording"].firstMatch.tap() }
        XCTAssertTrue(mic.waitForExistence(timeout: 5), "mic back")

        let field = app.textFields["Ask Omni anything…"].firstMatch.exists
            ? app.textFields["Ask Omni anything…"].firstMatch : app.textViews.firstMatch
        field.tap()
        field.typeText("Home bar check")
        shot("86b-home-typing")
        app.buttons["Send"].firstMatch.tap()
        XCTAssertTrue(app.buttons["chat-history"].firstMatch.waitForExistence(timeout: 5), "switched to Omni")
        sleep(1)
        shot("87-home-sent-to-omni")
    }

    /// Dictation with the backend fallback: record ~3 s, ■ → (server mode) "Transcribing…"
    /// → the bar closes and the mic is back, with no error banner.
    func test15_DictationServerFallback() {
        let app = launch(tab: "omni")
        let mic = app.buttons["Dictate"].firstMatch
        XCTAssertTrue(mic.waitForExistence(timeout: 10), "mic")
        mic.tap()
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        for _ in 0..<2 {
            for label in ["Allow", "OK"] where springboard.buttons[label].waitForExistence(timeout: 2) {
                springboard.buttons[label].firstMatch.tap()
                break
            }
        }
        let stop = app.buttons["Stop recording"].firstMatch
        XCTAssertTrue(stop.waitForExistence(timeout: 10), "recording bar")
        sleep(3)
        XCTAssertTrue(stop.exists, "still recording after 3 s (no silent close)")
        shot("88-dictation-recording")
        stop.tap()
        let transcribing = app.otherElements["dictation-transcribing"].firstMatch
        if transcribing.waitForExistence(timeout: 2) { shot("89-dictation-transcribing") }
        XCTAssertTrue(mic.waitForExistence(timeout: 60) || app.buttons["Send"].firstMatch.exists, "bar closed after transcription")
        sleep(1)
        shot("89b-dictation-done")
    }

    /// History drawer: slides in from the left; tapping the app strip on the right closes it.
    func test16_HistoryDrawer() {
        let app = launch(tab: "omni")
        let button = app.buttons["chat-history"].firstMatch
        XCTAssertTrue(button.waitForExistence(timeout: 10), "history button")
        button.tap()
        let title = app.staticTexts["Omnigence"].firstMatch
        XCTAssertTrue(title.waitForExistence(timeout: 5), "drawer open")
        sleep(1)
        shot("75-history-drawer-open")
        // Tap the visible strip of the app on the right edge.
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.95, dy: 0.5)).tap()
        sleep(1)
        XCTAssertFalse(title.isHittable, "drawer closed after tapping outside")
        XCTAssertTrue(button.isHittable, "app usable again")
        shot("76-history-drawer-closed")

        // Gear → closes the drawer and opens Profile (settings).
        button.tap()
        let gear = app.buttons["drawer-settings"].firstMatch
        XCTAssertTrue(gear.waitForExistence(timeout: 5), "gear button")
        shot("77-history-drawer-gear")
        gear.tap()
        XCTAssertTrue(navBar(app, "Profile", "個人檔案", "个人档案"), "Profile opened")

        // Tab shortcuts at the top of the drawer: Jobs → closes the drawer, opens Jobs.
        let again = launch(tab: "omni")
        again.buttons["chat-history"].firstMatch.tap()
        let jobs = again.buttons["drawer-tab-jobs"].firstMatch
        XCTAssertTrue(jobs.waitForExistence(timeout: 5), "Jobs shortcut")
        XCTAssertTrue(again.buttons["drawer-tab-home"].exists && again.buttons["drawer-tab-approvals"].exists
                      && again.buttons["drawer-tab-profile"].exists, "all tab shortcuts")
        sleep(1)
        shot("78-history-drawer-tabs")
        jobs.tap()
        XCTAssertTrue(navBar(again, "Jobs", "工作"), "Jobs opened")
    }

    /// Template library: Quotation / Invoice / Receipt only; "+" (top right) offers the
    /// upload sources; a photo goes photo → PDF → detect → confirm screen. Stops before
    /// "Create template", so nothing is built or saved.
    func test17_TemplateUploadPhoto() {
        let app = XCUIApplication()
        app.launchArguments = ["-OmniStartTab", "profile"]
        app.launch()
        let library = app.buttons.containing(NSPredicate(format: "label CONTAINS[c] 'Template Library'")).firstMatch
        XCTAssertTrue(library.waitForExistence(timeout: 10), "Template Library row")
        library.tap()
        XCTAssertTrue(app.buttons["Quotation"].firstMatch.waitForExistence(timeout: 10), "Quotation tab")
        XCTAssertFalse(app.buttons["Purchase"].exists, "no Purchase tab")
        XCTAssertFalse(app.buttons["Others"].exists, "no Others tab")
        app.buttons["upload-template"].firstMatch.tap()
        XCTAssertTrue(app.buttons["Choose from Photos"].firstMatch.waitForExistence(timeout: 5), "upload menu")
        XCTAssertTrue(app.buttons["Choose File (PDF or Excel)"].firstMatch.exists, "file option")
        sleep(1)
        shot("60-templates-menu")
        app.terminate()

        // Same screen, started with a sample photo (debug hook).
        let sample = ProcessInfo.processInfo.environment["OMNI_TEMPLATE_SAMPLE"] ?? ""
        guard !sample.isEmpty else { return }
        app.launchArguments = ["-OmniStartTab", "profile", "-OmniTemplateUploadSample", sample]
        app.launch()
        app.buttons.containing(NSPredicate(format: "label CONTAINS[c] 'Template Library'")).firstMatch.tap()
        sleep(2)
        shot("61-templates-analyzing")
        let name = app.textFields["template-name"].firstMatch
        XCTAssertTrue(name.waitForExistence(timeout: 150), "confirm screen after detection")
        sleep(1)
        shot("62-templates-confirm")
    }

    /// Run after deleting and reinstalling the app: History comes from the backend.
    func test10_HistoryAfterReinstall() {
        let app = launch(tab: "omni")
        XCTAssertTrue(app.buttons["chat-history"].firstMatch.waitForExistence(timeout: 10))
        app.buttons["chat-history"].firstMatch.tap()
        let row = app.buttons.containing(NSPredicate(format: "label CONTAINS[c] 'history check'")).firstMatch
        XCTAssertTrue(row.waitForExistence(timeout: 10), "history row from backend")
        sleep(1)
        shot("94-history-after-reinstall")
        row.tap()
        XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label CONTAINS[c] 'history check'")).firstMatch.waitForExistence(timeout: 10), "restored")
        sleep(1)
        shot("95-restored-after-reinstall")
    }

    /// Profile → Language switches the app live (no relaunch), then back to English.
    func test14_AppLanguageSwitchesLive() {
        let app = launch(tab: "profile")
        let row = app.buttons["profile-language"]
        XCTAssertTrue(row.waitForExistence(timeout: 10), "language row")
        row.tap()
        let hans = app.buttons["language-zh-Hans"]
        XCTAssertTrue(hans.waitForExistence(timeout: 5), "simplified option")
        hans.tap()
        XCTAssertTrue(app.navigationBars["语言"].waitForExistence(timeout: 5), "title in Simplified")
        shot("96-language-hans")
        app.buttons["language-zh-Hant"].tap()
        XCTAssertTrue(app.navigationBars["語言"].waitForExistence(timeout: 5), "title in Traditional")
        shot("97-language-hant")
        app.navigationBars.buttons.element(boundBy: 0).tap()
        XCTAssertTrue(app.staticTexts["個人檔案"].waitForExistence(timeout: 5), "Profile in Traditional")
        shot("98-profile-hant")
        app.buttons["profile-language"].tap()
        app.buttons["language-en"].tap()
        XCTAssertTrue(app.navigationBars["Language"].waitForExistence(timeout: 5), "back to English")
    }
}
