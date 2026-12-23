// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import SwiftUI
import FlingKit

/// Port: under the remote for Kodi, a DLNA renderer or a Fire TV — the Kodi login (asked once,
/// kept in the Keychain), what Kodi / the renderer plays now, and play / pause / stop / seek for
/// a renderer, which has no arrows (the remote's modes are hidden for it).
struct MediaTVRows: View {
    @ObservedObject var state: AppState
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if state.kodiLoginAsked { KodiLoginRows(state: state, wrong: state.kodiLoginWrong) }
            if let now = state.netTVPlaying { MediaPlayingRow(now: now) }
            if let caps = state.netTVCapabilities, caps.contains(.transport), !caps.contains(.dpad) { transport }
        }
    }

    private var transport: some View {
        HStack(spacing: 5) {
            KeyPill(symbol: "gobackward.10", label: "−10 s", state: state, code: 89)
            KeyPill(symbol: "playpause", label: "Play", state: state, code: 85)
            KeyPill(symbol: "stop", label: "Stop", state: state, code: 86)
            KeyPill(symbol: "goforward.10", label: "+10 s", state: state, code: 90)
        }
        .environment(\.layoutDirection, .leftToRight)                // back is on the left in Arabic too
    }
}

/// The login Kodi's web server asks for.
struct KodiLoginRows: View {
    let state: AppState, wrong: Bool
    @State private var user = "kodi"
    @State private var password = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(tr(wrong ? MediaTVText.kodiWrongLogin : MediaTVText.kodiLogin))
                .font(.system(size: 10.5)).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            TextField(tr("Login"), text: $user).accessibilityLabel(tr("Login"))
                .textFieldStyle(.roundedBorder).font(.system(size: 11.5))
            HStack(spacing: 6) {
                SecureField(tr("Password"), text: $password).accessibilityLabel(tr("Password"))
                    .textFieldStyle(.roundedBorder)
                    .onSubmit(signIn)
                Button(tr("Sign in"), action: signIn).fixedSize()
                    .disabled(user.trimmingCharacters(in: .whitespaces).isEmpty && password.isEmpty)
            }
            .font(.system(size: 11.5))
            Text(tr("Kept in the Keychain on this Mac."))
                .font(.system(size: 9.5)).foregroundStyle(.tertiary)
        }
    }

    private func signIn() {
        state.kodiLogin(user: user, password: password)
        password = ""
    }
}

/// What Kodi or a DLNA TV plays.
struct MediaPlayingRow: View {
    let now: MediaNowPlaying

    var body: some View {
        HStack(spacing: 6) {
            Image(systemName: now.playing == false ? "pause.fill" : "play.fill")
                .font(.system(size: 9)).foregroundStyle(.secondary)
            VStack(alignment: .leading, spacing: 1) {
                Text(now.title).font(.system(size: 11.5, weight: .semibold)).lineLimit(1)
                let sub = [now.subtitle, now.timeLine].filter { !$0.isEmpty }.joined(separator: " · ")
                if !sub.isEmpty {
                    Text(sub).font(.system(size: 10)).foregroundStyle(.secondary).lineLimit(1)
                }
            }
        }
        .help([now.title, now.subtitle].filter { !$0.isEmpty }.joined(separator: "\n"))
    }
}
