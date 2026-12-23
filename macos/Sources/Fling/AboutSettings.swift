// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port: Settings → About, as the PC's (fling_settings.py, _page_about): the icon, the name, the
/// version and build, "Check for updates", the authors of the original Fling, the licence, links.
/// The check only tells and links to the release page: updating is the installer's work.
struct AboutSettings: View {
    /// What the check found; nil before the first press.
    enum Status: Equatable { case checking, done(UpdateCheck.Outcome) }

    @State private var status: Status?

    /// `status`: a state to draw at once (the pictures: ShotHarness).
    init(status: Status? = nil) { _status = State(initialValue: status) }

    static let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
    static let build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? ""

    /// "Version 0.13.6 (66)"; a build run outside the app bundle has no version.
    static var versionLine: String {
        guard !version.isEmpty else { return tr("Development build") }
        return tr("Version ") + version + (build.isEmpty ? "" : " (\(build))")
    }

    var body: some View {
        Form {
            Section {
                HStack(alignment: .top, spacing: 16) {
                    Image(nsImage: NSApp.applicationIconImage)
                        .resizable().interpolation(.high).frame(width: 72, height: 72)
                        .accessibilityHidden(true)
                    VStack(alignment: .leading, spacing: 3) {
                        Text(verbatim: "FlingPort").font(.system(size: 24, weight: .bold))
                        Text(Self.versionLine).font(.system(size: 12)).foregroundStyle(.secondary)
                            .textSelection(.enabled)
                        Text(tr("Videos and tabs on the TV, its remote on your Mac."))
                            .font(.system(size: 12.5)).padding(.top, 4)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                .padding(.vertical, 4)
            }
            Section {
                HStack(spacing: 12) {
                    Button(tr("Check for updates")) { check() }
                        .disabled(status == .checking)
                    if status == .checking { ProgressView().controlSize(.small) }
                    VStack(alignment: .leading, spacing: 2) { statusLine }
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 0)
                }
            }
            Section(tr("Authors")) {
                Text(tr("© 2026 orfixe and the Fling port contributors"))
                Text(Self.original).fixedSize(horizontal: false, vertical: true)
                Text(tr("MIT License, for the code of this port.")).foregroundStyle(.secondary)
                HStack(spacing: 14) {
                    link("License", UpdateCheck.web + "/blob/main/LICENSE")
                    link("Third-party notices", UpdateCheck.web + "/blob/main/THIRD-PARTY-NOTICES.md")
                    link("Credits", UpdateCheck.web + "/blob/main/CREDITS.md")
                }
            }
            Section(tr("Links")) {
                HStack(spacing: 14) {
                    link("Source code", UpdateCheck.web)
                    link("Report a problem", UpdateCheck.web + "/issues")
                    link("Releases", UpdateCheck.web + "/releases")
                    link("What's new", UpdateCheck.web + "/blob/main/CHANGELOG.md")
                }
            }
        }
        .formStyle(.grouped)
        .onAppear { if ShotHarness.checksUpdatesAtOnce { check() } }
    }

    /// One calm line beside the button, whatever the check found: no alert, also without a network.
    @ViewBuilder private var statusLine: some View {
        switch status {
        case nil: EmptyView()
        case .checking: Text(tr("Checking for updates…")).foregroundStyle(.secondary)
        case .done(.latest): Text(tr("You have the latest version.")).foregroundStyle(.secondary)
        case .done(.newer(let version, let page)):
            Text(tr("Version available: ") + version)
            Link(tr("Open the release page"), destination: page).lookLink()
        case .done(.offline): Text(tr("GitHub can't be reached. Try again later.")).foregroundStyle(.secondary)
        case .done(.failed): Text(tr("Couldn't check. Open “Releases” below.")).foregroundStyle(.secondary)
        }
    }

    private func check() {
        status = .checking
        Task {
            let outcome = await UpdateCheck.check(mine: Self.version)
            await MainActor.run { status = .done(outcome) }
        }
    }

    private func link(_ title: String, _ address: String) -> some View {
        Link(tr(title), destination: URL(string: address)!).lookLink()
    }

    /// "The original Fling for macOS was made by Damion Rashford and Tatiana", the names as links.
    private static var original: AttributedString {
        let people = [("{a}", "Damion Rashford", "https://github.com/damionrashford"),
                      ("{b}", "Tatiana", "https://github.com/tatianathevisionary")]
        var text = AttributedString(tr("The original Fling for macOS was made by {a} and {b}"))
        for (mark, name, address) in people {
            guard let range = text.range(of: mark) else { continue }
            var linked = AttributedString(name)
            linked.link = URL(string: address)
            text.replaceSubrange(range, with: linked)
        }
        var repo = AttributedString("github.com/tatianathevisionary/fling")
        repo.link = URL(string: "https://github.com/tatianathevisionary/fling")
        return text + AttributedString(Lang.current == "ar" ? " \u{200F}· " : " · ") + repo        // between two Latin names it stood on the wrong side
    }
}

/// Settings → About, in Russian: the PC's words.
enum AboutRU {
    static let exact: [String: String] = [
        "About": "О программе",
        "Version ": "Версия ",
        "Development build": "Сборка для разработки",
        "Check for updates": "Проверить обновления",
        "Checking for updates…": "Проверяю…",
        "You have the latest version.": "У вас последняя версия.",
        "Version available: ": "Доступна версия ",
        "Open the release page": "Открыть страницу выпуска",
        "GitHub can't be reached. Try again later.": "Нет связи с GitHub. Попробуйте позже.",
        "Couldn't check. Open “Releases” below.": "Проверить не удалось. Откройте «Выпуски» ниже.",
        "Authors": "Авторы",
        "© 2026 orfixe and the Fling port contributors": "© 2026 orfixe и участники порта Fling",
        "The original Fling for macOS was made by {a} and {b}": "Оригинальный Fling для macOS создали {a} и {b}",
        "MIT License, for the code of this port.": "Лицензия MIT — для кода этого порта.",
        "License": "Лицензия",
        "Third-party notices": "Сторонние компоненты",
        "Credits": "Благодарности",
        "Links": "Ссылки",
        "Source code": "Исходный код",
        "Report a problem": "Сообщить о проблеме",
        "Releases": "Выпуски",
        "What's new": "Что нового",
    ]
}
