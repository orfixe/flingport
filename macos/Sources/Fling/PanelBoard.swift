// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import SwiftUI
import FlingKit

/// Port (as on Android): the panel in small. A block is dragged to its place, its minus takes it off, and what was
/// taken off waits under "Add". From the keyboard: Tab to a block, ↑ ↓ move it, ⌫ takes it off.
struct PanelBoard: View {
    @ObservedObject private var store = PanelLayoutStore.shared
    @ObservedObject private var motion = Motion.shared
    @State private var heights: [String: CGFloat] = [:]
    @State private var dragged: (id: String, dy: CGFloat)?
    @FocusState private var focused: String?
    private static let gap: CGFloat = 4

    var body: some View {
        let lay = store.layout
        // while a block is dragged the others already stand as they will after the drop
        let after = dragged.map { lay.placing($0.id, at: PanelLayout.dropIndex($0.id, dy: $0.dy, board: lay.board, heights: heights, gap: Self.gap)) } ?? lay
        VStack(alignment: .leading, spacing: 12) {
            VStack(spacing: Self.gap) {
                ForEach(after.board, id: \.self) { id in
                    row(id, lay)
                        .offset(y: dragged?.id == id ? lift(id, from: lay, to: after) : 0)
                        .zIndex(dragged?.id == id ? 1 : 0)
                        .transaction { if dragged?.id == id { $0.animation = nil } }     // it is under the pointer
                }
            }
            .animation(motion.on ? .easeOut(duration: 0.16) : nil, value: after.board)
            .padding(8)
            .frame(maxWidth: 320)
            .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(Look.shared.window))
            .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(Color.primary.opacity(0.12)))
            .frame(maxWidth: .infinity)
            if !lay.tray.isEmpty { tray(lay) }
        }
    }

    /// From its place in the new order to where the pointer holds it.
    private func lift(_ id: String, from: PanelLayout, to: PanelLayout) -> CGFloat {
        PanelLayout.top(of: id, board: from.board, heights: heights, gap: Self.gap) + (dragged?.dy ?? 0)
            - PanelLayout.top(of: id, board: to.board, heights: heights, gap: Self.gap)
    }

    private func row(_ id: String, _ lay: PanelLayout) -> some View {
        let name = tr(PanelLayout.blocks.first { $0.id == id }?.name ?? id)
        let held = dragged?.id == id
        return HStack(spacing: 8) {
            Grip()
            VStack(alignment: .leading, spacing: 5) {
                Text(name).font(.system(size: 10)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                BlockPicture(id: id, layout: lay)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            Button { change(lay.toggling(id)) } label: {
                Image(systemName: "minus.circle.fill").font(.system(size: 15)).symbolRenderingMode(.hierarchical)
                    .frame(width: 24, height: 24).contentShape(Rectangle())
            }
            .buttonStyle(.plain).foregroundStyle(.red).help(tr("Remove"))
            .accessibilityHidden(true)                                    // an action of the block
        }
        .padding(.horizontal, 8).padding(.vertical, 7)
        .background(RoundedRectangle(cornerRadius: 9, style: .continuous).fill(Look.shared.window)
            .overlay(RoundedRectangle(cornerRadius: 9, style: .continuous).fill(Color.primary.opacity(0.035)))
            .shadow(color: .black.opacity(held ? 0.25 : 0), radius: 6, y: 2))
        .overlay(RoundedRectangle(cornerRadius: 9, style: .continuous)
            .strokeBorder(held ? Color.accentColor : Color.primary.opacity(0.08), lineWidth: held ? 2 : 1))
        .contentShape(Rectangle())
        .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { heights[id] = $0 }
        .shotSpot(id)
        .gesture(DragGesture(minimumDistance: 3, coordinateSpace: .global)
            .onChanged { dragged = (id, $0.translation.height) }
            .onEnded { g in
                let to = lay.placing(id, at: PanelLayout.dropIndex(id, dy: g.translation.height, board: lay.board, heights: heights, gap: Self.gap))
                change(to)
            })
        .focusable(interactions: .edit)
        .focused($focused, equals: id)
        .onKeyPress(.upArrow) { change(lay.stepping(id, by: -1)); return .handled }
        .onKeyPress(.downArrow) { change(lay.stepping(id, by: 1)); return .handled }
        .onKeyPress(keys: [.delete, .deleteForward, KeyEquivalent("\u{7F}")]) { _ in      // ⌫ itself sends 7F
            let next = lay.board.drop { $0 != id }.dropFirst().first ?? lay.board.last { $0 != id }
            change(lay.toggling(id))
            focused = next
            return .handled
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(name)
        .accessibilityValue("\((lay.board.firstIndex(of: id) ?? 0) + 1) / \(lay.board.count)")
        .accessibilityAdjustableAction { change(lay.stepping(id, by: $0 == .increment ? -1 : 1)) }
        .accessibilityAction(named: tr("Up")) { change(lay.stepping(id, by: -1)) }
        .accessibilityAction(named: tr("Down")) { change(lay.stepping(id, by: 1)) }
        .accessibilityAction(named: tr("Remove")) { change(lay.toggling(id)) }
    }

    private func change(_ to: PanelLayout) {
        animate(.easeOut(duration: 0.16)) {
            dragged = nil
            if to != store.layout { store.layout = to }
        }
    }

    private func tray(_ lay: PanelLayout) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(tr("Add")).font(.system(size: 11, weight: .semibold)).foregroundStyle(.secondary)
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 150), spacing: 8, alignment: .top)], spacing: 8) {
                ForEach(lay.tray, id: \.self) { id in
                    let name = tr(PanelLayout.blocks.first { $0.id == id }?.name ?? id)
                    Button { change(lay.toggling(id)) } label: {
                        VStack(alignment: .leading, spacing: 6) {
                            HStack(alignment: .firstTextBaseline, spacing: 5) {
                                Image(systemName: "plus.circle.fill").foregroundStyle(Color.accentColor)
                                Text(name).multilineTextAlignment(.leading).fixedSize(horizontal: false, vertical: true)
                            }
                            .font(.system(size: 11))
                            Shrunk(scale: 0.6, width: 134) { BlockPicture(id: id, layout: lay) }.opacity(0.75)
                        }
                        .padding(8)
                        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                        .background(RoundedRectangle(cornerRadius: 9, style: .continuous).fill(Color.primary.opacity(0.03)))
                        .overlay(RoundedRectangle(cornerRadius: 9, style: .continuous)
                            .strokeBorder(Color.primary.opacity(0.18), style: StrokeStyle(lineWidth: 1, dash: [4, 3])))
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(tr("Add") + ": " + name)
                    .shotSpot("add " + id)
                }
            }
        }
    }
}

/// Six dots: this can be dragged.
private struct Grip: View {
    @State private var over = false

    var body: some View {
        VStack(spacing: 3) {
            ForEach(0..<3, id: \.self) { _ in
                HStack(spacing: 3) { ForEach(0..<2, id: \.self) { _ in Circle().frame(width: 3, height: 3) } }
            }
        }
        .foregroundStyle(.tertiary)
        .frame(width: 14).frame(maxHeight: .infinity)
        .contentShape(Rectangle())
        .onHover { if $0 != over { over = $0; if $0 { NSCursor.openHand.push() } else { NSCursor.pop() } } }
        .onDisappear { if over { over = false; NSCursor.pop() } }          // ⌫ took the block off under the pointer
    }
}

/// `content` drawn `width / scale` wide and shown at `scale`, taking only the room it is seen in.
struct Shrunk<Content: View>: View {
    let scale: CGFloat
    let width: CGFloat
    @ViewBuilder let content: Content
    @State private var height: CGFloat = 0

    var body: some View {
        content
            .frame(width: width / scale)
            .fixedSize(horizontal: false, vertical: true)
            .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { height = $0 }
            .scaleEffect(scale, anchor: .topLeading)
            .frame(width: width, height: height * scale, alignment: .topLeading)
    }
}

/// A block as it looks in the panel, in small and without words: the keys' look, their size, the tiles in a row and
/// the remote's page are the chosen ones.
struct BlockPicture: View {
    let id: String
    let layout: PanelLayout
    var look: KeyLook?

    private var k: CGFloat { CGFloat(layout.keyScale) }

    var body: some View {
        Group {
            switch id {
            case "cast": cast
            case "tv": tv
            case "apps": apps
            case "modes": modes
            case "volume": volume
            case "keyboard": keyboard
            default: widgets
            }
        }
        .frame(maxWidth: .infinity)
        .environment(\.layoutDirection, .leftToRight)                   // arrows and seek keys keep their sides
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    private func key(_ symbol: String, _ size: CGFloat = 22, wide: CGFloat? = nil, accented: Bool = false, danger: Bool = false) -> some View {
        Image(systemName: symbol).font(.system(size: size * k * 0.42, weight: .semibold))
            .modifier(KeyFace(accented: accented, danger: danger, width: (wide ?? size) * k, height: size * k, look: look))
    }

    /// A line of words.
    private func bar(_ width: CGFloat, _ strength: Double = 0.22, height: CGFloat = 5) -> some View {
        Capsule().fill(Color.primary.opacity(strength)).frame(width: width, height: height)
    }

    /// A slider or a progress line, a part of it done.
    private func track(_ part: CGFloat, knob: Bool = false) -> some View {
        GeometryReader { g in
            ZStack(alignment: .leading) {
                Capsule().fill(Color.primary.opacity(0.15)).frame(height: 4)
                Capsule().fill(Color.accentColor).frame(width: g.size.width * part, height: 4)
                if knob {
                    Circle().fill(.white).shadow(color: .black.opacity(0.3), radius: 1, y: 0.5)
                        .frame(width: 11, height: 11).offset(x: g.size.width * part - 5.5)
                }
            }
            .frame(maxHeight: .infinity)
        }
        .frame(height: 12)
    }

    private var cast: some View {
        HStack(spacing: 9) {
            RoundedRectangle(cornerRadius: 5, style: .continuous)
                .fill(LinearGradient(colors: [.indigo, .purple], startPoint: .topLeading, endPoint: .bottomTrailing))
                .overlay(Image(systemName: "play.fill").font(.system(size: 12)).foregroundStyle(.white.opacity(0.9)))
                .frame(width: 64, height: 36)
            VStack(alignment: .leading, spacing: 5) {
                bar(76, 0.4)
                bar(48)
                track(0.4)
            }
        }
    }

    private var tv: some View {
        HStack {
            VStack(alignment: .leading, spacing: 5) {
                bar(40)
                bar(84, 0.4)
            }
            Spacer(minLength: 4)
            key("ellipsis")
            key("power", danger: true)
        }
    }

    private var apps: some View {
        let n = layout.tilesPerRow
        let tiles: [(String, Color)] = [("play.rectangle.fill", .red), ("film", .indigo), ("music.note", .green),
                                        ("tv", .blue), ("gamecontroller.fill", .orange)]
        return HStack(spacing: 5) {
            ForEach(0..<n, id: \.self) { i in
                RoundedRectangle(cornerRadius: 5, style: .continuous).fill(tiles[i % tiles.count].1.opacity(0.75))
                    .overlay(Image(systemName: tiles[i % tiles.count].0).font(.system(size: 11)).foregroundStyle(.white))
                    .frame(maxWidth: .infinity).frame(height: 28)
            }
        }
    }

    @ViewBuilder private var modes: some View {
        VStack(spacing: 8) {
            if layout.pad == nil {
                HStack(spacing: 0) {
                    ForEach(["dpad", "hand.point.up.left", "circle.grid.3x3", "playpause"], id: \.self) { s in
                        Image(systemName: s).font(.system(size: 9)).frame(maxWidth: .infinity).frame(height: 17)
                            .foregroundStyle(s == "dpad" ? Color.accentColor : Color.secondary)
                            .background(RoundedRectangle(cornerRadius: 5).fill(Color.primary.opacity(s == "dpad" ? 0.09 : 0)).padding(1.5))
                    }
                }
                .background(RoundedRectangle(cornerRadius: 6).fill(Color.primary.opacity(0.05)))
            }
            if layout.pad == "media" {
                HStack(spacing: 9) {
                    key("backward.end.fill", 24)
                    key("playpause.fill", 32, accented: true)
                    key("forward.end.fill", 24)
                }
                track(0.4)
            } else {
                ring
                HStack(spacing: 6) {
                    key("arrow.uturn.backward", 17, wide: 38)
                    key("house", 17, wide: 38)
                }
            }
        }
    }

    private var ring: some View {
        let d = 74 * CGFloat(layout.ringScale)
        return ZStack {
            RingDisc(look: look)
            ForEach(Array(["chevron.up", "chevron.right", "chevron.down", "chevron.left"].enumerated()), id: \.offset) { i, s in
                let a = Double(i - 1) * .pi / 2
                Image(systemName: s).font(.system(size: d * 0.11, weight: .bold)).foregroundStyle(.secondary)
                    .offset(x: d * 0.36 * cos(a), y: d * 0.36 * sin(a))
            }
            Text(verbatim: "OK").font(.system(size: d * 0.11, weight: .semibold))
                .modifier(KeyFace(accented: true, width: d * 0.33, height: d * 0.33, look: look))
        }
        .frame(width: d, height: d)
    }

    private var volume: some View {
        HStack(spacing: 8) {
            key("speaker.slash")
            track(0.55, knob: true)
            key("minus")
            key("plus")
        }
    }

    private var keyboard: some View {
        HStack(spacing: 7) {
            HStack(spacing: 6) {
                Image(systemName: "keyboard").font(.system(size: 10)).foregroundStyle(.secondary)
                Rectangle().fill(Color.accentColor).frame(width: 1.5, height: 11)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 7).frame(height: 24)
            .background(RoundedRectangle(cornerRadius: 6, style: .continuous).fill(Color.primary.opacity(0.05)))
            .overlay(RoundedRectangle(cornerRadius: 6, style: .continuous).strokeBorder(Color.primary.opacity(0.18)))
            key("mic.fill")
        }
    }

    private var widgets: some View {
        HStack(spacing: 6) {
            ForEach(["clock", "thermometer.medium"], id: \.self) { s in
                HStack(spacing: 6) {
                    Image(systemName: s).font(.system(size: 13)).foregroundStyle(Color.accentColor)
                    VStack(alignment: .leading, spacing: 4) { bar(30, 0.4); bar(20) }
                    Spacer(minLength: 0)
                }
                .padding(7)
                .background(RoundedRectangle(cornerRadius: 7, style: .continuous).fill(Color.primary.opacity(0.06)))
            }
        }
    }
}

/// The D-pad's disc in the keys' look (as DPadRingView draws it).
struct RingDisc: View {
    var look: KeyLook?
    @ObservedObject private var store = PanelLayoutStore.shared
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        let c = KeyColors(dark: scheme == .dark)
        if let ring = (look ?? store.look).ring {
            KeyBody(shape: Circle(), effect: ring.effect, dark: c.dark,
                    fill: ring.fill == .tonal ? Color.primary.opacity(0.05) : c.fill(ring.fill))
                .overlay(Circle().strokeBorder(c.line(ring.line), lineWidth: ring.lineWidth))
        } else {
            Circle().fill(Color.primary.opacity(0.04))
        }
    }
}

/// One of a few, chosen from pictures. The chosen one has an accent outline: a fill would swallow tonal keys.
struct PictureChoice<ID: Hashable, Picture: View>: View {
    let title: String
    let options: [(id: ID, name: String)]
    let chosen: ID?
    var minimum: CGFloat = 84
    let pick: (ID) -> Void
    @ViewBuilder let picture: (ID) -> Picture
    @State private var hovered: ID?

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(title)
            LazyVGrid(columns: [GridItem(.adaptive(minimum: minimum), spacing: 7, alignment: .top)], alignment: .leading, spacing: 7) {
                ForEach(options, id: \.id) { o in card(o.id, o.name) }
            }
        }
        .accessibilityElement(children: .contain)
        .accessibilityLabel(title)
    }

    private func card(_ id: ID, _ name: String) -> some View {
        let on = id == chosen
        return Button { pick(id) } label: {
            VStack(spacing: 6) {
                picture(id).allowsHitTesting(false).accessibilityHidden(true)
                Spacer(minLength: 0)
                // no word broken in two ("Классический"); the same size chosen or not
                Text(name).font(.system(size: WordSize.of(name, size: 10.5, weight: .semibold, width: minimum - 14, least: 0.75), weight: on ? .semibold : .regular))
                    .multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true)
            }
            .padding(7)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(RoundedRectangle(cornerRadius: 9, style: .continuous).fill(Color.primary.opacity(hovered == id ? 0.07 : 0.025)))
            .overlay(RoundedRectangle(cornerRadius: 9, style: .continuous)
                .strokeBorder(on ? Color.accentColor : Color.primary.opacity(0.1), lineWidth: on ? 2 : 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .onHover { hovered = $0 ? id : (hovered == id ? nil : hovered) }
        .accessibilityLabel(name)
        .accessibilityAddTraits(on ? [.isButton, .isSelected] : .isButton)
    }
}

/// A whole layout as a small picture: its top, as high as the others'.
struct LayoutPicture: View {
    let layout: PanelLayout

    var body: some View {
        Shrunk(scale: 0.34, width: 72) {
            VStack(spacing: 14) { ForEach(layout.board, id: \.self) { BlockPicture(id: $0, layout: layout) } }.padding(10)
        }
        .frame(width: 72, height: 118, alignment: .top)
        .background(Look.shared.window)
        .clipShape(RoundedRectangle(cornerRadius: 6, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 6, style: .continuous).strokeBorder(Color.primary.opacity(0.12)))
    }
}
