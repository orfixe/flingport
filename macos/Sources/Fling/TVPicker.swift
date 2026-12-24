// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import AppKit
import Combine
import ImageIO
import SwiftUI
import FlingKit

/// Port: the small window over the TV's name at the panel's foot: the TVs, the search for them, adding
/// one by its address or from Tailscale. The panel stays open and visible behind it. Esc, a choice
/// or a click elsewhere closes it, and its search with it.
@MainActor
final class TVPickerWindow: NSPanel, NSWindowDelegate, PanelChildWindow {
    private static var open: TVPickerWindow?
    /// The click that closed it was on its own button: that click doesn't open it again.
    /// The press on the button that closed the list (its number): that same click must not open it again.
    private static var closedByPress: Int?
    static let width: CGFloat = 290

    private let state: AppState
    private weak var anchor: NSView?
    private var sizeWatch: NSKeyValueObservation?
    private var watchers: [NSObjectProtocol] = []

    static func toggle(state: AppState, from anchor: NSView?, adding: Bool = false) {
        if let open { open.dismiss(); return }
        // only that very click: a pause in time swallowed the next one too when the mouse was let go elsewhere
        let press = closedByPress
        closedByPress = nil
        if let press, NSApp.currentEvent?.eventNumber == press { return }
        // from the second window too: the panel is the one that takes the keys back
        guard let anchor, let parent = anchor.window?.parent ?? anchor.window else { ATVLog.shared.log("panel", "TV list: no button to open over"); return }
        ATVLog.shared.log("panel", "TV list: opened")
        let w = TVPickerWindow(state: state, anchor: anchor, adding: adding)
        open = w
        w.place()
        parent.addChildWindow(w, ordered: .above)
        w.makeKeyAndOrderFront(nil)
        state.startFinding()
    }

    private init(state: AppState, anchor: NSView, adding: Bool) {
        self.state = state
        self.anchor = anchor
        super.init(contentRect: NSRect(x: 0, y: 0, width: Self.width, height: 160),
                   styleMask: [.borderless, .fullSizeContentView], backing: .buffered, defer: true)
        isReleasedWhenClosed = false
        level = anchor.window?.level ?? .statusBar
        isOpaque = false
        backgroundColor = .clear
        hasShadow = true
        hidesOnDeactivate = false
        collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary, .transient]
        delegate = self
        let glass = FlingPanel.glass()
        contentView = glass
        let host = NSHostingController(rootView: TVPicker(state: state, adding: adding) { [weak self] in self?.dismiss() }.look())
        host.sizingOptions = [.preferredContentSize]
        host.view.frame = glass.bounds
        host.view.autoresizingMask = [.width, .height]
        glass.addSubview(host.view)
        self.host = host
        sizeWatch = host.observe(\.preferredContentSize, options: [.new]) { [weak self] _, _ in
            MainActor.assumeIsolated { self?.place() }
        }
        // the panel went (Esc, another app): so does this
        for name in [NSPopover.didCloseNotification, NSWindow.didMoveNotification, NSWindow.didResizeNotification] {
            watchers.append(NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main) { [weak self] n in
                MainActor.assumeIsolated {
                    guard let self else { return }
                    if name == NSPopover.didCloseNotification { if n.object is FlingPanel { self.dismiss() } }
                    else if n.object as? NSWindow === self.anchor?.window { self.place() }
                }
            })
        }
    }
    private var host: NSViewController?

    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }

    /// Above its button, right edges together, inside the screen; it grows upwards.
    private func place() {
        guard let anchor, let parent = anchor.window else { return }
        let button = parent.convertToScreen(anchor.convert(anchor.bounds, to: nil))
        let area = (parent.screen ?? NSScreen.main)?.visibleFrame ?? parent.frame
        let want = host?.preferredContentSize.height ?? 0
        let bottom = button.maxY + 6
        let height = min(max(want, 60), area.maxY - bottom - 4)
        let x = min(max(button.maxX - Self.width + 4, area.minX + 8), area.maxX - Self.width - 8)
        let frame = NSRect(x: x, y: bottom, width: Self.width, height: height)
        if frame != self.frame { setFrame(frame, display: isVisible) }
    }

    func dismiss() {
        guard Self.open === self else { return }
        ATVLog.shared.log("panel", "TV list: closed")
        Self.open = nil
        state.cancelFinding()
        watchers.forEach(NotificationCenter.default.removeObserver)
        watchers = []
        sizeWatch = nil
        let parent = self.parent
        let hadKeys = isKeyWindow
        parent?.removeChildWindow(self)
        orderOut(nil)
        // the animation's pictures go too; after this click, which came from inside
        DispatchQueue.main.async { self.contentView = nil; self.host = nil }
        if hadKeys, parent?.isVisible == true { parent?.makeKey() }
    }

    func windowDidResignKey(_ notification: Notification) {
        if let e = NSApp.currentEvent, e.type == .leftMouseDown, let anchor, e.window === anchor.window,
           anchor.convert(anchor.bounds, to: nil).insetBy(dx: -3, dy: -3).contains(e.locationInWindow) {
            Self.closedByPress = e.eventNumber
        }
        DispatchQueue.main.async { [weak self] in
            guard let self, Self.open === self, !self.isKeyWindow else { return }
            let panel = self.parent
            self.dismiss()
            // another FlingPort window took the keys (Settings): the panel goes too, as without this one
            if let key = NSApp.keyWindow, key !== panel { (panel?.delegate as? FlingPanel)?.performClose(nil) }
        }
    }

    override func sendEvent(_ event: NSEvent) {
        if event.type == .keyDown, event.keyCode == 53 { dismiss(); return }      // Esc, in the field too
        super.sendEvent(event)
    }

    /// FlingPort has no Edit menu: ⌘V and the like by hand.
    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        if event.modifierFlags.intersection(.deviceIndependentFlagsMask) == .command {
            let action: Selector? = switch event.keyCode {            // by position: a Russian layout too
            case 9: #selector(NSText.paste(_:))
            case 8: #selector(NSText.copy(_:))
            case 7: #selector(NSText.cut(_:))
            case 0: #selector(NSText.selectAll(_:))
            default: nil
            }
            if let action, NSApp.sendAction(action, to: nil, from: self) { return true }
        }
        return super.performKeyEquivalent(with: event)
    }
}

/// The view the picker's window stands on.
struct AnchorView: NSViewRepresentable {
    final class Box { weak var view: NSView? }
    let box: Box
    func makeNSView(context: Context) -> NSView { let v = NSView(); box.view = v; return v }
    func updateNSView(_ v: NSView, context: Context) { box.view = v }
}

struct TVPicker: View {
    @ObservedObject var state: AppState
    @ObservedObject private var pairOffers = PairOfferStore.shared
    @StateObject private var tailnet = TailnetModel()
    @State var adding = false
    @State var address = ""
    @State private var checking = false
    @State var problem: String?
    @State private var hover: String?
    @FocusState private var fieldFocused: Bool
    var close: () -> Void = {}

    private var searching: Bool { state.tvSearch == .searching }
    private var nothing: Bool { state.devices.isEmpty && state.tvSearch == .empty }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            header
            if adding { addBlock }
            if !state.devices.isEmpty { list }
            if !(adding && problem != nil) { status(problem ?? searchLine) }
            if nothing, !adding { TVHowTo().padding(.top, 6) }
            if pairOffers.hidden(for: state) {           // pairing after "Not needed" hid its offer
                Button(tr("Pair…")) { close(); pairOffers.pair(state) }
                    .buttonStyle(.plain).font(.system(size: 11)).foregroundStyle(Color.accentColor)
                    .padding(.horizontal, 12).padding(.top, 6)
            }
        }
        .padding(.bottom, 8)
        .frame(width: TVPickerWindow.width)
        .fixedSize(horizontal: false, vertical: true)
    }

    private var header: some View {
        HStack(spacing: 8) {
            Text(tr("Devices")).font(.system(size: 12.5, weight: .semibold))
            if searching {
                BusyMark().scaleEffect(0.8).frame(width: 16, height: 16)
            } else {
                icon("arrow.clockwise", tr("Search again")) { problem = nil; state.startFinding() }
            }
            Spacer()
            icon(adding ? "minus" : "plus", tr("Add a device")) {
                adding.toggle()
                problem = nil
                if adding {
                    DispatchQueue.main.async { fieldFocused = true }
                    Task { await tailnet.refresh() }
                }
            }
        }
        .padding(.leading, 12).padding(.trailing, 8).padding(.top, 8).padding(.bottom, 5)
    }

    private func icon(_ symbol: String, _ tip: String, _ action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol).font(.system(size: 11.5, weight: .semibold))
                .foregroundStyle(hover == symbol ? Color.primary : Color.secondary)
                .frame(width: 22, height: 20)
                .background(Color.primary.opacity(hover == symbol ? 0.1 : 0), in: RoundedRectangle(cornerRadius: 5))
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 ? symbol : (hover == symbol ? nil : hover) }
        .help(tip)
        .accessibilityLabel(tip)
    }

    // MARK: the TVs

    @ViewBuilder private var list: some View {
        let rows = VStack(spacing: 1) { ForEach(state.devices) { row($0) } }.padding(.horizontal, 6)
        if state.devices.count > 7 {
            ScrollView { rows }.frame(height: 7.5 * 41)
        } else {
            rows
        }
    }

    private func row(_ d: DeviceInfo) -> some View {
        let on = state.selectedDevice?.ip == d.ip
        let online = state.tvOnline[d.ip]
        return Button {
            close()
            Task { await state.select(device: d) }
        } label: {
            HStack(spacing: 9) {
                Circle().fill(online == true ? Color.green : online == false ? Color.red : Color.secondary.opacity(0.6))
                    .frame(width: 7, height: 7)
                VStack(alignment: .leading, spacing: 1) {
                    Text(verbatim: d.name).font(.system(size: 12.5, weight: on ? .semibold : .regular)).lineLimit(1)
                    Text(detail(d, online)).font(.system(size: 10.5)).foregroundStyle(.secondary).lineLimit(1).minimumScaleFactor(0.8)
                }
                Spacer(minLength: 4)
                if on { Image(systemName: "checkmark").font(.system(size: 11, weight: .bold)).foregroundStyle(Color.accentColor) }
            }
            .padding(.horizontal, 8)
            .frame(height: 40)
            .background(on ? Color.accentColor.opacity(0.14) : Color.primary.opacity(hover == d.ip ? 0.07 : 0),
                        in: RoundedRectangle(cornerRadius: 7))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 ? d.ip : (hover == d.ip ? nil : hover) }
        .help(d.name + "\n" + detail(d, online) + "\n" + d.ip)
        .contextMenu { Button(tr("Forget this device")) { Task { await state.forgetTV(ip: d.ip) } } }
        .accessibilityAddTraits(on ? .isSelected : [])
        .accessibilityAction(named: tr("Forget this device")) { Task { await state.forgetTV(ip: d.ip) } }
    }

    private func detail(_ d: DeviceInfo, _ online: Bool?) -> String {
        let kind = tr(state.kind(of: d).label) + (d.isTailnet ? " · Tailscale" : "") + (state.hasNamesake(d) ? " · " + d.ip : "")
        return online == false ? tr("Offline") + " · " + kind : kind
    }

    // MARK: adding

    private var addBlock: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(tr("The TV's IP address (Settings → Network on the TV):"))
                .font(.system(size: 10.5)).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 6) {
                TextField("192.0.2.10", text: $address)
                    .textFieldStyle(.roundedBorder)
                    .font(.system(size: 11.5, design: .monospaced))
                    .focused($fieldFocused)
                    .disabled(checking)
                    .onSubmit(add)
                if checking {
                    BusyMark()
                } else {
                    Button(tr("Add"), action: add).controlSize(.small)
                        .disabled(address.trimmingCharacters(in: .whitespaces).isEmpty)
                }
            }
            if problem != nil { status(problem).padding(.horizontal, -12).padding(.top, -4) }
            ForEach(tailnetTVs) { p in
                Button { Task { await addPeer(p) } } label: {
                    HStack(spacing: 6) {
                        Image(systemName: "plus.circle").foregroundStyle(Color.accentColor)
                        Text(verbatim: p.host).lineLimit(1).help(p.host)
                        Text(verbatim: "Tailscale").foregroundStyle(.secondary)
                        Spacer(minLength: 0)
                        if tailnet.adding != nil { BusyMark().scaleEffect(0.7) }
                    }
                    .font(.system(size: 11.5))
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .disabled(tailnet.adding != nil)
            }
            Button(tr("TVs on Tailscale…")) { RemoteAccessWindow.show(state: state) }
                .buttonStyle(.plain).font(.system(size: 11)).foregroundStyle(Color.accentColor)
        }
        .padding(.horizontal, 12).padding(.bottom, 8)
    }

    private var tailnetTVs: [TailnetPeer] {
        let known = Set(state.devices.map(\.ip))
        return Array((tailnet.state?.status?.peers ?? []).filter { $0.looksLikeTV && !known.contains($0.ip) }.prefix(4))
    }

    private func addPeer(_ p: TailnetPeer) async {
        problem = nil
        await tailnet.add(p.ip, name: p.host, into: state)
        if let m = tailnet.message { problem = m } else { close() }
    }

    private func add() {
        let ip = address
        guard !checking, !ip.trimmingCharacters(in: .whitespaces).isEmpty else { return }
        checking = true
        problem = nil
        Task {
            let why = await state.addTV(ip: ip)
            checking = false
            if let why {
                problem = why
                DispatchQueue.main.async { fieldFocused = true }
            } else { close() }
        }
    }

    // MARK: the one status line

    @ViewBuilder private func status(_ line: String?) -> some View {
        if let line {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(tr(line)).font(.system(size: 11))
                    .foregroundStyle(problem != nil || blocked ? Color.orange : Color.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                if line == TVFindText.noPermission {
                    Spacer(minLength: 0)
                    Button(tr("Open")) { Self.openLocalNetwork() }.controlSize(.small)
                }
            }
            .padding(.horizontal, 12).padding(.top, 5)
        }
    }

    private var blocked: Bool { [.noNetwork, .noPermission, .vpnBlocks].contains(state.tvSearch) }

    private var searchLine: String? {
        // with TVs on the list the mark in the header is enough: a line would move the rows
        if !state.devices.isEmpty, searching { return nil }
        if !state.devices.isEmpty, state.tvSearch == .empty { return TVFindText.nobodyAnswered }
        return TVFindText.line(state.tvSearch)
    }

    static func openLocalNetwork() {
        if let u = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_LocalNetwork") { NSWorkspace.shared.open(u) }
    }
}

// MARK: - nothing found

/// No TVs: what to check, with the TV's menus on the way to debugging (the Android app's picture).
struct TVHowTo: View {
    /// The TV's menus in Russian, for everyone else in English.
    static var picture: URL? {
        Bundle.main.url(forResource: Lang.current == "ru" ? "tv_adb_howto" : "tv_adb_howto_en", withExtension: "webp")
    }
    @ObservedObject private var motion = Motion.shared

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            if let picture = Self.picture {
                WebPView(url: picture, plays: motion.on)
                    .aspectRatio(16 / 9, contentMode: .fit)
                    .clipShape(RoundedRectangle(cornerRadius: 8))
                    .accessibilityHidden(true)
            }
            step(1, "The TV is on and on the same network as this Mac.")
            step(2, "Android TV: Settings → About → press “Build” 7 times, then Developer options → Network debugging.")
            step(3, "Still not here? Press + and type its address.")
        }
        .padding(.horizontal, 12).padding(.top, 2)
    }

    private func step(_ n: Int, _ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 7) {
            Text(verbatim: "\(n)").font(.system(size: 10.5, weight: .bold)).foregroundStyle(Color.accentColor)
            Text(tr(text)).font(.system(size: 11.5)).fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// An animated WebP, one picture in memory at a time; still: the first one.
struct WebPView: NSViewRepresentable {
    let url: URL
    let plays: Bool

    func makeNSView(context: Context) -> Player { Player(url) }
    func updateNSView(_ v: Player, context: Context) { v.plays = plays }
    static func dismantleNSView(_ v: Player, coordinator: ()) { v.stop() }

    final class Player: NSView {
        private let source: CGImageSource?
        private var index = 0
        private var timer: Timer?
        var plays = false { didSet { if plays != oldValue { restart() } } }

        init(_ url: URL) {
            source = CGImageSourceCreateWithURL(url as CFURL, [kCGImageSourceShouldCache: false] as CFDictionary)
            super.init(frame: .zero)
            wantsLayer = true
            layer?.contentsGravity = .resizeAspect
            show()
        }
        required init?(coder: NSCoder) { nil }

        override func viewDidMoveToWindow() { restart() }
        func stop() { timer?.invalidate(); timer = nil }

        private func restart() {
            stop()
            index = 0
            show()
            if plays, window != nil { next() }
        }

        private func show() {
            guard let source, let image = CGImageSourceCreateImageAtIndex(source, index, nil) else { return }
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            layer?.contents = image
            CATransaction.commit()
        }

        private func next() {
            guard let source, CGImageSourceGetCount(source) > 1 else { return }
            let all = CGImageSourceCopyPropertiesAtIndex(source, index, nil) as? [CFString: Any]
            let webp = all?[kCGImagePropertyWebPDictionary] as? [CFString: Any]
            let wait = webp?[kCGImagePropertyWebPUnclampedDelayTime] as? Double ?? 0.5
            timer = Timer.scheduledTimer(withTimeInterval: max(wait, 0.05), repeats: false) { [weak self] _ in
                MainActor.assumeIsolated {
                    guard let self, let source = self.source else { return }
                    self.index = (self.index + 1) % CGImageSourceGetCount(source)
                    self.show()
                    self.next()
                }
            }
        }
    }
}

enum PickerRU {
    static let exact: [String: String] = [
        "Devices": "Устройства",
        "Add a device": "Добавить устройство",
        "Forget this device": "Забыть это устройство",
        TVFindText.empty: "Устройства не найдены",
        TVFindText.nobodyAnswered: "Не найдено",
        TVFindText.noNetwork: "Mac не подключён к сети.",
        TVFindText.noPermission: "macOS не пускает FlingPort в локальную сеть. Разрешите: Системные настройки → Конфиденциальность и безопасность → Локальная сеть.",
        TVFindText.vpnBlocks: "VPN на этом Mac не пускает FlingPort в домашнюю сеть. Выключите его или разрешите в нём доступ к локальной сети.",
        "The TV is on and on the same network as this Mac.": "ТВ включён и в той же сети, что и этот Mac.",
        "Android TV: Settings → About → press “Build” 7 times, then Developer options → Network debugging.":
            "Android TV: Настройки → Об устройстве → 7 раз нажмите «Сборка», затем Для разработчиков → Отладка по сети.",
        "Still not here? Press + and type its address.": "Всё ещё нет? Нажмите + и введите его адрес.",
    ]
}
