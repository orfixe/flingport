/// Port: the TV's own volume, as RemoteSetVolumeLevel reports it.
public struct TVVolume: Equatable, Sendable {
    public let level: Int
    public let max: Int
    public let muted: Bool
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

    public init(forwarding: Bool?, audioSystem: String? = nil, audioSystemActive: Bool = false) {
        self.forwarding = forwarding
        self.audioSystem = audioSystem
        self.audioSystemActive = audioSystemActive
    }

    /// The box's own level is not the volume one hears: the keys, no slider. nil: not known.
    public var keysOnly: Bool? {
        if audioSystem != nil, audioSystemActive { return true }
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
