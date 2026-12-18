# Omni iOS — Wave 1 contract

This is the public API the feature code builds on. Wave 1 froze it for the Wave 2 feature agents; the Wave 3 integration applied their contract requests (marked *Wave 3* below). Keep feature code on these APIs; change `App/`, `Core/`, or `DesignSystem/` deliberately and update this file with it.

There are two exceptions:

- Agent B owns `Core/Persistence/ChatPersistence.swift`.
- Agent D owns `Core/Auth/AuthService.swift`. Its implementation can change, but the public API listed below must stay.

Everything is one module (`Omni`), so there are no imports beyond `SwiftUI` and `Foundation`.

---

## 1. Environment and DI

```swift
@MainActor @Observable final class AppEnvironment {
    let settings: AppSettings
    let api: APIClient        // not @Observable — reach it via env.api
    let auth: AuthService
    let chat: ChatStore
    let router: AppRouter
    static func preview() -> AppEnvironment
}
extension View { func omniEnvironment(_ env: AppEnvironment) -> some View }   // injects all of the above
```

In a view:

```swift
@Environment(AppEnvironment.self) private var env      // env.api
@Environment(AppRouter.self) private var router
@Environment(ChatStore.self) private var chat
@Environment(AuthService.self) private var auth
@Environment(AppSettings.self) private var settings
```

For previews: `#Preview { HomeView().omniEnvironment(.preview()) }`.

## 2. Router (`App/AppRouter.swift`)

```swift
enum AppTab: String, CaseIterable { case home, jobs, omni, approvals, profile }   // .title, .systemImage
enum AppRoute: Hashable { case job(id: String) }       // resolved by .appDestinations() on every tab stack
enum ApprovalsSegment: String, CaseIterable, Identifiable { case quotations, reconciliation }  // .title

@MainActor @Observable final class AppRouter {
    var selectedTab: AppTab
    var homePath, jobsPath, omniPath, approvalsPath, profilePath: NavigationPath
    var approvalsSegment: ApprovalsSegment        // Approvals view should bind its segmented control to this
    private(set) var chatFocusRequest: Int        // bumps on every openChat (ChatView: focus composer)
    var approvalsBadgeCount: Int                  // Wave 3: CREATED+ISSUED quotations; set by MainTabView and QuotationApprovalsView

    func pathBinding(for: AppTab) -> Binding<NavigationPath>
    func popToRoot(_ tab: AppTab)
    func openChat(prefill: String? = nil, intent: String? = nil, context: FinanceContext? = nil)
    func openJob(id: String)                      // Jobs tab + push AppRoute.job(id:)
    func openApprovals(_ segment: ApprovalsSegment)
    @discardableResult func handle(uiAction: UIAction) -> Bool   // navigate paths; false for template_upload
    @discardableResult func handle(path: String) -> Bool
}
```

`MainTabView` already wraps each tab in `NavigationStack(path: router.pathBinding(for:))` and applies `.appDestinations()`.

- **Feature roots must not create their own `NavigationStack`.**
- To push the job detail, use `NavigationLink(value: AppRoute.job(id: job.id))`.
- Feature-local pushes are allowed. Use your own `Hashable` type with `.navigationDestination(for:)` declared inside your feature view.

`handle(path:)` maps paths as follows:

| Path | Destination |
|---|---|
| `/dashboard/jobs/:id` | Job detail |
| `/dashboard*`, `/jobs*` | Jobs tab |
| `/finance/reconcile*` | Approvals › Reconciliation |
| `/approvals*`, `/finance/quotation*` | Approvals › Quotations |
| `/`, `/home` | Home |
| `/profile`, `/settings*` | Profile |
| `/chat` | Omni |

## 3. Networking

```swift
@MainActor final class APIClient {
    func send<R>(_ endpoint: Endpoint<R>) async throws -> R                 // throws APIError
    func sendRaw<R>(_ endpoint: Endpoint<R>) async throws -> Data
    func url(for: Service, path: String, query: [URLQueryItem] = []) -> URL?
    @discardableResult func ping(_ service: Service, baseURL: String? = nil) async throws -> Int  // ms; GET /health or /api/health
    func agent(_ endpoint: Endpoint<AgentResponse>, kind: AgentCallKind) async throws -> NormalizedAgentReply
}
enum Service { case main /*:8000*/, flask /*:5001*/, voice /*:8010*/ }   // .displayName, .healthPath
```

**Isolation:** `APIClient` is `@MainActor`. Call it from views, `.task {}`, or `@MainActor` stores. Awaiting does not block the UI.

**Timeouts:** standard calls use 30 s. Agent and LLM calls (agent endpoints, parse-statement, reconcile) use 600 s. Render uses 60 s.

### Usage

```swift
@State private var jobs: [DashboardJob] = []
@State private var error: APIError?
.task {
    do { jobs = try await env.api.send(Endpoints.dashboardJobs()).jobs; error = nil }
    catch { let e = APIError.wrap(error); if !e.isCancellation { self.error = e } }
}
```

### Errors (`APIError: LocalizedError`; `localizedDescription` is user-friendly)

| Case | Meaning |
|---|---|
| `.invalidURL(String)` | A base URL or path couldn't form a URL |
| `.cannotConnect(service:url:)` | Friendly "can't reach … BIND_HOST=0.0.0.0" message |
| `.timedOut(service:)` | No response within the timeout |
| `.http(status:message:)` | `message` is FastAPI `detail` (422 lists are flattened) or Flask `error` |
| `.decoding(String)` | 2xx body didn't match the model |
| `.agentFailed(String)` | HTTP 200 with `status:"fail"` |
| `.cancelled` | Task cancelled. Ignore it. |
| `.transport(String)` | Any other URLSession error |
| `.unauthorized(String)` | GoTrue auth failure |

Helpers:

- `statusCode`
- `isNotFound` (404)
- `isCancellation`
- `isRetryable`
- `static wrap(_ error:) -> APIError`

### Endpoint factories (`Endpoints.*`)

**Agent (`Endpoints+Agent.swift`, :8000):**

| Factory | HTTP | Response |
|---|---|---|
| `agentOrchestrator(_ AgentOrchestratorRequest)` | POST /agent/agent-orchestrator | `AgentResponse` |
| `resumeFlow(_ HumanFeedbackRequest)` | POST /agent/resume-flow | `AgentResponse` |
| `financeDirect(_ FinanceDirectRequest)` | POST /agent/finance | `AgentResponse` |
| `financeResume(_ HumanFeedbackRequest)` | POST /agent/finance/resume | `AgentResponse` |
| `quickActions()` | GET /agent/quick-actions | `QuickActionsResponse` (`.actions`, sorted) |
| `mainHealth()` | GET /health | `JSONValue` |

`ResumeTarget` (`.finance`, `.orchestrator`) has `.endpoint(_ HumanFeedbackRequest) -> Endpoint<AgentResponse>`.

**Dashboard (`Endpoints+Dashboard.swift`, :8000):**

| Factory | HTTP | Response |
|---|---|---|
| `dashboardSummary(year: Int? = nil)` | GET /agent/dashboard/summary?year= | `HomeSummary` |
| `dashboardJobs()` | GET /agent/dashboard/jobs | `DashboardJobsResponse` (`.jobs`) |
| `jobDetail(id:)` | GET /agent/dashboard/jobs/{id} | `JobDetailResponse` (`.job`) — 404 if missing |
| `deleteJob(id:)` | DELETE /agent/dashboard/jobs/{id} | `DeleteJobResponse` |
| `dashboardQuotations()` | GET /agent/dashboard/quotations | `DashboardQuotationsResponse` (`.quotations`) |
| `updateQuotationStatus(quoNo:to: QuotationStatus)` | PATCH /agent/dashboard/quotations/{quo_no}/status | `QuotationStatusUpdateResponse` — bad transition → `.http(400, detail)` |
| `renderQuotation(quoNo:)` | GET /agent/dashboard/quotations/{quo_no}/render | `QuotationRenderResponse` (`.document: RenderedQuotation`) |

**Reconciliation (`Endpoints+Reconcile.swift`, :8000):**

| Factory | HTTP | Response |
|---|---|---|
| `seedReconcileDemo()` | POST /agent/reconciliation/seed-demo | `SeedDemoResponse` (`.runId`) |
| `reconcileSummary(runId:)` | GET …/summary?run_id= | `ReconcileSummary` |
| `reconcileExceptions(runId:status:issueType:aiFixable:limit:offset:)` | GET …/exceptions | `ExceptionListResponse` (`.items`, `.total`) |
| `reconcileException(id:)` | GET …/exceptions/{id} | `ReconcileException` |
| `reconcileExceptionDiff(id:)` | GET …/exceptions/{id}/diff | `ExceptionDiff` |
| `performExceptionAction(id:action:performedBy:reasoning:)` | POST …/exceptions/{id}/action | `ExceptionActionResponse` — 422 bad transition, 404 unknown |
| `bulkExceptionAction(ids:action:performedBy:reasoning:aiFixableOnly:)` *Wave 3* | POST …/exceptions/bulk-actions | `BulkExceptionActionResponse` (`.results: [{id, status: ok\|error\|skipped, newStatus?, detail?}]`, `.isOK`) — always 200; `aiFixableOnly` defaults to `false` here (backend default is `true`) |
| `reconcileTodos(runId:limit:)` | GET …/todos | `[ReconcileTodo]` |
| `reconcileAuditLogs(runId:exceptionId:limit:)` | GET …/audit-logs | `AuditLogListResponse` (`.items`) |
| `parseStatement(fileName:data:)` | POST …/parse-statement (multipart `file`, .xlsx/.xls) | `BankStatementExtraction` |
| `reconcileStatement(_ BankStatementExtraction)` | POST …/reconcile | `ReconciliationResult` |

**Templates (`Endpoints+Templates.swift`, Flask :5001):**

| Factory | HTTP | Response |
|---|---|---|
| `templates(docType: TemplateDocType = .quotation)` | GET /api/templates?doc_type= | `TemplatesResponse` (`.templates`) |
| `templatePreview(name:docType: String)` | GET /api/templates/{name}/preview?doc_type= | `TemplatePreview` |
| `flaskHealth()` | GET /api/health | `JSONValue` |

**Custom endpoints:**

```swift
Endpoint<T: Decodable>(service:method:path:query:body:timeout:)
Endpoint<T>(service:method:path:query:body:timeout:decode:)
```

- Bodies are `.none`, `.json(encodable)`, `.rawJSON(Data)`, or `.multipart(MultipartFormData)`.
- Use `Endpoints.segment(_:)` to percent-encode a path segment.
- For multipart, `MultipartFormData` provides `addField(name:value:)`, `addFile(name:fileName:mimeType:data:)`, and `static mimeType(forFileName:)`.

### JSONValue

`enum JSONValue { string, number(Double), bool, object([String: JSONValue]), array, null }` is `Codable`, `Hashable`, and `Sendable`. It supports literals.

- Subscripts: `v["key"]` and `v[0]`.
- Accessors: `stringValue`, `doubleValue`, `intValue`, `boolValue`, `objectValue`, `arrayValue`, `isNull`, `isTruthy`, `anyValue`.
- Serialization: `prettyString`, `jsonString(pretty:)`.
- Construction: `static parse(_:)` and `init(any:)`.

**Object keys are preserved exactly.** No snake→camel conversion is applied anywhere. Pass `AttachedDocument.data` straight to the JSX renderer as props.

## 4. Models (`Core/Models`)

All model decoders are lenient: missing or mistyped fields become nil, 0, or [].

**Status enums** (`Status.swift`):

- Each conforms to `StringStatus` and has `init(rawValue:)`, `rawValue`, `label`, `tone: StatusTone`, and `color`. Unknown values decode to `.unknown(raw)`.
- The enums:
  - `QuotationStatus`: `notCreated`, `created` ("Draft"), `issued` ("Sent"), `accepted` ("Signed"), `rejected`, `expired`. It also has:
    - `nextStatus`: CREATED→ISSUED, ISSUED→ACCEPTED
    - `nextActionLabel`: "Mark as Sent" / "Mark as Signed"
    - `exists`
  - `JobStatus`: `new`, `inProgress`, `completed`, `cancelled`
  - `InvoiceStatus`
  - `ExceptionStatus`: has `.isResolved` and `.allowedActions: [ExceptionAction]`
  - `IssueType`: has `.systemImage`
  - `FieldMatchStatus`
  - `MatchCategory`: has `.isCleared`
- `ExceptionAction: String` has `approve` (APPROVE), `reject`, `requestDocs` (REQUEST_DOCS), and `escalate`, each with `.label`, `.systemImage`, and `.tone`.
- `StatusTone` values are `neutral`, `info` (blue), `success` (green), `warning` (amber), `danger` (red), and `accent` (purple). Use `.color` to get the color.

**Agent** (`AgentModels.swift`):

- `FinanceContext(activeJobNo:activeQuoNo:)` encodes as `active_job_no` / `active_quo_no`. It has `.isEmpty` and `.nilIfEmpty`.
- `AgentOrchestratorRequest(sessionId:message:userId:context:)`
- `FinanceDirectRequest(sessionId:message:intent:)`
- `HumanFeedbackRequest(sessionId:message:)`
- `AgentResponse { status: AgentStatus, result: JSONValue?, uiAction, attachedDocument, sessionId }`, with `.normalized(kind: AgentCallKind) throws -> NormalizedAgentReply`
- `AgentCallKind`: `.orchestrator`, `.finance`, `.resume`
- `NormalizedAgentReply { message, data, needsHumanFeedback, uiAction, attachedDocument, status }`
- `AttachedDocument { id, name, docType, jsxCode?, data: JSONValue? }` is `Codable` and `Identifiable`, and has `.hasRenderableJSX`.
- `UIAction { type, path?, state? }` has `.kind`: `.templateUpload`, `.navigate(path:)`, or `.other(String)`.

**Dashboard** (`DashboardModels.swift`):

- `DashboardJob { id, jobNo?, client?, project?, status: JobStatus, dateCreated?, progress: JobProgress }`, plus `.createdDate` and `.displayTitle`.
- `JobProgress { quotationCount, quotationStatus, invoiceCount, invoicedAmount, paidAmount, settled }` has `.stage: JobStage`.
- `JobStage`: `none`, `quoted`, `invoiced`, `paid`, `received` (Comparable). `JobStage.steps` holds the 4 visible steps and each has `.label`.
- `DashboardQuotation { quoNo (=id), status, dateIssued?, clientName?, projectName?, totalAmount?, currency?, revision?, itemCount, dateCreated? }`
- `HomeSummary { year, jobs: JobsSummary{active,pending,completed,total,trend}, quotations: QuotationsSummary{draft,sent,accepted,total,trend}, invoices: InvoicesSummary{pending,paid,overdue,total,revenue,trend}, revenue: RevenueSummary{total,currency,trend} }`
  - `SummaryTrend { value, isUp }`.
  - Note that the invoices trend is the overdue %.
- `JobDetail { id, jobNo?, title?, status, …, company: JobCompany?, quotations: [JobQuotation], invoices: [JobInvoice] }`, plus `.displayTitle`, `.latestQuotationStatus`, `.stage`, and `.financeContext`.
- `JobQuotation { id, quoNo, dateIssued?, status, currency?, totalAmount?, revisionNo, itemCount, items: [QuotationLineItem] }`
- `QuotationLineItem { no?, content?, quantity?, unit?, unitPrice?, discount?, subtotal? }`
- `JobInvoice { id, invoiceNo, status: InvoiceStatus, dateIssued?, dateDue?, totalAmount?, currency?, items: [InvoiceLineItem], payments: [JSONValue] }`
- `RenderedQuotation { success, quotationNo, templateName?, docType, quotationData: QuotationUIData?, data: JSONValue?, jsxCode? }` has `.asAttachedDocument`.
  - `jsxCode` and `data` are nil when no template matched. In that case, show the native summary from `quotationData`.
- `QuotationUIData { quotationNo?, revision?, date?, projectName?, clientName?, clientAddress?, clientPhone?, projectItems, totalAmount?, currency? }`
- `String.nonEmpty` returns nil for blank strings.

**Quick actions:** `QuickAction { id, label, iconKey, intent?, placeholder?, sortOrder }` has `.systemImage`, an SF Symbol mapped from the react-icons key.

**Reconcile** (`ReconcileModels.swift`):

- `SeedDemoResponse { runId, resultCount, exceptionCount }`
- `ReconcileSummary { runId, totalRecords, matchedCount, amountDiffCount, unmatchedCount, matchRate, totalExceptions, openExceptions, resolvedExceptions, resolutionRate, aiFixableCount, issueBreakdown: [String: Int] }`, plus `.matchRatePercent` and `.resolutionRatePercent`.
- `ReconcileException { id, transaction: ReconcileTransaction?, issueType, explanation, suggestedAction?, audit*, status: ExceptionStatus, aiFixable, matchResultId? }`
- `ReconcileTransaction { id?, date?, amount, description?, source?, transactionType?, counterparty?, category?, remarks? }`
- `ExceptionDiff { exceptionId, matchResultId, fields: [FieldDiff{fieldName, bankValue, excelValue, status, note}], overallStatus }`
- `ExceptionActionResponse { exceptionId, newStatus, action }`
- `ReconcileTodo`
- `AuditLogEntry`
- `BulkExceptionActionRequest` / `BulkExceptionActionResponse` / `BulkExceptionActionResult` (*Wave 3*, see the bulk endpoint above).
- `BankStatementExtraction { bankName?, clientName?, accountNumber?, currency?, transactions: [StatementTransaction] }` is `Codable`. Send it back unchanged to `reconcileStatement`.
- `StatementTransaction { date, type?, counterpartyName?, counterpartyAccount?, withdrawal, deposit, balance?, remarks? }` has `.netAmount`.
- `ReconciliationResult { totalRows, clearedCount, reviewCount, invoicesScanned, receiptsScanned, matches: [TransactionMatch], narrative }`
- `TransactionMatch { date, amount, direction, counterpartyName?, category: MatchCategory, reason, matchedInvoiceNos }` has `.isIncoming`.

**Templates** (`TemplateModels.swift`):

- `TemplateDocType`: `quotation`, `invoice`, `receipt`, `purchase`, `others` (*Wave 3*; systemImage "doc"). Each has `.label` and `.systemImage`.
- `TemplateSummary { id, name, docType, size?, jsxPath?, htmlPath? }`
- `TemplatePreview { jsx?, layoutHtml?, schema: JSONValue?, layoutAdjustments: JSONValue?, docType, templateName }` has `.defaultProps` and `.asAttachedDocument`.

## 5. Chat store (`Features/Chat/ChatStore.swift`, owned by Agent B, API frozen)

```swift
struct ChatMessage: Identifiable, Codable, Hashable {
    enum Role { case user, agent, confirmation, error }
    enum ConfirmationState { case pending, confirmed, cancelled }
    var id: String; var role: Role; var content: String; var timestamp: Date
    var attachedDocument: AttachedDocument?; var uiAction: UIAction?; var confirmationState: ConfirmationState?
}

@MainActor @Observable final class ChatStore {
    private(set) var messages: [ChatMessage]
    private(set) var isLoading: Bool
    private(set) var sessionId: String
    var pendingIntent: String?
    private(set) var isWaitingForFeedback: Bool
    private(set) var resumeVia: ResumeTarget?
    var financeContext: FinanceContext?
    var draft: String
    var composerPlaceholder: String?
    private(set) var quickActions: [QuickAction]
    private(set) var quickActionsError: APIError?

    func send(_ text: String) async
    func newSession()
    func prepare(prefill: String?, intent: String?, context: FinanceContext?)
    func selectQuickAction(_ action: QuickAction) async
    @discardableResult func confirm(messageId: String) -> UIAction?
    func cancel(messageId: String)
    func loadQuickActions() async
}
```

`send` routing is already implemented as a port of `chatSlice.ts` (see the header comment in the file):

1. If there is a pending intent, call `/agent/finance`.
2. If waiting for feedback, resume. If the resume throws, fall back to a fresh orchestrator call.
3. Otherwise call the orchestrator with `financeContext`.

**Persistence** is `ChatPersistence.save(ChatSnapshot)`, `.load()`, and `.clear()`. Agent B implements `save` and `load`.

## 6. Documents (`Features/Documents`, Agent E)

```swift
enum DocumentSource: Hashable, Identifiable {
    case attached(AttachedDocument)
    case quotation(quoNo: String)                 // fetch Endpoints.renderQuotation
    case template(name: String, docType: String)  // fetch Endpoints.templatePreview
    var id: String; var title: String
}
struct DocumentPreviewSheet: View { init(source: DocumentSource) }
// present: .sheet(item: $previewSource) { DocumentPreviewSheet(source: $0) }
```

## 7. Settings and auth

```swift
@MainActor @Observable final class AppSettings {
    var mainBaseURL, flaskBaseURL, voiceBaseURL: String   // defaults http://127.0.0.1:8000 / :5001 / :8010
    var authBypass: Bool                                  // default true
    private(set) var devUserId: String                    // stable UUID
    func regenerateDevUserId()                            // Wave 3: new UUID, applies immediately
    var speechLocale: String                              // default "zh-HK"
    var lastRunId: String?                                // reconciliation run
    static let supportedSpeechLocales: [(id: String, name: String)]
    func baseURL(for: Service) -> String
    func setBaseURL(_: String, for: Service)
    static func defaultBaseURL(for: Service) -> String
    func applyHost(_ host: String)                        // sets all 3 with default ports
    func resetServerURLs()
}

@MainActor @Observable final class AuthService {
    var isAuthenticated: Bool        // authBypass || session != nil
    var isSupabaseConfigured: Bool
    var currentUserId: String        // Supabase user id, else settings.devUserId (use as user_id / performed_by)
    var email: String?
    var accessToken: String?
    var displayName: String
    private(set) var session: AuthSession?
    private(set) var isWorking: Bool
    func signIn(email: String, password: String) async throws   // GoTrue password grant (implemented)
    func signOut()
    func refreshIfNeeded() async
}
enum Secrets { static var supabaseURL: URL?; static var supabaseAnonKey: String?; static var isSupabaseConfigured: Bool }
enum Keychain { set/data/string/setCodable/codable/delete }
```

## 8. Utilities

- **`Formatters`:**
  - `currency(_:code:)` → "MOP 1,234.00"
  - `compactCurrency` → "MOP 12.3K"
  - `number`
  - `percent(0…100)`
  - `parseDate(String?) -> Date?`. It accepts ISO 8601 with or without fractional seconds and timezone, Python `isoformat()` without a timezone, "yyyy-MM-dd", and "yyyy-MM-dd HH:mm:ss".
  - `date(String?)` → "11 Oct 2026"
  - `date(Date)`
  - `dateTime(Date)`
  - `relative(Date)` and `relative(String?)`
  - `fileSize(Int?)`
- **`Haptics`** (`@MainActor`): `tap()`, `impact()`, `selection()`, `success()`, `warning()`, `error()`.

## 9. Design system (`DesignSystem/`)

**Tokens** (`Theme`):

- `Theme.Colors`:
  - `.primary` #7B52AE, `.primaryDark` #4A2C7A, `.accent` #8B5CF6, `.primarySoft`
  - `.background` #F5F5F7, `.card`, `.surfaceMuted`
  - `.textPrimary`, `.textSecondary`, `.textTertiary`, `.border`
  - `.agentBubble`, `.userBubble`, `.brandGradient`
- `Theme.Status`: `.blue`, `.green`, `.amber`, `.red`, `.gray`
- `Theme.Radius`: `sm` 8, `md` 12, `lg` 16, `xl` 22, `pill`
- `Theme.Spacing`: `xxs` 2, `xs` 4, `sm` 8, `md` 12, `lg` 16, `xl` 24, `xxl` 32
- `Theme.Shadow`
- `Theme.Fonts`: `statValue`, `sectionTitle`, `caption`, `mono`
- `Color(hex: 0x7B52AE)`

**Components:**

```swift
view.cardStyle(padding: CGFloat = 16, cornerRadius: CGFloat = 16)
view.omniScreenBackground()
SectionHeader(_ title: String, actionTitle: String? = nil, action: (() -> Void)? = nil)
StatCard(title:value:subtitle:systemImage:tint:trend: StatCard.Trend?)   // StatCard.Trend(summary.jobs.trend, caption:, invertColors:)
StatusBadge(status: some StringStatus, systemImage: nil, size: .regular | .small)
StatusBadge(text:tone:systemImage:size:)
ProgressStepper(stage: JobStage, style: .compact | .large)
EmptyStateView(systemImage:title:message:actionTitle:action:)
ErrorBanner(message:retry:dismiss:)  /  ErrorBanner(error:retry:dismiss:)
// Always pass `retry:` by label. Both parameters are optional closures, so a bare
// trailing closure binds to the LAST one (`dismiss`), not `retry`:
//   ErrorBanner(error: e, retry: { Task { await load() } })   // ✓
//   ErrorBanner(error: e) { Task { await load() } }            // ✗ this is `dismiss`
LoadingView(_ message: String? = nil)
PrimaryButton(_ title:, systemImage:, style: .filled | .tinted | .outline | .destructive, isLoading:, fullWidth: = true, action:)
ChipButton(_ title:, systemImage:, isSelected:, tint:, count: Int?, action:)
PressableButtonStyle()
```

## 10. Rules for Wave 2

- Build with your own derived data path, for example `-derivedDataPath /tmp/omni-dd-<agent>`. Run `xcodegen generate` after adding files. Never commit `.xcodeproj`.
- Wrap iOS-only modifiers that the macOS fallback type-check doesn't know (`.navigationBarTitleDisplayMode`, `.keyboardType`, `.textInputAutocapitalization`, `.listStyle(.insetGrouped)`, `UIKit`) in `#if os(iOS)` **only if** you type-check against macOS. With Xcode present, compile for the iOS Simulator instead.
- Wrap every `#Preview` in `#if DEBUG … #endif`.
- **Type-checking without Xcode** (CommandLineTools only, no iOS SDK): `#Preview` is a macro whose plugin ships only with Xcode, so copy the sources to a scratch directory, strip the `#if DEBUG` / `#Preview` blocks, and run
  `swiftc -typecheck -sdk "$(xcrun --show-sdk-path --sdk macosx)" -target arm64-apple-macos14 -swift-version 5 -strict-concurrency=complete $(find <scratch> -name '*.swift')`.
  `#if os(iOS)` code is **not** checked this way; it needs a real iOS Simulator build.
- Strict concurrency is `complete`. Keep UI state in `@MainActor` types.
- No third-party packages and no unit tests.

## Backend notes (found during Wave 1)

- **The reconciliation dashboard router is not registered locally (still true in Wave 3).** `backend/feature/reconcile_engine/core/reconcile_api.py` imports `models/{transaction,match_result,exception_report}.py`. Those files are **missing from the working tree**: only `.pyc` files remain, and they were never in git. `main_server.py` catches the ImportError and skips the router, so `seed-demo`, `summary`, `exceptions`, `todos`, and `audit-logs` return **404** until the files are restored.
  - `parse-statement` and `reconcile` are a separate router and work.
  - Treat a 404 from seed-demo / summary as "Reconciliation demo unavailable on this backend", not as a stale run.
- **A stale `run_id` is NOT a 404.** When the router is registered, `GET /summary?run_id=<unknown>` returns **200 with a zeroed summary** (`total_records: 0`, `total_exceptions: 0`), and `/exceptions` returns an empty list. Detect a stale run by an all-zero summary, not by status code. A 404 only means the router is missing.
- **Agent responses always return HTTP 200.** Failures arrive as `status:"fail"`. A template-create message gets `ui_action: {type: "template_upload", state: {maxFiles: 1}}`. No backend code currently emits `navigate`.
- **Quotation `revision` is stored as a string** ("0"). The job detail exposes it as an int `revision_no`.
- **Dates are timezone-less Python ISO strings** ("2026-10-11T17:27:00.048227") and are parsed as local time.
- **`/agent/dashboard/jobs/{id}` takes the job UUID** (`DashboardJob.id`), not `job_no`.
- **The quotation status PATCH accepts `quo_no` or `job_no`.** The only valid transitions are CREATED→ISSUED, CREATED→ACCEPTED, and ISSUED→ACCEPTED.
- **Template names may contain spaces and CJK characters** (e.g. "Bbb建築工程有限公司 Quotation"). The factories percent-encode them.
