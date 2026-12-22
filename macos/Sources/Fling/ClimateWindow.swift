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

    static func show() {
        if window == nil {
            let w = NSWindow(contentViewController: NSHostingController(rootView: ClimateView(model: ClimateModel()).look()))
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
    static let intro = "The room temperature and the thermostat, shown by the Climate widget."
    static let http = "This address isn't encrypted (http): people on your network could see the token."
    static let tokenHelp = "Made in Home Assistant: your profile → Security → Long-lived access tokens."
    static let tokenSaved = "The token is saved. Paste a new one to replace it."
    static let needToken = "Paste the token for this address."
    static let sensorHelp = "With one thermostat, the sensor's values show on it; otherwise on their own."
    static let nothing = "Connected, but Home Assistant has no thermostats and no temperature or humidity sensors."
    static let choose = "Connected. Choose what to show."
    static let pickOne = "Turn on a thermostat or choose a sensor."
    static let saved = "Saved. The temperature will show in the widget."
    static let forgotten = "The climate settings and the token are deleted from this Mac. You can revoke the token in your Home Assistant profile."
    static let readHelp = "It must end with the temperature as text, such as 21.5 °C. The widget's README explains JSON with the humidity and the target."
    static let setHelp = "Gets the new target as its input, for example 22.5."
    static let shortcutsFail = "The list of shortcuts can't be read. Open the Shortcuts app once and try again."

    static func error(_ code: ClimateError.Code) -> String {
        switch code {
        case .address: return "That doesn't look like an address. Example: http://homeassistant.local:8123"
        case .insecure: return "This address is outside the home network: it needs https://, or the token would travel unencrypted."
        case .unreachable: return "Home Assistant doesn't answer. Check the address and the port (usually :8123), and that this Mac is on the same network and may look for devices on it (System Settings → Privacy & Security → Local Network)."
        case .tls: return "No secure connection: the system doesn't trust the certificate, or this address needs http://."
        case .redirect: return "This address redirects to another one. Enter the one that stays in the browser's address bar."
        case .auth: return "Home Assistant didn't accept the token. Make a new one in the profile and paste all of it."
        case .blocked: return "Home Assistant blocked this Mac after failed logins. Remove its address from ip_bans.yaml and restart Home Assistant."
        case .busy: return "Home Assistant asks to wait. Try again in a minute."
        case .locked: return "The Keychain didn't give or take the token. Paste it again, and allow FlingPort if the Keychain asks."
        case .shortcut: return "Choose a shortcut that exists; its name can't begin with a dash."
        case .output: return "The shortcut ran, but gave no temperature. Its last action must output text with a number."
        case .unavailable, .refused, .invalid: return "The shortcut didn't finish. Run it once in the Shortcuts app and allow what it asks for."
        case .notHA, .missing: return "Something other than Home Assistant answers at this address."
        }
    }
}

@MainActor
final class ClimateModel: ObservableObject {
    @Published var kind = ClimateSettings.Kind.homeAssistant { didSet { if kind != oldValue { edited() } } }
    @Published var url = "" { didSet { if url != oldValue { edited() } } }
    @Published var token = "" { didSet { if token != oldValue { edited() } } }
    @Published var readShortcut = "" { didSet { if readShortcut != oldValue { edited() } } }
    @Published var setShortcut = ""
    @Published private(set) var shortcuts: [String] = []
    @Published private(set) var choices: ClimateChoices?      // of the last good test
    @Published var on: Set<String> = []
    @Published var temperature = ""
    @Published var humidity = ""
    @Published private(set) var tested = false                // the test of what is in the form was good
    @Published private(set) var busy = false
    @Published private(set) var hasToken = false
    @Published private(set) var canForget = false
    @Published private(set) var status = ""                   // already translated
    @Published private(set) var bad = false

    private let settings = Climate.settings
    private var run = 0                                       // the test that counts; older answers are dropped
    private var login: (url: String, token: String)?          // what the good test used

    init() { load() }

    /// Worth a warning: http to another machine. Not to this Mac itself (a Home Assistant in a container
    /// here), where nobody on the network sees the token.
    var plainHTTP: Bool {
        guard let clean = try? ClimateProto.cleanURL(url), clean.hasPrefix("http:"),
              let host = URLComponents(string: clean)?.host else { return false }
        return !ClimateProto.isThisMac(host)
    }

    private func edited() {
        run += 1
        busy = false
        tested = false
        choices = nil
        login = nil
        say("")
    }

    private func say(_ text: String, bad: Bool = false) {
        status = text.isEmpty ? "" : tr(text)
        self.bad = bad
    }

    private func fail(_ error: Error) {
        say(ClimateText.error((error as? ClimateError)?.code ?? .locked), bad: true)
    }

    func load() {
        let c = settings.chosen()
        var trouble: Error?
        var saved: (url: String, token: String)?
        do { saved = try settings.login() } catch { trouble = error }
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
            if let u = URL(string: try ClimateProto.cleanURL(url) + "/profile") { NSWorkspace.shared.open(u) }
        } catch {
            fail(error)
        }
    }

    func listShortcuts() {
        Task {
            do {
                shortcuts = try await ShortcutsClimate.available()
            } catch {
                say(ClimateText.shortcutsFail, bad: true)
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
            let at = try ClimateProto.cleanURL(url)
            let typed = token.trimmingCharacters(in: .whitespacesAndNewlines)
            var use = (url: at, token: typed)
            if typed.isEmpty {                                // a saved token stays with its address
                guard let saved = try settings.login(), saved.url == at else {
                    say(ClimateText.needToken, bad: true)
                    return
                }
                use = saved
            }
            let ha = try HomeAssistant(url: use.url, token: use.token)
            busy = true
            say("Checking Home Assistant…")
            Task { [use] in await finishHA(ha, use, me) }
        } catch {
            fail(error)
        }
    }

    private func finishHA(_ ha: HomeAssistant, _ use: (url: String, token: String), _ me: Int) async {
        do {
            let found = try await ha.choices()
            guard me == run else { return }
            busy = false
            if found.isEmpty { return say(ClimateText.nothing, bad: true) }
            on.formIntersection(found.thermostats.map { $0.entity })
            if !found.temperature.contains(where: { $0.entity == temperature }) { temperature = "" }
            if !found.humidity.contains(where: { $0.entity == humidity }) { humidity = "" }
            if found.thermostats.count == 1 && temperature.isEmpty && humidity.isEmpty { on = [found.thermostats[0].entity] }
            choices = found
            login = use
            tested = true
            say(ClimateText.choose)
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
            fail(error)
        }
    }
}

struct ClimateView: View {
    @ObservedObject var model: ClimateModel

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
    }

    private func note(_ text: String) -> some View {
        Text(tr(text)).font(.system(size: 11)).foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
    }

    private var homeAssistant: some View {
        Section {
            TextField(tr("Home Assistant address"), text: $model.url, prompt: Text(verbatim: "http://homeassistant.local:8123"))
            if model.plainHTTP { note(ClimateText.http) }
            SecureField(tr("Long-lived access token"), text: $model.token)
            if model.hasToken { note(ClimateText.tokenSaved) }
            note(ClimateText.tokenHelp)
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
                    Toggle(isOn: isOn(t.entity)) { Text(verbatim: t.title) }
                }
            }
        }
        Section {
            sensorPicker("Separate temperature sensor", $model.temperature, c.temperature)
            sensorPicker("Separate humidity sensor", $model.humidity, c.humidity)
            note(ClimateText.sensorHelp)
        }
    }

    private func isOn(_ entity: String) -> Binding<Bool> {
        Binding(get: { model.on.contains(entity) },
                set: { yes in model.on = yes ? model.on.union([entity]) : model.on.subtracting([entity]) })
    }

    private func sensorPicker(_ title: String, _ value: Binding<String>, _ all: [ClimateChoice]) -> some View {
        Picker(tr(title), selection: value) {
            Text(tr("No separate sensor")).tag("")
            ForEach(all, id: \.entity) { Text(verbatim: $0.title).tag($0.entity) }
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
                if model.busy { ProgressView().controlSize(.small) }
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
        ClimateText.intro: "Температура в комнате и термостат. Их показывает виджет «Климат».",
        ClimateText.http: "Адрес без шифрования (http): токен могут увидеть те, кто подключён к вашей сети.",
        ClimateText.tokenHelp: "Создаётся в Home Assistant: ваш профиль → Безопасность → Долгосрочные токены доступа.",
        ClimateText.tokenSaved: "Токен сохранён. Вставьте новый, чтобы заменить.",
        ClimateText.needToken: "Вставьте токен для этого адреса.",
        ClimateText.sensorHelp: "С одним термостатом значения датчика показываются на нём, иначе отдельно.",
        ClimateText.nothing: "Связь есть, но в Home Assistant нет ни термостатов, ни датчиков температуры и влажности.",
        ClimateText.choose: "Связь есть. Выберите, что показывать.",
        ClimateText.pickOne: "Отметьте термостат или выберите датчик.",
        ClimateText.saved: "Сохранено. Температура появится в виджете.",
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
        ClimateText.error(.notHA): "По этому адресу отвечает не Home Assistant.",
    ]
}
