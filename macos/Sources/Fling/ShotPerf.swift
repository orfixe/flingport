// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
#if DEBUG
import AppKit
import SwiftUI
import FlingKit

/// Port, development only, not in a release build: `FLING_SHOT_PERF=start,windows,live,idle,periodic Fling --shots <folder>`
/// prints what opening things costs: memory, processor time, and which windows and models stay after they are closed.
/// The windows are see-through and off the screen; nothing is asked of a TV, a browser or the network.
@MainActor
enum ShotPerf {
    static func run(state: AppState) {
        let parts = ProcessInfo.processInfo.environment["FLING_SHOT_PERF"]?.split(separator: ",") ?? []
        // never a run away: over 1 GB or 8 minutes it ends itself
        Thread.detachNewThread {
            for _ in 0..<480 { sleep(1); if megabytes > 1024 { print("perf STOPPED: memory"); exit(3) } }
            print("perf STOPPED: time"); exit(3)
        }
        print(String(format: "perf start: %.1f MB, %.0f ms CPU so far", megabytes, cpu * 1000))
        if parts.contains("start") { start(state) }
        if parts.contains("closed") { closed() }
        if parts.contains("windows") { windows(state) }
        if parts.contains("live") { live() }
        if parts.contains("idle") { idle(state) }
        if parts.contains("periodic") { periodic(state) }
        if parts.contains("timers") { timers() }
        if parts.contains("icon") { icon() }
        if parts.contains("web") { web() }
        if parts.contains("connecting") { connecting(state) }
        if parts.contains("still") { still(state) }
        exit(0)
    }

    // MARK: - measures

    /// What the system counts as this process's memory (Activity Monitor's column).
    nonisolated static var megabytes: Double {
        var info = task_vm_info_data_t()
        var n = mach_msg_type_number_t(MemoryLayout<task_vm_info_data_t>.size / MemoryLayout<integer_t>.size)
        let r = withUnsafeMutablePointer(to: &info) {
            $0.withMemoryRebound(to: integer_t.self, capacity: Int(n)) { task_info(mach_task_self_, task_flavor_t(TASK_VM_INFO), $0, &n) }
        }
        return r == KERN_SUCCESS ? Double(info.phys_footprint) / 1_048_576 : -1
    }

    /// Processor seconds of this process, all threads.
    static var cpu: Double { Double(clock_gettime_nsec_np(CLOCK_PROCESS_CPUTIME_ID)) / 1e9 }

    private static func cost(_ name: String, times: Int = 1, _ body: () -> Void) {
        let c = cpu, m = megabytes
        for _ in 0..<times { autoreleasepool(invoking: body) }
        print(String(format: "perf %@: %.3f ms CPU each (x%d), %+.1f MB", name, (cpu - c) * 1000 / Double(times), times, megabytes - m))
    }

    private static func settle(_ s: TimeInterval) { autoreleasepool { ShotLive.settle(s) } }

    /// `settle` that wakes nobody itself.
    private static func rest(_ s: TimeInterval) {
        let end = Date(timeIntervalSinceNow: s)
        while Date() < end { RunLoop.main.run(mode: .default, before: end) }
    }

    private static func hide(_ w: NSWindow) {
        w.alphaValue = 0
        w.ignoresMouseEvents = true
        w.isReleasedWhenClosed = false
        w.setFrameOrigin(NSPoint(x: -10000, y: -10000))
        w.orderBack(nil)
    }

    // MARK: - parts

    private static func start(_ state: AppState) {
        cost("first words (\(Lang.current))") { _ = tr("Volume") }
        cost("known word", times: 2000) { _ = tr("Volume") }
        cost("unknown word", times: 2000) { _ = tr("A title nobody translates") }
        cost("self check") { _ = SelfCheck.run() }
        cost("mini apps' packages (\(WidgetGlue.samples.count))") { for dir in WidgetGlue.samples { _ = try? WidgetPackage.read(folder: dir) } }
        cost("icon + look") { Look.shared.start() }
        cost("mini apps' catalog") { _ = WidgetGlue.bundled }
        cost("menu-bar icon, first") { _ = MenuBarLogo.image(.connected) }
        cost("first panel") {
            let host = NSHostingController(rootView: PanelScroll { PanelView(state: state, probesPermissions: false) }.look(glass: true))
            host.sizingOptions = [.preferredContentSize]
            let w = NSWindow(contentViewController: host)
            hide(w); host.view.layoutSubtreeIfNeeded(); w.displayIfNeeded(); w.orderOut(nil)
        }
        cost("language list") { _ = Lang.isPartial("de") }
    }

    /// What a window that is only ordered out goes on doing: the panel's is.
    private static func closed() {
        final class Count: ObservableObject { var task = 0, line = 0, gone = 0 }
        struct Probe: View {
            let n: Count
            var body: some View {
                TimelineView(.periodic(from: .now, by: 0.25)) { _ in let _ = { n.line += 1 }(); Text("x") }
                    .task { while !Task.isCancelled { n.task += 1; try? await Task.sleep(for: .milliseconds(250)) } }
                    .onDisappear { n.gone += 1 }
            }
        }
        let n = Count()
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 50, height: 50), styleMask: [.borderless], backing: .buffered, defer: false)
        w.contentViewController = NSHostingController(rootView: Probe(n: n))
        hide(w); settle(2)
        print("perf closed: open 2 s: task \(n.task), timeline \(n.line)")
        n.task = 0; n.line = 0
        w.orderOut(nil); settle(2)
        print("perf closed: ordered out 2 s: task \(n.task), timeline \(n.line), onDisappear \(n.gone)")
    }

    private final class Weak { weak var o: AnyObject?; init(_ o: AnyObject?) { self.o = o } }

    /// `make` 20 times: opened, laid out, closed; how many of its objects are still there.
    private static func again(_ name: String, times: Int = 20, _ make: () -> (NSWindow, [AnyObject])) {
        var kept: [Weak] = []
        var after1 = 0.0
        let c = cpu, m = megabytes
        for i in 0..<times {
            autoreleasepool {
                let (w, objects) = make()
                hide(w)
                kept.append(Weak(w)); kept.append(Weak(w.contentViewController)); kept += objects.map(Weak.init)
                settle(0.15)
                w.close()
            }
            settle(0.05)
            if i == 1 { after1 = megabytes }
        }
        settle(1.5)
        print(String(format: "perf open/close %@ x%d: %.0f ms CPU each, before %.1f, after 2 %.1f, at the end %.1f MB; alive %d of %d",
                     name, times, (cpu - c) * 1000 / Double(times), m, after1, megabytes, kept.filter { $0.o != nil }.count, kept.count))
    }

    private static func windows(_ state: AppState) {
        // the panel: one window, shown and ordered out, as FlingPanel does
        let host = NSHostingController(rootView: PanelScroll { PanelView(state: state, probesPermissions: false) }.look(glass: true))
        host.sizingOptions = [.preferredContentSize]
        let panel = NSWindow(contentViewController: host)
        var after1 = 0.0
        let c = cpu, m = megabytes
        for i in 0..<20 {
            autoreleasepool {
                hide(panel); state.panelIsOpen = true; settle(0.15)
                panel.orderOut(nil); state.panelIsOpen = false; settle(0.05)
            }
            if i == 1 { after1 = megabytes }
        }
        settle(1)
        print(String(format: "perf open/close panel x20: %.0f ms CPU each, before %.1f, after 2 %.1f, at the end %.1f MB",
                     (cpu - c) * 1000 / 20, m, after1, megabytes))
        for page in SettingsView.Page.allCases where page != .keys {      // TV keys reads this Mac's real ones
            again("settings-\(page.rawValue)") { (SettingsWindow.make(page: page), []) }
        }
        again("tv details") {
            let model = TVInfoModel.demos(tv: "Demo TV").first { $0.0 == "whole" }!.1
            let w = NSWindow(contentViewController: NSHostingController(rootView: TVInfoView(model: model, close: {}).look()))
            return (w, [model])
        }
        for tab in [ToolsTab.tools, .catalog] {
            again("tools-\(tab)") {
                let chosen = ToolsWindowController.TabSelection(), tools = ToolsModel(), catalog = CatalogModel(state: state)
                chosen.tab = tab
                let w = NSWindow(contentViewController: NSHostingController(rootView:
                    ToolsRootView(selection: chosen, tools: tools, catalog: catalog).look()))
                return (w, [chosen, tools, catalog])
            }
        }
    }

    /// A mini app's page switched on and off 20 times: its web view has to go each time.
    private static func web() {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("perf-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: root) }
        let center = WidgetCenter(library: WidgetLibrary(root: root))
        center.runtime = WidgetGlue.resources
        guard let dir = WidgetGlue.samples.first(where: { $0.lastPathComponent == "MMM-FlingPortClimate" }) ?? WidgetGlue.samples.first,
              let p = try? WidgetPackage.read(folder: dir), center.install(p, hosts: []) else { print("perf web: no mini app"); return }
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 312, height: 200), styleMask: [.borderless], backing: .buffered, defer: false)
        hide(w)
        center.setVisible(true)
        var views: [Weak] = [], ran = 0, after1 = 0.0
        let c = cpu, m = megabytes
        for i in 0..<20 {
            autoreleasepool {
                guard let one = center.widgets.first else { return }
                let r = center.runner(one)
                let end = Date(timeIntervalSinceNow: 10)
                if r.phase == .off { r.setVisible(false); r.setVisible(true) }
                while r.phase != .running, Date() < end { settle(0.05) }
                if r.phase == .running { ran += 1 }
                if let v = r.webView { w.contentView?.addSubview(v); views.append(Weak(v)) }
                views.append(Weak(r))
                settle(0.1)
                center.setEnabled(one.id, false)
            }
            autoreleasepool { if let one = center.widgets.first { center.setEnabled(one.id, true) } }
            if i == 1 { after1 = megabytes }
        }
        center.setVisible(false)
        if let one = center.widgets.first { center.setEnabled(one.id, false) }
        settle(2)
        print(String(format: "perf mini app on/off x20: ran %d, %.0f ms CPU each, before %.1f, after 2 %.1f, at the end %.1f MB; alive %d of %d",
                     ran, (cpu - c) * 1000 / 20, m, after1, megabytes, views.filter { $0.o != nil }.count, views.count))
    }

    private struct FakeADB: ProcessRunning {
        func run(_ executable: String, _ args: [String]) throws -> String { "List of devices attached\n192.0.2.20:5555\tdevice\n" }
    }

    /// LIVE with a script in scrcpy's place: started and stopped 20 times.
    private static func live() {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("perf-\(UUID().uuidString)")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        for name in ["scrcpy", "adb"] {
            let f = dir.appendingPathComponent(name)
            try? "#!/bin/sh\necho INFO: demo\nexec /bin/sleep 60\n".write(to: f, atomically: true, encoding: .utf8)
            try? FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: f.path)
            setenv("FLING_\(name.uppercased())", f.path, 1)
        }
        let screen = TVScreen(defaults: UserDefaults(suiteName: "perf-\(UUID().uuidString)")!, runner: FakeADB())
        var pids: [Int32] = [], errors = 0
        screen.onStarted = { pid, _ in pids.append(pid) }
        screen.onError = { _ in errors += 1 }
        func files() -> Int { (0..<Int32(1024)).filter { fcntl($0, F_GETFD) != -1 }.count }
        func round() {
            autoreleasepool {
                let n = pids.count
                screen.open(.screen, ip: "192.0.2.20")
                let end = Date(timeIntervalSinceNow: 10)
                while pids.count == n, errors == 0, Date() < end { settle(0.02) }
                settle(0.05)
                screen.stop()
                settle(0.3)
            }
        }
        round()
        let f = files(), c = cpu, m = megabytes
        for _ in 0..<20 { round() }
        settle(3.5)
        let left = pids.filter { kill($0, 0) == 0 }.count
        print(String(format: "perf live x20: %.0f ms CPU each, before %.1f, at the end %.1f MB; started %d, still running %d, errors %d, open files %d → %d",
                     (cpu - c) * 1000 / 20, m, megabytes, pids.count - 1, left, errors, f, files()))
    }

    /// The panel's views at rest: shown and closed, nothing playing and something playing.
    private static func idle(_ state: AppState) {
        let host = NSHostingController(rootView: PanelScroll { PanelView(state: state, probesPermissions: false) }.look(glass: true))
        let w = NSWindow(contentViewController: host)
        let seconds = Double(ProcessInfo.processInfo.environment["FLING_SHOT_PERF_SECONDS"] ?? "") ?? 60
        for playing in [false, true] {
            state.apply(tab: nil, status: CastStatus(title: playing ? "Big Buck Bunny" : nil, elapsed: playing ? 10 : nil,
                                                     duration: playing ? 9000 : nil, volume: 40, muted: false, state: playing ? .playing : .idle))
            for open in [true, false] {
                if open { hide(w) } else { w.orderOut(nil) }
                state.panelIsOpen = open
                settle(2)
                let c = cpu
                settle(seconds)
                print(String(format: "perf rest, panel %@, %@: %.0f ms CPU in %.0f s", open ? "open" : "closed", playing ? "playing" : "nothing plays",
                             (cpu - c) * 1000, seconds))
            }
        }
    }

    /// Times the processor was woken for this process.
    private static var wakes: UInt64 {
        var u = rusage_info_v4()
        _ = withUnsafeMutablePointer(to: &u) { p in p.withMemoryRebound(to: rusage_info_t?.self, capacity: 1) { proc_pid_rusage(getpid(), RUSAGE_INFO_V4, $0) } }
        return u.ri_interrupt_wkups + u.ri_pkg_idle_wkups
    }

    /// The app's repeating timers with nothing to do, a minute: one for each, as before 1.1.0, exact and with leave to be
    /// late; then the one clock (Beat) with the same jobs.
    private static func timers() {
        for late in [0, 0.5] as [TimeInterval] {
            var fired = 0
            let all = [2.0, 3, 2, 30].map { every in
                let t = Timer.scheduledTimer(withTimeInterval: every, repeats: true) { _ in MainActor.assumeIsolated { fired += 1 } }
                t.tolerance = late
                return t
            }
            let w = wakes, c = cpu
            rest(60)
            print(String(format: "perf timers, up to %.1f s late, a minute: fired %d, woken %d, %.1f ms CPU", late, fired, Int(wakes - w), (cpu - c) * 1000))
            all.forEach { $0.invalidate() }
        }
        let beat = Beat()
        var ran = 0
        beat.add("online", every: { Pace.online(panelOpen: false) }) { ran += 1 }
        beat.add("status", every: { Pace.status(panelOpen: false, casting: false, queue: false) }) { ran += 1 }
        beat.add("adb", every: { Pace.adb(works: true, panelOpen: false, live: false) }) { ran += 1 }
        let w = wakes, c = cpu
        rest(60)
        print(String(format: "perf timers, one clock, a minute: ran %d, woken %d, %.1f ms CPU", ran, Int(wakes - w), (cpu - c) * 1000))
    }

    private struct SleepyADB: ProcessRunning {
        func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
            sleep(60)
            return ProcessResult(exitCode: 1, stdout: "", stderr: "")
        }
    }

    /// "Connecting…" and its neighbours at the panel's widths: how high each is, before and after its button or mark joins.
    private static func connecting(_ state: AppState) {
        let folder = CommandLine.arguments[CommandLine.arguments.firstIndex(of: "--shots")! + 1]
        let how = "\(Lang.current) \(Motion.shared.on ? "moving" : "still")"
        let adb = ADBController(locate: { "/bin/echo" }, makeClient: { ADBClient(executable: $0, runner: SleepyADB()) })
        adb.use(ip: "192.0.2.20")
        Task { await adb.connect() }
        settle(0.3)
        for w in PanelGeometry.widths.values.sorted() {
            let all: [(String, AnyView)] = [
                ("connecting", AnyView(ConnectingLine(state: state, since: Date(timeIntervalSinceNow: 60)))),
                ("connecting, 5 s on", AnyView(ConnectingLine(state: state, since: Date(timeIntervalSinceNow: -6)))),
                ("stalled", AnyView(StatusLine(state: state, text: TVConnectionText.timeout, progress: true, fix: .retry))),
                ("offline", AnyView(OfflineLine(state: state, tv: state.devices[0]))),
                ("offline, checking", AnyView(OfflineLine(state: state, tv: state.devices[0], work: .check))),
                ("adb", AnyView(ADBSection(adb: adb, state: state))),
            ]
            for (name, v) in all {
                let h = NSHostingController(rootView: v.look().frame(width: w).fixedSize(horizontal: false, vertical: true))
                    .sizeThatFits(in: CGSize(width: w, height: 5000)).height
                print("connecting \(how) \(Int(w)) \(name): \(h) high")
            }
            ShotHarness.save(VStack(alignment: .leading, spacing: 6) { ForEach(all.indices, id: \.self) { all[$0].1; Divider() } }.frame(width: w),
                             "connecting-\(how.replacingOccurrences(of: " ", with: "-"))-\(Int(w))", folder)
        }
        // LIVE: off, connecting to a TV that doesn't answer, called off
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("perf-\(UUID().uuidString)")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        for name in ["scrcpy", "adb"] {
            let f = dir.appendingPathComponent(name)
            try? "#!/bin/sh\nexec /bin/sleep 6\n".write(to: f, atomically: true, encoding: .utf8)
            try? FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: f.path)
            setenv("FLING_\(name.uppercased())", f.path, 1)
        }
        for step in ["off", "connecting", "called-off"] {
            if step != "off" { Live.screen.toggle(.screen, ip: "192.0.2.20") }
            settle(0.2)
            let pills = HStack(spacing: 12) { LivePill(state: state); LivePill(state: state, mini: true) }
            print("connecting \(how): LIVE \(step): \(NSHostingController(rootView: pills).sizeThatFits(in: CGSize(width: 300, height: 100)))")
            ShotHarness.save(VStack(alignment: .leading, spacing: 0) { PanelHeader(state: state); pills.padding(8) }.frame(width: 316),
                             "live-\(step)-\(how.replacingOccurrences(of: " ", with: "-"))", folder)
        }
        // the button comes by itself at 5 s
        let h = NSHostingController(rootView: ConnectingLine(state: state, since: Date(timeIntervalSinceNow: -3)).look().frame(width: 280))
        let w = NSWindow(contentViewController: h)
        func picture() -> Data? {
            guard let rep = h.view.bitmapImageRepForCachingDisplay(in: h.view.bounds) else { return nil }
            h.view.cacheDisplay(in: h.view.bounds, to: rep)
            return rep.tiffRepresentation
        }
        hide(w); settle(0.5)
        let first = picture()
        settle(0.5)
        let before = picture() != first
        settle(2)
        print("connecting \(how): the button joined by 4 s \(before), by 6 s \(picture() != first)")
        w.orderOut(nil)
    }

    /// What is drawn again and again by a view that only waits: processor time of ten busy marks and a "Connecting…" in 10 s.
    private static func still(_ state: AppState) {
        func measure(_ name: String, _ view: some View) {
            let w = NSWindow(contentViewController: NSHostingController(rootView: view.frame(width: 280)))
            hide(w); rest(2)
            let c = cpu, k = wakes
            rest(10)
            print(String(format: "perf waiting, %@, %@: %.1f ms CPU, woken %d in 10 s", Motion.shared.on ? "moving" : "still", name, (cpu - c) * 1000, Int(wakes - k)))
            w.orderOut(nil)
        }
        measure("a word", Text(verbatim: "x"))
        measure("ten marks", VStack { ForEach(0..<10, id: \.self) { _ in BusyMark() } })
        measure("connecting", ConnectingLine(state: state, since: Date(timeIntervalSinceNow: -60)))
    }

    /// The app's icon as About shows it: at the start, another one chosen, the original again.
    private static func icon() {
        let folder = CommandLine.arguments[CommandLine.arguments.firstIndex(of: "--shots")! + 1]
        for (name, icon) in [("start", LookIcon.fling), ("sunset", .sunset), ("back", .fling)] {
            let m = megabytes, c = cpu
            Look.shared.preview(LookChoice(icon: icon))
            settle(1)
            print(String(format: "perf icon %@: %.0f ms CPU, %+.1f MB", name, (cpu - c) * 1000, megabytes - m))
            ShotHarness.save(Image(nsImage: NSApp.applicationIconImage).resizable().interpolation(.high).frame(width: 144, height: 144), "icon-" + name, folder)
        }
        let m = megabytes
        for icon in LookIcon.allCases { autoreleasepool { Look.shared.preview(LookChoice(icon: icon)); settle(0.5) } }
        settle(1)
        print(String(format: "perf icon, all %d tried: %+.1f MB", LookIcon.allCases.count, megabytes - m))
    }

    /// An hour of the app's own timers, one after another without the waits.
    private static func periodic(_ state: AppState) {
        let dog = GuardWatchdog()
        cost("watchdog, an hour", times: 720) { dog.tick() }
        let adb = ADBController(locate: { nil })
        cost("ADB tick, an hour", times: 1800) { adb.tick() }
        cost("Mac's own tunnel address, an hour", times: 120) { _ = TVReachability.tunnelIPv4() }
        let apps = WorkspaceAppsReader()
        cost("which browsers run, once", times: 100) { _ = Browser.allCases.filter { apps.isRunning(bundleID: $0.bundleIdentifier) } }
        cost("the same, the whole list each time", times: 100) {
            _ = Browser.allCases.filter { b in NSWorkspace.shared.runningApplications.contains { $0.bundleIdentifier == b.bundleIdentifier } }
        }
        cost("menu-bar look, an hour", times: 1800) { _ = MenuBarLogo.look(state, link: .up) }
    }
}
#endif
