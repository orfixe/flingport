// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import SwiftUI
import FlingKit

/// "Check connection" at the head of the window "Connect TV" (as on the PC): step by step, where the way to the TV ends.
/// Only on a press; nothing appears on the TV (ConnectionCheck.swift).
struct ConnectionCheckRow: View {
    @ObservedObject var state: AppState
    @State private var check: ConnectionCheck?
    @State private var busy = false

    /// Of the TV chosen now, not of the one before.
    private var shown: ConnectionCheck? { check?.ip == state.selectedDevice?.ip ? check : nil }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(verbatim: state.selectedDevice?.name ?? tr("No TV chosen")).font(.system(size: 12, weight: .medium))
                    .lineLimit(1).truncationMode(.middle)
                Spacer(minLength: 8)
                if busy { BusyMark() }
                Button(tr(ConnectionCheckText.title)) { run() }.controlSize(.small).disabled(busy || state.selectedDevice == nil)
            }
            if let c = shown {
                ForEach(c.lines, id: \.step) { l in
                    HStack(alignment: .firstTextBaseline, spacing: 6) {
                        Image(systemName: Self.symbol(l.result)).font(.system(size: 10.5)).foregroundStyle(Self.tint(l.result)).frame(width: 14)
                            .accessibilityHidden(true)
                        Text(tr(ConnectionCheckText.caption(l.step))).foregroundStyle(.secondary).fixedSize()
                        Spacer(minLength: 8)
                        Text(tr(l.text)).multilineTextAlignment(.trailing).fixedSize(horizontal: false, vertical: true)
                    }
                    .font(.system(size: 11.5))
                    .accessibilityElement(children: .combine)
                }
            }
        }
        .padding(.horizontal, 14).padding(.top, 4).padding(.bottom, 7)
    }

    private func run() {
        busy = true
        Task { check = await state.checkConnection(); busy = false }
    }
    private static func symbol(_ r: ConnectionCheck.Result) -> String {
        switch r {
        case .ok: return "checkmark.circle.fill"
        case .failed: return "xmark.circle.fill"
        case .ask: return "exclamationmark.circle.fill"
        case .none, .skipped: return "minus.circle"
        }
    }
    private static func tint(_ r: ConnectionCheck.Result) -> Color {
        switch r {
        case .ok: return .green
        case .failed: return .red
        case .ask: return .orange
        case .none, .skipped: return .secondary
        }
    }
}

enum ConnectionCheckRU {
    static let exact: [String: String] = [
        ConnectionCheckText.title: "Проверить подключение",
        "Network": "Сеть", "Connected": "Подключено", "TV on the network": "ТВ в сети", "Pairing": "Связь",
        ConnectionCheckText.answers: "Отвечает",
        ConnectionCheckText.noPort: "ТВ в сети, но пульт пока не отвечает.",
        ConnectionCheckText.noRemote: "Нет у этого ТВ",
        ConnectionCheckText.notPaired: "Свяжите FlingPort с ТВ: на его экране появится код.",
        ConnectionCheckText.notAllowed: "Нужно подтверждение на ТВ",
        ConnectionCheckText.adb: "Работает по ADB",
        ConnectionCheckText.adbAway: "Сейчас недоступно",
        ConnectionCheckText.skipped: "Не проверено",
    ]
}
