// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppIntents
import SwiftUI
import WidgetKit

/// The Mac's desktop remotes: real WidgetKit widgets. They run in a sandbox of their own and only
/// talk to Flingport on this Mac (DeskRemote.swift), which talks to the TV. macos/build.sh builds it.
enum Link {
    private static var d: UserDefaults { .standard }

    /// Nobody listens: the app may just not know yet that a widget was placed. It is told, once.
    static func find() async -> (port: Int, state: DeskRemote)? {
        if let f = await look() { return f }
        CFNotificationCenterPostNotification(CFNotificationCenterGetDarwinNotifyCenter(),
                                             CFNotificationName(DeskRemote.knock as CFString), nil, nil, true)
        try? await Task.sleep(for: .milliseconds(700))
        return await look()
    }

    private static func look() async -> (port: Int, state: DeskRemote)? {
        for p in DeskRemote.order(last: d.integer(forKey: "port")) {
            guard let (_, data) = await DeskRemote.ask(port: p), let s = DeskRemote.parse(data) else { continue }
            d.set(p, forKey: "port")
            d.set(s.russian, forKey: "ru")
            return (p, s)
        }
        return nil
    }

    private static let turn = Turn()
    /// One key after the other. One that waited too long for the ones before it is dropped.
    static func press(_ action: String, level: Int? = nil) async {
        let tapped = Date.now
        await turn.take()
        if !DeskRemote.late(tapped: tapped, now: .now) { await send(action, level) }
        await turn.give()
    }

    /// Sent once: a key is never repeated on an error, it may have gone.
    private static func send(_ action: String, _ level: Int?) async {
        var p = DeskRemote.Press(action: action, at: .now)
        if let (port, s) = await find() {
            p.wasOn = s.on
            if let (status, data) = await DeskRemote.ask(port: port, action: action, level: level) {
                p.failure = DeskRemote.failure(status: status, body: data)
            } else { p.failure = .notSent }
        } else { p.failure = .closed }
        p.at = .now
        d.set(p.action, forKey: "p_action"); d.set(p.at, forKey: "p_at")
        d.set(p.wasOn.map { $0 ? 1 : 0 } ?? -1, forKey: "p_on"); d.set(p.failure?.rawValue, forKey: "p_fail")
    }

    static var last: DeskRemote.Press? {
        guard let a = d.string(forKey: "p_action"), let at = d.object(forKey: "p_at") as? Date else { return nil }
        let on = d.integer(forKey: "p_on")
        return .init(action: a, at: at, wasOn: on < 0 ? nil : on == 1,
                     failure: d.string(forKey: "p_fail").flatMap(DeskRemote.Failure.init))
    }

    /// The app's language; the Mac's until the app has answered once.
    static var russian: Bool {
        d.object(forKey: "ru") as? Bool ?? (Locale.preferredLanguages.first?.hasPrefix("ru") == true)
    }
}

actor Turn {
    private var busy = false, waiting: [CheckedContinuation<Void, Never>] = []
    func take() async {
        if !busy { busy = true; return }
        await withCheckedContinuation { waiting.append($0) }
    }
    func give() { if waiting.isEmpty { busy = false } else { waiting.removeFirst().resume() } }
}

struct RemoteKey: AppIntent {
    static let title: LocalizedStringResource = "TV remote key"
    static let isDiscoverable = false
    @Parameter(title: "Key") var action: String
    @Parameter(title: "Level") var level: Int?
    init() {}
    init(_ action: String, level: Int? = nil) { self.action = action; self.level = level }
    func perform() async throws -> some IntentResult {
        await Link.press(action, level: level)
        return .result()
    }
}

struct Entry: TimelineEntry {
    let date: Date
    /// nil: Flingport isn't running.
    let state: DeskRemote?
    var line = ""
    /// The line is a press, "On" / "Off" or why a key didn't go: the small widget shows only these.
    var passing = false
    var dot = DeskRemote.Dot.unknown, lit = false
    var russian = false
    /// When the app said all this: the time what plays has reached counts from here.
    var asked = Date.now
    /// How far a long name has gone (DeskRemote.slide).
    var step = 0
}

struct Provider: TimelineProvider {
    static var sample: Entry {
        let ru = Link.russian
        return Entry(date: .now, state: DeskRemote(tv: ru ? "ТВ" : "TV", online: true, on: true, volume: 35, russian: ru),
                     line: "YouTube", dot: .online, lit: true, russian: ru)
    }
    func placeholder(in context: Context) -> Entry { Self.sample }
    func getSnapshot(in context: Context, completion: @escaping (Entry) -> Void) {
        if context.isPreview { completion(Self.sample); return }
        Task { completion(await entries(0)[0]) }
    }
    /// Asked again after a key, when the app says something changed, and rarely by the clock (WidgetKit
    /// itself holds that back while nobody looks at the desktop).
    func getTimeline(in context: Context, completion: @escaping (Timeline<Entry>) -> Void) {
        Task { completion(Timeline(entries: await entries(Head.width(context.family, context.displaySize)), policy: .after(.now + DeskRemote.lookAgain))) }
    }
    /// `width`: the room for the name; 0: none is shown that could be too long.
    private func entries(_ width: CGFloat) async -> [Entry] {
        let s = await Link.find()?.state
        let now = Date.now
        guard let s else { return [Entry(date: now, state: nil, russian: Link.russian)] }
        let p = Link.last
        let moments = s.moments(p, asked: now)
        // a long name goes there and back again and again, until the next look
        let steps = width <= 0 ? 0 : max(DeskRemote.slideSteps(Slide.over(s.tv ?? "", .name, width)),
                                         DeskRemote.slideSteps(Slide.over(s.line(p, asked: now, now: moments.last(where: { $0 < now + 60 }) ?? now), .line, width)))
        let whole = DeskRemote.lookAgain
        let ticks = DeskRemote.slideTicks(steps, for: whole).map { now + $0 }
        return Set(moments + ticks).sorted().map {
            Entry(date: $0, state: s, line: s.line(p, asked: now, now: $0),
                         passing: s.passing(p, asked: now, now: $0) != nil,
                         dot: s.dot(asked: now, now: $0), lit: s.lit(asked: now, now: $0), russian: s.russian,
                         asked: now, step: DeskRemote.slideStep(steps, at: $0.timeIntervalSince(now), for: whole))
        }
    }
}

private struct Kind: Widget {
    var kind = "", title: LocalizedStringKey = "", about: LocalizedStringKey = "", family = WidgetFamily.systemSmall
    var look: (Entry) -> AnyView = { _ in AnyView(EmptyView()) }
    init() {}
    init<V: View>(_ kind: String, _ title: LocalizedStringKey, _ about: LocalizedStringKey, _ family: WidgetFamily,
                  @ViewBuilder _ look: @escaping (Entry) -> V) {
        self.kind = kind; self.title = title; self.about = about; self.family = family
        self.look = { AnyView(look($0)) }
    }
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: Provider()) { e in
            Group { if e.state == nil { ClosedLook(russian: e.russian) } else { look(e) } }
                .containerBackground(.fill.tertiary, for: .widget)
        }
        .configurationDisplayName(title).description(about)
        .supportedFamilies([family])
    }
}

struct SmallRemote: Widget {
    var body: some WidgetConfiguration {
        Kind("remote.small", "TV remote: small", "Power and the volume.", .systemSmall) { SmallLook(e: $0) }.body
    }
}
struct MainRemote: Widget {
    var body: some WidgetConfiguration {
        Kind("remote.main", "TV remote", "What is on the TV and how loud; power, volume and pause.", .systemMedium) { MainLook(e: $0) }.body
    }
}
struct PadRemote: Widget {
    var body: some WidgetConfiguration {
        Kind("remote.pad", "TV remote with arrows", "The arrows as a cross, back, home and power; the volume.", .systemLarge) { PadLook(e: $0) }.body
    }
}
