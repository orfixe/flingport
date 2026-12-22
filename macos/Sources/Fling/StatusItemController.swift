import AppKit
import IOKit.ps
import Network
import SwiftUI
import Combine
import FlingKit

@MainActor
final class StatusItemController: NSObject {

    private let statusItem: NSStatusItem
    private let popover = FlingPanel()   // port: its own window, fits the screen (FlingPanel.swift)
    private let state: AppState
    private var touchBar: PanelTouchBar?
    private var cancellables = Set<AnyCancellable>()
    private var pollTimer: Timer?
    private var scrollRemote: ScrollRemote?
    private var keyRemote: KeyRemote?
    /// Port: the chosen TV's link for the icon and the notifications (TVLinkWatch).
    private var linkWatch = TVLinkWatch()
    private var seenChecks = 0
    private var shownLook: MenuBarLogo.Look?
    private var ticks = 0
    /// Port: the "signal" animation of the logo (as the PC tray): on while the TV is looked
    /// for and while casting, two runs on every change; ends only after a whole run.
    private var animTimer: Timer?
    private var frame = 0
    private var runsLeft = 0
    /// Port: the Mac's own network, for `AppState.macNetwork`.
    private let network = NWPathMonitor()

    init(state: AppState) {
        self.state = state
        self.statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        super.init()

        // No fixed contentSize: panel height varies by state, and pinning it
        // clips the taller states.
        // Port: up to the screen's height, then it scrolls (PanelScroll.swift)
        let host = NSHostingController(rootView: PanelScroll { PanelView(state: state) }.look(glass: true))
        host.sizingOptions = [.preferredContentSize]
        popover.contentViewController = host
        // Port: the second window beside it (tabs, what plays, widgets; FlingPanel.swift)
        popover.sideContent = NSHostingView(rootView: PanelView(state: state, side: true).look(glass: true))

        if let button = statusItem.button {
            button.image = MenuBarLogo.image(.unchecked)   // port: the PC logo (MenuBarLogo.swift)
            button.imagePosition = .imageOnly      // port: no clock beside it
            button.target = self
            button.action = #selector(handleClick(_:))
            button.sendAction(on: [.leftMouseUp, .rightMouseUp])
        }

        state.objectWillChange
            .receive(on: RunLoop.main)
            .sink { [weak self] in self?.updateLink() }
            .store(in: &cancellables)

        // Port: Settings → Animations and the system's "Reduce motion", also while the panel is open
        Motion.shared.objectWillChange
            .receive(on: RunLoop.main)
            .sink { [weak self] in self?.popover.animates = Motion.shared.on; self?.animate() }
            .store(in: &cancellables)
        popover.animates = Motion.shared.on
        // Port: Settings → Appearance changed the icon (LookUI.swift)
        NotificationCenter.default.publisher(for: Look.changed).receive(on: RunLoop.main)
            .sink { [weak self] _ in self?.animate() }
            .store(in: &cancellables)

        startPolling()
        watchMac()
        scrollRemote = ScrollRemote(state: state) { [weak popover] event in
            guard let popover, popover.isShown, !WidgetWebView.takesScroll(event),          // port: widgets
                  !PanelRoom.shared.takesScroll(event) else { return false }           // port: a panel that scrolls
            return event.window === popover.contentViewController?.view.window
        }
        // Port: the Mac keyboard drives the TV while the panel is open (KeyRemote.swift)
        keyRemote = KeyRemote(state: state, popover: popover) { [weak popover] event in
            guard let popover, popover.isShown else { return false }
            return event.window === popover.contentViewController?.view.window
        }

        // Port: the extension bridge / notifications ask about and open the panel
        PortServices.shared.isPanelShown = { [weak popover] in popover?.isShown ?? false }
        PortServices.shared.holdPanel = { [weak popover] on in popover?.hold(on) }
        PortServices.shared.openPanel = { [weak self] in
            guard let self, !self.popover.isShown, let button = self.statusItem.button else { return }
            self.togglePopover(button)
        }
        // Port: MacBooks with a Touch Bar get the remote's keys there while the panel is open
        touchBar = PanelTouchBar(state: state) { [weak popover] bar in popover?.setTouchBar(bar) }
        PortServices.shared.togglePanel = { [weak self] in
            guard let self, let button = self.statusItem.button else { return }
            self.togglePopover(button)
        }
        // Port: Samsung TVs (Smart View) join the TV list and the remote (FlingKit/Samsung/)
        state.enableSamsung()
        // Port: LG webOS, Roku, Philips and Panasonic TVs over their own network remotes (FlingKit/NetTV/)
        state.enableNetTV()

        // Not awaited: `refresh()` is subprocess I/O, and blocking init on it
        // stops the run loop from ever drawing the status item.
        Task { await state.refresh() }
        state.autoFind()                            // port: the search for TVs runs by itself
    }

    /// Port: checks around the Mac's sleep, or without its network, say nothing about the TV
    /// (AppState+Link): "TV is not responding" came after every sleep.
    private func watchMac() {
        let nc = NSWorkspace.shared.notificationCenter
        nc.publisher(for: NSWorkspace.willSleepNotification)
            .sink { [weak self] _ in MainActor.assumeIsolated { self?.state.macSleeps() } }
            .store(in: &cancellables)
        nc.publisher(for: NSWorkspace.didWakeNotification)
            .sink { [weak self] _ in MainActor.assumeIsolated { self?.state.macWakes() } }
            .store(in: &cancellables)
        network.pathUpdateHandler = { [weak self] path in
            let up = path.status == .satisfied
            Task { @MainActor in self?.state.macNetwork(up: up) }
        }
        network.start(queue: DispatchQueue(label: "fling.network.path"))
    }

    /// Polls only while the popover is open or something plays on the TV; an idle
    /// menu bar must not hit the device every two seconds.
    private func startPolling() {
        pollTimer = Timer.scheduledTimer(withTimeInterval: 2.0, repeats: true) { [weak self] _ in
            Task { @MainActor in
                guard let self else { return }
                self.ticks &+= 1
                // Port: with the panel closed the TV is still checked every 26 s (as on the PC),
                // for the icon and the notifications
                if !self.popover.isShown, self.ticks % 13 == 0 { await self.state.checkOnline() }
                guard self.popover.isShown || self.state.panel == .casting else { return }
                // Port: no clock in the menu bar, so with the panel closed every 10 s is enough; a
                // queue needs the end of its video at once
                guard self.popover.isShown || PortServices.shared.queue.isActive || self.ticks % 5 == 0 else { return }
                // Closed-popover ticks are for the widgets and notifications; a full
                // refresh would spawn browser reads nothing displays.
                if self.popover.isShown {
                    self.state.autoFind()
                    await self.state.refresh()
                } else {
                    await self.state.refreshStatus()
                }
            }
        }
    }

    /// Port: one step of TVLinkWatch per finished check; the icon and its tooltip follow.
    private func updateLink() {
        if state.onlineChecks != seenChecks {
            seenChecks = state.onlineChecks
            let tv = state.selectedDevice
            let event = linkWatch.observe(host: tv?.ip, online: tv.flatMap { state.lastCheck[$0.ip] })
            if let event, let tv, PortSettings.shared.notifyTVLink {
                Notifier.shared.post(trf(event == .reachable ? "TV “{name}” is reachable" : "TV “{name}” is not responding",
                                         ["name": tv.name]))
            }
        }
        let look = MenuBarLogo.look(state, link: linkWatch.link)
        if look != shownLook {
            let first = shownLook == nil
            shownLook = look
            if look == .unchecked { uncheckedSince = Date() }
            if !first { runsLeft = 2 }
            animate()
        }
        let name = state.selectedDevice?.name
        statusItem.button?.toolTip = name.map {
            trf("FlingPort — {name}", ["name": linkWatch.link == .down ? trf("{name} · not reachable", ["name": $0]) : $0])
        } ?? "FlingPort"
    }

    /// Not with Settings → Animations off / "Reduce motion", nor on battery.
    private var mayAnimate: Bool {
        guard Motion.shared.on else { return false }
        // the power source asked once a minute, not on every run
        if Date().timeIntervalSince(powerAskedAt) > 60 {
            powerAskedAt = Date()
            let source = IOPSGetProvidingPowerSourceType(IOPSCopyPowerSourcesInfo()?.takeRetainedValue())?.takeUnretainedValue() as String?
            onBattery = source == kIOPSBatteryPowerValue
        }
        return !onBattery
    }
    private var powerAskedAt = Date.distantPast
    private var onBattery = false
    /// "Not checked yet" animates at most this long: a TV that is never checked (not found on
    /// the network) doesn't keep the icon moving.
    private var uncheckedSince = Date()

    private var keepsAnimating: Bool {
        shownLook == .unchecked && Date().timeIntervalSince(uncheckedSince) < 30
    }

    private func animate() {
        guard let look = shownLook else { return }
        guard mayAnimate, keepsAnimating || runsLeft > 0 else {
            animTimer?.invalidate(); animTimer = nil; frame = 0; runsLeft = 0
            statusItem.button?.image = MenuBarLogo.image(look)
            return
        }
        guard animTimer == nil else { return }       // running: picks up the new look on its next frame
        frame = 0
        statusItem.button?.image = MenuBarLogo.image(look, frame: 0)
        animTimer = Timer.scheduledTimer(withTimeInterval: 0.24, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.nextFrame() }
        }
    }

    private func nextFrame() {
        guard let look = shownLook else { return }
        frame += 1
        if frame == MenuBarLogo.frames {             // a whole run is over
            frame = 0
            if runsLeft > 0 { runsLeft -= 1 }
            if !mayAnimate || (!keepsAnimating && runsLeft == 0) {
                animTimer?.invalidate(); animTimer = nil
                statusItem.button?.image = MenuBarLogo.image(look)
                return
            }
        }
        statusItem.button?.image = MenuBarLogo.image(look, frame: frame)
    }

    @objc private func handleClick(_ sender: NSStatusBarButton) {
        let isRightClick = NSApp.currentEvent?.type == .rightMouseUp
        isRightClick ? showMenu(from: sender) : togglePopover(sender)
    }

    private func togglePopover(_ sender: NSStatusBarButton) {
        if popover.isShown {
            scrollRemote?.resetGesture()
            popover.performClose(nil)
        } else if !popover.closedByThisClick {        // port: else this click has just closed it
            PanelRoom.shared.fit(sender.window?.screen)   // port
            popover.show(relativeTo: sender.bounds, of: sender, preferredEdge: .minY)
            popover.contentViewController?.view.window?.makeKey()
            Task { await state.refresh() }
        }
    }

    /// Uses `popUp` rather than `statusItem.menu`, which would permanently
    /// hijack left-click and stop the popover from ever opening.
    /// Port: the menu's top is put under the menu bar, not under the icon. On a Mac with a notch
    /// the bar (33 points) is higher than the icon's button (22), so "4 points under the button"
    /// was still inside the bar, and macOS opened the menu scrolled, its first line ("Cast this
    /// tab") hidden behind an arrow.
    private func showMenu(from button: NSStatusBarButton) {
        if popover.isShown { popover.performClose(nil) }
        let menu = ContextMenuBuilder(state: state).build()
        guard let window = button.window else { return }
        let icon = window.convertToScreen(button.convert(button.bounds, to: nil))
        let top = min(icon.minY, window.screen?.visibleFrame.maxY ?? icon.minY) - 6
        menu.popUp(positioning: nil, at: NSPoint(x: icon.minX, y: top), in: nil)
    }
}
