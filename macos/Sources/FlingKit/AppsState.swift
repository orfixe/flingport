// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: what can be done about an empty place, in the order of the buttons (the first is the main one).
public enum AppsFix: Hashable, Sendable {
    case find, cancelFind, address, network, chooseTV
    case allowAgain
    case checkAgain, wake, otherTV
    case connect, addAction, usualActions
    case addCard, usualCards, settings
    case addApp, usualApps, readApps, helper, package, clearSearch

    /// English; the panel translates.
    public var title: String {
        switch self {
        case .find: return "Find TV"
        case .cancelFind: return "Cancel"
        case .address: return "Enter the address"
        case .network: return "Open"
        case .chooseTV: return "Choose TV"
        case .allowAgain, .checkAgain, .readApps: return "Check again"
        case .wake: return "Wake"
        case .otherTV: return "Other TV"
        case .connect: return "Connection…"
        case .addAction, .addCard, .addApp: return "Add"
        case .usualActions, .usualCards: return "Restore the set"
        case .settings: return "Set up"
        case .helper: return "Allow"
        case .usualApps: return "Add the default set (YouTube, Netflix…)"
        case .package: return "Enter a package…"
        case .clearSearch: return "Clear the search"
        }
    }
}

/// Port: why a place of the second window (or the tiles) is empty: one reason, one way on.
public enum AppsState: Equatable, Sendable {
    // the whole window: while one of these stands, the sections say nothing of their own
    case noTV, searching, notFound, noNetwork, noPermission, vpn, chooseTV
    case pair, contacting, code, checkingCode, allow, denied, pairFailed
    case away(TVSilence?)
    // Actions
    case actionsEmptied, noActions, actionsNeedADB
    // the mini apps
    case noCards, cardsOff
    // the tiles and the TV's app list
    case noApps, listNotAllowed, listDeclined, listEmpty, listUnsupported, listFailed, nothingFound(String)

    public var title: String {
        switch self {
        case .noTV: return "No TV chosen"
        case .searching: return TVFindText.searching
        case .notFound: return TVFindText.empty
        case .noNetwork: return TVFindText.noNetwork
        case .noPermission: return "FlingPort isn't allowed onto the local network"
        case .vpn: return "A VPN hides your home network"
        case .chooseTV: return "Choose your TV"
        case .pair: return "Pair the remote with the TV"
        case .contacting: return "Contacting TV…"
        case .code: return "Enter the code on the TV screen"
        case .checkingCode: return "Checking the code…"
        case .allow: return "Press “Allow” on the TV"
        case .denied: return "The TV didn't allow FlingPort"
        case .pairFailed: return "Pairing didn't work"
        case .away: return TVLinkState.offlineText
        case .actionsEmptied: return "No actions here"
        case .noActions: return "No quick actions for this TV"
        case .actionsNeedADB: return "More actions after connecting ADB"
        case .noCards: return "No mini apps yet."
        case .cardsOff: return "All mini apps are turned off"
        case .noApps: return "No apps here yet"
        case .listNotAllowed: return "The TV shows its apps only over ADB"
        case .listDeclined: return "FlingPort may not read this TV's apps"
        case .listEmpty: return "The TV hasn't sent its apps yet"
        case .listUnsupported: return "This TV doesn't list its apps"
        case .listFailed: return "Couldn't read the TV's apps"
        case .nothingFound: return "Nothing found"
        }
    }

    /// The second line, nil when the title says it all.
    public var text: String? {
        switch self {
        case .noTV, .notFound: return "The TV has to be on and on the same network as this Mac."
        case .noPermission: return TVFindText.noPermission
        case .vpn: return TVFindText.vpnBlocks
        case .pair: return "Press “Pair” in the panel: the TV shows a code, type it there."
        case .code: return "The field for it is in the panel."
        case .pairFailed: return "Press “Pair” in the panel once more."
        case .away(let why): return why?.text
        case .listDeclined: return "Read over ADB"
        default: return nil
        }
    }

    /// The step is made in the panel beside (or on the TV): the same button isn't repeated here.
    public var isInPanel: Bool { [.pair, .pairFailed, .contacting, .code, .checkingCode, .allow].contains(self) }

    public var fixes: [AppsFix] {
        switch self {
        case .noTV, .notFound, .noNetwork, .vpn: return [.find, .address]
        case .searching: return [.cancelFind, .address]
        case .noPermission: return [.network, .find]
        case .chooseTV: return [.chooseTV, .find]
        case .pair, .pairFailed, .contacting, .code, .checkingCode, .allow: return []
        case .denied: return [.allowAgain, .otherTV]
        case .away(let why):
            return why == .notAllowed ? [.network, .checkAgain, .otherTV]
                : why?.canWake == false ? [.checkAgain, .otherTV] : [.checkAgain, .wake, .otherTV]
        case .actionsEmptied: return [.addAction, .usualActions]
        case .actionsNeedADB, .listNotAllowed: return [.connect]
        case .noCards, .cardsOff: return [.usualCards]   // "Add" and "Set up" are at the foot of the window anyway
        case .noActions: return [.addCard]
        case .noApps: return [.addApp, .usualApps]
        case .listDeclined: return [.helper]
        case .listEmpty, .listFailed: return [.readApps]
        case .listUnsupported: return [.package]
        case .nothingFound: return [.clearSearch]
        }
    }

    /// Under way: grey, with the busy mark.
    public var isProgress: Bool { [.searching, .contacting, .checkingCode].contains(self) }
}

/// Port: how the chosen TV lets this Mac in, over any of its remotes.
public enum AppsPairing: Equatable, Sendable {
    /// Paired, or there is nothing to pair, or the person said "Not needed".
    case none
    case offered, contacting, code, checkingCode, allow, denied, failed
}

/// Port: all that the second window's state is decided from.
public struct AppsFacts: Equatable, Sendable {
    public var hasTV = false
    public var knownTVs = 0
    public var search = TVFindPhase.idle
    public var pairing = AppsPairing.none
    public var link = TVLinkState.unknown
    public var silence: TVSilence?
    public var profile = TVProfile()
    public var actions = AppsActions()
    public var lacks: Set<AppsAction> = []
    public var onRemote: Set<AppsAction> = []
    public var onCards: Set<AppsAction> = []
    /// Mini apps added / turned on; the block itself shown (Settings → Panel layout).
    public var cards = 0
    public var cardsOn = 0
    public var showsCards = true
    public init() {}

    public var shownActions: [AppsActions.Item] {
        guard hasTV else { return [] }
        var now = profile
        // a TV that doesn't answer does nothing now, whatever was read before
        if link == .offline { for o in TVOperation.allCases where now[o] == .yes { now.answers[o] = .down } }
        return actions.shown(now, lacks: lacks, remote: onRemote, cards: onCards)
    }
}

public extension AppsState {
    /// The one reason that covers the window, nil when the TV is there.
    static func window(_ f: AppsFacts) -> AppsState? {
        guard f.hasTV else {
            // TVs are on the list: one is a click away, whatever the search says
            if f.knownTVs > 0 { return .chooseTV }
            switch f.search {
            case .idle, .done: return .noTV
            case .searching: return .searching
            case .empty: return .notFound
            case .noNetwork: return .noNetwork
            case .noPermission: return .noPermission
            case .vpnBlocks: return .vpn
            }
        }
        // a pairing under way is what the person does now
        switch f.pairing {
        case .contacting: return .contacting
        case .code: return .code
        case .checkingCode: return .checkingCode
        case .allow: return .allow
        default: break
        }
        if f.link == .offline { return .away(f.silence) }
        switch f.pairing {
        case .offered: return .pair
        case .denied: return .denied
        case .failed: return .pairFailed
        default: return nil
        }
    }

    /// A mini app that only works the TV waits while there is none, or none that answers: else each says so again.
    static func waits(_ needs: Set<WidgetPermission>, _ window: AppsState?) -> Bool {
        switch window {
        case .noTV, .searching, .notFound, .noNetwork, .noPermission, .vpn, .chooseTV, .away:
            return !needs.isDisjoint(with: [.keys, .volume, .launch, .tools, .agent, .sleep])
        default: return false
        }
    }

    static func actions(_ f: AppsFacts) -> AppsState? {
        guard window(f) == nil, f.shownActions.isEmpty else { return nil }
        if f.actions.chosen?.isEmpty == true { return .actionsEmptied }
        let from = (f.actions.chosen ?? AppsActions.usual).filter { !f.lacks.contains($0) }
        // on the remote or a mini app beside: it isn't missing
        if from.contains(where: { [.yes, .down].contains(f.profile[$0.operation]) }) { return nil }
        if from.contains(where: { $0.operation == .adb && f.profile[.adb] == .ask }) { return .actionsNeedADB }
        // "not known yet" isn't "none"
        return from.contains { f.profile[$0.operation] == .unknown } ? nil : .noActions
    }

    static func cards(_ f: AppsFacts) -> AppsState? {
        guard window(f) == nil, f.showsCards else { return nil }
        return f.cards == 0 ? .noCards : f.cardsOn == 0 ? .cardsOff : nil
    }
}

/// Port: where the TV's list of apps is.
public enum AppsList: Equatable, Sendable {
    case here, reading, empty, notAllowed, declined, unsupported, failed

    /// `own`: the list of a TV that names its apps itself (Samsung, LG, Roku), nil on others. `android`: a TV that lists
    /// them over ADB: `consent` nil while the person hasn't said: asked here, where the list is wanted; a no isn't asked again (Settings has it).
    public static func of(own: Int?, android: Bool, adb: Bool, consent: Bool?, listed: Int, reading: Bool) -> AppsList {
        if let own { return own > 0 ? .here : .empty }
        guard android else { return .unsupported }
        if listed > 0 { return .here }
        guard adb else { return .notAllowed }
        guard let consent else { return .declined }
        return !consent ? .here : reading ? .reading : .failed
    }
}

public extension AppsState {
    /// The chooser behind "+": `matches` of `query` in the list and the usual apps.
    static func chooser(_ list: AppsList, query: String, matches: Int) -> AppsState? {
        let q = query.trimmingCharacters(in: .whitespacesAndNewlines)
        if !q.isEmpty, matches == 0 { return .nothingFound(q) }
        switch list {
        case .here, .reading: return nil
        case .empty: return .listEmpty
        case .notAllowed: return .listNotAllowed
        case .declined: return .listDeclined
        case .unsupported: return .listUnsupported
        case .failed: return .listFailed
        }
    }
}

/// Port: "Now on the TV": one session is one card.
public enum AppsNow: Equatable, Sendable {
    /// Cast from this Mac: its card has the controls. `tv`: what the TV plays by itself, as ADB sees it.
    case none, cast, tv

    /// `away`: the TV doesn't answer, what was read before isn't "now". `onRemote`: the remote's page says it (Kodi, DLNA).
    public static func decide(casting: Bool, tvPlays: Bool, away: Bool, onRemote: Bool = false) -> AppsNow {
        if away { return .none }
        if casting { return .cast }
        return tvPlays && !onRemote ? .tv : .none
    }

    /// The mini app "Now on TV" has nothing to add: nothing plays, FlingPort's own card is on screen with it, or
    /// the TV doesn't answer and what is known was before.
    public static func cardIsIdle(playing: Bool, away: Bool, ownCardShown: Bool) -> Bool { !playing || away || ownCardShown }

    /// The browser's page is what the TV plays: only then its picture and address belong on the card.
    public static func isPage(_ page: String?, of title: String?) -> Bool {
        guard let page, let title, title.count > 2 else { return false }
        return page.localizedCaseInsensitiveContains(title)
    }
}

public extension AppState {
    /// `declined`: "Not needed" was pressed for this TV (PairOffer).
    func appsPairing(declined: Bool) -> AppsPairing {
        switch tvPairing {
        case .starting: return .contacting
        case .waitingForPIN: return .code
        case .verifying: return .checkingCode
        case .failed: return tvPaired ? .none : .failed
        case .idle: break
        }
        if tvPaired { return .none }
        if isSamsungSelected, let s = samsung?.remote.state {
            if s == .waiting { return .allow }
            if s == .denied { return .denied }
        } else if isNetTVSelected, let s = netTV?.state {
            if s == .waiting { return .allow }
            if s == .denied { return .denied }
        }
        guard let ip = selectedDevice?.ip else { return .none }
        let offer = PairOffer.decide(device: ip, paired: false, declined: declined ? [ip] : [],
                                     forgot: lastError == TVConnectionText.forgotten, hasRemote: hasRemoteToPair)
        return offer.showsOffer && offer.showsPair ? .offered : .none
    }

    /// The facts the TV and the search give; the window adds its own.
    func appsFacts(adb: String?, declined: Bool) -> AppsFacts {
        var f = AppsFacts()
        f.hasTV = selectedDevice != nil
        f.knownTVs = devices.count
        f.search = tvSearch
        f.pairing = appsPairing(declined: declined)
        f.link = tvLink
        f.silence = selectedDevice.flatMap { silence(of: $0.ip) }
        f.profile = tvProfile(adb: adb)
        if !takesFiles { f.lacks = [.files, .slideshow] }
        return f
    }
}
