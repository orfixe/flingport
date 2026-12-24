// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import FlingKit
import SwiftUI

/// Port: the app's one ClimateHub. `didChange` is posted on the main thread after every new reading;
/// ask hub.snapshot() for the data. Nothing runs before the first call.
enum Climate {
    static let didChange = Notification.Name("FlingPortClimateDidChange")
    static let settings = ClimateSettings()
    static let hub = ClimateHub(changed: {
        DispatchQueue.main.async { NotificationCenter.default.post(name: Climate.didChange, object: nil) }
    }, load: { try Climate.settings.provider() })
}

/// Port: the Climate window (fling_climate_ui.py, plus Shortcuts). ClimateWindow.show() opens it, from
/// Settings → Mini apps and for flingport.climate.setup().
@MainActor
enum ClimateWindow {
    private static var window: NSWindow?
    private static var model: ClimateModel?

    static func show() {
        if let window {
            if !window.isVisible && !window.isMiniaturized { model?.load() }       // closed before: what is true now
        } else {
            let m = ClimateModel()
            model = m
            let w = NSWindow(contentViewController: NSHostingController(rootView: ClimateView(model: m).look()))
            w.title = tr("Climate")
            w.styleMask = [.titled, .closable, .miniaturizable]
            w.isReleasedWhenClosed = false
            w.center()
            window = w
        }
        NSApp.activate(ignoringOtherApps: true)
        window?.makeKeyAndOrderFront(nil)
    }
}

enum ClimateText {
    static let intro = "The room temperature and the thermostat, shown by the Climate mini app."
    static let http = "This address isn't encrypted (http): people on your network could see the token."
    static let tokenHelp = "Made in Home Assistant: your profile → Security → Long-lived access tokens."
    static let tokenOnce = "Press “Create token” there and copy it at once: it is shown only one time."
    static let tokenKept = "The token and the address are kept in this Mac's login Keychain, as “Flingport · Climate”, and are sent only to the address you enter."
    static let found = "Thermostats found: {n}, sensors: {m}."
    static let silent = "no reading"
    static let tokenSaved = "The token is saved. Paste a new one to replace it."
    static let needToken = "Paste the token for this address."
    static let sensorHelp = "With one thermostat, the sensor's values show on it; otherwise on their own."
    static let nothing = "Connected, but Home Assistant has no thermostats and no temperature or humidity sensors."
    static let pickOne = "Turn on a thermostat or choose a sensor."
    static let saved = "Saved. The temperature will show in the mini app."
    static let forgotten = "The climate settings and the token are deleted from this Mac. You can revoke the token in your Home Assistant profile."
    static let notForgotten = "The Keychain didn't let FlingPort delete the token. Press Forget again, and allow it if the Keychain asks."
    static let readHelp = "It must end with the temperature as text, such as 21.5 °C. The mini app's README explains JSON with the humidity and the target."
    static let setHelp = "Gets the new target as its input, for example 22.5."
    static let shortcutsFail = "The list of shortcuts can't be read. Open the Shortcuts app once and try again."

    static func error(_ code: ClimateError.Code) -> String {
        switch code {
        case .address: return "That doesn't look like an address. Example: http://homeassistant.local:8123"
        case .insecure: return "This address is outside the home network: it needs https://, or the token would travel unencrypted."
        case .unreachable: return "Home Assistant doesn't answer. Check the address and the port (usually :8123), and that this Mac is on the same network and may look for devices on it (System Settings → Privacy & Security → Local Network)."
        case .tls: return "No secure connection: the system doesn't trust the certificate, or this address needs http://."
        case .redirect: return "This address redirects to another one. Enter the one that stays in the browser's address bar."
        case .starting: return "Home Assistant is starting or has failed. Wait a minute and test again."
        case .auth: return "Home Assistant didn't accept the token. Make a new one in the profile and paste all of it."
        case .blocked: return "Home Assistant blocked this Mac after failed logins. Remove its address from ip_bans.yaml and restart Home Assistant."
        case .busy: return "Home Assistant asks to wait. Try again in a minute."
        case .locked: return "The Keychain didn't give or take the token. Paste it again, and allow FlingPort if the Keychain asks."
        case .shortcut: return "Choose a shortcut that exists; its name can't begin with a dash."
        case .output: return "The shortcut ran, but gave no temperature. Its last action must output text with a number."
        case .unavailable, .refused, .invalid: return "The shortcut didn't finish. Run it once in the Shortcuts app and allow what it asks for."
        case .notHA, .missing: return "Something other than Home Assistant answers at this address. Check the address and the port (usually :8123)."
        }
    }
}

@MainActor
final class ClimateModel: ObservableObject {
    @Published var kind = ClimateSettings.Kind.homeAssistant { didSet { if kind != oldValue { edited() } } }
    @Published var url = "" { didSet { if url != oldValue { edited() } } }
    @Published var token = "" { didSet { if token != oldValue { edited() } } }
    @Published var readShortcut = "" { didSet { if readShortcut != oldValue { edited() } } }
    @Published var setShortcut = "" { didSet { if setShortcut != oldValue { unsaved() } } }
    @Published private(set) var shortcuts: [String] = []
    @Published private(set) var choices: ClimateChoices?      // of the last good test
    @Published var on: Set<String> = [] { didSet { if on != oldValue { unsaved() } } }
    @Published var temperature = "" { didSet { if temperature != oldValue { unsaved() } } }
    @Published var humidity = "" { didSet { if humidity != oldValue { unsaved() } } }
    @Published private(set) var tested = false                // the test of what is in the form was good
    @Published private(set) var busy = false
    @Published private(set) var hasToken = false
    @Published private(set) var canForget = false
    @Published private(set) var status = ""                   // already translated
    @Published private(set) var bad = false

    private let settings: ClimateSettings
    private let listed: () async throws -> [String]
    private var filling = false                               // the form is filled in by the test itself
    private var run = 0                                       // the test that counts; older answers are dropped
    private var login: (url: String, token: String)?          // what the good test used

    init(settings: ClimateSettings = Climate.settings, listed: @escaping () async throws -> [String] = { try await ShortcutsClimate.available() }) {
        self.settings = settings
        self.listed = listed
        load()
    }

    #if DEBUG
    /// ShotFit: a good test's answer, and the words under it.
    func show(_ found: ClimateChoices?, _ text: String) {
        choices = found
        say(text)
    }
    func show(_ code: ClimateError.Code) {
        choices = nil
        fail(ClimateError(code))
    }
    #endif

    /// Worth a warning: http to another machine. Not to this Mac itself (a Home Assistant in a container
    /// here), where nobody on the network sees the token.
    var plainHTTP: Bool {
        guard let clean = try? ClimateProto.cleanURL(url), clean.hasPrefix("http:"),
              let host = URLComponents(string: clean)?.host else { return false }
        return !ClimateProto.isThisMac(host)
    }

    private func edited() {
        if filling { return }
        run += 1
        busy = false
        tested = false
        choices = nil
        login = nil
        say("")
    }

    /// "Saved" is no longer true.
    private func unsaved() {
        if status == tr(ClimateText.saved) { say("") }
    }

    private func say(_ text: String, bad: Bool = false) {
        status = text.isEmpty ? "" : tr(text)
        self.bad = bad
    }

    private func fail(_ error: Error) {
        say(ClimateText.error((error as? ClimateError)?.code ?? .locked), bad: true)
    }

    private func fill(_ change: () -> Void) {
        filling = true
        change()
        filling = false
    }

    func load() {
        let c = settings.chosen()
        var trouble: Error?
        var saved: (url: String, token: String)?
        do { saved = try settings.login() } catch { trouble = error }
        edited()
        kind = c?.kind ?? .homeAssistant
        url = saved?.url ?? ""
        token = ""
        readShortcut = c?.readShortcut ?? ""
        setShortcut = c?.setShortcut ?? ""
        on = Set((c?.thermostats ?? []).map { $0.entity })
        temperature = c?.temperature ?? ""
        humidity = c?.humidity ?? ""
        hasToken = saved != nil
        canForget = c != nil || saved != nil || trouble != nil
        if let trouble { fail(trouble) }
        if kind == .homeAssistant && hasToken { test() }
    }

    func openProfile() {
        do {
            if let u = URL(string: try (login?.url ?? ClimateProto.places(url)[0]) + "/profile") { NSWorkspace.shared.open(u) }
        } catch {
            fail(error)
        }
    }

    func listShortcuts() {
        Task {
            do {
                shortcuts = try await listed()
            } catch {
                if kind == .shortcuts { say(ClimateText.shortcutsFail, bad: true) }
            }
        }
    }

    func test() {
        edited()
        let me = run
        do {
            if kind == .shortcuts {
                let p = try ShortcutsClimate(read: readShortcut)
                busy = true
                say("Running the shortcut…")
                Task { await finishShortcut(p, me) }
                return
            }
            let places = try ClimateProto.places(url)
            let typed = token.trimmingCharacters(in: .whitespacesAndNewlines)
            var saved: (url: String, token: String)?
            if typed.isEmpty {                                // a saved token stays with its address
                saved = try settings.login()
                guard let at = saved?.url, places.contains(at) else {
                    say(ClimateText.needToken, bad: true)
                    return
                }
            }
            busy = true
            say("Checking Home Assistant…")
            Task { [saved, url] in await finishHA(url, saved?.token ?? typed, only: saved?.url, me) }
        } catch {
            fail(error)
        }
    }

    private func finishHA(_ typed: String, _ token: String, only: String?, _ me: Int) async {
        do {
            let (at, found) = try await HomeAssistant.find(typed, token: token, only: only)
            guard me == run else { return }
            busy = false
            fill { url = at }                                 // the one that answered
            if only != nil { await Climate.hub.tokenWorks() }
            guard me == run else { return }
            if found.isEmpty { return say(ClimateText.nothing, bad: true) }
            on.formIntersection(found.thermostats.map { $0.entity })
            if !found.temperature.contains(where: { $0.entity == temperature }) { temperature = "" }
            if !found.humidity.contains(where: { $0.entity == humidity }) { humidity = "" }
            if found.thermostats.count == 1 && temperature.isEmpty && humidity.isEmpty { on = [found.thermostats[0].entity] }
            choices = found
            login = (at, token)
            tested = true
            status = trf(ClimateText.found, ["n": "\(found.thermostats.count)", "m": "\(found.sensors)"])
            bad = false
        } catch {
            guard me == run else { return }
            busy = false
            fail(error)
        }
    }

    private func finishShortcut(_ p: ShortcutsClimate, _ me: Int) async {
        do {
            let found = try await p.read(now: 0)
            guard me == run else { return }
            busy = false
            tested = true
            let value = found.first?.current.map { $0.formatted() } ?? ""
            status = tr("The shortcut says") + " \(value) °\(found.first?.unit ?? "C")"
            bad = false
        } catch {
            guard me == run else { return }
            busy = false
            fail(error)
        }
    }

    func save() {
        do {
            if kind == .shortcuts {
                try settings.saveShortcuts(read: readShortcut, set: setShortcut)
            } else {
                guard let login, let choices else { return }
                let picked = choices.thermostats.filter { on.contains($0.entity) }
                if picked.isEmpty && temperature.isEmpty && humidity.isEmpty { return say(ClimateText.pickOne, bad: true) }
                try settings.saveHomeAssistant(url: login.url, token: login.token, thermostats: picked,
                                               temperature: temperature, humidity: humidity)
                hasToken = true
                fill { token = "" }                           // a saved token is never shown
            }
            canForget = true
            say(ClimateText.saved)
            Task { await Climate.hub.reload() }
        } catch {
            fail(error)
        }
    }

    func forget() {
        do {
            try settings.forget()
            load()
            say(ClimateText.forgotten)
            Task { await Climate.hub.reload() }
        } catch {
            say(ClimateText.notForgotten, bad: true)
        }
    }
}

struct ClimateView: View {
    @ObservedObject var model: ClimateModel
    @State private var seen = false                           // the token being typed, as text

    var body: some View {
        VStack(spacing: 0) {
            Form {
                Section {
                    note(ClimateText.intro)
                    Picker(tr("Temperature from"), selection: $model.kind) {
                        Text("Home Assistant").tag(ClimateSettings.Kind.homeAssistant)
                        Text(tr("Shortcuts")).tag(ClimateSettings.Kind.shortcuts)
                    }
                }
                if model.kind == .homeAssistant { homeAssistant } else { shortcuts }
                if let c = model.choices { chooser(c) }
            }
            .formStyle(.grouped)
            footer
        }
        .frame(width: 520, height: 640)
        .onChange(of: model.token.isEmpty) { _, empty in if empty { seen = false } }      // the next one is hidden again
    }

    private func note(_ text: String) -> some View {
        Text(tr(text)).font(.system(size: 11)).foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
    }

    private var homeAssistant: some View {
        Section {
            TextField(tr("Home Assistant address"), text: $model.url, prompt: Text(verbatim: "http://homeassistant.local:8123"))
            if model.plainHTTP { note(ClimateText.http) }
            HStack(spacing: 6) {
                if seen && !model.token.isEmpty {
                    TextField(tr("Long-lived access token"), text: $model.token)
                } else {
                    SecureField(tr("Long-lived access token"), text: $model.token)
                }
                Button { seen.toggle() } label: { Image(systemName: seen ? "eye.slash" : "eye").foregroundStyle(Color.accentColor).frame(width: 18, height: 14) }
                    .roomy(HitTarget.room(18, most: 4), HitTarget.room(14))
                    .disabled(model.token.isEmpty)            // the saved one can't be looked at
                    .help(tr(seen ? "Hide" : "Show"))
                    .accessibilityLabel(tr(seen ? "Hide" : "Show") + ": " + tr("Long-lived access token"))
            }
            if model.hasToken { note(ClimateText.tokenSaved) }
            if model.choices == nil {                         // then the list needs the room
                note(ClimateText.tokenHelp)
                note(ClimateText.tokenOnce)
                note(ClimateText.tokenKept)
            }
            Button(tr("Open the Home Assistant profile")) { model.openProfile() }
        }
    }

    private var shortcuts: some View {
        Section {
            shortcutPicker("Shortcut that reads the temperature", $model.readShortcut, none: "Not chosen")
            note(ClimateText.readHelp)
            shortcutPicker("Shortcut that sets the target", $model.setShortcut, none: "None: view only")
            note(ClimateText.setHelp)
        }
        .onAppear { model.listShortcuts() }
    }

    private func shortcutPicker(_ title: String, _ value: Binding<String>, none: String) -> some View {
        Picker(tr(title), selection: value) {
            Text(tr(none)).tag("")
            let gone = !value.wrappedValue.isEmpty && !model.shortcuts.contains(value.wrappedValue)
            if gone { Text(verbatim: value.wrappedValue).tag(value.wrappedValue) }
            ForEach(Array(Set(model.shortcuts)).sorted(), id: \.self) { Text(verbatim: $0).tag($0) }
        }
    }

    @ViewBuilder private func chooser(_ c: ClimateChoices) -> some View {
        if !c.thermostats.isEmpty {
            Section(tr("Thermostats to show")) {
                ForEach(c.thermostats, id: \.entity) { t in
                    Toggle(isOn: isOn(t.entity)) { Text(verbatim: line(t, c)) }
                }
            }
        }
        Section {
            sensorPicker("Separate temperature sensor", $model.temperature, c.temperature, c)
            sensorPicker("Separate humidity sensor", $model.humidity, c.humidity, c)
            note(ClimateText.sensorHelp)
        }
    }

    /// "Hall · 21.5 °C": what it says now helps to tell them apart.
    private func line(_ choice: ClimateChoice, _ c: ClimateChoices) -> String {
        guard let r = c.now[choice.entity] else { return choice.title }
        if r.silent { return choice.title + " · " + tr(ClimateText.silent) }
        guard let v = r.value else { return choice.title }
        let number = v.formatted(.number.precision(.fractionLength(0...1)).locale(Locale(identifier: Lang.current)))
        return choice.title + " · " + number + (r.unit == "%" ? " %" : " °" + r.unit)
    }

    private func isOn(_ entity: String) -> Binding<Bool> {
        Binding(get: { model.on.contains(entity) },
                set: { yes in model.on = yes ? model.on.union([entity]) : model.on.subtracting([entity]) })
    }

    private func sensorPicker(_ title: String, _ value: Binding<String>, _ all: [ClimateChoice], _ c: ClimateChoices) -> some View {
        Picker(tr(title), selection: value) {
            Text(tr("No separate sensor")).tag("")
            ForEach(all, id: \.entity) { Text(verbatim: line($0, c)).tag($0.entity) }
        }
    }

    private var footer: some View {
        VStack(alignment: .leading, spacing: 10) {
            if !model.status.isEmpty {
                Text(verbatim: model.status).font(.system(size: 12))
                    .foregroundStyle(model.bad ? Color.red : Color.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            HStack {
                if model.canForget { Button(tr("Forget")) { model.forget() } }
                Spacer()
                if model.busy { BusyMark() }
                Button(tr("Test")) { model.test() }.disabled(model.busy)
                Button(tr("Save")) { model.save() }.keyboardShortcut(.defaultAction).disabled(!model.tested)
            }
        }
        .padding(16)
    }
}

/// Port: Russian for this window; wording follows desktop/fling_climate_ui.py.
enum ClimateRU {
    static let exact: [String: String] = [
        "Climate": "Климат",
        "Temperature from": "Откуда температура",
        "Shortcuts": "Быстрые команды",
        "Home Assistant address": "Адрес Home Assistant",
        "Long-lived access token": "Долгосрочный токен доступа",
        "Open the Home Assistant profile": "Открыть профиль Home Assistant",
        "Shortcut that reads the temperature": "Команда, которая узнаёт температуру",
        "Shortcut that sets the target": "Команда, которая меняет цель",
        "Not chosen": "Не выбрана",
        "None: view only": "Нет: только просмотр",
        "Thermostats to show": "Какие термостаты показывать",
        "Separate temperature sensor": "Отдельный датчик температуры",
        "Separate humidity sensor": "Отдельный датчик влажности",
        "No separate sensor": "Без отдельного датчика",
        "Forget": "Забыть",
        "Test": "Проверить",
        "Save": "Сохранить",
        "Running the shortcut…": "Выполняю быструю команду…",
        "Checking Home Assistant…": "Проверяю Home Assistant…",
        "The shortcut says": "Ответ быстрой команды:",
        ClimateText.intro: "Температура в комнате и термостат. Их показывает мини-приложение «Климат».",
        ClimateText.http: "Адрес без шифрования (http): токен могут увидеть те, кто подключён к вашей сети.",
        ClimateText.tokenHelp: "Создаётся в Home Assistant: ваш профиль → Безопасность → Долгосрочные токены доступа.",
        ClimateText.tokenSaved: "Токен сохранён. Вставьте новый, чтобы заменить.",
        ClimateText.needToken: "Вставьте токен для этого адреса.",
        ClimateText.sensorHelp: "С одним термостатом значения датчика показываются на нём, иначе отдельно.",
        ClimateText.nothing: "Связь есть, но в Home Assistant нет ни термостатов, ни датчиков температуры и влажности.",
        ClimateText.found: "Найдено термостатов: {n}, датчиков: {m}.",
        ClimateText.silent: "нет показаний",
        ClimateText.tokenOnce: "Нажмите там «Создать токен» и сразу скопируйте его: второй раз он не показывается.",
        ClimateText.tokenKept: "Токен и адрес хранятся в связке ключей «Вход» этого Mac под именем «Flingport · Climate» и отправляются только по введённому адресу.",
        ClimateText.notForgotten: "Связка ключей не дала FlingPort удалить токен. Нажмите «Забыть» ещё раз и разрешите доступ, если она спросит.",
        ClimateText.error(.starting): "Home Assistant ещё запускается или дал сбой. Подождите минуту и проверьте ещё раз.",
        ClimateText.pickOne: "Отметьте термостат или выберите датчик.",
        ClimateText.saved: "Сохранено. Температура появится в мини-приложении.",
        ClimateText.forgotten: "Настройки климата и токен удалены с этого Mac. Отозвать токен можно в профиле Home Assistant.",
        ClimateText.readHelp: "Она должна заканчиваться температурой в виде текста, например 21,5 °C. Как выдать JSON с влажностью и целью, написано в README виджета.",
        ClimateText.setHelp: "Получает новую цель на вход, например 22.5.",
        ClimateText.shortcutsFail: "Список быстрых команд не читается. Откройте один раз приложение «Быстрые команды» и повторите.",
        ClimateText.error(.address): "Это не похоже на адрес. Пример: http://homeassistant.local:8123",
        ClimateText.error(.insecure): "Этот адрес не в домашней сети: для него нужен https://, иначе токен уйдёт без шифрования.",
        ClimateText.error(.unreachable): "Home Assistant не отвечает. Проверьте адрес и порт (обычно :8123), что Mac в той же сети и что ему разрешено искать в ней устройства (Системные настройки → Конфиденциальность и безопасность → Локальная сеть).",
        ClimateText.error(.tls): "Защищённое соединение не установлено: сертификату не доверяет система или по этому адресу нужен http://.",
        ClimateText.error(.redirect): "Этот адрес перенаправляет на другой. Введите тот, который остаётся в строке браузера.",
        ClimateText.error(.auth): "Home Assistant не принял токен. Создайте новый в профиле и вставьте его целиком.",
        ClimateText.error(.blocked): "Home Assistant заблокировал этот Mac после неудачных входов. Уберите его адрес из ip_bans.yaml и перезапустите Home Assistant.",
        ClimateText.error(.busy): "Home Assistant просит подождать. Повторите через минуту.",
        ClimateText.error(.locked): "Связка ключей не отдала или не приняла токен. Вставьте его ещё раз и разрешите доступ FlingPort, если связка ключей спросит.",
        ClimateText.error(.shortcut): "Выберите существующую команду; её название не может начинаться с дефиса.",
        ClimateText.error(.output): "Команда выполнилась, но не выдала температуру. Последнее действие должно выводить текст с числом.",
        ClimateText.error(.refused): "Команда не завершилась. Выполните её один раз в приложении «Быстрые команды» и разрешите то, что она попросит.",
        ClimateText.error(.notHA): "По этому адресу отвечает не Home Assistant. Проверьте адрес и порт (обычно :8123).",
    ]
}
