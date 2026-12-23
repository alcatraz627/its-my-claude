// The menu bar light of s4s: shows when an agent uses this Mac, in which ways, and who is next.
//
//   (nothing)            the light; it leaves by itself when nobody holds or waits
//   --snapshot <folder>  draws the light and its panel in every state
//   --self-test          the reading rules, exit 0 when they hold
//
// s4s starts it (`shine` there). Guide: ~/.claude/features/s4s.md

import AppKit
import SwiftUI

let home = FileManager.default.homeDirectoryForCurrentUser
let folder = ProcessInfo.processInfo.environment["S4S_STATE"].map { URL(fileURLWithPath: $0) } ?? home.appendingPathComponent(".claude/state/s4s")

@MainActor
final class Light: NSObject, NSApplicationDelegate {
    private let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    private let panel = HangingPanel()
    private let model = DeskModel()
    private lazy var outside = OutsideClick(icon: item) { [weak self] in MainActor.assumeIsolated { self?.close() } }
    private var poll: Timer?, ring: Timer?, drawn: Desk?, quietSince: Date?

    func applicationDidFinishLaunching(_ note: Notification) {
        item.isVisible = false
        item.button?.target = self
        item.button?.action = #selector(clicked)
        panel.onCancel = { [weak self] in self?.close() }
        model.stop = { [weak self] in self?.tell("stop") }
        model.stepAway = { [weak self] in self?.tell("go"); self?.close() }
        SingleInstance.whenAsked { [weak self] in self?.look() }
        look()
        let t = Timer(timeInterval: 1, repeats: true) { [weak self] _ in MainActor.assumeIsolated { self?.look() } }
        t.tolerance = 0.2
        RunLoop.main.add(t, forMode: .common)
        poll = t
    }

    /// Reads the file once and draws only what changed.
    private func look() {
        let desk = (try? Data(contentsOf: folder.appendingPathComponent("state.json"))).flatMap { Desk($0) } ?? Desk()
        if desk.level == .none, !panel.isVisible {
            let since = quietSince ?? Date()
            quietSince = since
            // A moment's grace, because one turn often follows another.
            if Date().timeIntervalSince(since) > (desk.isFresh ? 8 : 2) { NSApp.terminate(nil) }
        } else {
            quietSince = nil
        }
        if panel.isVisible { model.time = Date() }
        let pressed = desk.touch != nil && desk.touch?.at != drawn?.touch?.at
        if desk != drawn {
            drawn = desk
            model.desk = desk
            item.isVisible = desk.level != .none
            draw()
            if pressed { ripple() }
        }
    }

    private func draw(ring: CGFloat? = nil) {
        guard let desk = drawn, desk.level != .none else { return }
        let picture = Ember.picture(desk, ring: ring)
        item.button?.image = picture
        item.button?.toolTip = picture.accessibilityDescription
    }

    /// One ring out from the light for a press an agent made.
    private func ripple() {
        guard ring == nil, !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion else { return }
        let began = Date()
        ring = Timer.scheduledTimer(withTimeInterval: 1 / 30, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated {
                guard let self else { return }
                let part = Date().timeIntervalSince(began) / 0.45
                self.draw(ring: part < 1 ? part : nil)
                if part >= 1 { self.ring?.invalidate(); self.ring = nil }
            }
        }
    }

    @objc private func clicked() {
        if panel.isVisible { close() } else if !outside.justClosed { open() }
    }

    private func open() {
        guard let button = item.button else { return }
        model.time = Date()
        let host = NSHostingController(rootView: DeskPanel(model: model).hangingSurface())
        host.sizingOptions = [.preferredContentSize]
        panel.contentViewController = host
        panel.hang(below: button)
        panel.makeKeyAndOrderFront(nil)
        button.highlight(true)
        outside.start()
    }

    private func close() {
        outside.stop()
        guard panel.isVisible else { return }
        panel.orderOut(nil)
        panel.contentViewController = nil
        item.button?.highlight(false)
    }

    /// The owner's own verbs, `stop` and `go`.
    private func tell(_ verb: String) {
        let s4s = home.appendingPathComponent(".claude/scripts/s4s/s4s").path
        var given = ["PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:\(home.path)/.local/bin", "HOME": home.path]
        // A light started on another folder, as a test does, speaks to that one.
        given["S4S_STATE"] = ProcessInfo.processInfo.environment["S4S_STATE"]
        DispatchQueue.global(qos: .userInitiated).async { [given] in _ = KitCommand.run("/usr/bin/env", ["python3", s4s, verb], limit: 10, environment: given) }
    }
}

let args = CommandLine.arguments
if let i = args.firstIndex(of: "--snapshot"), i + 1 < args.count {
    MainActor.assumeIsolated { Samples.draw(into: args[i + 1]) }
    exit(0)
}
if args.contains("--self-test") { exit(MainActor.assumeIsolated { Samples.check() } ? 0 : 1) }

guard SingleInstance.claim(in: folder, id: "gcc-s4s-light") else { exit(0) }
MainActor.assumeIsolated {
    let app = NSApplication.shared, light = Light()
    app.delegate = light
    app.setActivationPolicy(.accessory)
    withExtendedLifetime(light) { app.run() }
}
