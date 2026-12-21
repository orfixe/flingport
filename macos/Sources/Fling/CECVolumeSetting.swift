// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import SwiftUI
import FlingKit

/// Port (PC: Settings → Remote → "HDMI-CEC"): the box's volume keys go on to the TV or receiver over
/// HDMI. The switch shows what the box itself says, so one changed on the box or by the PC shows too.
struct CECVolumeSetting: View {
    @ObservedObject var state: AppState
    @ObservedObject var adb: ADBController
    /// The TV the last switch didn't work for.
    @State private var failed: String?

    private var box: String? { state.isSamsungSelected || state.isNetTVSelected ? nil : state.selectedDevice?.ip }
    private var cec: CECVolume? { box == nil ? nil : state.cecVolume }
    private var on: Bool { cec?.forwarding == true }
    private var works: Bool { adb.connectedClient?.ip == box && cec.map { $0.canForward || on } == true }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Toggle(Self.title, isOn: Binding(get: { on }, set: { want in
                let asked = box
                failed = nil
                Task { if await !adb.setCECVolume(want) { failed = asked } }
            }))
            .disabled(!works || adb.switchingCEC)
            Text(verbatim: note).font(.system(size: 11)).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private static var ru: Bool { Lang.isRussian }
    static var title: String { ru ? "Громкость по HDMI-CEC" : "Volume over HDMI-CEC" }

    private var note: String {
        let ru = Self.ru
        guard box != nil else { return ru ? "Для приставки Android TV, вставленной в телевизор." : "For an Android TV box plugged into a TV." }
        if failed == box {
            return ru ? "Не получилось. Проверьте, что HDMI-CEC включён в настройках приставки."
                : "That didn't work. Check that HDMI-CEC is on in the box's settings."
        }
        guard adb.connectedClient?.ip == box else { return ru ? "Нужен ADB: подключите его в панели." : "Needs ADB: connect it in the panel." }
        guard let cec else { return ru ? "Спрашиваю приставку…" : "Asking the box…" }
        if cec.selfIsTV { return ru ? "Это сам телевизор: его громкость и так меняется напрямую." : "This is a TV itself: its volume is set directly." }
        if !cec.canForward, !on {
            return ru ? "Телевизоры Samsung не слушают громкость по HDMI-CEC. Добавьте телевизор в список устройств: он управляется по сети."
                : "Samsung TVs ignore volume over HDMI-CEC. Add the TV to the devices: it is controlled over the network."
        }
        let to = [cec.audioSystem, cec.tvName].compactMap { $0 }.first { !AudioChain.plainName($0) }
        let whom = to.map { "“\($0)”" }
        if on {
            return ru ? "− / + приставка передаёт дальше: \(to.map { "«\($0)»" } ?? "телевизору или ресиверу"). Уровень по HDMI-CEC не виден, поэтому без ползунка."
                : "The box passes − / + on to \(whom ?? "the TV or receiver"). HDMI-CEC tells no level, so there is no slider."
        }
        return ru ? "− / + будут менять громкость телевизора или ресивера, а не приставки. Ползунка не будет."
            : "− / + will change the TV's or receiver's volume, not the box's. There will be no slider."
    }
}
