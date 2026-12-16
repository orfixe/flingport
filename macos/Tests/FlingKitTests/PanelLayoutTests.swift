// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
@testable import FlingKit

/// Port: the panel layout's rules (desktop tests/test_layout.py).
struct PanelLayoutTests {
    @Test func normalizeDropsJunkAndRestoresBlocks() {
        let raw = PanelLayout(preset: "nope", order: ["volume", "header", "volume", "cast"],
                              hidden: ["menu", "apps", "apps"], tiles: 9, keys: "xl")
        let l = raw.normalized()
        #expect(Set(l.order) == Set(PanelLayout.ids) && l.order.count == PanelLayout.ids.count)
        #expect(l.order.first == "tv" || l.order.contains("volume"))
        #expect(l.hidden == ["apps"])
        #expect(l.tiles == 0 && l.keys == "m")
        #expect(l.preset == nil)
    }

    @Test func missingBlockComesBackAfterItsNeighbour() {
        let l = PanelLayout(preset: nil, order: ["cast", "tv", "modes", "volume", "keyboard"], hidden: [], tiles: 0, keys: "m").normalized()
        #expect(l.order == ["cast", "tv", "apps", "modes", "volume", "keyboard", "widgets"])
    }

    @Test func presets() {
        #expect(PanelLayout.standard.normalized().preset == "classic")
        #expect(PanelLayout.preset("big").normalized().preset == "big")
        #expect(PanelLayout.preset("big").castFirst == false)
        #expect(PanelLayout.preset("compact").tilesPerRow == 5)
        #expect(PanelLayout.preset("big").keyScale == 1.25)
        #expect(PanelLayout.standard.tilesPerRow == 4)
        #expect(PanelLayout.standard.remoteOrder == ["tv", "apps", "modes", "volume", "keyboard"])
    }

    /// Above or below the remote, and in which order with the casting block.
    @Test func partsOfThePanel() {
        #expect(PanelLayout.standard.parts == ["cast", "remote", "widgets"])
        #expect(PanelLayout.preset("big").parts == ["remote", "cast", "widgets"])
        let top = PanelLayout.standard.moving("widgets", by: -9)
        #expect(top.parts == ["widgets", "cast", "remote"])
        #expect(top.castFirst)
        #expect(PanelLayout.standard.moving("widgets", by: -2).parts == ["cast", "remote", "widgets"])
        #expect(!top.remoteOrder.contains("widgets"))
        // a layout stored before widgets existed keeps its preset
        let old = PanelLayout(preset: "compact", order: ["cast", "tv", "modes", "volume", "apps", "keyboard"],
                              hidden: [], tiles: 5, keys: "s")
        #expect(old.normalized().preset == "compact")
    }

    @Test func moveAndToggle() {
        let l = PanelLayout.standard.moving("cast", by: 1)
        #expect(l.order.prefix(2) == ["tv", "cast"])
        #expect(l.preset == nil)
        #expect(PanelLayout.standard.moving("cast", by: -3).order.first == "cast")
        let h = PanelLayout.standard.toggling("keyboard")
        #expect(!h.shows("keyboard"))
        #expect(h.toggling("keyboard").shows("keyboard"))
        #expect(PanelLayout.standard.toggling("menu").hidden.isEmpty)
    }

    @Test func storedAndDefaultForgotten() {
        let d = UserDefaults(suiteName: "layout-\(UUID().uuidString)")!
        #expect(PanelLayout.load(d) == .standard)
        PanelLayout.preset("big").save(d)
        #expect(PanelLayout.load(d).preset == "big")
        PanelLayout.standard.save(d)
        #expect(d.data(forKey: "panelLayout") == nil)
    }
}

/// The panel's two windows (PanelGeometry.swift).
@Suite struct PanelGeometryTests {
    @Test func test_main_width_follows_the_key_size() {
        #expect(PanelGeometry.mainWidth(keys: "s", side: true) == 280)
        #expect(PanelGeometry.mainWidth(keys: "m", side: true) == 316)
        #expect(PanelGeometry.mainWidth(keys: "l", side: true) == 384)
        #expect(PanelGeometry.mainWidth(keys: "unknown", side: true) == 316)
    }

    @Test func test_without_the_second_window_never_narrower_than_316() {
        #expect(PanelGeometry.mainWidth(keys: "s", side: false) == 316)
        #expect(PanelGeometry.mainWidth(keys: "m", side: false) == 316)
        #expect(PanelGeometry.mainWidth(keys: "l", side: false) == 384)
    }

    @Test func test_every_key_size_has_its_own_width() {
        let w = ["s", "m", "l"].map { PanelGeometry.mainWidth(keys: $0, side: true) }
        #expect(w == w.sorted() && Set(w).count == 3)
        #expect(Set(PanelGeometry.widths.keys) == Set(PanelLayout.keyScales.keys))
    }

    @Test func test_second_window_goes_right_when_there_is_room() {
        let screen = CGRect(x: 0, y: 0, width: 1440, height: 900)
        let panel = CGRect(x: 200, y: 300, width: 316, height: 560)
        let side = PanelGeometry.sideFrame(panel: panel, screen: screen)
        #expect(side == CGRect(x: 524, y: 300, width: 318, height: 560))
    }

    @Test func test_second_window_is_as_wide_as_the_remote_but_not_under_318() {
        #expect(PanelGeometry.sideWidth(keys: "s") == 318)       // 280 would not hold the theme / language row
        #expect(PanelGeometry.sideWidth(keys: "m") == 318)
        #expect(PanelGeometry.sideWidth(keys: "l") == 384)       // the remote's own width
        let screen = CGRect(x: 0, y: 0, width: 1440, height: 900)
        let panel = CGRect(x: 200, y: 300, width: 384, height: 560)
        let side = PanelGeometry.sideFrame(panel: panel, screen: screen, width: PanelGeometry.sideWidth(keys: "l"))
        #expect(side.width == panel.width && side.maxY == panel.maxY && side.minY == panel.minY)   // edges level
    }

    @Test func test_second_window_goes_left_at_the_right_edge() {
        // the menu-bar icon is usually on the right: the panel is at the screen's right edge
        let screen = CGRect(x: 0, y: 0, width: 1440, height: 900)
        let panel = CGRect(x: 1116, y: 300, width: 316, height: 560)
        let side = PanelGeometry.sideFrame(panel: panel, screen: screen)
        #expect(side.maxX == panel.minX - PanelGeometry.gap)
        #expect(side.minX >= screen.minX)
    }

    @Test func test_second_window_stays_on_a_screen_too_narrow_for_both() {
        let screen = CGRect(x: 0, y: 0, width: 600, height: 900)
        let panel = CGRect(x: 150, y: 300, width: 316, height: 560)
        let side = PanelGeometry.sideFrame(panel: panel, screen: screen)
        #expect(side.minX >= screen.minX + PanelGeometry.gap)
        #expect(side.maxX <= screen.maxX - PanelGeometry.gap)
    }

    @Test func test_second_window_fits_its_content_but_stays_on_the_screen() {
        let screen = CGRect(x: 0, y: 0, width: 1440, height: 900)
        let panel = CGRect(x: 200, y: 400, width: 280, height: 432)
        let taller = PanelGeometry.sideFrame(panel: panel, screen: screen, content: 600)
        #expect(taller.maxY == panel.maxY && taller.height == 600)      // same top, own height
        let shorter = PanelGeometry.sideFrame(panel: panel, screen: screen, content: 100)
        #expect(shorter.height == panel.height)                          // never shorter than the panel
        let huge = PanelGeometry.sideFrame(panel: panel, screen: screen, content: 5000)
        #expect(huge.minY == screen.minY + PanelGeometry.gap && huge.maxY == panel.maxY)
    }

    @Test func test_second_window_on_a_screen_left_of_the_main_one() {
        let screen = CGRect(x: -1920, y: 0, width: 1920, height: 1080)
        let panel = CGRect(x: -330, y: 400, width: 316, height: 600)
        let side = PanelGeometry.sideFrame(panel: panel, screen: screen)
        #expect(side.maxX == panel.minX - PanelGeometry.gap)
        #expect(side.height == panel.height && side.minY == panel.minY)
    }
}
