// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import SwiftUI
import FlingKit

/// Port (PC panel 0.10.7): the unpaired TV's rows — the hint, "Turn TV On", "Pair with TV" and
/// "Not needed" beside it, which hides the offer for this TV (pairing stays in the footer's TVs
/// menu, "Pair with TV…"). With no TV chosen there is nothing to pair with or to turn on.
/// A TV that forgot this Mac shows "Pair with TV" anyway: its error line says to press it.
/// What shows is decided by `PairOffer` (FlingKit/PanelLook.swift).
struct PairOfferRows: View {
    @ObservedObject var state: AppState
    @ObservedObject private var store = PairOfferStore.shared

    var body: some View {
        let offer = PairOffer.decide(device: state.selectedDevice?.ip, paired: state.tvPaired,
                                     declined: store.declined,
                                     forgot: state.lastError == TVConnectionText.forgotten,
                                     hasRemote: state.selectedDevice.flatMap { state.hasRemotePort[$0.ip] })
        if offer.showsOffer {
            VStack(alignment: .leading, spacing: 0) {
                if offer.showsWake {
                    Text(tr("Pair once with the TV to unlock apps, the d-pad, and typing."))
                        .font(.system(size: 11)).foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.horizontal, 14).padding(.top, 10).padding(.bottom, 6)
                    MenuRow(title: "Turn TV On", icon: "power") { Task { await state.wakeTV() } }
                }
                if offer.showsPair {
                HStack(spacing: 4) {
                    MenuRow(title: "Pair with TV", icon: "dot.radiowaves.left.and.right", accented: true) {
                        Task { await state.startTVPairing() }
                    }
                    if offer.showsNotNeeded, let ip = state.selectedDevice?.ip {
                        Button(tr("Not needed")) { store.decline(ip) }
                            .buttonStyle(.borderless)
                            .font(.system(size: 11))
                            .foregroundStyle(.secondary)
                            .help(tr("Don't offer pairing for this TV. You can pair later: “Pair with TV…” in the TVs menu below."))
                            .padding(.trailing, 14)
                    }
                }
                }
            }
            .padding(.bottom, 4)
        }
    }
}

/// The TVs whose pairing offer "Not needed" hid (UserDefaults, see `PairOffer`).
@MainActor
final class PairOfferStore: ObservableObject {
    static let shared = PairOfferStore()
    @Published private(set) var declined = PairOffer.declined()

    func decline(_ ip: String) {
        PairOffer.decline(ip)
        declined = PairOffer.declined()
    }

    /// The footer's "Pair with TV…": the offer comes back for this TV, and pairing starts.
    func pair(_ state: AppState) {
        if let ip = state.selectedDevice?.ip {
            PairOffer.undecline(ip)
            declined = PairOffer.declined()
        }
        Task { await state.startTVPairing() }
    }

    /// Whether the footer's menu needs "Pair with TV…" (the offer is hidden for this TV).
    func hidden(for state: AppState) -> Bool {
        guard let ip = state.selectedDevice?.ip, !state.tvPaired else { return false }
        return declined.contains(ip)
    }
}
