// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import UserNotifications
import FlingKit

/// Port: the Windows / Linux toasts ("Now on TV: …", queue messages) as macOS notifications.
/// Permission is asked the first time something is posted.
@MainActor
final class Notifier: NSObject, UNUserNotificationCenterDelegate {
    static let shared = Notifier()

    /// UNUserNotificationCenter traps without a bundle (`swift run`, tests).
    private var center: UNUserNotificationCenter? {
        Bundle.main.bundleIdentifier == nil ? nil : UNUserNotificationCenter.current()
    }
    private var asked = false

    func post(_ body: String) {
        post(title: "Flingport", body: body, picture: nil)
    }

    /// Port (as on the PC): the "new video on the TV" notice — the video's name as the title,
    /// channel / app as the text, its cover or the playing app's icon as the picture.
    func post(_ notice: TrackNotice) {
        post(title: notice.title, body: notice.detail.isEmpty ? tr("Now on TV") : notice.detail,
             picture: notice.picture)
    }

    private func post(title: String, body: String, picture: TrackNotice.Picture?) {
        guard let center else { NSLog("Flingport: %@ — %@", title, body); return }
        center.delegate = self
        let send: () -> Void = {
            Task { @MainActor in
                let c = UNMutableNotificationContent()
                c.title = title
                c.body = body
                if let picture, let file = await Self.attachmentFile(picture),
                   let a = try? UNNotificationAttachment(identifier: "picture", url: file) {
                    c.attachments = [a]
                }
                try? await center.add(UNNotificationRequest(identifier: UUID().uuidString, content: c, trigger: nil))
            }
        }
        if asked { send(); return }
        asked = true
        center.requestAuthorization(options: [.alert, .sound]) { ok, _ in if ok { send() } }
    }

    /// A copy the notification may keep (the system moves an attachment's file into its own
    /// store): the cover fetched (a few seconds at most, else no picture), or the icon file copied.
    private static func attachmentFile(_ picture: TrackNotice.Picture) async -> URL? {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("FlingportNotice", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        switch picture {
        case .cover(let url):
            guard url.scheme == "https" else { return nil }
            var req = URLRequest(url: url)
            req.timeoutInterval = 4
            guard let (data, resp) = try? await URLSession.shared.data(for: req),
                  (resp as? HTTPURLResponse)?.statusCode == 200, data.count > 0, data.count < 4_000_000
            else { return nil }
            let ext = url.pathExtension.isEmpty ? "jpg" : url.pathExtension
            let file = dir.appendingPathComponent(UUID().uuidString).appendingPathExtension(ext)
            return (try? data.write(to: file)) == nil ? nil : file
        case .appIcon(let url):
            guard url.isFileURL else { return nil }
            let ext = url.pathExtension.isEmpty ? "png" : url.pathExtension
            let file = dir.appendingPathComponent(UUID().uuidString).appendingPathExtension(ext)
            return (try? FileManager.default.copyItem(at: url, to: file)) == nil ? nil : file
        }
    }

    /// Flingport is a menu-bar app, always "active": show banners anyway.
    nonisolated func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                            withCompletionHandler done: @escaping (UNNotificationPresentationOptions) -> Void) {
        done([.banner, .list])
    }
}
