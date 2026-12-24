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
            StatusLine(state: state, text: error, progress: TVConnectionText.isProgressNote(error), fix: state.errorFix)
        } else if state.tvLink == .offline, let tv = state.selectedDevice {
            OfflineLine(state: state, tv: tv)   // port: what to do about it, not only that it is so
                .id(tv.ip)                      // the check of the TV before isn't this one's
        } else if state.tvLink == .connecting, case .connecting(let since) = state.tvLinkPhase {
            ConnectingLine(state: state, since: since)
        } else if state.tvLink == .stalled {
            StatusLine(state: state, text: TVConnectionText.timeout, progress: true, fix: .retry)
        }
    }

    /// The pairing code field says "doesn't match" itself, right under the code.
    private func pinEntryShowsIt(_ error: String) -> Bool {
        error == TVConnectionText.wrongPIN && (state.tvPairing == .waitingForPIN || state.tvPairing == .verifying)
    }
}

/// Port (TVKeepAsk, as the PC's line for a setting of the person's TV): "Keep this TV reachable while it sleeps?", once for
/// each TV, in the panel when it opens. Only about the chosen TV, while its ADB is up and the switch in Settings is on.
struct KeepAskLine: View {
    /// For the log: which button, and whether the panel had the keys then (a click on a panel left open on the screen).
    private static func pressed(_ button: String) -> String {
        let key = NSApp.keyWindow
        return "button \"\(button)\", the panel \(key?.level == .statusBar ? "is" : "is not") the key window, FlingPort \(NSApp.isActive ? "is" : "is not") in front"
    }

    @ObservedObject var state: AppState
    @ObservedObject var adb: ADBController
    @ObservedObject private var settings = PortSettings.shared

    var body: some View {
        if let asked = adb.keepQuestion, asked == state.selectedDevice?.ip, adb.isConnected, settings.keepTVNet {
            VStack(alignment: .leading, spacing: 6) {
                Text(tr(TVKeepAsk.title)).font(.system(size: 11.5, weight: .semibold))
                    .fixedSize(horizontal: false, vertical: true)
                Text(tr(TVKeepAsk.text)).font(.system(size: 11)).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 8) {
                    Button(tr(TVKeepAsk.yes)) { adb.answerKeep(true, from: Self.pressed("Keep reachable")) }
                    Button(tr(TVKeepAsk.no)) { adb.answerKeep(false, from: Self.pressed("Leave as it is")) }
                }
                .controlSize(.small)
            }
            .padding(.horizontal, 14).padding(.vertical, 8)
            .frame(maxWidth: .infinity, alignment: .leading)
            .accessibilityElement(children: .contain)
        }
    }
}

/// "Connecting…"; after 5 s "Reconnect" joins it: one wait, not a look every second. The line is as high before.
struct ConnectingLine: View {
    let state: AppState
    let since: Date
    @State private var waited: Date?

    private var offers: Bool { waited == since || TVLinkState.offersReconnect(phase: .connecting(since: since)) }

    var body: some View {
        StatusLine(state: state, text: TVLinkState.connectingText, progress: true, fix: offers ? .reconnect : nil)
            .frame(minHeight: 24)
            .task(id: since) {
                let left = TVLinkState.reconnectOfferAfter - Date().timeIntervalSince(since)
                if left > 0 { try? await Task.sleep(for: .seconds(left)) }
                if !Task.isCancelled { waited = since }
            }
    }
}

struct StatusLine: View {
    let state: AppState
    let text: String, progress: Bool, fix: TVFix?

    var body: some View {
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
struct OfflineLine: View {
    @ObservedObject var state: AppState
    let tv: DeviceInfo
    enum Work { case wake, check }
    /// Its mark stands in the button pressed: beside the buttons it cut their words.
    @State var work: Work?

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
            ViewThatFits(in: .horizontal) {
                HStack(spacing: 6) { doing(why); others }
                VStack(alignment: .leading, spacing: 6) { HStack(spacing: 6) { doing(why) }; others }
            }
            .controlSize(.small).font(.system(size: 10.5, weight: .medium))
        }
        .padding(.horizontal, 14).padding(.vertical, 5)
    }

    @ViewBuilder private func doing(_ why: TVSilence?) -> some View {
        if why == .notAllowed {
            Button(tr("Open")) { TVPicker.openLocalNetwork() }
        } else if why?.canWake != false {
            button("Wake", .wake) { await state.wakeTV() }
                .help(tr("Wake-on-LAN and Cast wake: works when the TV sleeps on this network"))
        }
        button("Check again", .check) {}
    }

    /// Not shut while this TV is asked: another may be taken at once.
    @ViewBuilder private var others: some View {
        if state.devices.count > 1 {
            Menu(tr("Other TV")) {
                ForEach(state.devicesByKind.filter { $0.ip != tv.ip }) { d in
                    Button(state.chooserLabel(d, translate: { tr($0) })) { Task { await state.select(device: d) } }
                }
            }
            .menuStyle(.borderlessButton).fixedSize()
        }
    }

    private func button(_ title: String, _ its: Work, _ action: @escaping () async -> Void) -> some View {
        Button { run(its, action) } label: {
            Text(tr(title)).lineLimit(1).opacity(work == its ? 0 : 1)
                .overlay { if work == its { BusyMark().scaleEffect(0.75) } }
        }
        .accessibilityLabel(tr(title)).accessibilityValue(work == its ? tr("Working…") : "")
        .disabled(work != nil)
    }

    private func run(_ its: Work, _ action: @escaping () async -> Void) {
        work = its
        Task {
            await action()
            try? await Task.sleep(for: .seconds(2))
            await state.checkOnline(force: true)
            work = nil
        }
    }
}
