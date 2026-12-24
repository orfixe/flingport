// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import AppKit
import SwiftUI
import FlingKit

/// Port: one menu for every card, the same by a right click anywhere on it (its web page too) and by its "…".
indirect enum CardItem {
    case action(String, String, enabled: Bool = true, () -> Void)
    case menu(String, String, [CardItem])
    case divider
}

/// The browser's card isn't a mini app from a file: it has this name in PanelWidgetPlaces.
enum BrowserCardID { static let id = "flingport.browser" }

@MainActor
enum CardMenu {
    /// `card`: the mini app a card goes by (WidgetCenter.cards); nil: the browser's card.
    static func items(_ card: InstalledWidget?) -> [CardItem] {
        let center = WidgetCenter.shared, places = PanelWidgetStore.shared, column = WidgetColumn.shared
        let id = card?.id ?? BrowserCardID.id, inPanel = places.places.contains(id)
        let pages = card.map { center.members($0).filter { !center.native.contains(BundledWidget.catalogName($0.module)) } } ?? []
        var out: [CardItem] = []
        for w in card.map(center.members) ?? [] {
            for host in asks(w) {
                out.append(.action(String(format: tr("Wants to connect to %@: Allow"), host), "network") { center.allow(host, for: w.id) })
            }
        }
        if !out.isEmpty { out.append(.divider) }
        if let card, !inPanel {
            let beside = places.inColumn(center.cards)
            if beside.count > 1, let i = beside.firstIndex(where: { $0.id == card.id }) {
                out.append(.action(tr("Up"), "arrow.up", enabled: i > 0) { center.swapCards(card.id, beside[i - 1].id) })
                out.append(.action(tr("Down"), "arrow.down", enabled: i < beside.count - 1) { center.swapCards(card.id, beside[i + 1].id) })
            }
        }
        out.append(inPanel ? .action(tr("Back to the side window"), "sidebar.right") { places.remove(id) }
                           : .action(tr("Move to the panel"), "rectangle.portrait.and.arrow.forward") { places.place(id, in: "bottom") })
        let folded = column.isCollapsed(id)
        out.append(.action(tr(folded ? "Unfold" : "Fold"), folded ? "chevron.down" : "chevron.up") { column.toggle(id) })
        out.append(.divider)
        if !pages.isEmpty { out.append(.action(tr("Refresh"), "arrow.clockwise") { pages.forEach { center.runner($0).reload() } }) }
        out.append(.action(tr("Mini app settings…"), "slider.horizontal.3") { PortServices.shared.openSettings(page: .widgets) })
        out.append(.divider)
        out.append(.action(tr("Hide this card"), "minus.circle") {
            if let card { hide(card) } else { column.browserOff = true }
        })
        let back = hidden()
        if !back.isEmpty { out.append(.menu(tr("Add"), "plus", back)) }
        if !inPanel { out.append(.action(tr("Hide the side window"), "rectangle.trailinghalf.inset.filled") { column.hidden = true }) }
        return out
    }

    /// Addresses to approve, without those a bundled module does well without.
    static func asks(_ w: InstalledWidget) -> [String] {
        let skip = BundledWidget.find(w.module, in: WidgetGlue.bundled)?.notNeeded ?? []
        return WidgetCenter.shared.blockedHosts(w.id).filter { !skip.contains($0) }
    }

    /// The mini apps that were on when their card was hidden: these come back with it, not one turned off before.
    private static let hiddenKey = "cards_hidden"

    private static func hide(_ card: InstalledWidget) {
        let all = CardGroup.members(card, in: WidgetCenter.shared.widgets), on = all.filter(\.enabled)
        var put = Set(UserDefaults.standard.stringArray(forKey: hiddenKey) ?? []).subtracting(all.map(\.id))
        put.formUnion(on.map(\.id))
        UserDefaults.standard.set(put.sorted(), forKey: hiddenKey)
        on.forEach { WidgetCenter.shared.setEnabled($0.id, false) }
    }

    /// Cards put away before: one press brings them back as they were.
    static func hidden() -> [CardItem] {
        let center = WidgetCenter.shared
        var out: [CardItem] = [], seen: Set<CardGroup> = []
        if WidgetColumn.shared.browserOff { out.append(.action(tr("Browser tab"), "globe") { WidgetColumn.shared.browserOff = false }) }
        for w in center.widgets where !w.enabled && !PanelCards.isOneKey(w.module) {
            let all = CardGroup.members(w, in: center.widgets)
            if let g = CardGroup.of(w.module), !all.contains(where: \.enabled) {
                guard seen.insert(g).inserted else { continue }        // the whole card comes back at once
                out.append(.action(WidgetColumn.title(all.first?.module ?? w.module), "plus") {
                    let put = Set(UserDefaults.standard.stringArray(forKey: hiddenKey) ?? []), had = all.filter { put.contains($0.id) }
                    (had.isEmpty ? all : had).forEach { center.setEnabled($0.id, true) }
                })
            } else if CardGroup.allNative.contains(BundledWidget.catalogName(w.module)), all.contains(where: { $0.enabled && CardGroup.allNative.contains(BundledWidget.catalogName($0.module)) }) {
                continue                                               // its card is there and has it
            } else {
                out.append(.action(WidgetColumn.title(w.module), "plus") { center.setEnabled(w.id, true) })
            }
        }
        return out
    }

    // MARK: - for a web page, whose clicks AppKit gets

    private final class Item: NSMenuItem {
        private var run: () -> Void = {}
        convenience init(_ title: String, _ run: @escaping () -> Void) {
            self.init(title: title, action: #selector(pressed), keyEquivalent: "")
            self.run = run
            target = self
        }
        @objc private func pressed() { run() }
    }

    static func nsMenu(_ items: [CardItem]) -> NSMenu {
        let m = NSMenu()
        m.autoenablesItems = false
        for i in items {
            switch i {
            case .divider: m.addItem(.separator())
            case .action(let title, let symbol, let on, let run):
                let item = Item(title, run)
                item.isEnabled = on
                item.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
                m.addItem(item)
            case .menu(let title, let symbol, let inside):
                let item = NSMenuItem(title: title, action: nil, keyEquivalent: "")
                item.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
                item.submenu = nsMenu(inside)
                m.addItem(item)
            }
        }
        return m
    }
}

/// The same items in SwiftUI's menus.
struct CardItems: View {
    let items: [CardItem]
    var body: some View {
        ForEach(items.indices, id: \.self) { i in
            switch items[i] {
            case .divider: Divider()
            case .action(let title, let symbol, let on, let run): Button(action: run) { Label(title, systemImage: symbol) }.disabled(!on)
            case .menu(let title, let symbol, let inside): Menu { AnyView(CardItems(items: inside)) } label: { Label(title, systemImage: symbol) }
            }
        }
    }
}

/// What every card has: its surface, the grip, the menu and folding.
struct CardFrame<Content: View>: View {
    let id: String
    let title: String
    let collapsed: Bool
    /// The app draws the card: its name stands on top. A web page has its own first line.
    var named = false
    var alert = false
    let items: () -> [CardItem]
    @ViewBuilder let content: Content
    @State private var hovering = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if collapsed {
                Button { WidgetColumn.shared.toggle(id) } label: {
                    HStack(spacing: 6) {
                        WidgetGrip(id: id)
                        Image(systemName: "chevron.forward").font(.system(size: 9, weight: .semibold))
                        Text(title).font(.system(size: 11.5, weight: .medium)).lineLimit(1)
                        Spacer(minLength: 0)
                    }
                    .padding(.trailing, 10).frame(minHeight: 32)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .help(tr("Unfold")).accessibilityLabel(tr("Unfold") + ": " + title)
            } else if named {
                Text(title).font(.system(size: 12, weight: .semibold)).lineLimit(1)
                    .padding(.leading, 11).padding(.trailing, 68).frame(minHeight: 30)
                    .accessibilityAddTraits(.isHeader)
            }
            // folded, a web page keeps running (no reload)
            content
                .frame(height: collapsed ? 0 : nil).clipped()
                .opacity(collapsed ? 0 : 1)
                .accessibilityHidden(collapsed)
        }
        .frame(maxWidth: .infinity)
        .background(Color.primary.opacity(0.05))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(alignment: .topTrailing) {
            // Always there, dim: a web page takes the hover, so it can't call them up. They lie in the page's top
            // edge, which the page keeps empty for them (WidgetWeb.controlsRoom).
            if !collapsed {
                HStack(spacing: 0) {
                    WidgetGrip(id: id)
                    menu
                }
                .opacity(hovering || alert ? 1 : 0.45)
                .padding(.trailing, 1).padding(.top, named ? 3 : 0)
            }
        }
        .contentShape(RoundedRectangle(cornerRadius: 12))
        .contextMenu { CardItems(items: items()) }
        .onHover { hovering = $0 }
        .accessibilityElement(children: .contain)
        .accessibilityLabel(title)
    }

    private var menu: some View {
        Menu { CardItems(items: items()) } label: {
            Image(systemName: alert ? "exclamationmark.circle.fill" : "ellipsis.circle.fill")
                .foregroundStyle(alert ? Color.orange : Color.secondary)
                .frame(width: 32, height: 24).contentShape(Rectangle())
        }
        .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
        .help(tr(alert ? "The mini app wants to connect to the internet" : "Mini app menu"))
        .accessibilityLabel(tr(alert ? "The mini app wants to connect to the internet" : "Mini app menu"))
    }
}
