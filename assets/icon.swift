import AppKit
let args = CommandLine.arguments
let canvas = NSImage(size: NSSize(width: 1024,height: 1024), flipped: false) { _ in
    let rect = NSRect(x: 76,y: 76,width: 872,height: 872)
    let path = NSBezierPath(roundedRect: rect, xRadius: 215,yRadius: 215)
    NSGraphicsContext.saveGraphicsState()
    path.addClip()
    NSGradient(starting: NSColor(srgbRed: 0.09,green: 0.15,blue: 0.21,alpha: 1), ending: NSColor(srgbRed: 0.025,green: 0.055,blue: 0.10,alpha: 1))!.draw(in: rect,angle: 110)
    NSGraphicsContext.restoreGraphicsState()
    NSColor(srgbRed: 0.30,green: 0.40,blue: 0.49,alpha: 0.5).setStroke()
    path.lineWidth = 8; path.stroke()
    let glow = NSColor(srgbRed: 0.98,green: 0.65,blue: 0.24,alpha: 1)
    glow.setStroke()
    let chevron = NSBezierPath(); chevron.move(to: NSPoint(x: 300,y: 655)); chevron.line(to: NSPoint(x: 470,y: 512)); chevron.line(to: NSPoint(x: 300,y: 369))
    chevron.lineWidth = 71; chevron.lineCapStyle = .round; chevron.lineJoinStyle = .round; chevron.stroke()
    NSColor(srgbRed: 0.85,green: 0.93,blue: 0.99,alpha: 1).setStroke()
    let underscore = NSBezierPath(); underscore.move(to: NSPoint(x: 560,y: 372)); underscore.line(to: NSPoint(x: 729,y: 372)); underscore.lineWidth = 62; underscore.lineCapStyle = .round; underscore.stroke()
    return true
}
guard let tiff = canvas.tiffRepresentation, let bitmap = NSBitmapImageRep(data: tiff), let png = bitmap.representation(using: .png, properties: [:]) else { fatalError("icon render failed") }
try png.write(to: URL(fileURLWithPath: args[1]))
