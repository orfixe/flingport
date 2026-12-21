// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
// Draws macos/Flingport.icns: the logo of the PC and Android apps (desktop/fling_app.py logo_pixmap, a
// 64-unit grid) on macOS's icon grid: a 824-point plate in 1024, with the system's soft shadow.
//   swift macos/tools/make_icon.swift macos/Flingport.icns
import AppKit

func draw(_ px: Int) -> Data {
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let c = NSGraphicsContext.current!.cgContext
    c.scaleBy(x: CGFloat(px) / 1024, y: CGFloat(px) / 1024)
    let plate = CGPath(roundedRect: CGRect(x: 100, y: 100, width: 824, height: 824), cornerWidth: 185, cornerHeight: 185, transform: nil)
    c.saveGState()
    c.setShadow(offset: CGSize(width: 0, height: -10 * CGFloat(px) / 1024), blur: 24 * CGFloat(px) / 1024,
                color: NSColor.black.withAlphaComponent(0.3).cgColor)
    c.addPath(plate); c.setFillColor(NSColor(srgbRed: 0.3, green: 0.42, blue: 1, alpha: 1).cgColor); c.fillPath()
    c.restoreGState()
    c.saveGState()
    c.addPath(plate); c.clip()
    let colours = [NSColor(srgbRed: 0x3E / 255, green: 0x8B / 255, blue: 1, alpha: 1).cgColor,
                   NSColor(srgbRed: 0x5B / 255, green: 0x4D / 255, blue: 1, alpha: 1).cgColor] as CFArray
    c.drawLinearGradient(CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB), colors: colours, locations: [0, 1])!,
                         start: CGPoint(x: 100, y: 924), end: CGPoint(x: 924, y: 100), options: [])
    c.restoreGState()
    // the 64-unit grid, y down
    c.translateBy(x: 100, y: 924); c.scaleBy(x: 824 / 64, y: -824 / 64)
    func white(_ a: CGFloat) -> CGColor { NSColor(white: 1, alpha: a).cgColor }
    c.addPath(CGPath(roundedRect: CGRect(x: 13, y: 26, width: 38, height: 25), cornerWidth: 6, cornerHeight: 6, transform: nil))
    c.setFillColor(white(0.14)); c.setStrokeColor(white(1)); c.setLineWidth(3.5); c.drawPath(using: .fillStroke)
    for (x, y, r, a) in [(16.5, 12.5, 2, 0.55), (23.5, 16, 2.75, 0.75), (30.5, 21.5, 3.5, 0.9), (37.5, 35, 5.25, 1)] as [(CGFloat, CGFloat, CGFloat, CGFloat)] {
        c.setFillColor(white(a)); c.fillEllipse(in: CGRect(x: x - r, y: y - r, width: 2 * r, height: 2 * r))
    }
    return rep.representation(using: .png, properties: [:])!
}

let out = URL(fileURLWithPath: CommandLine.arguments[1])
let set = FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID().uuidString).iconset")
try FileManager.default.createDirectory(at: set, withIntermediateDirectories: true)
for s in [16, 32, 128, 256, 512] {
    try draw(s).write(to: set.appendingPathComponent("icon_\(s)x\(s).png"))
    try draw(s * 2).write(to: set.appendingPathComponent("icon_\(s)x\(s)@2x.png"))
}
let p = try Process.run(URL(fileURLWithPath: "/usr/bin/iconutil"), arguments: ["-c", "icns", set.path, "-o", out.path])
p.waitUntilExit()
try? FileManager.default.removeItem(at: set)
exit(p.terminationStatus)
