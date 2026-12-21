// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: where the sound's loudness is set, for any set of devices — the device on screen, the
/// TV a box is plugged into, an AV receiver or soundbar the sound goes through (as
/// android/src/app/fling/AudioChain.java and desktop/fling_tvaudio.py decide it). Pure: the
/// panel only draws it, `AudioChainTests` checks the choices.
///
/// One hop is the main one — the device that really sets the loudness and that FlingPort can
/// reach; the main slider (or − 🔇 + when its level isn't known) goes there. The others are a
/// tap away under it. A box at its top isn't the main one when a TV or a receiver behind it can
/// be reached: turning the box down only throws sound away.
public struct AudioChain: Equatable, Sendable {
    public enum Kind: Int, Sendable {
        /// The device on screen itself (an Android TV, or a box with nothing reachable behind it).
        case itself
        /// A box, listed under the TV / receiver behind it.
        case box
        case tv
        /// An AV receiver or soundbar.
        case receiver
        /// A speaker the device on screen plays to straight (Bluetooth, USB, optical, line out,
        /// HDMI ARC with the set's own level): `AudioOutput`, read over ADB.
        case speaker
    }

    /// How − / + reach a hop.
    public enum Via: Sendable {
        /// The device on screen's own remote (a box passes them on over HDMI-CEC when the hop is behind it).
        case device
        /// The hop's own network remote (`host`).
        case network
        case none
    }

    public struct Hop: Equatable, Sendable {
        public let kind: Kind
        /// Its own name (the device's, or what it calls itself over HDMI-CEC); nil: none worth showing.
        public let name: String?
        /// Its maker ("LG", "Denon"), for a hop with no name of its own.
        public let maker: String?
        public let host: String?
        public let via: Via
        /// -1: not known (the keys, no slider). On the device's own scale (0…max).
        public let level: Int
        public let max: Int
        /// The output the sound leaves by (`AudioOutput`), nil: not known / not worth saying.
        public let port: AudioOutput.Port?
        /// Its volume is set on the speaker / soundbar itself: no slider, no − / + (mute still goes).
        public let fixed: Bool

        public init(kind: Kind, name: String?, maker: String? = nil, host: String? = nil,
                    via: Via, level: Int, max: Int, port: AudioOutput.Port? = nil, fixed: Bool = false) {
            self.kind = kind; self.name = name; self.maker = maker; self.host = host
            self.via = via; self.level = fixed ? -1 : level; self.max = fixed ? -1 : max
            self.port = port; self.fixed = fixed
        }

        func on(_ port: AudioOutput.Port?) -> Hop {
            Hop(kind: kind, name: name, maker: maker, host: host, via: via, level: level, max: max, port: port, fixed: fixed)
        }

        public var known: Bool { level >= 0 && max > 0 }
        /// The level as 0–100, -1 when not known.
        public var percent: Int { known ? Int((Double(Swift.min(level, max)) * 100 / Double(max)).rounded()) : -1 }
        /// Reached over the network but only read: its level is shown, not set from here.
        public var readOnly: Bool { via == .none && host != nil }
        /// Below its top: a box here holds the sound of what's behind it down.
        public var low: Bool { known && level < max }
    }

    /// What is known about the devices; -1 / nil: not known.
    public struct Facts: Sendable {
        /// The device on screen is a TV's own Android TV / Google TV (CEC type 0), not a box.
        public var selfIsTV = false
        public var selfName: String?
        public var selfLevel = -1, selfMax = -1
        /// The box passes its volume keys on over HDMI-CEC ("fixed volume": its own level can't change).
        public var selfFixed = false
        /// The device on screen is a network TV itself (LG, Samsung, … with no box): its own remote.
        public var direct = false
        /// A TV at CEC address 0 behind the box, or one found over the network for it.
        public var tv = false
        public var tvName: String?, tvMaker: String?
        /// The TV's own network remote for the volume, else nil.
        public var tvHost: String?
        public var tvLevel = -1                    // 0–100 over the network
        /// The TV's network remote reads its level but can't set it (yet): shown under the box.
        public var tvReadOnly = false
        /// An AV receiver / soundbar at CEC address 5, and whether the sound goes through it (System Audio).
        public var receiver = false, receiverActive = false
        public var receiverName: String?, receiverMaker: String?
        public var receiverHost: String?
        public var receiverLevel = -1
        /// Where the device on screen sends its sound (over ADB), nil: not known — then the
        /// chain is decided from HDMI-CEC alone.
        public var output: AudioOutput?

        public init() {}
    }

    /// Main first.
    public let hops: [Hop]
    /// The device on screen is a network TV on its own: its volume is its own, no HDMI-CEC.
    public var direct = false
    /// Whose level it is isn't known yet (AppState+VolumeWait): "…" instead of a number.
    public var waiting = false
    /// The main control is the device on screen's own volume (no other device to name).
    public var mainIsOnScreen: Bool { direct || main?.kind == .itself }
    public var main: Hop? { hops.first }
    /// The hops under the main one.
    public var others: [Hop] { Array(hops.dropFirst()) }

    /// The others' line opens by itself only while a box below its top holds the sound down.
    public var autoOpen: Bool { others.contains { $0.kind == .box && $0.low } }

    public func hop(_ kind: Kind) -> Hop? { hops.first { $0.kind == kind } }

    public static func decide(_ f: Facts) -> AudioChain {
        if f.direct {                              // a network TV on its own: its level, else its keys
            return AudioChain(hops: [Hop(kind: .tv, name: f.selfName, host: f.tvHost,
                                         via: f.tvHost == nil ? .device : .network, level: f.selfLevel,
                                         max: f.selfLevel >= 0 ? Swift.max(f.selfMax, 1) : -1)], direct: true)
        }
        if let o = f.output, o.external {          // a speaker of its own: the TV / receiver don't matter
            return AudioChain(hops: [speaker(f, o)])
        }
        let chain = byCEC(f)
        guard let o = f.output, o.arc else { return chain }
        // HDMI ARC / eARC to a soundbar or receiver: named by it
        if chain.hop(.receiver) != nil {
            return AudioChain(hops: chain.hops.map { $0.kind == .receiver ? $0.on(o.port) : $0 })
        }
        if o.full || o.fixed {                     // its level stays at the top: the soundbar's keys (CEC) or the soundbar itself
            return AudioChain(hops: [Hop(kind: .receiver, name: f.receiverName, maker: f.receiverMaker, via: .device,
                                         level: -1, max: -1, port: o.port, fixed: o.fixed && !o.full)])
        }
        return AudioChain(hops: [speaker(f, o)])   // ARC on the set's own level
    }

    /// The device's own output, at the device's own level (the remote's word first).
    private static func speaker(_ f: AudioChain.Facts, _ o: AudioOutput) -> Hop {
        let reported = f.selfLevel >= 0 && f.selfMax > 0
        let fixed = o.fixed && !o.full
        return Hop(kind: .speaker, name: o.name, via: .device,
                   level: o.full ? -1 : (reported ? f.selfLevel : o.level),
                   max: reported ? f.selfMax : o.max, port: o.port, fixed: fixed)
    }

    /// The chain from HDMI-CEC alone (and the network TVs found for it).
    private static func byCEC(_ f: Facts) -> AudioChain {
        let receiverOn = f.receiver && f.receiverActive
        if f.selfIsTV || (!f.tv && !receiverOn) {
            // an Android TV itself, or a box with nothing known behind it: its own level. An
            // Android TV passes its volume keys to a receiver in System Audio itself.
            let me = Hop(kind: .itself, name: f.selfName, via: .device,
                         level: f.selfFixed ? -1 : f.selfLevel, max: f.selfMax)
            guard receiverOn else { return AudioChain(hops: [me]) }
            return AudioChain(hops: [receiver(f, viaDevice: true)] + (me.known ? [me] : []))
        }
        let box = Hop(kind: .box, name: f.selfName, via: .device, level: f.selfLevel, max: f.selfMax)
        let tv: Hop? = f.tvHost != nil
            ? Hop(kind: .tv, name: f.tvName, maker: f.tvMaker, host: f.tvHost, via: f.tvReadOnly ? .none : .network,
                  level: f.tvLevel, max: f.tvLevel >= 0 ? 100 : -1)
            : f.tv ? Hop(kind: .tv, name: f.tvName, maker: f.tvMaker, via: f.selfFixed ? .device : .none,
                         level: -1, max: -1) : nil
        let main: Hop?
        if receiverOn, f.receiverHost != nil || f.selfFixed { main = receiver(f, viaDevice: f.selfFixed) }
        else if receiverOn { main = nil }          // a receiver FlingPort can't reach: the box is all there is
        else if let tv, tv.via != .none { main = tv }
        else { main = nil }
        guard let main else {                      // nothing behind the box to reach: the box's own volume
            let own = Hop(kind: .box, name: f.selfName, via: .device, level: f.selfFixed ? -1 : f.selfLevel, max: f.selfMax)
            return AudioChain(hops: [own] + (tv.map { $0.known ? [$0] : [] } ?? []))
        }
        var out = [main]
        if main.kind != .tv, let tv, tv.known { out.append(tv) }     // the TV's level stays a tap away
        if !f.selfFixed, box.known { out.append(box) }               // a box that forwards its keys has no level of its own
        return AudioChain(hops: out)
    }

    private static func receiver(_ f: Facts, viaDevice: Bool) -> Hop {
        if let host = f.receiverHost {
            return Hop(kind: .receiver, name: f.receiverName, maker: f.receiverMaker, host: host, via: .network,
                       level: f.receiverLevel, max: f.receiverLevel >= 0 ? 100 : -1)
        }
        return Hop(kind: .receiver, name: f.receiverName, maker: f.receiverMaker,
                   via: viaDevice ? .device : .none, level: -1, max: -1)
    }

    // MARK: - names

    /// A CEC name that says only what the device is ("TV", "AVR"): no name to show.
    public static func plainName(_ n: String?) -> Bool {
        guard let t = n?.trimmingCharacters(in: .whitespaces), !t.isEmpty else { return true }
        return t.range(of: #"^(?i)(tv|avr|audio( system)?|soundbar|receiver|hdmi)$"#, options: .regularExpression) != nil
    }

    /// A TV's maker from its CEC vendor id (the IEEE OUI), nil: one FlingPort doesn't name.
    public static func tvMaker(vendor: Int?) -> String? {
        switch vendor {
        case 0x0000F0: return "Samsung"
        case 0x00E091: return "LG"
        case 0x080046: return "Sony"
        case 0x00903E: return "Philips"
        case 0x008045: return "Panasonic"
        case 0x08001F: return "Sharp"
        default: return nil
        }
    }

    /// A receiver's or soundbar's maker (libCEC's list), else a TV maker's soundbar.
    public static func receiverMaker(vendor: Int?) -> String? {
        switch vendor {
        case 0x00A0DE: return "Yamaha"
        case 0x0005CD: return "Denon"
        case 0x000678: return "Marantz"
        case 0x0009B0: return "Onkyo"
        case 0x00E036: return "Pioneer"
        case 0x9C645E, 0x001950: return "Harman Kardon"
        default: return tvMaker(vendor: vendor)
        }
    }

    /// The facts of a box / Android TV that answers over the Android TV remote (and maybe ADB).
    /// `reported`: its level as the remote says; `levelHeld`: the level is held at the top (no
    /// ADB, a walk got stuck there) — the old sign, used only when the box says nothing.
    public static func facts(name: String?, reported: TVVolume?, cec: CECVolume?, levelHeld: Bool) -> Facts {
        var f = Facts()
        f.selfName = name
        if let reported { f.selfLevel = reported.level; f.selfMax = reported.max }
        guard let cec else { f.selfFixed = levelHeld; return f }
        f.selfIsTV = cec.selfIsTV
        f.selfFixed = !cec.selfIsTV && (cec.forwarding ?? levelHeld)
        f.tv = cec.tv
        f.tvName = plainName(cec.tvName) ? nil : cec.tvName
        f.tvMaker = tvMaker(vendor: cec.tvVendor)
        f.receiver = cec.audioSystem != nil
        f.receiverActive = cec.audioSystemActive
        f.receiverName = plainName(cec.audioSystem) ? nil : cec.audioSystem
        f.receiverMaker = receiverMaker(vendor: cec.audioSystemVendor)
        f.output = cec.output
        return f
    }
}

/// Port: what `dumpsys hdmi_control` says about the bus besides the receiver (`ADBParse.cecVolume`):
/// the device's own CEC type, the TV at address 0, the makers (as TvAudioProto.cec on Android).
enum CECBus {
    static func read(_ dump: String, into cec: inout CECVolume) {
        var type: Int?
        for raw in dump.split(whereSeparator: \.isNewline) {
            let line = String(raw)
            if let t = int(line, #"getCecLocalDeviceTypes: \[?(\d+)"#) { type = t }
            else if type == nil, let t = int(line, #"mDeviceType: (\d+)"#) { type = t }
            if line.contains("logical_address: 0x00 ") {
                cec.tv = true
                if cec.tvVendor == nil { cec.tvVendor = vendor(line) }
                if cec.tvName.isEmpty { cec.tvName = name(line) }
            } else if line.contains("logical_address: 0x05 ") {
                cec.audioSystemVendor = vendor(line)
            }
        }
        cec.selfIsTV = type == 0
    }

    private static func int(_ line: String, _ pattern: String) -> Int? {
        guard let re = try? NSRegularExpression(pattern: pattern),
              let m = re.firstMatch(in: line, range: NSRange(line.startIndex..., in: line)),
              let r = Range(m.range(at: 1), in: line) else { return nil }
        return Int(line[r])
    }

    /// The CEC vendor id, nil when it gave none (0 / 0xFFFFFF).
    static func vendor(_ line: String) -> Int? {
        guard let re = try? NSRegularExpression(pattern: #"vendor_id: (0x[0-9a-fA-F]+|\d+)"#),
              let m = re.firstMatch(in: line, range: NSRange(line.startIndex..., in: line)),
              let r = Range(m.range(at: 1), in: line) else { return nil }
        let v = line[r].lowercased()
        let n = v.hasPrefix("0x") ? Int(v.dropFirst(2), radix: 16) : Int(v)
        guard let n, n > 0, n < 0xFFFFFF else { return nil }
        return n
    }

    /// The name a device gives itself over CEC (its OSD name), cleaned; "" none.
    static func name(_ line: String) -> String {
        guard let re = try? NSRegularExpression(pattern: #"display_name: (.*?)(?:\s+\w+: |$)"#),
              let m = re.firstMatch(in: line, range: NSRange(line.startIndex..., in: line)),
              let r = Range(m.range(at: 1), in: line) else { return "" }
        let allowed = CharacterSet.alphanumerics.union(CharacterSet(charactersIn: " .+()-"))
        let s = String(String.UnicodeScalarView(line[r].unicodeScalars.filter { allowed.contains($0) }))
            .trimmingCharacters(in: .whitespaces)
        return String(s.prefix(40))
    }
}

/// Port: the volume slider behaves like the system's (android/src/app/fling/Ui.java `Slider`):
/// a tap away from the handle moves one step of 5 % toward it, never to the finger (a stray tap
/// must not blast the volume); a tick on every 5 % and at the ends.
public enum VolumeStep {
    public static let percent = 5

    /// The level one step up (`up`) or down from `level` on a 0…`max` scale: the next multiple of
    /// 5 % (37 → 40 or 35), at least one unit of the device's own scale (a TV going to 15).
    public static func next(level: Int, max: Int, up: Bool) -> Int {
        guard max > 0 else { return level }
        let pct = Double(level) * 100 / Double(max)
        let p = Double(percent)
        let target = up ? ((pct / p).rounded(.down) + 1) * p : ((pct / p).rounded(.up) - 1) * p
        var n = Int((target * Double(max) / 100).rounded())
        if up, n <= level { n = level + 1 }
        if !up, n >= level { n = level - 1 }
        return Swift.min(max, Swift.max(0, n))
    }

    /// Moving from `old` to `new` (0…`max`) crossed a 5 % mark or reached an end: a tick.
    public static func ticks(from old: Int, to new: Int, max: Int) -> Bool {
        guard max > 0, old != new else { return false }
        if new == 0 || new == max { return true }
        let a = old * 100 / max / percent, b = new * 100 / max / percent
        return a != b
    }

    /// A click `distance` points from the handle's centre is a step, not a grab (the handle
    /// itself, and a little around it, is grabbed).
    public static func isStep(distance: Double, handle: Double = 11) -> Bool {
        abs(distance) > Swift.max(12, handle)
    }
}

/// Port (desktop SlimSlider.gentle): a slider raises the volume in steps — at most 4 % of the
/// scale every 90 ms, about a second from 20 % to 80 % — so a quick drag to the right never
/// blasts the room; quieter goes at once.
public enum VolumeRise {
    public static let percent = 4
    public static let interval: Duration = .milliseconds(90)

    /// The next level to send on the way from `sent` to `target` (0…`max`): `target` itself when
    /// it is not higher, else at most 4 % of the scale (at least one unit) more than `sent`.
    public static func next(sent: Int, target: Int, max: Int) -> Int {
        guard target > sent, max > 0 else { return target }
        let step = Swift.max(1, Int((Double(max) * Double(percent) / 100).rounded()))
        return Swift.min(target, sent + step)
    }
}

/// Port (desktop Panel._even_volume): a box below its top makes everything quieter than its
/// slider says. "Even out" puts the box to its top and the main device down by as much, so the
/// room sounds the same and one slider rules from then on. The main device goes down first and
/// the box up after (`boxDelay`), so the room is never louder on the way.
public enum VolumeEvenOut {
    public static let boxDelay: Duration = .milliseconds(1500)

    public struct Plan: Equatable, Sendable {
        public let main: Int
        public let box: Int
    }

    /// Nil when there is nothing to even out: the box at its top or not known, or a main device
    /// without a level it can be set to. `mainNow`: the level the main device is going to, when
    /// a change is still on its way.
    public static func plan(main: AudioChain.Hop, box: AudioChain.Hop, mainNow: Int? = nil) -> Plan? {
        guard box.kind == .box, box.low, box.via != .none, main.known, !main.fixed, main.via != .none else { return nil }
        let now = mainNow ?? main.level
        return Plan(main: Swift.max(0, Int((Double(now) * Double(box.level) / Double(box.max)).rounded())), box: box.max)
    }
}
