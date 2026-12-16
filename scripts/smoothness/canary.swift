// Draws a pretend app panel being used for about a minute, with known faults planted in it,
// and writes the answer key to a second file. Anyone (a person or a model) who claims to
// see stutter in a recording is first shown this one.
//
//   canary VIDEO.mp4 KEY.json [seed]
//
// The same seed gives the same clip. A new seed moves every fault, changes its length and
// shuffles the order, so an answer cannot be remembered. Clean scenes are mixed in as traps.

import AVFoundation
import AppKit

let args = CommandLine.arguments
guard args.count >= 3 else { print("usage: canary VIDEO.mp4 KEY.json [seed]"); exit(2) }
struct Dice: RandomNumberGenerator {
    var s: UInt64
    mutating func next() -> UInt64 { s &+= 0x9E3779B97F4A7C15; var z = s; z = (z ^ (z >> 30)) &* 0xBF58476D1CE4E5B9; z = (z ^ (z >> 27)) &* 0x94D049BB133111EB; return z ^ (z >> 31) }
}
var dice = Dice(s: UInt64(args.count > 3 ? args[3] : "") ?? UInt64.random(in: 1...999_999))
let seed = dice.s
func roll(_ r: ClosedRange<Int>) -> Int { Int.random(in: r, using: &dice) }

let W = 720, H = 900, fps = 60
let tabs = ["Usage", "Agents", "Notes", "Lights", "Machine"]

/// Everything one frame shows.
struct Frame {
    var tab = 0, scroll = 0.0, shown = 14, push = 0.0, spinner = -1.0
    var alpha = 1.0, knob = 0.2, pointer = -1.0, blank = false, body = -1
}
struct Fault { let kind: String, from: Int, frames: Int, says: String }

var film: [Frame] = [], key: [Fault] = [], traps: [[String: Any]] = []
var now = Frame()
func hold(_ n: Int) { for _ in 0..<n { film.append(now) } }
func plant(_ kind: String, _ at: Int, _ n: Int, _ says: String) { key.append(Fault(kind: kind, from: at, frames: n, says: says)) }
func ms(_ n: Int) -> Int { Int((Double(n) * 1000 / Double(fps)).rounded()) }
func freshTab() { now.tab = (now.tab + roll(1...4)) % tabs.count; now.scroll = 0; now.push = 0; now.shown = 14; now.blank = false }

// ── scenes ──

func scrollWithStalls() {
    let n = 190, lengths = [roll(3...4), roll(5...7), roll(9...13)].shuffled(using: &dice)
    let at = [roll(25...45), roll(75...100), roll(130...155)]
    var f = 0
    while f < n {
        if let i = at.firstIndex(of: f) {
            plant("freeze", film.count, lengths[i], "scrolling stops dead, then jumps ahead to catch up")
            hold(lengths[i]); now.scroll += 5 * Double(lengths[i]); f += lengths[i]
        }
        now.scroll += 5; hold(1); f += 1
    }
}
func scrollAtLowRate() {
    for _ in 0..<60 { now.scroll += 5; hold(1) }
    let slow = roll(12...18), from = film.count
    for _ in 0..<slow { hold(3); now.scroll += 15 }
    plant("low frame rate", from, slow * 3, "scrolling turns choppy, about 20 steps a second instead of 60")
    for _ in 0..<60 { now.scroll += 5; hold(1) }
}
func scrollJerksBack() {
    for _ in 0..<roll(50...80) { now.scroll += 4; hold(1) }
    now.scroll -= 38; let from = film.count; hold(2); now.scroll += 46
    plant("jump", from, 2, "the list jerks backwards for two frames, then carries on")
    for _ in 0..<60 { now.scroll += 4; hold(1) }
}
func blankBeforeContent() {
    freshTab(); now.blank = true; let n = roll(18...34), from = film.count; hold(n); now.blank = false
    plant("late content", from, n, "the \(tabs[now.tab]) tab opens empty, then its rows arrive all at once"); hold(60)
}
func rowsTrickle() {
    freshTab(); now.shown = 0; let from = film.count
    for _ in 0..<5 { hold(roll(2...17)); now.shown += roll(1...3) }
    plant("uneven loading", from, film.count - from, "the \(tabs[now.tab]) tab fills in uneven bursts of rows")
    now.shown = 14; hold(60)
}
func layoutShift() {
    freshTab(); hold(roll(20...34)); now.push = 46
    plant("layout jump", film.count, 1, "on the \(tabs[now.tab]) tab a yellow banner appears late and shoves the rows down"); hold(60)
}
func oldContentFlashes() {
    let old = now.tab; freshTab(); now.body = old; let n = roll(2...4), from = film.count; hold(n); now.body = -1
    plant("wrong content flash", from, n, "the \(tabs[now.tab]) tab is lit but \(tabs[old]) rows show for an instant"); hold(60)
}
func spinnerSticks() {
    freshTab(); now.shown = 0; now.spinner = 0
    for _ in 0..<roll(30...45) { now.spinner += 6; hold(1) }
    let n = roll(7...12); plant("freeze", film.count, n, "the spinner sticks, then carries on turning"); hold(n)
    for _ in 0..<30 { now.spinner += 6; hold(1) }
    now.spinner = -1; now.shown = 14; hold(50)
}
func sliderLags() {
    let lag = roll(8...14), from = film.count, n = 100
    for i in 0..<(n + lag) { now.pointer = 0.2 + 0.6 * Double(min(i, n)) / Double(n); now.knob = 0.2 + 0.6 * Double(max(0, i - lag)) / Double(n); hold(1) }
    plant("lag", from, n + lag, "the slider's knob trails the pointer by \(ms(lag)) ms"); hold(30); now.pointer = -1; now.knob = 0.2; hold(20)
}

// ── traps: nothing wrong here ──

func trap(_ says: String, _ body: () -> Void) { let a = film.count; body(); traps.append(["start_s": Double(a) / 60, "end_s": Double(film.count) / 60, "says": says]) }
func easedScroll() { trap("a scroll that slows down naturally") { var v = 14.0; while v > 0.15 { now.scroll += v; v *= 0.965; hold(1) } } }
func restfulPause() { trap("still pause, about 1 s") { hold(roll(60...90)) } }
func cleanSwitch() { trap("a tab opens at once, complete") { freshTab(); hold(60) } }
func fadeIn() { trap("a tab fades in evenly over 200 ms") { freshTab(); for i in 1...12 { now.alpha = Double(i) / 12; hold(1) }; hold(50) } }
func steadySlider() { trap("a slider that follows the pointer exactly") { for i in 0...90 { now.pointer = 0.2 + 0.6 * Double(i) / 90; now.knob = now.pointer; hold(1) }; now.pointer = -1; now.knob = 0.2; hold(20) } }

var scenes: [() -> Void] = [scrollWithStalls, scrollAtLowRate, scrollJerksBack, blankBeforeContent, rowsTrickle, layoutShift,
                            oldContentFlashes, spinnerSticks, sliderLags, easedScroll, restfulPause, cleanSwitch, fadeIn, steadySlider]
hold(40)
for scene in scenes.shuffled(using: &dice) { scene(); hold(roll(25...45)) }

// ── drawing ──

func text(_ s: String, _ x: Double, _ y: Double, _ size: Double, _ c: NSColor, bold: Bool = false) {
    (s as NSString).draw(at: NSPoint(x: x, y: y), withAttributes: [.font: bold ? NSFont.boldSystemFont(ofSize: size) : NSFont.systemFont(ofSize: size), .foregroundColor: c])
}
func box(_ x: Double, _ y: Double, _ w: Double, _ h: Double, _ r: Double, _ c: NSColor) {
    c.setFill(); NSBezierPath(roundedRect: NSRect(x: x, y: y, width: w, height: h), xRadius: r, yRadius: r).fill()
}
let tints: [NSColor] = [.systemBlue, .systemPurple, .systemOrange, .systemPink, .systemTeal]
func draw(_ f: Frame) {
    box(0, 0, Double(W), Double(H), 0, NSColor(white: 0.12, alpha: 1))
    let body = f.body >= 0 ? f.body : f.tab
    NSGraphicsContext.saveGraphicsState()
    NSBezierPath(rect: NSRect(x: 0, y: 130, width: W, height: H - 130)).addClip()
    NSGraphicsContext.current!.cgContext.setAlpha(f.alpha)
    if f.push > 0 { box(24, 142, Double(W) - 48, 38, 8, .systemYellow); text("Update ready", 40, 150, 16, .black, bold: true) }
    if f.spinner >= 0 {
        let a = NSBezierPath(); a.lineWidth = 6; a.appendArc(withCenter: NSPoint(x: W / 2, y: 480), radius: 34, startAngle: f.spinner, endAngle: f.spinner + 270); NSColor.white.setStroke(); a.stroke()
    } else if !f.blank {
        let first = Int(f.scroll / 62)
        for i in first..<(first + 14) where i - first < f.shown {
            let y = 142 + f.push + Double(i) * 62 - f.scroll
            box(24, y, Double(W) - 48, 54, 10, NSColor(white: 0.2, alpha: 1)); box(38, y + 13, 28, 28, 14, tints[body])
            text("\(tabs[body]) row \(i + 1)", 82, y + 16, 18, .white)
        }
    }
    NSGraphicsContext.restoreGraphicsState()
    box(0, 0, Double(W), 130, 0, NSColor(white: 0.16, alpha: 1))
    for (i, t) in tabs.enumerated() {
        if i == f.tab { box(20 + Double(i) * 138, 16, 128, 40, 10, tints[i]) }
        text(t, 44 + Double(i) * 138, 25, 17, .white, bold: i == f.tab)
    }
    box(40, 92, 640, 8, 4, NSColor(white: 0.35, alpha: 1)); box(40 + 640 * f.knob - 13, 83, 26, 26, 13, .white)
    if f.pointer >= 0 { let x = 40 + 640 * f.pointer, p = NSBezierPath(); p.move(to: NSPoint(x: x, y: 98)); p.line(to: NSPoint(x: x, y: 124)); p.line(to: NSPoint(x: x + 17, y: 116)); p.close(); NSColor.systemRed.setFill(); p.fill() }
}

// ── writing ──

let url = URL(fileURLWithPath: args[1]); try? FileManager.default.removeItem(at: url)
let writer = try! AVAssetWriter(outputURL: url, fileType: .mp4)
let input = AVAssetWriterInput(mediaType: .video, outputSettings: [AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: W, AVVideoHeightKey: H,
                                                                  AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: 8_000_000]])
let pool = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA, kCVPixelBufferWidthKey as String: W, kCVPixelBufferHeightKey as String: H])
writer.add(input); writer.startWriting(); writer.startSession(atSourceTime: .zero)
for (i, f) in film.enumerated() {
    autoreleasepool {
        while !input.isReadyForMoreMediaData { usleep(1000) }
        var b: CVPixelBuffer?; CVPixelBufferPoolCreatePixelBuffer(nil, pool.pixelBufferPool!, &b); CVPixelBufferLockBaseAddress(b!, [])
        let c = CGContext(data: CVPixelBufferGetBaseAddress(b!), width: W, height: H, bitsPerComponent: 8, bytesPerRow: CVPixelBufferGetBytesPerRow(b!), space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)!
        c.translateBy(x: 0, y: CGFloat(H)); c.scaleBy(x: 1, y: -1)
        NSGraphicsContext.current = NSGraphicsContext(cgContext: c, flipped: true); draw(f)
        CVPixelBufferUnlockBaseAddress(b!, []); pool.append(b!, withPresentationTime: CMTime(value: Int64(i), timescale: Int32(fps)))
    }
}
input.markAsFinished(); let done = DispatchSemaphore(value: 0); writer.finishWriting { done.signal() }; done.wait()
let faults = key.sorted { $0.from < $1.from }.map { ["kind": $0.kind, "start_s": (Double($0.from) / 60 * 1000).rounded() / 1000, "duration_ms": ms($0.frames), "says": $0.says] as [String: Any] }
let doc: [String: Any] = ["seed": seed, "seconds": Double(film.count) / 60, "faults": faults, "traps": traps]
try! JSONSerialization.data(withJSONObject: doc, options: [.prettyPrinted, .sortedKeys]).write(to: URL(fileURLWithPath: args[2]))
print("\(film.count / 60) s, \(faults.count) faults, \(traps.count) clean traps")
