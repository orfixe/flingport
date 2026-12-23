// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import CoreGraphics

/// Port (as on Android): Settings → Panel layout shows the panel in small, and its blocks are dragged to their
/// places. What is stored stays `PanelLayout`.
extension PanelLayout {
    /// Every block from the top, as the panel shows them: the remote's blocks in one piece.
    var blocksFromTop: [String] { parts.flatMap { $0 == "remote" ? remoteOrder : [$0] } }
    /// The blocks on the board.
    public var board: [String] { blocksFromTop.filter(shows) }
    /// The blocks taken off, waiting under "Add".
    public var tray: [String] { Self.ids.filter { !shows($0) } }

    /// `block` put among the others on the board, with `index` of them above it. The remote's blocks stay together:
    /// casting and the mini apps dropped among them go to the nearer edge, and a remote block never leaves them.
    public func placing(_ block: String, at index: Int) -> PanelLayout {
        guard shows(block), Self.ids.contains(block) else { return self }
        let above = Set(board.filter { $0 != block }.prefix(max(0, index)))
        var remote = remoteOrder
        let start = parts.firstIndex(of: "remote") ?? 0
        var top = Array(parts[..<start]), bottom = Array(parts[(start + 1)...])

        /// After the last of `list` that is above the block, else before the first one shown.
        func insert(into list: inout [String]) {
            if let i = list.lastIndex(where: above.contains) { list.insert(block, at: i + 1) }
            else { list.insert(block, at: list.firstIndex(where: shows) ?? 0) }
        }
        if Self.outside.contains(block) {
            top.removeAll { $0 == block }
            bottom.removeAll { $0 == block }
            let shown = remote.filter(shows), over = shown.filter(above.contains).count
            if shown.isEmpty ? !bottom.contains(where: above.contains) : over * 2 < shown.count { insert(into: &top) }
            else { insert(into: &bottom) }
        } else {
            remote.removeAll { $0 == block }
            insert(into: &remote)
        }
        var l = self
        l.order = top + remote + bottom
        if l.board == board { return self }              // the same place: the preset stays chosen
        l.preset = nil
        return l.normalized()
    }

    /// One place up (-1) or down (1) on the board, over the whole remote where it can't stop inside it.
    /// Itself when there is nowhere to go.
    public func stepping(_ block: String, by step: Int) -> PanelLayout {
        guard step != 0, let from = board.firstIndex(of: block) else { return self }
        var i = from + step
        while i >= 0, i < board.count {
            let l = placing(block, at: i)
            if l.board != board { return l }
            i += step
        }
        return self
    }

    /// How many of the other blocks are above a block dragged by `dy`: those whose middle its own has passed.
    /// `heights` by block, `gap` between them.
    public static func dropIndex(_ block: String, dy: CGFloat, board: [String], heights: [String: CGFloat], gap: CGFloat) -> Int {
        guard let from = board.firstIndex(of: block) else { return 0 }
        func height(_ b: String) -> CGFloat { heights[b] ?? 0 }
        let own = height(block)
        let top = top(of: block, board: board, heights: heights, gap: gap) + dy
        var y: CGFloat = 0, n = 0
        for (i, b) in board.enumerated() where b != block {
            // upwards the block's top edge decides, downwards its bottom one: a tall block passes a low one as soon
            // as it covers half of it
            let middle = y + height(b) / 2 + (i > from ? own + gap : 0)
            if i < from ? top > middle : top + own > middle { n += 1 }
            y += height(b) + gap
        }
        return n
    }

    /// Where the block starts on the board.
    public static func top(of block: String, board: [String], heights: [String: CGFloat], gap: CGFloat) -> CGFloat {
        board.prefix { $0 != block }.reduce(0) { $0 + (heights[$1] ?? 0) + gap }
    }
}
