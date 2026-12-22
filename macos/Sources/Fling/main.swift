import AppKit
import FlingKit

// Port (macOS guard): --verify-release / --guard-check / --guard-selfcheck, no UI
if let code = GuardCLI.handle(CommandLine.arguments) { exit(code) }

// Port: the windows macOS draws itself speak the chosen language (L10n.swift), before AppKit starts
Lang.alignSystemWindows()

if let i = CommandLine.arguments.firstIndex(of: "--shots"), i + 1 < CommandLine.arguments.count {
    // Port: the README's Mac pictures, off screen, on demo data (ShotHarness.swift)
    MainActor.assumeIsolated { ShotHarness.run(into: CommandLine.arguments[i + 1]) }
} else if CommandLine.arguments.contains("--preview-panel") {
    // Top-level code always runs on the main thread; the compiler cannot
    // prove it, so state it rather than hopping actors.
    MainActor.assumeIsolated { PreviewHarness.run() }
} else {
    let app = NSApplication.shared
    let delegate = AppDelegate()
    app.delegate = delegate
    // Port, development only: FLING_DOCK=1 gives the app a Dock icon, so that tools which click
    // through an app's windows and list only ordinary apps can see it. A menu-bar app otherwise.
    app.setActivationPolicy(ProcessInfo.processInfo.environment["FLING_DOCK"] != nil ? .regular : .accessory)
    app.run()
}
