// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import UniformTypeIdentifiers
import FlingKit

/// Port: the key vault at start, before a TV or adb is asked.
enum KeysGlue {
    @MainActor static func start() {
        guard let vault = KeyVault.standard else { return }
        vault.copyADBKey()
        vault.offerADBKeys()
        guard vault.unreadable else { return }
        let a = NSAlert()
        a.alertStyle = .warning
        a.messageText = tr(KeysText.unreadable)
        a.informativeText = tr(KeysText.unreadableMore)
        a.addButton(withTitle: tr("Restore"))
        a.addButton(withTitle: tr("Later"))
        NSApp.activate(ignoringOtherApps: true)
        if a.runModal() == .alertFirstButtonReturn { vault.repair() }
    }
}

enum KeysText {
    static let unreadable = "Flingport can't read its saved TV keys."
    static let unreadableMore = "The file is kept. Restore sets it aside and takes the keys saved by earlier versions; TVs paired since then will ask again."
    static let badIdentity = "This Mac's key for Android TV can't be read."
    static let badIdentityMore = "The file is kept. Restore sets it aside and takes the copy of an earlier version; without one, pair the TVs again."
    static let about = "TVs that let this Mac in. Flingport recognises them at a new address and doesn't ask again."
    static let storage = "Kept on this Mac in files only your user account can read. Kodi logins are in the Keychain."
    static let file = "The file has everything needed to control these TVs. It is encrypted with your passphrase; Kodi logins aren't in it."
    static let wrong = "Wrong passphrase, or the file was changed."
    static let notAFile = "This isn't a Flingport key file, or it is damaged."
    static let newer = "This file is from a newer Flingport. Update Flingport on this Mac."
    static let tooBig = "This file is too big for a key file."
    static let short = "The passphrase needs at least 8 characters."
    static let notSame = "The passphrases differ."
    static let nothing = "No keys to export yet."
    static let notSaved = "The keys couldn't be saved. Check the free space on the disk and try again."
    static let failed = "That didn't work. Try again."
    static let adbLater = "ADB keys work after Flingport restarts."

    static func of(_ error: Error) -> String {
        switch error {
        case KeyFile.Failure.wrongPassphraseOrChanged: return wrong
        case KeyFile.Failure.notAKeyFile: return notAFile
        case KeyFile.Failure.newerVersion: return newer
        case KeyFile.Failure.tooBig: return tooBig
        case KeyFile.Failure.shortPassphrase: return short
        case KeyVault.TransferError.nothingToExport: return nothing
        case KeyVault.TransferError.notSaved: return notSaved
        case KeyVault.TransferError.unreadable: return unreadable
        case ATVError.certificateFailure: return badIdentity
        default: return failed
        }
    }
}

@MainActor
final class KeysModel: ObservableObject {
    enum Step: Equatable, Identifiable {
        case export
        case open(URL)
        var id: String { self == .export ? "export" : "open" }
    }

    @Published var tvs: [VaultTV] = []
    @Published var kodi: [String] = []
    @Published var adbKeys = 0
    @Published var step: Step?
    @Published var busy = false
    @Published var error: String?
    @Published var done: String?
    @Published var unreadable = false
    @Published var badIdentity = false

    private let vault = KeyVault.standard

    func reload() {
        guard let vault else { return }
        vault.copyADBKey()
        tvs = vault.tvs.sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
        adbKeys = vault.adbKeys().count
        kodi = KeychainKodiLogins().hosts()
        unreadable = vault.unreadable
        Task {
            badIdentity = await Task.detached { ATVCertificateStore.shared.identityUnreadable }.value
        }
    }

    private func changed() {
        reload()
        PortServices.shared.state?.keysChanged()
    }

    func restore() {
        vault?.repair()
        changed()
    }

    func restoreIdentity() {
        Task {
            await Task.detached { ATVCertificateStore.shared.repairIdentity() }.value
            changed()
        }
    }

    func forget(_ tv: VaultTV) {
        guard confirm(String(format: tr("Forget the keys of %@?"), title(tv)),
                      tr("The TV will ask to allow this Mac again."), button: tr("Forget")) else { return }
        vault?.forget(tv.id)
        changed()
    }

    func forgetKodi(_ ip: String) {
        guard confirm(String(format: tr("Forget the keys of %@?"), "Kodi · \(ip)"),
                      tr("Kodi will ask for its login again."), button: tr("Forget")) else { return }
        KeychainKodiLogins().remove(for: ip)
        reload()
    }

    func title(_ tv: VaultTV) -> String {
        tv.name.isEmpty ? (tv.addresses.first ?? tr("TV")) : tv.name
    }

    // MARK: - export, import

    func startExport() { clear(); step = .export }

    func startImport() {
        clear()
        let p = NSOpenPanel()
        if let type = UTType(filenameExtension: KeyFile.fileExtension) { p.allowedContentTypes = [type] }
        p.allowsMultipleSelection = false
        guard p.runModal() == .OK, let url = p.url else { return }
        step = .open(url)
    }

    private func clear() { error = nil; done = nil }

    func export(_ passphrase: String) async {
        guard let vault else { return }
        busy = true
        defer { busy = false }
        error = nil
        do {
            let data = try await Task.detached(priority: .userInitiated) { try vault.export(passphrase: passphrase) }.value
            step = nil
            let p = NSSavePanel()
            if let type = UTType(filenameExtension: KeyFile.fileExtension) { p.allowedContentTypes = [type] }
            p.nameFieldStringValue = "Flingport.\(KeyFile.fileExtension)"
            guard p.runModal() == .OK, let url = p.url else { return }
            do {
                try data.write(to: url, options: .atomic)
                done = tr("The keys are in the file.")
            } catch {
                self.error = tr(KeysText.notSaved)
            }
        } catch {
            self.error = tr(KeysText.of(error))
        }
    }

    func take(_ url: URL, _ passphrase: String) async {
        guard let vault else { return }
        busy = true
        defer { busy = false }
        error = nil
        do {
            let read = try await Task.detached(priority: .userInitiated) { () -> (KeyBundle, [String]) in
                let size = try url.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0
                guard size <= KeyFile.maxFile else { throw KeyFile.Failure.tooBig }
                let bundle = try KeyVault.read(try Data(contentsOf: url), passphrase: passphrase)
                return (bundle, vault.differing(bundle))
            }.value
            step = nil
            var replace = false
            if !read.1.isEmpty {
                guard let answer = askReplace(read.1) else { return }
                replace = answer
            }
            let result = try vault.take(read.0, replace: replace)
            vault.offerADBKeys()
            done = String(format: tr("TVs in the file: %d."), result.tvs)
            if result.adbKeys > 0 { done = (done ?? "") + " " + tr(KeysText.adbLater) }
            changed()
        } catch {
            self.error = tr(KeysText.of(error))
        }
    }

    /// true = the file's keys, false = the ones here, nil = no import.
    private func askReplace(_ names: [String]) -> Bool? {
        let a = NSAlert()
        a.messageText = tr("These TVs already have other keys here:")
        a.informativeText = names.joined(separator: "\n")
        a.addButton(withTitle: tr("Keep mine"))
        a.addButton(withTitle: tr("Replace"))
        a.addButton(withTitle: tr("Cancel"))
        switch a.runModal() {
        case .alertFirstButtonReturn: return false
        case .alertSecondButtonReturn: return true
        default: return nil
        }
    }

    private func confirm(_ title: String, _ text: String, button: String) -> Bool {
        let a = NSAlert()
        a.messageText = title
        a.informativeText = text
        a.addButton(withTitle: button)
        a.addButton(withTitle: tr("Cancel"))
        return a.runModal() == .alertFirstButtonReturn
    }
}

/// Settings → Keys: which TVs know this Mac, forget one, a file for another computer or phone.
struct KeysSettings: View {
    @StateObject private var m = KeysModel()

    var body: some View {
        Form {
            if m.unreadable { problem(KeysText.unreadable, KeysText.unreadableMore) { m.restore() } }
            if m.badIdentity { problem(KeysText.badIdentity, KeysText.badIdentityMore) { m.restoreIdentity() } }
            Section {
                grey(KeysText.about)
                if m.tvs.isEmpty && m.kodi.isEmpty { Text(tr("No TVs yet")).foregroundStyle(.secondary) }
                ForEach(m.tvs) { tv in row(m.title(tv), detail(tv)) { m.forget(tv) } }
                ForEach(m.kodi, id: \.self) { ip in row("Kodi", "\(ip) · \(tr("login"))") { m.forgetKodi(ip) } }
                if m.adbKeys > 0 { LabeledContent(tr("ADB keys"), value: "\(m.adbKeys)") }
                grey(KeysText.storage)
            }
            Section {
                HStack {
                    Button(tr("Export…")) { m.startExport() }
                        .disabled(m.tvs.isEmpty && m.adbKeys == 0)
                    Button(tr("Import…")) { m.startImport() }
                }
                .disabled(m.busy || m.unreadable)
                grey(KeysText.file)
                if let done = m.done { Text(done).font(.system(size: 11)) }
                if m.step == nil, let error = m.error { Text(error).font(.system(size: 11)).foregroundStyle(.red) }
            }
        }
        .formStyle(.grouped)
        .onAppear { m.reload() }
        .sheet(item: $m.step) { step in PassphraseSheet(m: m, step: step) }
    }

    private func grey(_ text: String) -> some View {
        Text(tr(text)).font(.system(size: 11)).foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
    }

    private func problem(_ title: String, _ more: String, fix: @escaping () -> Void) -> some View {
        Section {
            Label(tr(title), systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
            grey(more)
            Button(tr("Restore"), action: fix)
        }
    }

    private func row(_ title: String, _ detail: String, forget: @escaping () -> Void) -> some View {
        HStack {
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                Text(detail).font(.system(size: 11)).foregroundStyle(.secondary)
            }
            Spacer()
            Button(tr("Forget"), action: forget)
        }
    }

    private func detail(_ tv: VaultTV) -> String {
        let kinds = tv.secrets.map { secret -> String in
            switch secret {
            case .remote: return tr("Android TV remote")
            case .samsung: return "Samsung"
            case .lg: return "LG"
            }
        }
        return (kinds + tv.addresses).joined(separator: " · ")
    }
}

private struct PassphraseSheet: View {
    @ObservedObject var m: KeysModel
    let step: KeysModel.Step
    @State private var first = ""
    @State private var second = ""

    private var exporting: Bool { step == .export }

    /// What is wrong with what was typed, nil when it can go.
    private var hint: String? {
        guard exporting else { return nil }
        if !KeyFile.longEnough(first) { return KeysText.short }
        return first == second ? nil : KeysText.notSame
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(tr(exporting ? "Passphrase for the file" : "The file's passphrase")).font(.headline)
            SecureField(tr("Passphrase"), text: $first)
            if exporting { SecureField(tr("Once more"), text: $second) }
            if let error = m.error {
                Text(error).font(.system(size: 11)).foregroundStyle(.red)
            } else if let hint, !first.isEmpty {
                Text(tr(hint)).font(.system(size: 11)).foregroundStyle(.secondary)
            }
            HStack {
                if m.busy { ProgressView().controlSize(.small) }
                Spacer()
                Button(tr("Cancel")) { m.error = nil; m.step = nil }
                    .keyboardShortcut(.cancelAction)
                Button(tr(exporting ? "Export…" : "Import")) { go() }
                    .keyboardShortcut(.defaultAction)
                    .disabled(first.isEmpty || hint != nil)
            }
            .disabled(m.busy)
        }
        .textFieldStyle(.roundedBorder)
        .padding(16)
        .frame(width: 340)
    }

    private func go() {
        let passphrase = first
        Task {
            switch step {
            case .export: await m.export(passphrase)
            case .open(let url): await m.take(url, passphrase)
            }
        }
    }
}
