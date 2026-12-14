// A small window that asks for one key or combination and prints what was pressed.
//
// A terminal never sees ⌘ combinations or a modifier pressed alone, so a terminal tool that lets a
// person choose a shortcut opens this. It only reads keys typed into its own window, so it needs no
// permission. keycap.py builds it, runs it and turns the codes it prints into names.
//
//   keycap TITLE                   prints {"code":61,"mods":[],"bare":true}, or {"cancelled":true}
//   keycap --replay "EVENT ..."    the same rules over written-down events, for tests
//   keycap --picture FILE TITLE    draws the window to a PNG without showing it

import AppKit

struct Pressed {
    var code: Int
    var mods: [String]
    var bare: Bool
    var json: String {
        let m = mods.map { "\"\($0)\"" }.joined(separator: ",")
        return "{\"code\":\(code),\"mods\":[\(m)],\"bare\":\(bare)}"
    }
}

enum Answer { case pressed(Pressed), cancelled }

/// Names of the modifiers held in an event, in the order keycap.py writes them.
func held(_ f: NSEvent.ModifierFlags) -> [String] {
    var out: [String] = []
    if f.contains(.control) { out.append("ctrl") }
    if f.contains(.option) { out.append("option") }
    if f.contains(.shift) { out.append("shift") }
    if f.contains(.command) { out.append("cmd") }
    return out
}

/// Decides when a choice is complete. A key with whatever modifiers are held completes at once. A
/// modifier alone completes when it is let go, and only if no other key or modifier joined it.
struct Chooser {
    static let modifiers: Set<Int> = [54, 55, 56, 58, 59, 60, 61, 62, 63]
    private var alone: Int?
    private var down: Set<Int> = []

    mutating func modifier(_ code: Int) -> Answer? {
        guard Self.modifiers.contains(code) else { return nil }
        if down.remove(code) == nil {
            alone = down.isEmpty ? code : nil
            down.insert(code)
            return nil
        }
        guard down.isEmpty, let one = alone else { return nil }
        alone = nil
        return .pressed(Pressed(code: one, mods: [], bare: true))
    }

    mutating func key(_ code: Int, _ mods: [String]) -> Answer {
        alone = nil
        if code == 53 && mods.isEmpty { return .cancelled }
        return .pressed(Pressed(code: code, mods: mods, bare: false))
    }
}

func say(_ a: Answer) {
    switch a {
    case .pressed(let p): print(p.json)
    case .cancelled: print("{\"cancelled\":true}")
    }
}

/// Events as "m61" (that modifier changed) or "k2:ctrl+option" (that key went down with those held).
func replay(_ script: String) {
    var c = Chooser()
    for word in script.split(separator: " ") {
        let parts = word.dropFirst().split(separator: ":", omittingEmptySubsequences: false)
        let code = Int(parts[0]) ?? -1
        let mods = parts.count > 1 ? parts[1].split(separator: "+").map(String.init) : []
        if let a = word.hasPrefix("m") ? c.modifier(code) : c.key(code, mods) { return say(a) }
    }
    print("{\"waiting\":true}")
}

final class AskView: NSView {
    let heading: String
    var mods: [String] = [] { didSet { needsDisplay = true } }
    init(_ heading: String) {
        self.heading = heading
        super.init(frame: NSRect(x: 0, y: 0, width: 380, height: 168))
    }
    required init?(coder: NSCoder) { fatalError() }

    private func line(_ s: String, _ font: NSFont, _ colour: NSColor, y: CGFloat) {
        let a = NSAttributedString(string: s, attributes: [.font: font, .foregroundColor: colour])
        a.draw(at: NSPoint(x: (bounds.width - a.size().width) / 2, y: y))
    }

    override func draw(_ dirty: NSRect) {
        NSColor.windowBackgroundColor.setFill()
        bounds.fill()
        line(heading, .systemFont(ofSize: 13, weight: .semibold), .labelColor, y: 132)
        let glyph = ["ctrl": "⌃", "option": "⌥", "shift": "⇧", "cmd": "⌘"]
        let size: CGFloat = 44, gap: CGFloat = 10
        var x = (bounds.width - 4 * size - 3 * gap) / 2
        for name in ["ctrl", "option", "shift", "cmd"] {
            let on = mods.contains(name)
            let box = NSBezierPath(roundedRect: NSRect(x: x, y: 66, width: size, height: size), xRadius: 9, yRadius: 9)
            (on ? NSColor.controlAccentColor : NSColor.controlBackgroundColor).setFill()
            box.fill()
            NSColor.separatorColor.setStroke()
            box.stroke()
            let g = NSAttributedString(string: glyph[name]!, attributes: [
                .font: NSFont.systemFont(ofSize: 20), .foregroundColor: on ? NSColor.white : NSColor.secondaryLabelColor])
            g.draw(at: NSPoint(x: x + (size - g.size().width) / 2, y: 66 + (size - g.size().height) / 2))
            x += size + gap
        }
        line("Press a key, a combination, or one modifier alone", .systemFont(ofSize: 12), .secondaryLabelColor, y: 34)
        line("esc cancels", .systemFont(ofSize: 11), .tertiaryLabelColor, y: 14)
    }
}

func ask(_ heading: String) {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let before = NSWorkspace.shared.frontmostApplication
    let view = AskView(heading)
    let panel = NSPanel(contentRect: view.frame, styleMask: [.titled, .closable], backing: .buffered, defer: false)
    panel.title = "Choose a shortcut"
    panel.contentView = view
    panel.level = .floating
    panel.hidesOnDeactivate = false
    panel.center()
    var chooser = Chooser()
    func finish(_ a: Answer) {
        say(a)
        panel.orderOut(nil)
        before?.activate()
        exit(0)
    }
    NSEvent.addLocalMonitorForEvents(matching: [.keyDown, .flagsChanged]) { e in
        let mods = held(e.modifierFlags)
        view.mods = mods
        if let a = e.type == .keyDown ? chooser.key(Int(e.keyCode), mods) : chooser.modifier(Int(e.keyCode)) { finish(a) }
        return nil
    }
    NotificationCenter.default.addObserver(forName: NSWindow.willCloseNotification, object: panel, queue: .main) { _ in finish(.cancelled) }
    // A window left behind another one would wait for ever.
    DispatchQueue.main.asyncAfter(deadline: .now() + 60) { finish(.cancelled) }
    panel.makeKeyAndOrderFront(nil)
    app.activate(ignoringOtherApps: true)
    app.run()
}

func picture(_ file: String, _ heading: String) {
    _ = NSApplication.shared
    let view = AskView(heading)
    view.mods = ["ctrl", "option"]
    guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { exit(1) }
    view.cacheDisplay(in: view.bounds, to: rep)
    try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: file))
}

let args = Array(CommandLine.arguments.dropFirst())
switch args.first {
case "--replay": replay(args.count > 1 ? args[1] : "")
case "--picture" where args.count > 1: picture(args[1], args.count > 2 ? args[2] : "Choose a shortcut")
default: ask(args.first ?? "Choose a shortcut")
}
