// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
//
// Port (as the PC's first run, desktop/fling_welcome.py): welcome → choose the TV → pair the
// remote if it needs it → a three-step tour of the real panel. The steps before the tour take
// the panel's place; the tour dims the panel and lights the part it talks about.
import SwiftUI
import FlingKit

@MainActor
final class FirstRunCenter: ObservableObject {
    static let shared = FirstRunCenter()
    /// Nil: not running.
    @Published var step: FirstRunStep? = FirstRun.needed() ? .welcome : nil

    func next(state: AppState) {
        guard let s = step else { return }
        let offer = PairOffer.decide(device: state.selectedDevice?.ip, paired: state.tvPaired,
                                     declined: PairOfferStore.shared.declined, forgot: false,
                                     hasRemote: state.selectedDevice.flatMap { state.hasRemotePort[$0.ip] })
        let n = FirstRun.next(after: s, chosen: state.selectedDevice != nil, needsPairing: offer.showsPair)
        if let n { withAnimation(.easeInOut(duration: 0.2)) { step = n } } else { finish() }
    }

    /// "Done" and "Skip" alike: never again by itself.
    func finish() {
        FirstRun.finish()
        withAnimation(.easeInOut(duration: 0.2)) { step = nil }
    }

    /// ⋯ → "Take the tour again".
    func replay() { withAnimation(.easeInOut(duration: 0.2)) { step = .welcome } }
}

// MARK: - the steps before the tour

struct FirstRunView: View {
    @ObservedObject var state: AppState
    let step: FirstRunStep
    @ObservedObject private var run = FirstRunCenter.shared

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            switch step {
            case .welcome: welcome
            case .chooseTV: chooseTV
            case .pair: pair
            case .tour: EmptyView()
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var welcome: some View {
        VStack(alignment: .leading, spacing: 10) {
            Image(nsImage: NSApp.applicationIconImage).resizable().frame(width: 56, height: 56)
            Text(tr("Welcome to Flingport")).font(.system(size: 17, weight: .semibold))
            Text(tr("Videos and tabs from your Mac on the TV, and the TV's remote right here: arrows, volume, apps and typing."))
                .font(.system(size: 12)).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            buttons(primary: "Get started")
        }
        .padding(16)
    }

    private var chooseTV: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(tr("Choose your TV")).font(.system(size: 15, weight: .semibold))
            Text(tr("Flingport looks for Chromecast and Google TV on this network. A TV it doesn't find can be added by its IP address at the panel's foot."))
                .font(.system(size: 11.5)).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            VStack(spacing: 2) {
                if state.devices.isEmpty {
                    HStack(spacing: 7) {
                        BusyMark()
                        Text(tr("Looking for TVs…")).font(.system(size: 11.5)).foregroundStyle(.secondary)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.vertical, 8)
                }
                ForEach(state.devices, id: \.ip) { d in
                    let on = state.selectedDevice?.ip == d.ip
                    Button { Task { await state.select(device: d) } } label: {
                        HStack(spacing: 8) {
                            Image(systemName: "tv").font(.system(size: 12)).foregroundStyle(on ? Color.accentColor : .secondary)
                            Text(verbatim: d.name).font(.system(size: 12.5, weight: on ? .semibold : .regular)).lineLimit(1)
                            Spacer(minLength: 4)
                            if on { Image(systemName: "checkmark").font(.system(size: 11, weight: .bold)).foregroundStyle(Color.accentColor) }
                        }
                        .padding(.horizontal, 10).padding(.vertical, 7)
                        .background(on ? Color.accentColor.opacity(0.14) : Color.primary.opacity(0.04),
                                    in: RoundedRectangle(cornerRadius: 7))
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding(.vertical, 2)
            buttons(primary: "Next step", enabled: state.selectedDevice != nil)
        }
        .padding(16)
    }

    private var pair: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(tr("Pair the remote")).font(.system(size: 15, weight: .semibold))
            Text(tr("Once, so the arrows, apps and typing reach the TV: the TV shows a code, type it here."))
                .font(.system(size: 11.5)).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            RemoteView(state: state)                // the real pairing: Pair, the code, the error
                .padding(.horizontal, -16)
                .onChange(of: state.tvPaired) { _, paired in if paired { run.next(state: state) } }
            buttons(primary: "Next step")
        }
        .padding(16)
    }

    private func buttons(primary: String, enabled: Bool = true) -> some View {
        HStack {
            Button(tr("Skip")) { run.finish() }
                .buttonStyle(.borderless).foregroundStyle(.secondary)
                .help(tr("Skip the introduction; ⋯ → “Take the tour again” brings it back"))
            Spacer()
            Button(tr(primary)) { run.next(state: state) }
                .keyboardShortcut(.defaultAction)
                .buttonStyle(.borderedProminent)
                .disabled(!enabled)
        }
        .font(.system(size: 12))
        .padding(.top, 6)
    }
}

// MARK: - the tour

/// The parts of the panel the tour points at.
enum TourSpot: Int { case remote, side, settings }

struct TourSpots: PreferenceKey {
    static let defaultValue: [Int: Anchor<CGRect>] = [:]
    static func reduce(value: inout [Int: Anchor<CGRect>], nextValue: () -> [Int: Anchor<CGRect>]) {
        value.merge(nextValue()) { $1 }
    }
}

extension View {
    func tourSpot(_ s: TourSpot) -> some View {
        anchorPreference(key: TourSpots.self, value: .bounds) { [s.rawValue: $0] }
    }
}

/// Dims the panel, cuts a lit hole round the part the step is about, and puts the step's card
/// beside it (below when there is room, else above, else over the part's foot).
struct TourOverlay: View {
    @ObservedObject var state: AppState
    let spots: [Int: Anchor<CGRect>]
    @ObservedObject private var run = FirstRunCenter.shared
    @State private var cardHeight: CGFloat = 130

    private static let texts: [(title: String, body: String)] = [
        ("The remote", "Arrows, volume, apps and typing. While the panel is open, the Mac's keyboard drives the TV too."),
        ("The second window", "Casting, browser tabs and widgets open beside the panel. This button shows or hides it; it lights up when something plays."),
        ("Settings", "Themes, the language, the size of the keys and what the panel shows."),
    ]

    var body: some View {
        if case .tour(let i) = run.step, let anchor = spots[i] {
            GeometryReader { g in
                let r = g[anchor].insetBy(dx: -4, dy: -4)
                let below = g.size.height - r.maxY >= cardHeight + 8
                let above = r.minY >= cardHeight + 8
                let y = below ? r.maxY + 8 : above ? r.minY - 8 - cardHeight : r.maxY - cardHeight - 8
                ZStack(alignment: .topLeading) {
                    Path { p in
                        p.addRect(CGRect(origin: .zero, size: g.size))
                        p.addRoundedRect(in: r, cornerSize: CGSize(width: 9, height: 9))
                    }
                    .fill(Color.black.opacity(0.45), style: FillStyle(eoFill: true))
                    .contentShape(Rectangle())          // the panel under it waits for the tour
                    RoundedRectangle(cornerRadius: 9).strokeBorder(Color.accentColor, lineWidth: 2)
                        .frame(width: r.width, height: r.height).offset(x: r.minX, y: r.minY)
                        .allowsHitTesting(false)
                    card(i)
                        .frame(width: g.size.width - 24)
                        .background(GeometryReader { c in Color.clear.preference(key: CardHeight.self, value: c.size.height) })
                        .offset(x: 12, y: max(6, y))
                }
                .onPreferenceChange(CardHeight.self) { h in DispatchQueue.main.async { cardHeight = h } }
            }
            .transition(.opacity)
        }
    }

    private func card(_ i: Int) -> some View {
        let t = Self.texts[min(i, Self.texts.count - 1)]
        let last = i + 1 == FirstRunStep.tourSteps
        return VStack(alignment: .leading, spacing: 6) {
            Text(String(format: tr("Step %d of %d"), i + 1, FirstRunStep.tourSteps))
                .font(.system(size: 10, weight: .medium)).foregroundStyle(.secondary)
            Text(tr(t.title)).font(.system(size: 13.5, weight: .semibold))
            Text(tr(t.body)).font(.system(size: 11.5)).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            HStack {
                if !last {
                    Button(tr("Skip")) { run.finish() }.buttonStyle(.borderless).foregroundStyle(.secondary)
                }
                Spacer()
                Button(tr(last ? "Done" : "Next step")) { run.next(state: state) }
                    .keyboardShortcut(.defaultAction)
                    .buttonStyle(.borderedProminent)
            }
            .font(.system(size: 12))
            .padding(.top, 2)
        }
        .padding(12)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(Color.primary.opacity(0.12)))
        .shadow(color: .black.opacity(0.25), radius: 10, y: 4)
    }
}

private struct CardHeight: PreferenceKey {
    static let defaultValue: CGFloat = 0
    static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) { value = max(value, nextValue()) }
}

enum FirstRunRU {
    static let exact: [String: String] = [
        "Welcome to Flingport": "Добро пожаловать в Flingport",
        "Videos and tabs from your Mac on the TV, and the TV's remote right here: arrows, volume, apps and typing.":
            "Видео и вкладки с Mac — на телевизор, а пульт ТВ — прямо здесь: стрелки, громкость, приложения и набор текста.",
        "Get started": "Начать",
        "Choose your TV": "Выберите телевизор",
        "Flingport looks for Chromecast and Google TV on this network. A TV it doesn't find can be added by its IP address at the panel's foot.":
            "Flingport ищет Chromecast и Google TV в этой сети. ТВ, который не нашёлся, можно добавить по IP-адресу внизу панели.",
        "Looking for TVs…": "Ищем телевизоры…",
        "Next step": "Далее",
        "Pair the remote": "Сопрягите пульт",
        "Once, so the arrows, apps and typing reach the TV: the TV shows a code, type it here.":
            "Один раз, чтобы стрелки, приложения и набор текста доходили до ТВ: телевизор покажет код — введите его здесь.",
        "Skip": "Пропустить",
        "Skip the introduction; ⋯ → “Take the tour again” brings it back":
            "Пропустить знакомство; вернуть его — ⋯ → «Пройти знакомство снова»",
        "Done": "Готово",
        "Step %d of %d": "Шаг %d из %d",
        "The remote": "Пульт",
        "Arrows, volume, apps and typing. While the panel is open, the Mac's keyboard drives the TV too.":
            "Стрелки, громкость, приложения и набор текста. Пока панель открыта, ТВ слушается и клавиатуры Mac.",
        "The second window": "Второе окно",
        "Casting, browser tabs and widgets open beside the panel. This button shows or hides it; it lights up when something plays.":
            "Трансляция, вкладки браузера и виджеты открываются рядом с панелью. Эта кнопка показывает и прячет окно; она подсвечивается, когда что-то играет.",
        "Settings": "Настройки",
        "Themes, the language, the size of the keys and what the panel shows.":
            "Темы, язык, размер кнопок и то, что видно на панели.",
        "Take the tour again": "Пройти знакомство снова",
        // the second window's button (PanelHeader)
        "Side": "Окно",
    ]
}
