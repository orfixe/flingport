// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
@testable import FlingKit

/// Port: Kodi (JSON-RPC), plain DLNA renderers (UPnP) and Fire TV (adb shell) — requests and
/// canned answers, no device needed. Addresses are documentation ones (192.0.2.x).
struct KodiProtoTests {

    @Test func requestIsJSONRPC() throws {
        let text = KodiProto.request("Input.Up")
        let m = try #require(NetTVProto.json(text) as? [String: Any])
        #expect(m["jsonrpc"] as? String == "2.0")
        #expect(m["method"] as? String == "Input.Up")
        #expect((m["params"] as? [String: Any])?.isEmpty == true)
        #expect(KodiProto.request("Player.Open", ["item": ["file": "http://192.0.2.10/a.mp4"]])
                == #"{"id":1,"jsonrpc":"2.0","method":"Player.Open","params":{"item":{"file":"http://192.0.2.10/a.mp4"}}}"#)
    }

    @Test func authorization() {
        #expect(KodiProto.authorization(user: "kodi", password: "demo") == "Basic a29kaTpkZW1v")
        #expect(KodiProto.authorization(user: "", password: "") == nil)
    }

    @Test func results() throws {
        #expect(try KodiProto.result(#"{"id":1,"jsonrpc":"2.0","result":"pong"}"#) as? String == "pong")
        #expect(throws: KodiProto.Failure.error("Invalid params.")) {
            try KodiProto.result(#"{"error":{"code":-32602,"message":"Invalid params."},"id":1,"jsonrpc":"2.0"}"#)
        }
        #expect(throws: KodiProto.Failure.notJSONRPC) { try KodiProto.result("<html>router</html>") }
        #expect(throws: KodiProto.Failure.notJSONRPC) { try KodiProto.result(#"{"status":"ok"}"#) }
    }

    @Test func probe() {
        let pong = #"{"id":1,"jsonrpc":"2.0","result":"pong"}"#
        #expect(KodiProto.probe(status: 200, wwwAuthenticate: nil, body: pong) == .pong)
        #expect(KodiProto.probe(status: 401, wwwAuthenticate: #"Basic realm="Kodi""#, body: "") == .login)
        #expect(KodiProto.probe(status: 401, wwwAuthenticate: #"Basic realm="XBMC""#, body: "") == .login)
        #expect(KodiProto.probe(status: 401, wwwAuthenticate: #"Basic realm="Router""#, body: "") == nil)
        #expect(KodiProto.probe(status: 200, wwwAuthenticate: nil, body: "<html/>") == nil)
        #expect(KodiProto.probe(status: 404, wwwAuthenticate: nil, body: pong) == nil)
    }

    @Test func names() {
        let props: [String: Any] = ["name": "Kodi", "version": ["major": 21, "minor": 1, "tag": "stable"]]
        let n = KodiProto.names(properties: props, labels: ["System.FriendlyName": "Living room"])
        #expect(n.name == "Living room")
        #expect(n.model == "Kodi 21.1")
        let none = KodiProto.names(properties: nil, labels: ["System.FriendlyName": " "])
        #expect(none.name == "Kodi" && none.model == "Kodi")
    }

    @Test func keys() throws {
        #expect(KodiProto.key(19)?.method == "Input.Up")
        #expect(KodiProto.key(23)?.method == "Input.Select")
        #expect(KodiProto.key(66)?.method == "Input.Select")
        #expect(KodiProto.key(4)?.method == "Input.Back")
        #expect(KodiProto.key(3)?.method == "Input.Home")
        #expect(KodiProto.key(82)?.method == "Input.ContextMenu")
        let up = try #require(KodiProto.key(24))
        #expect(up.method == "Application.SetVolume" && up.params["volume"] as? String == "increment")
        #expect(KodiProto.key(164)?.params["mute"] as? String == "toggle")
        #expect(KodiProto.key(10)?.params["action"] as? String == "number3")
        #expect(KodiProto.key(67)?.params["action"] as? String == "backspace")
        #expect(KodiProto.key(89)?.params["action"] as? String == "stepback")
        #expect(KodiProto.key(90)?.params["action"] as? String == "stepforward")
        #expect(KodiProto.key(26) == nil)                  // power: Kodi has none
        #expect(KodiProto.playPause(85) as? String == "toggle")
        #expect(KodiProto.playPause(126) as? Bool == true)
        #expect(KodiProto.playPause(127) as? Bool == false)
        #expect(KodiProto.playPause(19) == nil)
    }

    @Test func activePlayers() {
        let r: [Any] = [["playerid": 0, "playertype": "internal", "type": "audio"],
                        ["playerid": 1, "playertype": "internal", "type": "video"], ["type": "picture"]]
        #expect(KodiProto.activePlayers(r) == [1, 0])
        #expect(KodiProto.activePlayers([Any]()) == [])
        #expect(KodiProto.activePlayers(nil) == [])
    }

    @Test func openLinks() throws {
        let yt = try #require(KodiProto.open("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=5"))
        #expect(yt.method == "Player.Open")
        #expect((yt.params["item"] as? [String: Any])?["file"] as? String == KodiProto.youtubePlugin + "dQw4w9WgXcQ")
        let file = try #require(KodiProto.open("http://192.0.2.20:8000/movie.mkv"))
        #expect((file.params["item"] as? [String: Any])?["file"] as? String == "http://192.0.2.20:8000/movie.mkv")
        #expect(KodiProto.open("plugin.video.youtube")?.method == "Addons.ExecuteAddon")
        #expect(KodiProto.open("netflix://") == nil)
        #expect(KodiProto.open("vnd.youtube.launch://") == nil)
    }

    @Test func volume() {
        let v = KodiProto.volume(["volume": 42, "muted": true])
        #expect(v?.level == 42 && v?.muted == true)
        #expect(KodiProto.volume(["volume": 150])?.level == 100)
        #expect(KodiProto.volume(["muted": false]) == nil)
        #expect(KodiProto.setVolume(130).1["volume"] as? Int == 100)
    }

    @Test func nowPlayingEpisode() throws {
        let item: [String: Any] = ["item": ["type": "episode", "title": "Pilot", "showtitle": "Demo Show", "season": 1,
                                            "episode": 2, "thumbnail": "image://http%3a%2f%2f192.0.2.5%2fa.jpg/", "label": "Pilot"]]
        let progress: [String: Any] = ["speed": 1, "time": ["hours": 0, "minutes": 1, "seconds": 5, "milliseconds": 0],
                                       "totaltime": ["hours": 0, "minutes": 42, "seconds": 10, "milliseconds": 0]]
        let n = try #require(KodiProto.nowPlaying(item: item, progress: progress, base: "http://192.0.2.30:8080"))
        #expect(n.title == "Pilot")
        #expect(n.subtitle == "Demo Show · S1E2")
        #expect(n.position == 65 && n.duration == 2530)
        #expect(n.playing == true)
        #expect(n.timeLine == "1:05 / 42:10")
        #expect(n.artwork?.absoluteString.hasPrefix("http://192.0.2.30:8080/image/image%3A%2F%2F") == true)
    }

    @Test func nowPlayingSongPausedAndNothing() throws {
        let song: [String: Any] = ["item": ["type": "song", "title": "Demo Song", "artist": ["Band A", "Band B"]]]
        let n = try #require(KodiProto.nowPlaying(item: song, progress: ["speed": 0], base: "http://192.0.2.30:8080"))
        #expect(n.subtitle == "Band A, Band B")
        #expect(n.playing == false)
        #expect(n.timeLine == "")
        #expect(KodiProto.nowPlaying(item: ["item": ["type": "unknown", "label": ""]], progress: nil, base: "") == nil)
        let yt: [String: Any] = ["item": ["title": "", "file": KodiProto.youtubePlugin + "abc123def"]]
        #expect(KodiProto.nowPlaying(item: yt, progress: nil, base: "")?.title == "YouTube")
        #expect(MediaNowPlaying.clock(3725) == "1:02:05")
    }
}

struct DLNAProtoTests {

    static let description = """
    <?xml version="1.0"?>
    <root xmlns="urn:schemas-upnp-org:device-1-0">
    <device><deviceType>urn:schemas-upnp-org:device:MediaRenderer:1</deviceType>
    <friendlyName>Demo &amp; Living room TV</friendlyName><manufacturer>Hisense</manufacturer>
    <modelName>55A6</modelName><UDN>uuid:00000000-0000-0000-0000-000000000001</UDN>
    <serviceList>
    <service><serviceType>urn:schemas-upnp-org:service:ConnectionManager:1</serviceType><controlURL>/cm/control</controlURL></service>
    <service>
    <serviceType>urn:schemas-upnp-org:service:RenderingControl:1</serviceType>
    <controlURL>/upnp/control/rc</controlURL><SCPDURL>/rc.xml</SCPDURL></service>
    <service><serviceType>urn:schemas-upnp-org:service:AVTransport:1</serviceType>
    <controlURL>upnp/control/avt</controlURL></service>
    </serviceList></device></root>
    """

    @Test func describe() throws {
        let r = try #require(DLNAProto.describe(Self.description, url: "http://192.0.2.40:49152/description.xml"))
        #expect(r.name == "Demo & Living room TV")
        #expect(r.label == "Hisense 55A6")
        #expect(r.avt == "http://192.0.2.40:49152/upnp/control/avt")
        #expect(r.avtService == "urn:schemas-upnp-org:service:AVTransport:1")
        #expect(r.rc == "http://192.0.2.40:49152/upnp/control/rc")
        #expect(r.udn == "uuid:00000000-0000-0000-0000-000000000001")
        #expect(r.location == "http://192.0.2.40:49152/description.xml")
        #expect(DLNAProto.ownedBy(r, ip: "192.0.2.40") == r)
        #expect(DLNAProto.ownedBy(r, ip: "192.0.2.41") == nil)
    }

    @Test func urlBaseAndForeignRenderingControl() throws {
        let x = """
        <root><URLBase>http://192.0.2.40:8200/</URLBase><device><friendlyName>Receiver</friendlyName>
        <serviceList><service><serviceType>urn:schemas-upnp-org:service:AVTransport:2</serviceType>
        <controlURL>avt</controlURL></service><service><serviceType>urn:schemas-upnp-org:service:RenderingControl:1</serviceType>
        <controlURL>http://192.0.2.99/rc</controlURL></service></serviceList></device></root>
        """
        let r = try #require(DLNAProto.describe(x, url: "http://192.0.2.40:1400/xml/device.xml"))
        #expect(r.avt == "http://192.0.2.40:8200/avt")
        #expect(r.avtService.hasSuffix("AVTransport:2"))
        let own = try #require(DLNAProto.ownedBy(r, ip: "192.0.2.40"))
        #expect(own.rc.isEmpty && own.rcService.isEmpty)       // another host's volume isn't used
        #expect(r.label == "DLNA")
        // a media server (no AVTransport) is not a renderer
        #expect(DLNAProto.describe("<root><device><friendlyName>NAS</friendlyName><serviceList><service><serviceType>"
            + "urn:schemas-upnp-org:service:ContentDirectory:1</serviceType><controlURL>/cd</controlURL></service>"
            + "</serviceList></device></root>", url: "http://192.0.2.50/d.xml") == nil)
    }

    @Test func softwarePlayersAreNotListed() {
        #expect(DLNAProto.isSoftwarePlayer(maker: "Microsoft Corporation", model: "Windows Media Player"))
        #expect(DLNAProto.isSoftwarePlayer(maker: "", model: "BubbleUPnP Renderer"))
        #expect(DLNAProto.isSoftwarePlayer(maker: "VideoLAN", model: "VLC"))
        #expect(DLNAProto.isSoftwarePlayer(maker: "Synology Inc", model: "DS218"))
        #expect(DLNAProto.isSoftwarePlayer(maker: "Plex, Inc.", model: "Plex Media Player"))
        #expect(DLNAProto.isSoftwarePlayer(maker: "", model: "gmediarender"))
        #expect(!DLNAProto.isSoftwarePlayer(maker: "Microsoft Corporation", model: "Xbox One"))
        #expect(!DLNAProto.isSoftwarePlayer(maker: "Hisense", model: "55A6"))
        #expect(!DLNAProto.isSoftwarePlayer(maker: "Denon", model: "AVR-X1700H"))
        #expect(DLNAProto.isKodi(maker: "XBMC Foundation", model: "Kodi"))
        #expect(!DLNAProto.isKodi(maker: "TCL", model: "C805"))
    }

    @Test func locationsPreferRenderers() {
        let a = "HTTP/1.1 200 OK\r\nST: urn:schemas-upnp-org:device:Basic:1\r\nLOCATION: http://192.0.2.40:1/basic.xml\r\n"
        let b = "HTTP/1.1 200 OK\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\nLocation: http://192.0.2.40:2/dmr.xml\r\n"
        let c = "HTTP/1.1 200 OK\r\nST: x\r\nLOCATION: https://192.0.2.40/secure.xml\r\n"
        #expect(DLNAProto.locations([a, b, b, c]) == ["http://192.0.2.40:2/dmr.xml", "http://192.0.2.40:1/basic.xml"])
    }

    /// A renderer that counts its volume to 30: shown and set in percent, stepped by one of its own steps.
    @Test func aRendererWithItsOwnVolumeScale() throws {
        var r = try #require(DLNAProto.describe(Self.description, url: "http://192.0.2.40:49152/description.xml"))
        let scpd = """
        <scpd><serviceStateTable>
        <stateVariable><name>Mute</name><dataType>boolean</dataType></stateVariable>
        <stateVariable sendEvents="no"><name>Volume</name><dataType>ui2</dataType>
        <allowedValueRange><minimum>0</minimum><maximum>30</maximum><step>1</step></allowedValueRange></stateVariable>
        </serviceStateTable></scpd>
        """
        #expect(DLNAProto.volumeMax(scpd: scpd) == 30)
        #expect(DLNAProto.volumeMax(scpd: "<scpd><stateVariable><name>Volume</name></stateVariable></scpd>") == nil)
        #expect(DLNAProto.volumeMax(scpd: scpd.replacingOccurrences(of: "30", with: "0")) == nil)
        let answer = "<u:GetVolumeResponse><CurrentVolume>15</CurrentVolume></u:GetVolumeResponse>"
        #expect(DLNAProto.percent(answer, r) == 15 && r.volumeTop == 100, "100 unless it says otherwise")
        r.volumeMax = 30
        #expect(DLNAProto.percent(answer, r) == 50 && DLNAProto.rawVolume(answer, r) == 15)
        #expect(DLNAProto.setVolume(r, 50).1.contains("<DesiredVolume>15</DesiredVolume>"))
        #expect(DLNAProto.setVolume(r, 140).1.contains("<DesiredVolume>30</DesiredVolume>"))
        #expect(DLNAProto.stepped(raw: 15, up: true, r) == 16 && DLNAProto.stepped(raw: 15, up: false, r) == 14)
        #expect(DLNAProto.stepped(raw: 30, up: true, r) == 30 && DLNAProto.stepped(raw: 0, up: false, r) == 0)
        r.volumeMax = nil
        #expect(DLNAProto.stepped(raw: 15, up: true, r) == 17)
        // a renderer kept by an earlier version has neither field
        let old = try JSONDecoder().decode(DLNARenderer.self, from: Data(#"{"name":"A","maker":"","model":"","avt":"http://192.0.2.40/a","avtService":"s","rc":"","rcService":"","presentation":"","udn":"","location":""}"#.utf8))
        #expect(old.volumeTop == 100)
    }

    @Test func calls() throws {
        let r = try #require(DLNAProto.describe(Self.description, url: "http://192.0.2.40:49152/description.xml"))
        let play = DLNAProto.play(r)
        #expect(play.0 == "\"urn:schemas-upnp-org:service:AVTransport:1#Play\"")
        #expect(play.1.contains("<InstanceID>0</InstanceID><Speed>1</Speed>"))
        let seek = DLNAProto.seek(r, to: 3725)
        #expect(seek.1.contains("<Unit>REL_TIME</Unit><Target>1:02:05</Target>"))
        let vol = DLNAProto.setVolume(r, 140)
        #expect(vol.0.hasSuffix("RenderingControl:1#SetVolume\""))
        #expect(vol.1.contains("<Channel>Master</Channel><DesiredVolume>100</DesiredVolume>"))
        #expect(DLNAProto.setMute(r, true).1.contains("<DesiredMute>1</DesiredMute>"))
        let uri = DLNAProto.setURI(r, url: "http://192.0.2.1:8000/a&b.mp4", title: "Demo <1>", mime: "video/mp4")
        #expect(uri.1.contains("<CurrentURI>http://192.0.2.1:8000/a&amp;b.mp4</CurrentURI>"))
        #expect(uri.1.contains("Demo &amp;lt;1&amp;gt;"))
        var r2 = r
        r2.avtService = "urn:schemas-upnp-org:service:AVTransport:2"
        let uri2 = DLNAProto.setURI(r2, url: "http://192.0.2.1/a.mp3", title: "", mime: "audio/mpeg")
        #expect(uri2.0 == "\"urn:schemas-upnp-org:service:AVTransport:2#SetAVTransportURI\"")
        #expect(!uri2.1.contains("AVTransport:1"))
    }

    @Test func keysAndToggle() {
        #expect(DLNAProto.action(85) == "")
        #expect(DLNAProto.action(126) == "Play")
        #expect(DLNAProto.action(127) == "Pause")
        #expect(DLNAProto.action(86) == "Stop")
        #expect(DLNAProto.action(19) == nil)
        #expect(DLNAProto.toggle(state: "PLAYING", lastPlaying: false) == "Pause")
        #expect(DLNAProto.toggle(state: "PAUSED_PLAYBACK", lastPlaying: true) == "Play")
        #expect(DLNAProto.toggle(state: "STOPPED", lastPlaying: true) == "Play")
        #expect(DLNAProto.toggle(state: nil, lastPlaying: true) == "Pause")
        #expect(DLNAProto.toggle(state: nil, lastPlaying: false) == "Play")
    }

    @Test func answers() {
        let transport = """
        <s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><u:GetTransportInfoResponse
        xmlns:u="urn:schemas-upnp-org:service:AVTransport:1"><CurrentTransportState>PLAYING</CurrentTransportState>
        <CurrentTransportStatus>OK</CurrentTransportStatus></u:GetTransportInfoResponse></s:Body></s:Envelope>
        """
        #expect(DLNAProto.transportState(transport) == "PLAYING")
        let pos = """
        <s:Envelope><s:Body><u:GetPositionInfoResponse><Track>1</Track><TrackDuration>0:42:10</TrackDuration>
        <TrackMetaData>&lt;DIDL-Lite&gt;&lt;item&gt;&lt;dc:title&gt;Demo &amp;amp; clip&lt;/dc:title&gt;&lt;/item&gt;&lt;/DIDL-Lite&gt;</TrackMetaData>
        <RelTime>0:01:05.250</RelTime><AbsTime>NOT_IMPLEMENTED</AbsTime></u:GetPositionInfoResponse></s:Body></s:Envelope>
        """
        let p = DLNAProto.position(pos)
        #expect(p.position == 65 && p.duration == 2530)
        #expect(p.title == "Demo & clip")
        #expect(DLNAProto.seconds("NOT_IMPLEMENTED") == nil)
        #expect(DLNAProto.seconds("00:00:00") == 0)
        #expect(DLNAProto.position("<TrackDuration>0:00:00</TrackDuration><RelTime>0:00:00</RelTime>").duration == nil)
        #expect(DLNAProto.seekTarget(position: 5, by: -10, duration: 100) == 0)
        #expect(DLNAProto.seekTarget(position: 95, by: 10, duration: 100) == 99)
        #expect(DLNAProto.seekTarget(position: 95, by: 10, duration: nil) == 105)
        #expect(DLNAProto.muted("<u:GetMuteResponse><CurrentMute>1</CurrentMute></u:GetMuteResponse>"))
        #expect(!DLNAProto.muted("<CurrentMute>0</CurrentMute>"))
        #expect(NetTVProto.volumeOf("<u:GetVolumeResponse><CurrentVolume>17</CurrentVolume></u:GetVolumeResponse>") == 17)
    }
}

struct FireTVProtoTests {

    @Test func identified() {
        #expect(FireTVProto.isFireTV(maker: "Amazon", model: "AFTMM"))
        #expect(FireTVProto.isFireTV(maker: "", model: "AFTKA"))
        #expect(!FireTVProto.isFireTV(maker: "Google", model: "Chromecast"))
        #expect(!FireTVProto.isFireTV(maker: "NVIDIA", model: "SHIELD Android TV"))
        #expect(FireTVProto.model(fromProps: "Amazon/AFTMM\n") == "AFTMM")
        #expect(FireTVProto.model(fromProps: "Amazon/\n") == "Fire TV")
        #expect(FireTVProto.model(fromProps: "Xiaomi/MIBOX4\n") == nil)
        #expect(FireTVProto.model(fromProps: "error: device unauthorized") == nil)
        let dial = "<root><device><friendlyName>Demo Fire TV</friendlyName><manufacturer>Amazon</manufacturer>"
            + "<modelName>AFTSSS</modelName></device></root>"
        let d = FireTVProto.describe(dial)
        #expect(d?.name == "Demo Fire TV" && d?.model == "AFTSSS")
        #expect(FireTVProto.describe("<root><device><manufacturer>Google Inc.</manufacturer><modelName>Eureka Dongle</modelName></device></root>") == nil)
    }

    @Test func keys() {
        #expect(FireTVProto.keyCommand(19) == "input keyevent 19")
        #expect(FireTVProto.keyCommand(85) == "input keyevent 85")
        #expect(FireTVProto.keyCommand(26) == "input keyevent 26")
        #expect(FireTVProto.keyCommand(9999) == nil)
    }

    @Test func apps() {
        #expect(FireTVProto.packages(for: "com.google.android.youtube.tv") == ["com.amazon.firetv.youtube", "com.google.android.youtube.tv"])
        #expect(FireTVProto.packages(for: "com.amazon.amazonvideo.livingroom") == ["com.amazon.avod", "com.amazon.amazonvideo.livingroom"])
        #expect(FireTVProto.packages(for: "com.netflix.ninja") == ["com.netflix.ninja"])
        #expect(FireTVProto.launchCommand("com.netflix.ninja") == "monkey -p com.netflix.ninja -c android.intent.category.LAUNCHER 1")
        #expect(FireTVProto.launchCommand("x; reboot") == nil)
        #expect(FireTVProto.launchFailed("** No activities found to run, monkey aborted."))
        #expect(!FireTVProto.launchFailed("Events injected: 1"))
    }

    @Test func links() {
        #expect(FireTVProto.viewCommand("https://youtu.be/dQw4w9WgXcQ", mime: nil)
                == "am start -a android.intent.action.VIEW -d 'https://youtu.be/dQw4w9WgXcQ' -p com.amazon.firetv.youtube")
        #expect(FireTVProto.viewCommand("http://192.0.2.1/it's.mp4", mime: "video/mp4")
                == "am start -a android.intent.action.VIEW -d 'http://192.0.2.1/it'\\''s.mp4' -t 'video/mp4'")
        #expect(FireTVProto.viewCommand("file:///etc/passwd", mime: nil) == nil)
        #expect(FireTVProto.viewFailed("Error: Activity not started, unable to resolve Intent"))
    }
}

struct MediaTVCapabilityTests {

    @Test func blocksPerKind() {
        let dlna = NetTVKind.dlna.capabilities
        #expect(!dlna.shows(block: "modes") && !dlna.shows(block: "apps") && !dlna.shows(block: "keyboard"))
        #expect(dlna.shows(block: "volume") && dlna.shows(block: "tv"))
        let kodi = NetTVKind.kodi.capabilities
        #expect(kodi.shows(block: "modes") && kodi.shows(block: "keyboard") && !kodi.shows(block: "apps"))
        let fire = NetTVKind.firetv.capabilities
        #expect(fire.shows(block: "apps") && fire.shows(block: "modes") && fire.contains(.volumeKeys) && !fire.contains(.volumeLevel))
        #expect(!NetTVKind.philips.capabilities.shows(block: "keyboard"))
        #expect(NetTVKind.webos.capabilities.shows(block: "apps"))
        #expect(NetTVCapabilities([]).shows(block: "tv"))
        #expect(!NetTVCapabilities([]).shows(block: "volume"))
    }

    @MainActor @Test func rendererWithoutVolume() throws {
        let d = try #require(UserDefaults(suiteName: "MediaTVTests-\(UUID().uuidString)"))
        let driver = MediaTVDriver(defaults: d, logins: MemoryKodiLogins(), locateADB: { nil })
        var r = DLNARenderer(name: "Demo", maker: "TCL", model: "C805", avt: "http://192.0.2.40/avt",
                             avtService: NetTVProto.upnpAVT)
        driver.remember(renderer: r, for: "192.0.2.40")
        let tv = NetTV(kind: .dlna, ip: "192.0.2.40", name: "Demo", model: "TCL C805")
        #expect(!driver.capabilities(tv).contains(.volumeLevel))
        #expect(!driver.capabilities(tv).shows(block: "volume"))
        r.rc = "http://192.0.2.40/rc"; r.rcService = NetTVProto.upnpRC
        driver.remember(renderer: r, for: "192.0.2.40")
        #expect(driver.capabilities(tv).shows(block: "volume"))
        driver.remember(kodiPort: 8081, for: "192.0.2.41")
        #expect(driver.kodiPort("192.0.2.41") == 8081)
        #expect(driver.kodiPort("192.0.2.42") == KodiProto.defaultPort)
        driver.forget("192.0.2.40")
        #expect(driver.renderer("192.0.2.40") == nil)
    }

    @Test func loginsInMemory() {
        let s = MemoryKodiLogins()
        s.save(user: "kodi", password: "demo", for: "192.0.2.30")
        #expect(s.login(for: "192.0.2.30")?.password == "demo")
        s.remove(for: "192.0.2.30")
        #expect(s.login(for: "192.0.2.30") == nil)
    }

    @Test func kindsInTheList() {
        #expect(DeviceKind.of(.kodi) == .kodi)
        #expect(DeviceKind.of(.dlna) == .dlna)
        #expect(DeviceKind.of(.firetv) == .fireTV)
        #expect(NetTVKind.firetv.label == "Fire TV · ADB")
        #expect(NetTV(kind: .dlna, ip: "192.0.2.40", name: "Demo", model: "").device.model == "DLNA")
        // a list saved before these kinds still reads
        let old = #"[{"kind":"roku","ip":"192.0.2.60","name":"Demo","model":"Roku","mac":"","mac2":"","uuid":"","api":1}]"#
        #expect((try? JSONDecoder().decode([NetTV].self, from: Data(old.utf8)))?.first?.kind == .roku)
    }
}

private struct QuietRunner: ProcessRunning {
    func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
        ProcessResult(exitCode: 0, stdout: "", stderr: "", timedOut: false)
    }
    func run(_ executable: String, _ args: [String]) throws -> String { "" }
}

@MainActor private final class Log { var lines: [String] = [] }

/// Port: what a TV answers never crashes the app; a renderer on a new port is found again;
/// Kodi and a Fire TV get the whole field; a TV's commands go in order.
struct NetTVSafetyTests {

    @Test func dlnaTimeTooLongIsUnknown() {
        #expect(DLNAProto.seconds("1:02:03") == 3723)
        #expect(DLNAProto.seconds("0:00:05.250") == 5)
        #expect(DLNAProto.seconds("9999999999999999:00:00") == nil)          // the hours fit, the seconds don't
        #expect(DLNAProto.seconds("99999999999999999999:00:00") == nil)      // not even the hours fit
        #expect(DLNAProto.seconds("2562047788015215:30:07") == Int.max)      // the longest that fits
        #expect(DLNAProto.seconds("2562047788015215:30:08") == nil)
        let xml = "<RelTime>0:00:10</RelTime><TrackDuration>9999999999999999:00:00</TrackDuration>"
        let p = DLNAProto.position(xml)
        #expect(p.position == 10 && p.duration == nil)
    }

    @Test func kodiTimeTooLongIsUnknown() {
        #expect(KodiProto.seconds(["hours": 1, "minutes": 2, "seconds": 3, "milliseconds": 0]) == 3723)
        #expect(KodiProto.seconds(["hours": 9999999999999999, "minutes": 0, "seconds": 0]) == nil)
        #expect(KodiProto.seconds(["hours": 0, "minutes": Int.max, "seconds": 0]) == nil)
        #expect(KodiProto.seconds(["hours": 0, "minutes": 0, "seconds": Int.max]) == Int.max)
        #expect(KodiProto.seconds(["hours": 0, "minutes": 1, "seconds": Int.max]) == nil)
    }

    @Test func rendererOnANewPortIsSearchedFor() async {
        let old = "http://192.0.2.40:49152/description.xml", new = "http://192.0.2.40:49153/description.xml"
        var searched = 0
        let found = await MediaTVDriver.firstAt([old], ip: "192.0.2.40",
                                                search: { searched += 1; return [old, "http://192.0.2.99/x.xml", new] },
                                                describe: { $0 == new ? "renderer" : nil })
        #expect(found == "renderer")
        #expect(searched == 1)
        // the kept one still answers: no search
        let fast = await MediaTVDriver.firstAt([old], ip: "192.0.2.40",
                                               search: { searched += 1; return [] },
                                               describe: { $0 == old ? "renderer" : nil })
        #expect(fast == "renderer" && searched == 1)
        // the old one is not asked twice, another address never
        var asked: [String] = []
        let none = await MediaTVDriver.firstAt([old], ip: "192.0.2.40", search: { [old, "http://192.0.2.99/x.xml"] },
                                               describe: { url -> String? in asked.append(url); return nil })
        #expect(none == nil && asked == [old])
    }

    @Test func kodiAndFireTVTextSetsTheWholeField() {
        #expect(NetTVKind.kodi.textSetsWholeField && !NetTVKind.firetv.textSetsWholeField)
        #expect(!NetTVKind.webos.textSetsWholeField && !NetTVKind.roku.textSetsWholeField)
        // Kodi's Input.SendText replaces the field: the whole text goes, "" clears it
        #expect(KodiProto.text("ab").1["text"] as? String == "ab")
        #expect(KodiProto.text("").1["text"] as? String == "")
    }

    @MainActor @Test func liveTypingOnKodiSendsTheWholeField() async throws {
        let d = try #require(UserDefaults(suiteName: "NetTVSafetyTests-\(UUID().uuidString)"))
        let hub = NetTVHub(defaults: d)
        hub.media = MediaTVDriver(defaults: d, logins: MemoryKodiLogins(), locateADB: { nil })
        let kodi = NetTV(kind: .kodi, ip: "192.0.2.30", name: "Demo Kodi", model: "Kodi 21.1")
        let roku = NetTV(kind: .roku, ip: "192.0.2.60", name: "Demo Roku", model: "Roku")
        hub.remember([kodi, roku])
        let state = AppState(catt: nil, browsers: BrowserReader(runner: QuietRunner()))
        state.enableNetTV(hub)
        state.selectedDevice = kodi.device
        #expect(state.liveTypingSetsWholeField)
        state.selectedDevice = roku.device
        #expect(!state.liveTypingSetsWholeField, "Roku adds what it gets: only the change")

        // with the whole field, "a" then "ab" then "" reaches the TV as "a", "ab", ""
        var sent: [LiveTyping.Step] = []
        let typist = LiveTypist(setsWholeField: { true }) { step, _ in sent.append(step); return true }
        typist.update("a")
        typist.update("ab")
        typist.update("")
        await typist.flush()
        #expect(sent == [.setField("a"), .setField("ab"), .setField("")])
    }

    @MainActor @Test func aTVsCommandsGoInOrder() async throws {
        let d = try #require(UserDefaults(suiteName: "NetTVSafetyTests-\(UUID().uuidString)"))
        let hub = NetTVHub(defaults: d)
        let tv = NetTV(kind: .roku, ip: "192.0.2.61", name: "Demo Roku", model: "Roku")
        let log = Log()
        hub.send(tv) { try await Task.sleep(for: .milliseconds(80)); log.lines.append("text") }   // slow: a keyboard switch
        hub.send(tv) { log.lines.append("enter") }
        hub.send(tv) { log.lines.append("next") }
        await hub.flushSending(tv.ip)
        #expect(log.lines == ["text", "enter", "next"])
    }
}
