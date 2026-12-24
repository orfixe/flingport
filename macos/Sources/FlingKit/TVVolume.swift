/// Port: the TV's own volume, as RemoteSetVolumeLevel reports it.
public struct TVVolume: Equatable, Sendable {
    public let level: Int
    public let max: Int
    public let muted: Bool
    /// False: the TV said its level, not whether its sound is on; `muted` is then only a guess.
    public var muteSaid = true
    /// Nil: it didn't say.
    public var toldMuted: Bool? { muteSaid ? muted : nil }
}

/// One decision of the volume walk: the remote protocol has no "set level",
/// so the slider reaches a level with VOLUME_UP / VOLUME_DOWN presses (upstream PR #15).
public enum TVVolumeWalk {
    public enum Step: Equatable, Sendable { case done, press(up: Bool) }

    /// Upper bound on presses for one drag.
    public static let maxPresses = 200

    /// `previousUp` is the direction of the last press. A TV that moves more
    /// than one unit per press can step over a level it can't land on; turning
    /// back would bounce around it, so the walk stops where it crossed.
    public static func next(now: Int, target: Int, previousUp: Bool?) -> Step {
        if now == target { return .done }
        let up = target > now
        if let previousUp, previousUp != up { return .done }
        return .press(up: up)
    }
}

/// Port: what a box says about its HDMI-CEC over ADB (`ADBClient.cecVolume`) — read, not
/// guessed, and the same for any box and TV maker.
public struct CECVolume: Equatable, Sendable {
    /// Does the box pass its volume keys on over HDMI-CEC? nil: it doesn't say.
    public var forwarding: Bool?
    /// An AV receiver or soundbar on the bus (CEC logical address 5), "" when it has no name.
    public var audioSystem: String?
    /// The sound goes through that receiver (CEC "system audio"): the volume that counts is its own.
    public var audioSystemActive = false
    /// Its maker (CEC vendor id), nil when it gave none.
    public var audioSystemVendor: Int?
    /// The device asked is a TV itself (its own CEC type is 0: an Android TV / Google TV set),
    /// not a box plugged into one.
    public var selfIsTV = false
    /// A TV at CEC logical address 0, the name it gives itself ("" none) and its maker.
    public var tv = false
    public var tvName = ""
    public var tvVendor: Int?
    /// Port: where the sound really goes (`dumpsys audio`), nil: not said.
    public var output: AudioOutput?

    public init(forwarding: Bool?, audioSystem: String? = nil, audioSystemActive: Bool = false) {
        self.forwarding = forwarding
        self.audioSystem = audioSystem
        self.audioSystemActive = audioSystemActive
    }

    /// "Volume over HDMI-CEC" can be switched on for this box (PC: fling_tvaudio.cec_offered): with a
    /// receiver or soundbar on the bus always, else behind any TV but a Samsung, which acknowledges CEC
    /// volume and does nothing. Never for a TV itself.
    public var canForward: Bool {
        !selfIsTV && (audioSystem != nil || tvVendor != Self.samsungVendor)
    }
    public static let samsungVendor = 0x0000F0

    /// The box's own level is held at its top (it passes its volume keys on): no slider of it.
    /// nil: not known. A receiver in System Audio doesn't fix the box's level: which control
    /// is the main one is `AudioChain`'s choice.
    public var keysOnly: Bool? {
        if selfIsTV { return false }
        // a speaker of its own (Bluetooth, USB, …): its level is the device's own, whatever CEC does
        if let output, output.external, !output.fixed { return false }
        return forwarding
    }
}

/// Port: HDMI-CEC "fixed volume" — the box's own level stays at its top while its volume keys
/// move the TV, so a slider of that level jumps back after every drag. Such a box gets the
/// volume keys instead of the slider. What the box says over ADB decides; without ADB, a level
/// that stays at the top while keys go out is the only sign there is, until the level moves.
struct FixedVolume {
    private var hosts: Set<String> = []
    private var told: [String: Bool] = [:]

    /// What the box said over ADB (nil: nothing, back to the guess).
    mutating func told(host: String, keysOnly: Bool?) {
        told[host] = keysOnly
        if keysOnly != nil { hosts.remove(host) }
    }

    /// A walk gave up: the keys went out and the level stayed at the top.
    mutating func walkStuck(host: String, level: Int, max: Int, target: Int) {
        if told[host] == nil, level == max, target < level { hosts.insert(host) }
    }

    /// The level the panel shows for what the TV reported; nil on fixed volume.
    mutating func shown(_ volume: TVVolume?, host: String) -> TVVolume? {
        guard let volume else { return nil }
        if let keysOnly = told[host] { return keysOnly ? nil : volume }
        if volume.level < volume.max { hosts.remove(host) }
        return hosts.contains(host) ? nil : volume
    }
}
