import AppKit
import FlingKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var controller: StatusItemController?
    private var shortcuts: GlobalShortcuts?

    func applicationDidFinishLaunching(_ notification: Notification) {
        // Port (macOS guard): self check, launch checks, watchdog — before anything runs
        GuardBootstrap.start()
        Look.shared.start()                 // port: Settings → Appearance (LookUI.swift)
        KeysGlue.start()                    // port: the key vault, before a TV or adb is asked (KeysSettings.swift)
        // Start watching app switches before the panel first takes the keyboard.
        _ = FrontmostAppTracker.shared
        let catt = CattClient.resolveExecutable().map {
            CattClient(executable: $0, runner: SystemProcessRunner())
        }
        // With voice negotiated, KEYCODE_SEARCH puts the TV into mic-listening
        // mode; typed search still works through IME text.
        let state = AppState(catt: catt, browsers: BrowserReader(),
                             atv: AndroidTVRemote(enableVoice: true),
                             prober: TabProber())
        controller = StatusItemController(state: state)
        shortcuts = GlobalShortcuts(state: state)
        HotkeyCenter.shared.apply()          // port: Settings → Shortcuts (HotkeyCenter.swift)
        MediaKeyTap.shared.start()           // port: the Mac's media keys on the TV, when switched on (MediaKeyTap.swift)
        // Port: extension bridge, ⌃⌥⌘C, file queue, notifications, Settings (PortServices.swift)
        PortServices.shared.start(state: state)
        ADBGlue.install(state: state)       // port: ADB (ADBView.swift)
        SceneGlue.install(state: state)     // port: scene steps (RemoteMore.swift)
        WidgetGlue.install(state: state)    // port: widgets (WidgetsUI.swift)
        GatewayController.shared.start(state: state)   // port: this Mac as a gateway to the TV (GatewayUI.swift)
    }

    /// Port: an APK opened with FlingPort from Finder ("Open With") is installed on the TV.
    func application(_ application: NSApplication, open urls: [URL]) {
        let apks = urls.filter { $0.pathExtension.lowercased() == "apk" }
        if !apks.isEmpty { ADBGlue.install(apks) }
    }

    /// Port: stops FlingPort's own adb server only (Android Studio's is left alone).
    func applicationWillTerminate(_ notification: Notification) {
        ADBGlue.shutdown()
    }
}
