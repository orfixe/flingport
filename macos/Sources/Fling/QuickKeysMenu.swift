import AppKit
import SwiftUI
import FlingKit

/// Port (PC tray menu `_remote_row`): the urgent TV keys as a row of icons at the top of the
/// menu bar icon's menu — power, pause, mute. No words: each is named by its tooltip; everything
/// else about the TV is in the panel.
enum QuickKeysMenu {
    static let power: Int32 = 26, playPause: Int32 = 85, mute: Int32 = 164

    /// The row, or nil without a chosen TV.
    @MainActor
    static func item(state: AppState) -> NSMenuItem? {
        guard state.selectedDevice != nil else { return nil }
        let item = NSMenuItem()
        let casting = state.panel == .casting
        let playing = casting ? state.status.isPlaying : true
        let row = QuickKeysRow(playing: playing) { [weak item] key in
            item?.menu?.cancelTracking()
            Task { @MainActor in
                switch key {
                case power: _ = await state.pressTVKey(power)
                case playPause:
                    // what FlingPort sent, else whatever plays on the TV
                    if casting { await state.togglePlayPause() } else { _ = await state.pressTVKey(playPause) }
                default: _ = await state.pressTVKey(key)
                }
            }
        }
        let host = NSHostingView(rootView: row.look())
        host.frame = NSRect(origin: .zero, size: host.fittingSize)
        item.view = host
        return item
    }
}

private struct QuickKeysRow: View {
    let playing: Bool
    let press: (Int32) -> Void

    var body: some View {
        HStack(spacing: 2) {
            key("power", tr("Power"), QuickKeysMenu.power)
            key(playing ? "pause.fill" : "play.fill", playing ? tr("Pause") : tr("Play"), QuickKeysMenu.playPause)
            key("speaker.slash", tr("Mute"), QuickKeysMenu.mute)
        }
        .padding(.horizontal, 6).padding(.vertical, 4)
        .frame(width: 240)
    }

    private func key(_ symbol: String, _ tip: String, _ code: Int32) -> some View {
        QuickKey(symbol: symbol, tip: tip) { press(code) }
    }
}

private struct QuickKey: View {
    let symbol: String
    let tip: String
    let action: () -> Void
    @State private var hover = false

    var body: some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.system(size: 15, weight: .regular))
                .frame(maxWidth: .infinity, minHeight: 30)
                .contentShape(Rectangle())
                .background(RoundedRectangle(cornerRadius: 6).fill(Color.primary.opacity(hover ? 0.12 : 0)))
        }
        .buttonStyle(.plain)
        .help(tip)
        .accessibilityLabel(tip)
        .onHover { hover = $0 }
    }
}
