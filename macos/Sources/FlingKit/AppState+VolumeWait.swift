// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (as on the PC): no level is shown before it is known whose it is. A box on HDMI reports
/// its own level, mostly its top, and only its HDMI-CEC (over ADB) says there is a TV behind it:
/// until then the slider would stand at 100 % and jump. What was learnt in this run is shown at
/// once; else "…", for `volumeWait` at most, then as without an answer. The Cast slider the same,
/// before the TV's first status.
@MainActor
extension AppState {
    /// The remote's level is there, whose it is isn't.
    var levelWaiting: Bool { levelWaitFor != nil && levelWaitFor == selectedDevice?.ip && cecVolume == nil }

    /// The panel opened: the wait starts now (the polls do too), not when the link came up.
    func waitForVolumes() {
        waitForLevel()
        waitForCastVolume()
    }

    /// Only for a box that will be asked over ADB: with none, its level is all there is. Without
    /// the remote the Cast level is the box's own as well.
    public func waitForLevel() {
        guard let ip = selectedDevice?.ip, !isSamsungSelected, !isNetTVSelected,
              reportedTVVolume != nil || !tvPaired, cecVolume == nil, cecAnswers(ip) else { return }
        levelWaitTask?.cancel()
        levelWaitFor = ip
        let limit = volumeWait
        levelWaitTask = Task { [weak self] in
            try? await Task.sleep(for: limit)
            if !Task.isCancelled { self?.levelWaitFor = nil }
        }
    }

    func endLevelWait() {
        levelWaitTask?.cancel()
        levelWaitTask = nil
        if levelWaitFor != nil { levelWaitFor = nil }
    }

    /// The chosen TV's last Cast level, else "…" until its status comes.
    func waitForCastVolume() {
        endCastVolumeWait()
        guard let ip = selectedDevice?.ip, !isSamsungSelected, !isNetTVSelected, panel != .setupNeeded else { return }
        if let known = castVolumes[ip] {
            if volumeAskedAt == nil { volume = known }
            return
        }
        castVolumeWaiting = true
        let limit = volumeWait
        castWaitTask = Task { [weak self] in
            try? await Task.sleep(for: limit)
            if !Task.isCancelled { self?.castVolumeWaiting = false }
        }
    }

    func endCastVolumeWait() {
        castWaitTask?.cancel()
        castWaitTask = nil
        if castVolumeWaiting { castVolumeWaiting = false }
    }

    /// The chosen TV's status was read (or the read failed): the wait is over.
    func castAnswered(_ status: CastStatus?) {
        if let ip = selectedDevice?.ip, status?.volume != nil {
            castVolumes[ip] = volume
            castVolumeAt = (ip, Date())
        }
        endCastVolumeWait()
    }

    /// Read or set in the last seconds: a step may start from it.
    var castVolumeFresh: Bool {
        guard castVolumeKnown, let at = castVolumeAt, at.ip == selectedDevice?.ip else { return false }
        return abs(Date().timeIntervalSince(at.at)) < BehindBoxVolume.freshFor
    }

    /// The Cast level was read or set for the chosen TV: a number worth showing.
    public var castVolumeKnown: Bool { selectedDevice.map { castVolumes[$0.ip] != nil } ?? false }
}
