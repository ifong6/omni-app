# Omni — iOS client

A native SwiftUI iPhone app for omni-app. It calls the **same backend APIs** as the React web client (`frontend/`), with a smaller feature set designed for a phone:

**Home · Jobs · Omni (chat) · Approvals · Profile**

- iOS 17+, SwiftUI, `@Observable`, async/await
- No third-party packages
- The Xcode project is generated from `project.yml` with XcodeGen. The generated `.xcodeproj` is gitignored.

## Quickstart

### 1. Xcode setup (once)

Install **Xcode 16 or later** (tested with Xcode 27.2) and XcodeGen, then point the command-line tools at Xcode and accept the license. These steps need `sudo` and must be run by you in a Terminal:

```bash
brew install xcodegen
sudo xcode-select -s /Applications/Xcode.app/Contents/Developer
sudo xcodebuild -license accept
xcodebuild -runFirstLaunch
xcodebuild -downloadPlatform iOS      # only if no iOS Simulator runtime is installed yet
```

Check that both work: `xcodebuild -version` and `xcodegen --version`.

### 2. Start the backend so the app can reach it

The servers listen on `127.0.0.1` by default. The **simulator** can reach that, a **physical device** cannot. Set `BIND_HOST=0.0.0.0` to listen on all interfaces:

```bash
# FastAPI orchestrator, dashboard and reconciliation (:8000) — required
cd backend && BIND_HOST=0.0.0.0 python main_server.py

# Flask legacy API (:5001) — template library and template previews.
# The Werkzeug debugger is switched off automatically when not bound to loopback.
cd backend && BIND_HOST=0.0.0.0 python app.py

# Voice agent (:8010) — optional, only used by the Profile connection test
cd backend/feature/voice-agent && BIND_HOST=0.0.0.0 python server.py
```

`main_server.py` runs the finance agent graph in-process, so the separate finance agent server (:8001) is not needed by the app.

Alternatively pass the host straight to uvicorn / flask:

```bash
cd backend && uvicorn main_server:app --host 0.0.0.0 --port 8000 --reload
cd backend && flask --app app:create_app run --host 0.0.0.0 --port 5001
```

Find the Mac's LAN IP with `ipconfig getifaddr en0`, then check from the Mac: `curl http://<LAN-IP>:8000/agent/quick-actions`.

### 3. Generate the Xcode project

```bash
cd mobile
xcodegen generate
```

Run it again whenever you add or remove files. `Omni.xcodeproj` is generated and gitignored.

### 4. Run on a simulator

```bash
open Omni.xcodeproj
```

Pick the **Omni** scheme and any iPhone simulator, then Run (⌘R). The default server URLs (`http://127.0.0.1:8000` / `:5001` / `:8010`) reach the Mac directly from the simulator.

From the CLI:

```bash
xcodebuild -scheme Omni -destination 'platform=iOS Simulator,name=iPhone 16' \
  -derivedDataPath /tmp/omni-dd build
```

### 5. Run on a physical iPhone

1. In Xcode, select the **Omni** target → *Signing & Capabilities* → choose your **Team** (a free Apple ID works). Change the bundle id (`com.omniapp.mobile`) if Xcode says it is taken.
2. On the iPhone: *Settings → Privacy & Security → Developer Mode* → on, and restart when asked. Connect the phone (USB or same Wi-Fi), select it as the run destination, and Run. The first time, trust the developer certificate under *Settings → General → VPN & Device Management*.
3. Start the backend with `BIND_HOST=0.0.0.0` (step 2). The phone and Mac must be on the same network.
4. In the app open **Profile → Server Settings**, enter the Mac's LAN IP (this fills in all three URLs: `http://<LAN-IP>:8000`, `:5001`, `:8010`) and tap **Test** on each.
5. Allow the **Local Network** prompt on first launch. If you denied it, re-enable it under *Settings → Omni*.

`Info.plist` enables `NSAllowsArbitraryLoads` and `NSAllowsLocalNetworking`. These are **for development only**; a release build needs HTTPS.

### Building without an accepted Xcode license

`xcodebuild` and `xcrun` refuse to run until the license is accepted, but the Xcode toolchain's `swiftc` does not. This compiles and links the app binary for the simulator, which is the full Swift compile and is how Wave 3 verified the code (it does not build the asset catalog or app bundle):

```bash
cd mobile/Omni
X=/Applications/Xcode.app/Contents/Developer
$X/Toolchains/XcodeDefault.xctoolchain/usr/bin/swiftc \
  -sdk $X/Platforms/iPhoneSimulator.platform/Developer/SDKs/iPhoneSimulator.sdk \
  -target arm64-apple-ios17.0-simulator -swift-version 5 -strict-concurrency=complete \
  -D DEBUG -Onone -wmo -parse-as-library -module-name Omni \
  -emit-executable -o /tmp/omni-check $(find . -name '*.swift')
```

### Supabase secrets (optional)

Login is **bypassed by default**, the same as web `AUTH_BYPASS=true`. In bypass mode a stable per-install UUID is used as `user_id`.

To use real Supabase login:

1. Copy `Config/Secrets.example.xcconfig` to `Config/Secrets.xcconfig`. That file is gitignored.
2. Fill it in from the repo-root `.env` values `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`. xcconfig treats `//` as a comment, so write the URL as `https:/$()/xyz.supabase.co`.
3. Turn off "Bypass login" in Profile.

`Config/Base.xcconfig` includes the secrets file with `#include?`, so the project still builds without it.

## Architecture

```
mobile/
├── project.yml                 XcodeGen spec (target Omni, iOS 17, com.omniapp.mobile)
├── Config/                     Base.xcconfig, Secrets(.example).xcconfig, generated Info.plist
└── Omni/
    ├── App/                    OmniApp, AppEnvironment, RootView, MainTabView, AppRouter
    ├── Core/
    │   ├── Config/             AppSettings (UserDefaults), Secrets (Info.plist)
    │   ├── Networking/         APIClient, APIError, Endpoint, Endpoints+{Agent,Dashboard,Reconcile,Templates},
    │   │                       Multipart, JSONValue, LenientDecoding
    │   ├── Models/             AgentModels, DashboardModels, QuickAction, ReconcileModels, TemplateModels, Status
    │   ├── Auth/               AuthService (GoTrue REST), Keychain
    │   ├── Persistence/        ChatPersistence
    │   └── Util/               Formatters, Haptics
    ├── DesignSystem/           Theme, Card, StatCard, StatusBadge, ProgressStepper, Feedback, Buttons
    ├── Features/               Home, Jobs, Chat, Documents, Approvals, Profile, Auth
    └── Resources/              Assets.xcassets (+ DocumentRenderer.html, vendor/ JS — Wave 2)
```

**Data flow:**

- `AppEnvironment` is created once in `OmniApp` and injected with `.omniEnvironment(env)`.
- Views read `@Environment(AppRouter.self)`, `ChatStore`, `AuthService`, `AppSettings`, and `AppEnvironment`, then call `env.api.send(Endpoints.xxx())`.
- `APIClient` is `@MainActor`. It reads base URLs from `AppSettings` live on every request and maps every failure to a user-presentable `APIError`.
- Agent endpoints always return HTTP 200. `AgentResponse.normalized(kind:)` ports the web normalization and throws on `status: "fail"`.
- `ChatStore` lives in `AppEnvironment`, so Home and Jobs can call `router.openChat(prefill:intent:context:)`.

**Notes:**

- **Persistence.** The chat session is saved as JSON in Application Support, so it survives a relaunch. Settings are saved in UserDefaults and the Supabase session in the Keychain.
- **Decoding.** Models declare explicit snake_case `CodingKeys` and decode leniently. A missing or mistyped field becomes nil or a default instead of failing the whole response. No key-conversion strategy is used, because it would rewrite the keys inside free-form `JSONValue` payloads such as template props.

### Folder ownership (agent swarm, historical)

Wave 3 integrated everything below; the table records who wrote what.

| Area | Owner |
|---|---|
| `App/`, `Core/**`, `DesignSystem/**`, `project.yml` | Wave 1 (Foundation); Wave 3 applied the contract requests |
| `Features/Home/**`, `Features/Jobs/**` | Agent A |
| `Features/Chat/**`, `Core/Persistence/ChatPersistence.swift` | Agent B |
| `Features/Approvals/**` | Agent C |
| `Features/Profile/**`, `Features/Auth/**`, `Core/Auth/AuthService.swift` | Agent D |
| `Features/Documents/**`, `Resources/DocumentRenderer.html`, `Resources/vendor/*` | Agent E |

See [`CONTRACT.md`](CONTRACT.md) for the public APIs that feature code builds on.

## Known limitations (v1)

- **Reconciliation exceptions** (seed-demo, summary, exceptions, todos, audit logs, bulk actions) currently return **404** on this backend: the router fails to import because three model files (`feature/reconcile_engine/models/{transaction,match_result,exception_report}.py`) are missing from the working tree (see CONTRACT.md → Backend notes). The app shows "unavailable" for that segment. Statement upload (parse-statement / reconcile) is a separate router and works.
- When that router is available, runs live **in backend memory**: a restart wipes them. A stale `run_id` comes back as a zeroed summary (HTTP 200), which the app detects and clears.
- **The JSX document preview needs internet** for the Tailwind CDN; without it the page renders unstyled. Documents with no matching template fall back to a native summary.
- **Voice** is on-device `SFSpeechRecognizer` dictation. The `:8010` voice agent is only used for the connection test.
- **Template creation / upload** (`ui_action: template_upload`) is desktop-only; chat shows a note instead.
- **Approvals badge** counts CREATED + ISSUED quotations and refreshes on launch, foreground, and tab switches, not live.
- The app is iPhone-only and portrait, with an English UI. Development transport security (`NSAllowsArbitraryLoads`) must be replaced with HTTPS for any release build.
