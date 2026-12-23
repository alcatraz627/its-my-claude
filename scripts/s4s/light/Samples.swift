import AppKit
import SwiftUI

/// Made-up moments, for drawing every state and for the self-test.
@MainActor
enum Samples {
    static let t = Date(timeIntervalSince1970: 1_798_000_000)

    private static func file(_ slots: String = "", _ queue: String = "", here: Bool = false, made: String = "null", beat: Double = 0) -> Data {
        Data(#"{"slots":[\#(slots)],"queue":[\#(queue)],"owner":{"here":\#(here)},"watch":{"beat":\#(t.timeIntervalSince1970 - beat)},"made":\#(made)}"#.utf8)
    }
    private static func turn(_ who: String, _ needs: String, _ why: String, _ gone: Double, _ left: Double) -> String {
        #"{"who":"\#(who)","needs":\#(needs),"why":"\#(why)","start":\#(t.timeIntervalSince1970 - gone),"end":\#(t.timeIntervalSince1970 + left)}"#
    }
    private static func wait(_ who: String, _ needs: String, _ why: String, _ secs: Int, from: Double? = nil) -> String {
        let later = from.map { #","from":\#(t.timeIntervalSince1970 + $0)"# } ?? ""
        return #"{"who":"\#(who)","needs":\#(needs),"why":"\#(why)","secs":\#(secs)\#(later)}"#
    }
    private static let screen = turn("sm", #"["screen"]"#, "Try the Settings window by mouse and keys", 120, 480)
    private static let sound = turn("lm", #"["screen","mic","speaker","webcam","emulator"]"#, "Install, then dictate a phrase and listen to it played back", 60, 1140)
    private static let heavy = turn("gcc-work", #"["heavy"]"#, "Replay a month of commands", 1800, 1800)
    private static let away = wait("sb", #"["screen"]"#, "Catch a widget's edge by hand", 600)
    private static let booked = wait("idream", #"["screen","mic"]"#, "Dashboard round", 900, from: 4500)
    private static let press = #"{"who":"sm","by":"cliclick","at":\#(t.timeIntervalSince1970),"turn":true}"#
    private static let stray = #"{"who":"vb","by":"cliclick","at":\#(t.timeIntervalSince1970 - 5),"turn":false}"#

    static let states: [(name: String, data: Data)] = [
        ("screen", file(screen, made: press)), ("many", file(sound + "," + heavy, away)), ("heavy", file(heavy, here: true)),
        ("waiting", file("", away + "," + booked, here: true)), ("booked", file("", booked, here: true)),
        ("unasked", file(heavy, made: stray)), ("next", file(screen, away + "," + booked)), ("empty", file()),
    ]

    static func draw(into path: String) {
        try? FileManager.default.createDirectory(atPath: path, withIntermediateDirectories: true)
        for dark in [true, false] {
            let look = NSAppearance(named: dark ? .darkAqua : .aqua)!, tail = dark ? "dark" : "light"
            NSApplication.shared.appearance = look
            for (name, data) in states {
                guard let desk = Desk(data, at: t) else { continue }
                let model = DeskModel()
                (model.desk, model.time) = (desk, t)
                save(DeskPanel(model: model, arming: name == "many").background(Color(nsColor: .windowBackgroundColor)), look, 2, "\(path)/panel-\(name)-\(tail).png")
            }
            let bar = HStack(spacing: 14) {
                ForEach(states.filter { $0.name != "empty" }, id: \.name) { s in
                    Image(nsImage: Ember.picture(Desk(s.data, at: t)!, ring: s.name == "screen" ? 0.4 : nil, now: t))
                }
            }
            .padding(.horizontal, 16).frame(height: 30)
            // The bar takes its colour from the wallpaper, so a warm and a cool one are drawn too.
            let bars = VStack(spacing: 0) {
                bar.background(dark ? Color(white: 0.13) : Color(white: 0.93))
                bar.background(dark ? Color(red: 0.77, green: 0.42, blue: 0.14) : Color(red: 0.98, green: 0.80, blue: 0.62))
                bar.background(dark ? Color(red: 0.16, green: 0.27, blue: 0.55) : Color(red: 0.72, green: 0.83, blue: 0.98))
            }
            save(bars, look, 4, "\(path)/bar-\(tail).png")
        }
        print("drawn in \(path)")
    }

    private static func save(_ view: some View, _ look: NSAppearance, _ scale: CGFloat, _ file: String) {
        let host = NSHostingView(rootView: view)
        host.appearance = look
        host.frame.size = host.fittingSize
        let w = NSWindow(contentRect: host.frame, styleMask: .borderless, backing: .buffered, defer: false)
        w.appearance = look
        w.contentView = host
        host.layoutSubtreeIfNeeded()
        let size = host.bounds.size
        guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size.width * scale), pixelsHigh: Int(size.height * scale), bitsPerSample: 8,
                                         samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0) else { return }
        rep.size = size
        host.cacheDisplay(in: host.bounds, to: rep)
        try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: file))
    }

    static func check() -> Bool {
        var ok = true
        func expect(_ what: String, _ yes: Bool) { print(yes ? "  ok   \(what)" : "  FAIL \(what)"); ok = ok && yes }
        func desk(_ name: String) -> Desk { Desk(states.first { $0.name == name }!.data, at: t)! }
        expect("screen turn: lit", desk("screen").level == .live && desk("screen").ways == [.screen])
        expect("two turns: every way in use, across agents", desk("many").ways == [.screen, .mic, .speaker, .webcam, .emulator, .heavy])
        expect("heavy work alone: no glow", desk("heavy").level == .busy)
        expect("owner here: a screen turn waits until they leave", desk("waiting").waitsForYou && desk("waiting").next[0].when == .whenAway)
        expect("booked turn: its time", desk("booked").next.first?.when == .at(t.addingTimeInterval(4500)))
        expect("booked past two hours: not shown", Desk(file("", wait("x", #"["screen"]"#, "", 60, from: 7300)), at: t)!.level == .none)
        expect("no turn asked: above everything else", desk("unasked").level == .unasked)
        expect("press under a turn: marks it only", desk("screen").touch?.hasTurn == true && desk("screen").level == .live)
        expect("turn past its end: over", Desk(file(turn("x", #"["screen"]"#, "", 600, -1)), at: t)!.level == .none)
        let stale = Desk(file(screen, beat: 30), at: t)!
        expect("s4s stopped: empty", stale.level == .none && !stale.isFresh)
        expect("broken file: unreadable", Desk(Data("{".utf8), at: t) == nil)
        print(ok ? "ALL PASS" : "FAILED")
        return ok
    }
}
