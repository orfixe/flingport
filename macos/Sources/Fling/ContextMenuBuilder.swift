import AppKit
import FlingKit

@MainActor
struct ContextMenuBuilder {
    let state: AppState

    func build() -> NSMenu {
        let menu = NSMenu()
        // Without this, AppKit ignores `isEnabled` and auto-enables everything.
        menu.autoenablesItems = false

        let casting = state.panel == .casting
        let castable = state.panel == .idleCastable || casting
        // port: power, pause, mute first, as icons (QuickKeysMenu.swift)
        if let keys = QuickKeysMenu.item(state: state) {
            menu.addItem(keys)
            menu.addItem(.separator())
        }

        menu.addItem(action(casting ? "Cast this tab instead" : "Cast this tab",
                            key: "C", modifiers: [.command, .shift],
                            enabled: castable) { MenuAnswer.run(state) { await state.castCurrentTab() } })
        menu.addItem(action("Cast clipboard URL") { MenuAnswer.run(state) { await PortServices.shared.castClipboard() } })
        menu.addItem(.separator())
        // port: files, slideshow, queue, notifications, Settings
        PortMenu.items { action($0, key: $1, modifiers: $2, enabled: $3, handler: $4) }.forEach(menu.addItem)
        menu.addItem(.separator())

        if state.installedBrowsers.count > 1 {
            menu.addItem(submenu("Source", items: state.installedBrowsers.map { browser in
                verbatim(browser.displayName) { MenuAnswer.run(state) { await state.select(browser: browser) } }
            }))
        }
        if !state.devices.isEmpty {
            menu.addItem(submenu("Device", items: state.devicesByKind.map { device in
                let item = verbatim(state.chooserLabel(device, translate: { tr($0) })) {
                    MenuAnswer.run(state) { await state.select(device: device) }
                }
                item.state = device == state.selectedDevice ? .on : .off
                return item
            }))
        }
        // Port: TVs on Tailscale, what works away from home (RemoteAccessView.swift)
        menu.addItem(action("Remote access (Tailscale)…") { RemoteAccessWindow.show(state: state) })
        menu.addItem(.separator())

        menu.addItem(action(state.status.isPlaying ? "Pause" : "Play",
                            enabled: casting) { MenuAnswer.run(state) { await state.togglePlayPause() } })
        menu.addItem(action(translated: trf("Back {n}s", ["n": "\(AppState.seekStep)"]), enabled: casting) {
            MenuAnswer.run(state) { await state.seek(by: -AppState.seekStep) }
        })
        menu.addItem(action(translated: trf("Forward {n}s", ["n": "\(AppState.seekStep)"]), enabled: casting) {
            MenuAnswer.run(state) { await state.seek(by: AppState.seekStep) }
        })

        // NSMenu cannot host a slider, so offer presets instead.
        // Port: the main volume, as the panel's (the TV behind a box, not the box).
        state.readMainVolume()
        let volume = state.mainVolume.percent
        menu.addItem(submenu(volume.map { "Volume — \($0)%" } ?? "Volume",
                             items: stride(from: 0, through: 100, by: 10).map { level in
            let item = action("\(level)%", enabled: state.takesVolumeLevel && state.mainVolume != .waiting) {
                MenuAnswer.run(state) { await state.setMainVolume(level) }
            }
            item.state = volume.map { abs($0 - level) < 5 } == true ? .on : .off
            return item
        }))

        menu.addItem(.separator())
        // Port: scenes and the sleep timer (RemoteMore.swift)
        RemoteStatusMenu.items(state: state).forEach { menu.addItem($0) }
        menu.addItem(.separator())
        menu.addItem(action("Stop casting", key: ".", modifiers: [.command],
                            enabled: casting) { MenuAnswer.run(state) { await state.stopCasting() } })
        menu.addItem(.separator())
        menu.addItem(LiveMenu.item(state: state))   // port: TV screen (scrcpy), LiveUI.swift
        menu.addItem(.separator())

        menu.addItem(action("Tools & Catalog…") { ToolsWindowController.shared.show(state: state) })
        let login = action("Open at Login") { LoginItem.toggle() }
        login.state = LoginItem.isEnabled ? .on : .off
        menu.addItem(login)

        if !ShortcutAccess.granted {
            menu.addItem(action(ShortcutAccess.title) { ShortcutAccess.request() })
        }

        menu.addItem(action("Quit FlingPort", key: "q", modifiers: [.command]) {
            NSApp.terminate(nil)
        })
        return menu
    }

    // MARK: - helpers

    private func action(_ title: String,
                        key: String = "",
                        modifiers: NSEvent.ModifierFlags = [],
                        enabled: Bool = true,
                        handler: @escaping () -> Void) -> NSMenuItem {
        action(translated: tr(title), key: key, modifiers: modifiers, enabled: enabled, handler: handler)
    }

    private func action(translated title: String,
                        key: String = "",
                        modifiers: NSEvent.ModifierFlags = [],
                        enabled: Bool = true,
                        handler: @escaping () -> Void) -> NSMenuItem {
        let item = NSMenuItem(title: title, action: #selector(Trampoline.fire), keyEquivalent: key)
        item.keyEquivalentModifierMask = modifiers
        item.isEnabled = enabled
        let trampoline = Trampoline(handler)
        item.target = trampoline
        item.representedObject = trampoline   // keeps the trampoline alive
        return item
    }

    /// A name (a TV's, a browser's): data, never translated.
    private func verbatim(_ title: String, handler: @escaping () -> Void) -> NSMenuItem {
        let item = action("", handler: handler)
        item.title = title
        return item
    }

    private func submenu(_ title: String, items: [NSMenuItem]) -> NSMenuItem {
        let parent = NSMenuItem(title: tr(title), action: nil, keyEquivalent: "")
        let sub = NSMenu()
        sub.autoenablesItems = false
        items.forEach { sub.addItem($0) }
        parent.submenu = sub
        return parent
    }
}

/// `NSMenuItem` needs an ObjC target; this carries a Swift closure to one.
final class Trampoline: NSObject {
    private let handler: () -> Void
    init(_ handler: @escaping () -> Void) { self.handler = handler }
    @objc func fire() { handler() }
}

/// Port: what a menu item couldn't do is said in a notification: the error line is in the panel, and it is closed.
@MainActor
enum MenuAnswer {
    static func run(_ state: AppState, _ action: @escaping @MainActor () async -> Void) {
        state.lastError = nil              // the same trouble twice is said twice
        Task {
            await action()
            if let text = TVConnectionText.aloud(state.lastError, panelShown: PortServices.shared.isPanelShown()) { Notifier.shared.post(tr(text)) }
        }
    }
}
