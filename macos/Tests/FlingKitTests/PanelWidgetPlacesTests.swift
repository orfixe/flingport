import Foundation
import Testing
@testable import FlingKit

/// Widgets dragged from the second window into the panel, and where they stand.
struct PanelWidgetPlacesTests {
    @Test func slotsRunFromTheTopDown() {
        #expect(PanelWidgetPlaces.slots == ["top", "after:cast", "after:tv", "after:apps", "after:modes",
                                            "after:volume", "after:keyboard", "bottom"])
    }

    /// Before 1.1.0 "Fling Agent" and "TV tools" were two cards: the place of either is the common card's now.
    @Test func aCommonCardKeepsThePlaceOfItsParts() {
        func w(_ n: String, on: Bool = true) -> InstalledWidget {
            InstalledWidget(module: "MMM-FlingPort" + n, version: "1.0.0", permissions: [], needsServer: false, hosts: [], config: "{}", height: 0, enabled: on)
        }
        var p = PanelWidgetPlaces()
        p.place("MMM-FlingPortAgent", in: "after:tv")
        p.lead([w("Tools"), w("Agent"), w("Sleep")])
        #expect(p.entries == [.init(id: "MMM-FlingPortTools", slot: "after:tv")])
        p.remove("MMM-FlingPortTools")
        p.lead([w("Tools"), w("Agent")])
        #expect(p.entries.isEmpty, "taken back to the side window, it stays there")
        p.place("MMM-FlingPortTools", in: "top")
        p.lead([w("Tools", on: false), w("Agent")])
        #expect(p.entries == [.init(id: "MMM-FlingPortAgent", slot: "top")], "the card goes by its first mini app that is on")
    }

    @Test func placedWhereDroppedAndInOrder() {
        var p = PanelWidgetPlaces()
        p.place("weather", in: "after:volume")
        p.place("clock", in: "after:volume")
        p.place("news", in: "after:volume", before: "clock")
        #expect(p.ids(in: "after:volume") == ["weather", "news", "clock"])
        p.place("weather", in: "top")                       // moved: taken from where it was
        #expect(p.ids(in: "after:volume") == ["news", "clock"])
        #expect(p.slot(of: "weather") == "top")
    }

    @Test func backToTheSideWindowAndGoneWidgetsLeave() {
        var p = PanelWidgetPlaces()
        p.place("weather", in: "top"); p.place("clock", in: "bottom")
        p.remove("weather")
        #expect(!p.contains("weather"))
        p.keepOnly(["other"])
        #expect(p.entries.isEmpty)
    }

    @Test func unknownSlotsGoToTheBottomOrAreDropped() {
        var p = PanelWidgetPlaces()
        p.place("weather", in: "after:nowhere")
        #expect(p.slot(of: "weather") == "bottom")
        let stored = PanelWidgetPlaces(entries: [.init(id: "a", slot: "sideways"), .init(id: "b", slot: "top")])
        #expect(stored.entries.map(\.id) == ["b"])
    }

    @Test func onlyOurDragIsTaken() {
        #expect(PanelWidgetPlaces.dragged("flingport-widget:w1") == "w1")
        #expect(PanelWidgetPlaces.dragged("flingport-widget:") == nil)
        #expect(PanelWidgetPlaces.dragged("https://example.com") == nil)
    }

    @Test func keptBetweenLaunches() {
        let d = UserDefaults(suiteName: "pwp-\(UUID().uuidString)")!
        var p = PanelWidgetPlaces()
        p.place("weather", in: "after:modes")
        p.save(d)
        #expect(PanelWidgetPlaces.load(d) == p)
        p.remove("weather"); p.save(d)
        #expect(PanelWidgetPlaces.load(d).entries.isEmpty)
    }
}
