// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

@MainActor
struct CardGroupTests {
    private func w(_ n: String, on: Bool = true) -> InstalledWidget {
        InstalledWidget(module: n.hasPrefix("X") ? n : "MMM-FlingPort" + n, version: "1.0.0", permissions: [], needsServer: false, hosts: [], config: "{}", height: 0, enabled: on)
    }
    private func names(_ l: [InstalledWidget]) -> [String] { l.map { $0.module.replacingOccurrences(of: "MMM-FlingPort", with: "") } }
    private func order(_ l: [InstalledWidget], _ a: String, _ b: String) -> [String] {
        CardGroup.swapped(l, w(a).id, w(b).id).map { $0.replacingOccurrences(of: "MMM-FlingPort", with: "") }
    }

    @Test func eachModuleHasOneGroupAtMost() {
        let all = CardGroup.allCases.flatMap(\.modules)
        #expect(Set(all).count == all.count)
        for g in CardGroup.allCases { #expect(Set(g.native).isSubset(of: g.modules)) }
        #expect(CardGroup.of("MMM-FlingportKeys") == .quick, "its name up to 0.13.4")
        #expect(CardGroup.of("weather") == nil && CardGroup.of("MMM-FlingPortClimate") == nil)
    }

    @Test func oneCardForThoseThatBelongTogether() {
        let l = [w("Keys"), w("Sleep"), w("Tools"), w("Xmine"), w("Agent"), w("Dim"), w("Break")]
        #expect(names(CardGroup.cards(l, shown: l)) == ["Keys", "Sleep", "Tools", "Xmine"])
        #expect(names(CardGroup.members(l[2], in: l)) == ["Agent", "Tools"], "the card's order, not the list's")
        // the first has nothing to do on this TV: the card stays, by the same name and place
        #expect(names(CardGroup.cards(l, shown: l.filter { !$0.module.hasSuffix("Tools") })) == ["Keys", "Sleep", "Tools", "Xmine"])
        #expect(names(CardGroup.cards(l, shown: l.filter { !["Tools", "Agent"].contains(names([$0])[0]) })) == ["Keys", "Sleep", "Xmine"])
        // turned off, the next one stands for it
        let off = [w("Sleep", on: false), w("Dim")]
        #expect(names(CardGroup.cards(off, shown: [off[1]])) == ["Dim"])
    }

    @Test func cardsMoveWhole() {
        let l = [w("Sleep"), w("Keys"), w("Dim"), w("Agent"), w("Tools")]
        #expect(order(l, "Sleep", "Keys") == ["Keys", "Sleep", "Dim", "Agent", "Tools"])
        #expect(order(l, "Agent", "Keys") == ["Sleep", "Agent", "Tools", "Keys", "Dim"])
        #expect(order(l, "Keys", "Agent") == ["Sleep", "Dim", "Agent", "Tools", "Keys"], "after the whole of it")
        #expect(order(l, "Sleep", "Dim") == names(l), "the same card")
        #expect(order(l, "Sleep", "Mute") == names(l), "not there")
        for a in l { for b in l { #expect(CardGroup.swapped(l, a.id, b.id).sorted() == l.map(\.id).sorted(), "nothing lost") } }
    }

    @Test func offeredOncePerCard() {
        let all = ["Agent", "Break", "Dim", "Favorites", "Keys", "Sleep", "Tools"].map { "MMM-FlingPort" + $0 }
        #expect(CardGroup.offered(all, installed: []) == ["Agent", "Break", "Favorites", "Keys"].map { "MMM-FlingPort" + $0 })
        #expect(!CardGroup.offered(all, installed: ["MMM-FlingPortSleep"]).contains("MMM-FlingPortDim"), "its card is there")
        #expect(!CardGroup.offered(all, installed: ["MMM-FlingPortSleep"]).contains("MMM-FlingPortBreak"), "the break is a part of it")
        #expect(CardGroup.offered(["MMM-FlingPortFavorites"], installed: ["MMM-FlingPortKeys"]) == ["MMM-FlingPortFavorites"])
    }

    @Test func drawnCardsLoadNoPage() throws {
        final class P: WidgetProvider {
            var widgetEvent: ((Any) -> Void)?
            var on: [Bool] = []
            func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any { ["m": method] }
            func widgetsActive(_ active: Bool) { on.append(active) }
        }
        let c = WidgetCenter(library: WidgetLibrary(root: FakeModule.tempFolder())), agent = P()
        c.native = CardGroup.allNative
        c.register(agent, for: "agent")
        let dir = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        guard let root = sequence(first: dir, next: { $0.path == "/" ? nil : $0.deletingLastPathComponent() })
            .map({ $0.appendingPathComponent("desktop/mm/modules/MMM-FlingPortSleep") }).first(where: { FileManager.default.fileExists(atPath: $0.path) }) else { return }
        c.install(try WidgetPackage.read(folder: root), hosts: [])
        c.setVisible(true)
        #expect(c.cards.count == 1 && c.pages.isEmpty && !c.hasRunner("MMM-FlingPortSleep"))
        #expect(agent.on.last == true, "the dimming's part is asked though only the timer was added")
        c.setVisible(false)
        #expect(agent.on.last == false)
    }

    @Test func theListKeepsItsMiniApps() throws {
        let lib = WidgetLibrary(root: FakeModule.tempFolder())
        try lib.setOrder(["MMM-FlingPortSleep"])
        #expect(lib.widgets.isEmpty, "an order of others is refused")
    }

    @Test func whatTheHelperSays() {
        let h = HelperNow(["state": "ok", "busy": "", "online": true, "dims": true, "dim": 40, "problems": [["code": "hot", "detail": "x"]],
                           "facts": ["ramFree": 1, "ramTotal": 4, "wired": true, "temp": 60]] as [String: Any])
        #expect(h.state == "ok" && h.dims && h.dim == 40 && h.wired && h.problems == ["hot"] && h.numbers["temp"] == 60)
        #expect(h.used("ramFree", of: "ramTotal") == 0.75 && h.used("diskFree", of: "diskTotal") == nil)
        #expect(HelperNow(["state": "noadb", "dim": NSNull()] as [String: Any]).dim == nil)
        #expect(HelperNow("?") == HelperNow())
        #expect([-40, -55, -56, -67, -68, -75, -76].map(HelperNow.bars) == [4, 4, 3, 3, 2, 2, 1])
    }

    /// 1.1.1: ADB set up but down now doesn't read as "never set up", once the module has the line for it.
    @Test func adbThatIsOnlyDownHasItsOwnLine() {
        #expect(HelperNow.whyADB(again: true, hasWords: true) == "WHY_ADB_AGAIN")
        #expect(HelperNow.whyADB(again: false, hasWords: true) == "WHY_ADB", "never set up, or disconnected by the person")
        #expect(HelperNow.whyADB(again: true, hasWords: false) == "WHY_ADB", "an older copy of the module: the line it has")
    }
}
