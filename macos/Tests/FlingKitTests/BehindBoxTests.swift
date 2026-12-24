// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
@testable import FlingKit

/// Port: the TV or receiver behind a box over its own network remote (`BehindBox`,
/// `BehindBoxVolume`): a box on a Samsung, a box on a TV FlingPort doesn't know, a receiver over
/// UPnP. Nothing here reaches the network: the requests are caught.
struct BehindBoxTests {

    private let box = "192.0.2.9"
    private let samsung = SamsungTV(ip: "192.0.2.20", name: "Demo Living Room", model: "QE55Q60", mac: "")

    private func renderer(maker: String, name: String, rc: String = "http://192.0.2.40:8080/rc") -> DLNARenderer {
        var r = DLNARenderer(name: name, maker: maker, model: "Demo AVR", avt: "http://192.0.2.40:8080/avt",
                             avtService: NetTVProto.upnpAVT)
        r.rc = rc
        r.rcService = NetTVProto.upnpRC
        return r
    }

    private func boxCEC(tvVendor: Int?, tvName: String = "TV", forwarding: Bool? = false) -> CECVolume {
        var cec = CECVolume(forwarding: forwarding)
        cec.tv = true
        cec.tvVendor = tvVendor
        cec.tvName = tvName
        return cec
    }

    // MARK: - which one

    @Test func onlyABoxThatDoesntPassItsKeysOnLooks() {
        #expect(BehindBox.wanted(boxCEC(tvVendor: 0x0000F0, forwarding: false)))
        #expect(BehindBox.wanted(boxCEC(tvVendor: 0x0000F0, forwarding: nil)))
        #expect(!BehindBox.wanted(boxCEC(tvVendor: 0x0000F0, forwarding: true)), "the keys reach the TV over HDMI-CEC")
        var set = boxCEC(tvVendor: 0x0000F0)
        set.selfIsTV = true
        #expect(!BehindBox.wanted(set), "an Android TV set is the TV")
        var bt = boxCEC(tvVendor: 0x0000F0)
        bt.output = AudioOutput(port: .bluetooth, device: "bt_a2dp")
        #expect(!BehindBox.wanted(bt), "a Bluetooth speaker plays, not the TV")
    }

    @Test func aBoxOnASamsungTheMacKnows() {
        let all = BehindBox.candidates(samsung: [samsung], netTVs: [], renderer: { _ in nil }, webosKeys: [:])
        let tv = BehindBox.tv(maker: AudioChain.tvMaker(vendor: 0x0000F0), cecName: "TV", box: box, in: all)
        #expect(tv?.host == "192.0.2.20" && tv?.way == .samsung)
        // two Samsungs: the one with the CEC name; neither: none
        let other = SamsungTV(ip: "192.0.2.21", name: "Demo Bedroom", model: "UE43", mac: "")
        let two = BehindBox.candidates(samsung: [samsung, other], netTVs: [], renderer: { _ in nil }, webosKeys: [:])
        #expect(BehindBox.tv(maker: "Samsung", cecName: "Demo Bedroom", box: box, in: two)?.host == "192.0.2.21")
        #expect(BehindBox.tv(maker: "Samsung", cecName: "TV", box: box, in: two) == nil, "several alike: none")
        // an LG behind the box with no LG known: none
        #expect(BehindBox.tv(maker: "LG", cecName: nil, box: box, in: all) == nil)
    }

    @Test func otherMakersByTheirOwnRemoteOrUPnP() {
        let lg = NetTV(kind: .webos, ip: "192.0.2.30", name: "Demo LG", model: "LG OLED")
        let philips = NetTV(kind: .philips, ip: "192.0.2.31", name: "Demo Philips", model: "")
        let roku = NetTV(kind: .roku, ip: "192.0.2.32", name: "Demo Sharp Roku TV", model: "")
        let sony = NetTV(kind: .dlna, ip: "192.0.2.33", name: "Demo Bravia", model: "")
        let kodi = NetTV(kind: .kodi, ip: "192.0.2.34", name: "Demo Kodi", model: "")
        let renderers = ["192.0.2.33": renderer(maker: "Sony Corporation", name: "Demo Bravia")]
        var all = BehindBox.candidates(samsung: [], netTVs: [lg, philips, roku, sony, kodi], renderer: { renderers[$0] },
                                       webosKeys: [:])
        #expect(!all.contains { $0.host == "192.0.2.30" }, "an LG without a key would ask \"Allow?\" on the TV")
        #expect(!all.contains { $0.host == "192.0.2.34" }, "Kodi is no TV's volume")
        all = BehindBox.candidates(samsung: [], netTVs: [lg, philips, roku, sony], renderer: { renderers[$0] },
                                   webosKeys: ["192.0.2.30": "demo-key"])
        #expect(BehindBox.tv(maker: "LG", cecName: nil, box: box, in: all)?.way == .webos)
        #expect(BehindBox.tv(maker: "LG", cecName: nil, box: box, in: all)?.keyID == "192.0.2.30")
        #expect(BehindBox.tv(maker: "Philips", cecName: nil, box: box, in: all)?.host == "192.0.2.31")
        #expect(BehindBox.tv(maker: "Sharp", cecName: nil, box: box, in: all)?.way == .roku)
        #expect(BehindBox.tv(maker: "Sony", cecName: nil, box: box, in: all)?.way == .upnp)
        #expect(BehindBox.tv(maker: nil, cecName: "Demo Bravia", box: box, in: all) == nil, "no maker: not guessed")
    }

    @Test func aReceiverOverUPnP() {
        let avr = NetTV(kind: .dlna, ip: "192.0.2.40", name: "Demo Receiver", model: "")
        let tvDMR = NetTV(kind: .dlna, ip: "192.0.2.41", name: "Demo Bravia", model: "")
        let renderers = ["192.0.2.40": renderer(maker: "Denon", name: "Demo Receiver"),
                         "192.0.2.41": renderer(maker: "Sony", name: "Demo Bravia", rc: "http://192.0.2.41:52323/rc")]
        let all = BehindBox.candidates(samsung: [], netTVs: [avr, tvDMR], renderer: { renderers[$0] }, webosKeys: [:])
        let r = BehindBox.receiver(maker: AudioChain.receiverMaker(vendor: 0x0005CD), cecName: "AVR", box: box, tv: nil, in: all)
        #expect(r?.host == "192.0.2.40" && r?.way == .upnp)
        // no maker said: by its CEC name only
        #expect(BehindBox.receiver(maker: nil, cecName: "Demo Receiver", box: box, tv: nil, in: all)?.host == "192.0.2.40")
        #expect(BehindBox.receiver(maker: nil, cecName: "AVR", box: box, tv: nil, in: all) == nil)
        // the box's TV is never its receiver
        #expect(BehindBox.receiver(maker: "Sony", cecName: nil, box: box, tv: "192.0.2.41", in: all) == nil)
    }

    // MARK: - the chain

    @Test func theNetworkTVIsTheMainOneTheBoxUnderIt() {
        var f = AudioChain.facts(name: "Demo Box", reported: TVVolume(level: 12, max: 15, muted: false),
                                 cec: boxCEC(tvVendor: 0x0000F0), levelHeld: false)
        f.tvHost = "192.0.2.20"
        f.tvName = "Demo Living Room"
        f.tvLevel = 30
        let c = AudioChain.decide(f)
        #expect(c.hops.map(\.kind) == [.tv, .box])
        #expect(c.main?.via == .network && c.main?.host == "192.0.2.20" && c.main?.percent == 30)
        #expect(c.main?.maker == "Samsung")
        #expect(c.others.first?.level == 12)
        #expect(c.autoOpen, "the box below its top holds the sound down")
        // its level not read yet: its keys over the network
        f.tvLevel = -1
        #expect(AudioChain.decide(f).main?.via == .network && AudioChain.decide(f).main?.known == false)
    }

    @Test func aTVTheMacDoesntKnowKeepsTheChoiceAsBefore() {
        let f = AudioChain.facts(name: "Demo Box", reported: TVVolume(level: 12, max: 15, muted: false),
                                 cec: boxCEC(tvVendor: 0x080046), levelHeld: false)
        let all = BehindBox.candidates(samsung: [samsung], netTVs: [], renderer: { _ in nil }, webosKeys: [:])
        #expect(BehindBox.tv(maker: AudioChain.tvMaker(vendor: 0x080046), cecName: "TV", box: box, in: all) == nil)
        let c = AudioChain.decide(f)
        #expect(c.hops.map(\.kind) == [.box], "the box's own level, as before")
        #expect(c.main?.level == 12)
    }

    @Test func aReceiverOnTheNetworkIsTheMainOne() {
        var cec = CECVolume(forwarding: false, audioSystem: "AVR", audioSystemActive: true)
        cec.tv = true
        cec.audioSystemVendor = 0x0005CD
        var f = AudioChain.facts(name: "Demo Box", reported: TVVolume(level: 15, max: 15, muted: false), cec: cec, levelHeld: false)
        f.receiverHost = "192.0.2.40"
        f.receiverLevel = 45
        let c = AudioChain.decide(f)
        #expect(c.main?.kind == .receiver && c.main?.via == .network && c.main?.percent == 45)
        #expect(c.main?.maker == "Denon")
    }

    // MARK: - the requests

    @MainActor final class Wire {
        var sent: [BehindBoxVolume.Request] = []
        var answer: (BehindBoxVolume.Request) -> String = { _ in "" }
        /// A UPnP fault (HTTP 500 with errorCode 501 "Action Failed", as a Tizen Samsung answers SetVolume).
        var faultOnSet = false
        var level = 8
        func sets() -> [BehindBoxVolume.Request] { sent.filter { $0.body?.contains("SetVolume") == true } }
    }

    /// The Samsung's own remote, caught: its token, the keys pressed, the pairing asked.
    @MainActor final class Keys: SamsungVolumeKeys {
        var onChange: (() -> Void)?
        var token = false
        var pressed: [String] = []
        var onPress: ((String) -> Void)?
        var paired: String?
        func hasToken(_ tokenKey: String, host: String) -> Bool { token }
        func press(_ key: String, host: String, tokenKey: String) async -> Bool {
            guard token else { return false }
            pressed.append(key)
            onPress?(key)
            await Task.yield()
            return true
        }
        func pair(host: String, tokenKey: String, name: String) { paired = host }
        func asking(_ host: String) -> Bool { paired == host && !token }
    }

    @MainActor private func volume(_ wire: Wire, renderer r: DLNARenderer? = nil, keys: Keys? = nil) -> BehindBoxVolume {
        BehindBoxVolume(send: { req in
            await MainActor.run { wire.sent.append(req) }
            let fault = await MainActor.run { wire.faultOnSet && req.body?.contains("SetVolume") == true }
            if fault { throw NetTVNet.Refused(status: 500) }
            return await MainActor.run { wire.answer(req) }
        }, findRenderer: { _ in r }, webosKeys: { [:] }, samsungKeys: keys ?? Keys(), stepGap: .zero)
    }

    private var samsungRC: DLNARenderer {
        renderer(maker: "Samsung Electronics", name: "Demo Living Room", rc: "http://192.0.2.20:9197/upnp/control/RenderingControl1")
    }

    /// A Samsung that reads its level (8) and refuses SetVolume, as a Tizen set does.
    @MainActor private func tizen(_ wire: Wire) {
        wire.faultOnSet = true
        wire.answer = { req in
            if req.body?.contains("GetVolume") == true { return "<CurrentVolume>\(wire.level)</CurrentVolume>" }
            if req.body?.contains("GetMute") == true { return "<CurrentMute>0</CurrentMute>" }
            return ""
        }
    }

    private var samsungCandidate: BehindBox.Candidate {
        BehindBox.candidates(samsung: [samsung], netTVs: [], renderer: { _ in nil }, webosKeys: [:])[0]
    }

    @MainActor @Test func aSamsungThatRefusesSetVolumeWithNoTokenIsOnlyShown() async {
        let wire = Wire()
        tizen(wire)
        let keys = Keys()
        let v = volume(wire, renderer: samsungRC, keys: keys)
        let c = samsungCandidate
        #expect(c.keyID == "192.0.2.20", "no MAC: its token is kept by address")
        #expect(v.canSet(c), "not known yet")
        await v.refresh(c)
        #expect(v.levels["192.0.2.20"]?.level == 8)
        #expect(wire.sets().first?.body?.contains("<DesiredVolume>8</DesiredVolume>") == true,
                "asked once with the level it has: nothing moves")
        #expect(!v.canSet(c) && v.canPair(c))
        // a slider would do nothing: nothing more is sent, no key, no "Allow?" on the TV
        let before = wire.sent.count
        v.set(c, 30)
        await v.key(c, ATVKeyCode.volumeUp)
        for _ in 0..<50 { await Task.yield() }
        #expect(wire.sets().count == 1 && keys.pressed.isEmpty && keys.paired == nil)
        #expect(wire.sent.count == before)
        // the chain: the box stays the main one, the TV's level shown under it
        var f = AudioChain.facts(name: "Demo Box", reported: TVVolume(level: 15, max: 15, muted: false),
                                 cec: boxCEC(tvVendor: 0x0000F0), levelHeld: false)
        f.tvHost = c.host; f.tvName = "Demo Living Room"; f.tvLevel = 8; f.tvReadOnly = true
        let chain = AudioChain.decide(f)
        #expect(chain.hops.map(\.kind) == [.box, .tv])
        #expect(chain.main?.via == .device && chain.main?.known == true)
        #expect(chain.others.first?.readOnly == true && chain.others.first?.percent == 8)
        // allowed: the TV asks, then its keys set the level
        v.pair(c)
        #expect(keys.paired == "192.0.2.20" && v.asking(c))
        keys.token = true
        #expect(v.canSet(c) && !v.canPair(c))
    }

    @MainActor @Test func aSamsungWithATokenStepsItsVolumeKeys() async {
        let wire = Wire()
        tizen(wire)
        let keys = Keys()
        keys.token = true
        // the TV moves with its keys: asked again after a pause, it says where it is
        keys.onPress = { wire.level += $0 == "KEY_VOLUP" ? 1 : $0 == "KEY_VOLDOWN" ? -1 : 0 }
        let v = volume(wire, renderer: samsungRC, keys: keys)
        let c = samsungCandidate
        await v.refresh(c)                                   // GetVolume 8, SetVolume refused
        #expect(v.canSet(c))
        v.set(c, 11)
        for _ in 0..<500 where keys.pressed.count < 3 { await Task.yield() }
        for _ in 0..<200 { await Task.yield() }
        #expect(keys.pressed == ["KEY_VOLUP", "KEY_VOLUP", "KEY_VOLUP"])
        #expect(wire.sets().count == 1, "RenderingControl isn't asked again this session")
        // the TV is asked what it has after the steps
        #expect(wire.sent.last?.body?.contains("GetMute") == true || wire.sent.last?.body?.contains("GetVolume") == true)

        // the newest level wins while the keys go
        keys.pressed.removeAll()
        v.set(c, 20)
        for _ in 0..<500 where keys.pressed.count < 2 { await Task.yield() }
        v.set(c, 9)
        var level: Int {
            11 + keys.pressed.filter { $0 == "KEY_VOLUP" }.count - keys.pressed.filter { $0 == "KEY_VOLDOWN" }.count
        }
        // by the clock: on a busy Mac a number of yields was over before the keys were
        for _ in 0..<500 where level != 9 { try? await Task.sleep(nanoseconds: 10_000_000) }
        try? await Task.sleep(nanoseconds: 50_000_000)
        #expect(level == 9, "ends at the newest level and stays: \(keys.pressed)")

        // − 🔇 + are the Samsung's own keys
        keys.pressed.removeAll()
        await v.key(c, ATVKeyCode.volumeDown)
        await v.key(c, ATVKeyCode.volumeMute)
        await v.key(c, ATVKeyCode.volumeUp)
        #expect(keys.pressed == ["KEY_VOLDOWN", "KEY_MUTE", "KEY_VOLUP"])
    }

    @MainActor @Test func aSamsungThatSetsOverUPnPKeepsIt() async {
        let wire = Wire()
        wire.answer = { req in req.body?.contains("GetVolume") == true ? "<CurrentVolume>8</CurrentVolume>" : "" }
        let keys = Keys()
        keys.token = true
        let v = volume(wire, renderer: samsungRC, keys: keys)
        let c = samsungCandidate
        await v.refresh(c)
        v.set(c, 12)
        for _ in 0..<500 where !wire.sets().contains(where: { $0.body?.contains(">12<") == true }) { await Task.yield() }
        #expect(wire.sets().contains { $0.body?.contains("<DesiredVolume>12</DesiredVolume>") == true })
        #expect(keys.pressed.isEmpty, "no keys when RenderingControl sets it")
    }

    @MainActor @Test func aReceiverThatRefusesSetVolumeIsOnlyRead() async {
        let wire = Wire()
        tizen(wire)
        let v = volume(wire, renderer: renderer(maker: "Denon", name: "Demo Receiver"))
        let c = BehindBox.Candidate(host: "192.0.2.40", name: "Demo Receiver", way: .upnp)
        await v.refresh(c)
        #expect(v.canSet(c), "only a Samsung is asked ahead")
        v.set(c, 30)
        for _ in 0..<500 where v.canSet(c) { await Task.yield() }
        #expect(!v.canSet(c) && !v.canPair(c))
    }

    @MainActor @Test func aUPnPLevelIsReadAndSet() async {
        let wire = Wire()
        wire.answer = { req in
            if req.body?.contains("GetVolume") == true { return "<CurrentVolume>35</CurrentVolume>" }
            if req.body?.contains("GetMute") == true { return "<CurrentMute>0</CurrentMute>" }
            return ""
        }
        let r = renderer(maker: "Denon", name: "Demo Receiver")
        let v = volume(wire, renderer: r)
        let c = BehindBox.Candidate(host: "192.0.2.40", name: "Demo Receiver", way: .upnp)
        await v.refresh(c)
        #expect(v.levels["192.0.2.40"] == TVVolume(level: 35, max: 100, muted: false))
        wire.sent.removeAll()
        v.set(c, 50)
        for _ in 0..<500 where !wire.sent.contains(where: { $0.body?.contains("GetMute") == true }) { await Task.yield() }
        let set = wire.sent.first { $0.body?.contains("SetVolume") == true }
        #expect(set?.url == "http://192.0.2.40:8080/rc")
        #expect(set?.body?.contains("<DesiredVolume>50</DesiredVolume>") == true)
        #expect(set?.headers["SOAPACTION"]?.contains("RenderingControl") == true)
    }

    @MainActor @Test func aSamsungsMuteGoesOverItsRenderingControl() async {
        let wire = Wire()
        wire.answer = { req in req.body?.contains("GetMute") == true ? "<CurrentMute>0</CurrentMute>" : "" }
        let r = renderer(maker: "Samsung Electronics", name: "Demo Living Room", rc: "http://192.0.2.20:9197/upnp/control/RenderingControl1")
        let v = volume(wire, renderer: r)
        await v.key(BehindBox.Candidate(host: "192.0.2.20", name: "Demo Living Room", way: .samsung), ATVKeyCode.volumeMute)
        let mute = wire.sent.first { $0.body?.contains("SetMute") == true }
        #expect(mute?.url.hasPrefix("http://192.0.2.20:9197/") == true)
        #expect(mute?.body?.contains("<DesiredMute>1</DesiredMute>") == true)
    }

    @MainActor @Test func panasonicPhilipsAndRokuTakeTheirOwnRequests() async {
        let wire = Wire()
        wire.answer = { req in
            if req.url.hasSuffix("audio/volume"), req.method == "GET" { return #"{"muted":false,"current":30,"min":0,"max":60}"# }
            return ""
        }
        let v = volume(wire)
        // Panasonic: RenderingControl at its fixed place, no search
        var viera = BehindBox.Candidate(host: "192.0.2.50", name: "Demo Viera", way: .viera)
        viera.api = 1
        await v.key(viera, ATVKeyCode.volumeMute)
        #expect(wire.sent.contains { $0.url == "http://192.0.2.50:55000/dmr/control_0" && $0.body?.contains("SetMute") == true })
        // Philips: its JointSpace level, then its key
        var philips = BehindBox.Candidate(host: "192.0.2.31", name: "Demo Philips", way: .philips)
        philips.api = 6
        await v.refresh(philips)
        #expect(v.levels["192.0.2.31"]?.level == 50)
        await v.key(philips, ATVKeyCode.volumeUp)
        #expect(wire.sent.contains { $0.url == "http://192.0.2.31:1925/6/input/key" && $0.body == #"{"key":"VolumeUp"}"# })
        // Roku: its keys only
        await v.key(BehindBox.Candidate(host: "192.0.2.32", name: "Demo Roku", way: .roku), ATVKeyCode.volumeDown)
        #expect(wire.sent.last?.url == "http://192.0.2.32:8060/keypress/VolumeDown")
    }

    // MARK: - the panel's state

    @MainActor @Test func theChosenBoxOnASamsungGetsItsSlider() async throws {
        let runner = SilentRunner()
        let state = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: runner),
                             browsers: BrowserReader(runner: runner))
        let d = try #require(UserDefaults(suiteName: "BehindBoxTests-\(UUID().uuidString)"))
        d.set(try JSONEncoder().encode([samsung]), forKey: SamsungHub.knownKey)
        // no search of the network: the hub knows the one TV, and nothing answers
        state.enableSamsung(SamsungHub(remote: SamsungRemote(tokens: MemorySamsungTokens()), defaults: d,
                                       discover: { .init(tvs: [], dlna: [:]) }, probe: { _ in nil }))
        let wire = Wire()
        wire.answer = { req in req.body?.contains("GetVolume") == true ? "<CurrentVolume>22</CurrentVolume>" : "" }
        state.behindBox = volume(wire, renderer: renderer(maker: "Samsung", name: "Demo Living Room",
                                                          rc: "http://192.0.2.20:9197/upnp/control/RenderingControl1"))
        await state.select(device: DeviceInfo(ip: box, name: "Demo Box", model: "Chromecast"))
        state.gotTVVolume(TVVolume(level: 15, max: 15, muted: false))
        state.gotCECVolume(host: box, boxCEC(tvVendor: 0x0000F0))
        var c = state.audioChain
        #expect(c.hops.map(\.kind) == [.tv, .box])
        #expect(c.main?.via == .network && c.main?.host == "192.0.2.20" && c.main?.known == false)
        #expect(c.main?.name == "Demo Living Room", "the CEC name \"TV\" says nothing: the network's name")
        await state.refreshNetworkHops()
        c = state.audioChain
        #expect(c.main?.level == 22)
        state.setVolume(of: try #require(c.main), to: 40)
        for _ in 0..<500 where !wire.sent.contains(where: { $0.body?.contains(">40<") == true }) { await Task.yield() }
        #expect(wire.sent.contains { $0.body?.contains("<DesiredVolume>40</DesiredVolume>") == true })
        #expect(state.selectedDevice?.ip == box, "the box stays chosen")
        // the box passes its keys on after all: the TV over HDMI-CEC, as before
        state.gotCECVolume(host: box, boxCEC(tvVendor: 0x0000F0, forwarding: true))
        #expect(state.audioChain.main?.via == .device)
    }

    /// A closed panel keeps its views: their loop asked the TV every 8 s for as long as FlingPort ran.
    @MainActor @Test func aClosedPanelAsksNothing() async throws {
        let runner = SilentRunner()
        let state = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: runner), browsers: BrowserReader(runner: runner))
        let d = try #require(UserDefaults(suiteName: "BehindBoxTests-\(UUID().uuidString)"))
        d.set(try JSONEncoder().encode([samsung]), forKey: SamsungHub.knownKey)
        state.enableSamsung(SamsungHub(remote: SamsungRemote(tokens: MemorySamsungTokens()), defaults: d,
                                       discover: { .init(tvs: [], dlna: [:]) }, probe: { _ in nil }))
        let wire = Wire()
        wire.answer = { $0.body?.contains("GetVolume") == true ? "<CurrentVolume>22</CurrentVolume>" : "" }
        state.behindBox = volume(wire, renderer: samsungRC)
        await state.select(device: DeviceInfo(ip: box, name: "Demo Box", model: "Chromecast"))
        state.gotTVVolume(TVVolume(level: 15, max: 15, muted: false))
        state.gotCECVolume(host: box, boxCEC(tvVendor: 0x0000F0))
        for _ in 0..<200 where state.audioChain.main?.level != 22 { try await Task.sleep(for: .milliseconds(20)) }     // choosing the box read it
        let before = wire.sent.count
        let loop = Task { await state.watchNetworkHops(every: .milliseconds(50)) }
        defer { loop.cancel() }
        try await Task.sleep(for: .milliseconds(4500))              // one TV is asked every 4 s at most
        #expect(wire.sent.count == before)
        state.remoteIsPinned = { true }                             // the remote's own window shows it
        for _ in 0..<200 where wire.sent.count == before { try await Task.sleep(for: .milliseconds(20)) }
        #expect(wire.sent.count > before)
    }

    @MainActor @Test func openingThePanelReadsTheLevelAtOnce() async throws {
        let runner = SilentRunner()
        let state = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: runner), browsers: BrowserReader(runner: runner))
        let d = try #require(UserDefaults(suiteName: "BehindBoxTests-\(UUID().uuidString)"))
        d.set(try JSONEncoder().encode([samsung]), forKey: SamsungHub.knownKey)
        state.enableSamsung(SamsungHub(remote: SamsungRemote(tokens: MemorySamsungTokens()), defaults: d,
                                       discover: { .init(tvs: [], dlna: [:]) }, probe: { _ in nil }))
        let wire = Wire()
        wire.answer = { $0.body?.contains("GetVolume") == true ? "<CurrentVolume>22</CurrentVolume>" : "" }
        state.behindBox = volume(wire, renderer: samsungRC)
        await state.select(device: DeviceInfo(ip: box, name: "Demo Box", model: "Chromecast"))
        state.gotTVVolume(TVVolume(level: 15, max: 15, muted: false))
        state.gotCECVolume(host: box, boxCEC(tvVendor: 0x0000F0))
        state.panelIsOpen = true
        for _ in 0..<200 where state.audioChain.main?.level != 22 { try await Task.sleep(for: .milliseconds(20)) }
        #expect(state.audioChain.main?.level == 22)
    }

    @MainActor @Test func aTizenSamsungBehindTheBoxIsShownUnderItUntilAllowed() async throws {
        let runner = SilentRunner()
        let state = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: runner),
                             browsers: BrowserReader(runner: runner))
        let d = try #require(UserDefaults(suiteName: "BehindBoxTests-\(UUID().uuidString)"))
        d.set(try JSONEncoder().encode([samsung]), forKey: SamsungHub.knownKey)
        state.enableSamsung(SamsungHub(remote: SamsungRemote(tokens: MemorySamsungTokens()), defaults: d,
                                       discover: { .init(tvs: [], dlna: [:]) }, probe: { _ in nil }))
        let wire = Wire()
        tizen(wire)
        let keys = Keys()
        state.behindBox = volume(wire, renderer: samsungRC, keys: keys)
        await state.select(device: DeviceInfo(ip: box, name: "Demo Box", model: "Chromecast"))
        state.gotTVVolume(TVVolume(level: 15, max: 15, muted: false))
        state.gotCECVolume(host: box, boxCEC(tvVendor: 0x0000F0))
        await state.refreshNetworkHops()
        var c = state.audioChain
        #expect(c.hops.map(\.kind) == [.box, .tv], "no dead slider: the box stays the main one")
        let tv = try #require(c.others.first)
        #expect(tv.readOnly && tv.percent == 8 && tv.host == "192.0.2.20")
        #expect(state.canAllowControl(tv) && !state.askingToAllow(tv))
        state.allowControl(of: tv)
        #expect(keys.paired == "192.0.2.20" && state.askingToAllow(tv))
        #expect(state.selectedDevice?.ip == box, "the box stays chosen")
        // allowed on the TV: its keys take the level, it is the main one again
        keys.token = true
        c = state.audioChain
        #expect(c.hops.map(\.kind) == [.tv, .box])
        #expect(c.main?.via == .network && c.main?.level == 8)
        state.setVolume(of: try #require(c.main), to: 6)
        for _ in 0..<500 where keys.pressed.count < 2 { await Task.yield() }
        #expect(keys.pressed == ["KEY_VOLDOWN", "KEY_VOLDOWN"])
    }
}
