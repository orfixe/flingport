// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import SwiftUI
import FlingKit

/// Port (as on Android / PC 0.10.8): the panel's error line, with the error's fix as a button
/// in it (Retry, Reconnect, Pair again, Choose TV). While the remote connects again by itself
/// it says so in grey, and after 5 s of that a "Reconnect" button joins it.
struct TVStatusLine: View {
    @ObservedObject var state: AppState

    var body: some View {
        if let error = state.lastError, !pinEntryShowsIt(error) {
            line(error, progress: TVConnectionText.isProgressNote(error), fix: state.errorFix)
        } else if state.tvLink == .offline, let tv = state.selectedDevice {
            OfflineLine(state: state, tv: tv)   // port: what to do about it, not only that it is so
        } else if state.tvLink == .connecting {
            // re-checked every second: the button joins after 5 s
            TimelineView(.periodic(from: .now, by: 1)) { context in
                line(TVLinkState.connectingText, progress: true,
                     fix: state.offersReconnect(now: context.date) ? .reconnect : nil)
            }
        }
    }

    /// The pairing code field says "doesn't match" itself, right under the code.
    private func pinEntryShowsIt(_ error: String) -> Bool {
        error == TVConnectionText.wrongPIN && (state.tvPairing == .waitingForPIN || state.tvPairing == .verifying)
    }

    private func line(_ text: String, progress: Bool, fix: TVFix?) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            // Port: errors red, "…in progress" notes grey (as on Windows / Linux)
            Text(tr(text))
                .font(.system(size: 10.5))
                .foregroundStyle(progress ? Color.secondary : Color.red)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: .infinity, alignment: .leading)
            if let fix { FixButton(state: state, fix: fix) }
        }
        .padding(.horizontal, 14).padding(.vertical, 4)
    }
}

/// The fix itself: a small bordered button; "Choose TV" lists the known TVs.
private struct FixButton: View {
    @ObservedObject var state: AppState
    let fix: TVFix

    var body: some View {
        Group {
            if fix == .chooseTV && !state.devices.isEmpty {
                Menu(tr(fix.title)) {
                    ForEach(state.devicesByKind) { device in
                        Button(state.chooserLabel(device, translate: { tr($0) })) {
                            Task { await state.select(device: device) }
                        }
                    }
                }
                .menuStyle(.borderlessButton)
                .fixedSize()
            } else {
                Button(tr(fix.title)) { Task { await state.perform(fix) } }
                    .buttonStyle(.bordered)
            }
        }
        .controlSize(.small)
        .font(.system(size: 10.5, weight: .medium))
        .accessibilityHint(tr("Fixes the problem above"))
    }
}

/// Port: the chosen TV doesn't answer — why that usually is, and what can be done from here:
/// wake it over the network, check again, or take another known TV.
private struct OfflineLine: View {
    @ObservedObject var state: AppState
    let tv: DeviceInfo
    @State private var busy = false

    var body: some View {
        let why = state.silence(of: tv.ip)
        VStack(alignment: .leading, spacing: 6) {
            if let why {
                VStack(alignment: .leading, spacing: 2) {
                    Text(trf("“{name}” isn't answering", ["name": tv.name])).fontWeight(.medium)
                    Text(tr(why.text)).foregroundStyle(.secondary)
                }
                .font(.system(size: 10.5)).fixedSize(horizontal: false, vertical: true)
            } else {
                Text(trf("“{name}” doesn't answer: it is off or asleep, or on another network.", ["name": tv.name]))
                    .font(.system(size: 10.5)).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            HStack(spacing: 6) {
                if why == .notAllowed {
                    Button(tr("Open")) { TVPicker.openLocalNetwork() }
                } else if why?.canWake != false {
                    Button(tr("Wake")) { run { await state.wakeTV() } }
                        .help(tr("Wake-on-LAN and Cast wake: works when the TV sleeps on this network"))
                }
                Button(tr("Check again")) { run {} }
                if state.devices.count > 1 {
                    Menu(tr("Other TV")) {
                        ForEach(state.devicesByKind.filter { $0.ip != tv.ip }) { d in
                            Button(state.chooserLabel(d, translate: { tr($0) })) { Task { await state.select(device: d) } }
                        }
                    }
                    .menuStyle(.borderlessButton).fixedSize()
                }
                if busy { ProgressView().controlSize(.mini) }
            }
            .controlSize(.small).font(.system(size: 10.5, weight: .medium)).disabled(busy)
        }
        .padding(.horizontal, 14).padding(.vertical, 5)
    }

    private func run(_ action: @escaping () async -> Void) {
        busy = true
        Task {
            await action()
            try? await Task.sleep(for: .seconds(2))
            await state.checkOnline(force: true)
            busy = false
        }
    }
}
