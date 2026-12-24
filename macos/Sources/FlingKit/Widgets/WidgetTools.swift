// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Combine
import Foundation

/// All that the "TV tools" card can ask for; nothing of the page's goes to the TV.
public enum TVTool: String, CaseIterable, Sendable {
    case screenshot, input, settings, optimize, reboot, connect
}

public struct TVToolOffer: Equatable, Sendable {
    public var actions: [TVTool] = []
    public var online = false
    /// The TV it is for; the page isn't told.
    public var tv: String?
    public init(actions: [TVTool] = [], online: Bool = false, tv: String? = nil) { self.actions = actions; self.online = online; self.tv = tv }

    /// What there is for the chosen TV, as on the PC (fling_widgettv.tools). `adb`: the TV ADB is connected to.
    @MainActor
    public init(state: AppState, adb: String?) {
        guard let ip = state.selectedDevice?.ip else { return }
        let linked = adb == ip, own = state.isSamsungSelected || state.isNetTVSelected, paired = own || state.tvPaired
        let can = state.tvProfile(adb: adb)
        tv = ip
        for a in TVTool.allCases {
            switch a {
            case .screenshot, .optimize, .reboot: if linked { actions.append(a) }
            case .input: if paired, can[.inputs] != .no { actions.append(a) }
            case .settings: if linked || (paired && can[.settings] != .no) { actions.append(a) }
            case .connect: if !linked, !own, can[.adb] != .no { actions.append(a) }     // not a Chromecast
            }
        }
        online = linked || (state.tvOnline[ip] ?? (state.tvIsOn == true))
    }
}

/// Port: `flingport.tools` for FlingPort's own "TV tools" card (WidgetBridge.ownToolsModule), as on the PC.
///   tools.get {}                → {"actions": […], "online": Bool}
///   tools.run {"action": name}  → true; only one that is offered now, one at a time
@MainActor
public final class ToolsWidgetProvider: WidgetProvider {
    public static let module = "MMM-FlingPortTools"
    static let notOffered = "not on this TV"

    private let read: () -> TVToolOffer
    private let act: (TVTool) async -> Bool
    private var sink: AnyCancellable?
    private var running = false
    private var offer: TVToolOffer
    public var widgetEvent: ((Any) -> Void)?
    /// The card has nothing to do on this TV: it isn't shown.
    public var onEmpty: ((Bool) -> Void)? { didSet { onEmpty?(offer.actions.isEmpty) } }

    /// `changes`: the TV, its links or its answer may be others now.
    public init(changes: AnyPublisher<Void, Never>, offer: @escaping () -> TVToolOffer, run: @escaping (TVTool) async -> Bool) {
        read = offer
        act = run
        self.offer = offer()
        sink = changes.sink { [weak self] in self?.look() }
    }

    func look() {
        let now = read()
        guard now != offer else { return }
        let was = offer
        offer = now
        if was.actions.isEmpty != now.actions.isEmpty { onEmpty?(now.actions.isEmpty) }
        if was.tv != now.tv || was.actions != now.actions || was.online != now.online { widgetEvent?(data) }
    }

    private var data: [String: Any] { ["actions": offer.actions.map(\.rawValue), "online": offer.online] }

    public func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any {
        look()
        switch method {
        case "get":
            return data
        case "run":
            guard args.count == 1, let name = args["action"] as? String, let tool = TVTool(rawValue: name) else {
                throw WidgetError(WidgetBridge.Refusal.args)
            }
            guard offer.actions.contains(tool), offer.online || tool == .connect else { throw WidgetError(Self.notOffered) }
            guard !running else { throw WidgetError(WidgetBridge.Refusal.busy) }
            let asked = offer.tv
            running = true
            defer { running = false }
            let went = await act(tool)
            guard read().tv == asked else { throw WidgetError(Self.notOffered) }        // another TV's card by now
            guard went else { throw WidgetError(WidgetBridge.Refusal.failed) }
            return true
        default:
            throw WidgetError(WidgetBridge.Refusal.method)
        }
    }

    public func widgetsActive(_ active: Bool) { if active { look() } }
}
