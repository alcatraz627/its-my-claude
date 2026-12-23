import AppKit

/// The light itself: an ember in the menu bar while an agent uses the Mac.
///
/// Lit and glowing while something of the person's is in use, an outline while
/// a turn is coming, a bare symbol for heavy work, red for an agent that never
/// asked. Each way in use has its own symbol, so the light says which.
///
/// The glow is steady, so it costs nothing at rest. A press made by an agent
/// sends one ring out from it.
enum Ember {
    static let amber = NSColor(srgbRed: 1.00, green: 0.70, blue: 0.36, alpha: 1)
    static let rose = NSColor(srgbRed: 0.89, green: 0.38, blue: 0.48, alpha: 1)
    static let alarm = NSColor(srgbRed: 0.93, green: 0.22, blue: 0.24, alpha: 1)
    static let coal = NSColor(srgbRed: 0.13, green: 0.05, blue: 0.05, alpha: 1)
    /// The rim and the symbols of the light.
    static let ember = NSColor(srgbRed: 1.00, green: 0.46, blue: 0.24, alpha: 1)
    static let flame = NSColor(srgbRed: 1.00, green: 0.87, blue: 0.66, alpha: 1)

    static let height: CGFloat = 22
    private static let halo: CGFloat = 5, pad: CGFloat = 6, step: CGFloat = 16

    /// `ring` runs from 0 to 1 as a press fades, and is nil at rest.
    static func picture(_ desk: Desk, ring: CGFloat? = nil, now: Date = Date()) -> NSImage {
        let level = desk.level
        let ways = level == .coming ? comingWays(desk) : level == .unasked ? [.screen] : desk.ways
        let shown = Array(ways.prefix(4))
        let words = trailing(desk, more: ways.count - shown.count, now: now)
        let wordWidth = words.map { ceil($0.size().width) + 3 } ?? 0
        let walks = level == .coming && desk.waitsForYou
        let inner = CGFloat(shown.count) * step + wordWidth + (walks ? step : 0)
        let width = level == .busy ? inner + 4 : inner + pad * 2 + halo * 2 - 2

        let image = NSImage(size: NSSize(width: max(width, 18), height: height), flipped: false) { rect in
            var x = rect.minX + 2
            if level != .busy {
                let pill = NSRect(x: rect.minX + halo, y: rect.midY - 8, width: rect.width - halo * 2, height: 16)
                let shape = NSBezierPath(roundedRect: pill, xRadius: 8, yRadius: 8)
                if level == .coming { outline(shape) } else { lit(shape, pill, level == .unasked, ring) }
                x = pill.minX + pad - 1
            }
            let ink: NSColor = level == .live ? flame : level == .unasked ? .white : .labelColor
            var symbols = shown.map(\.symbol)
            if walks { symbols.append("figure.walk") }
            if level == .live { glow(ember, blur: 3).set() }
            for name in symbols {
                draw(name, NSRect(x: x, y: rect.midY - 8, width: step, height: 16), level == .busy ? ink.withAlphaComponent(0.6) : ink)
                x += step
            }
            words?.draw(at: NSPoint(x: x + 1, y: rect.midY - (words?.size().height ?? 0) / 2))
            return true
        }
        image.accessibilityDescription = spoken(desk, now: now)
        return image
    }

    /// The state in words, for VoiceOver and the tooltip.
    static func spoken(_ desk: Desk, now: Date = Date()) -> String {
        if let t = desk.touch, !t.hasTurn { return "\(t.who) is using the mouse or keys without a turn" }
        if let t = desk.now.first(where: { $0.ways.contains(where: \.isTouch) }) ?? desk.now.first {
            return "\(t.who): \(t.ways.map(\.word).joined(separator: ", ")), \(minutes(t.end, now)) left"
        }
        guard let n = desk.next.first else { return "No agent is using this Mac" }
        switch n.when {
        case .at(let d): return "\(n.who) at \(clock(d))"
        case .whenAway: return "\(n.who) is waiting for you to step away"
        case .inLine: return "\(n.who) is next"
        }
    }

    static func minutes(_ end: Date, _ now: Date) -> String {
        let s = max(0, end.timeIntervalSince(now))
        return s < 60 ? "\(Int(s))s" : "\(Int((s / 60).rounded()))m"
    }
    static func clock(_ d: Date) -> String {
        let f = DateFormatter()
        f.dateFormat = "HH:mm"
        return f.string(from: d)
    }

    // MARK: Parts

    private static func comingWays(_ desk: Desk) -> [Way] { Way.allCases.filter { w in desk.next.contains { $0.ways.contains(w) } } }
    private static func firstTime(_ desk: Desk) -> Date? {
        desk.next.compactMap { if case .at(let d) = $0.when { d } else { nil } }.min()
    }

    /// A booked turn shows its time. More ways than fit show how many are left out.
    private static func trailing(_ desk: Desk, more: Int, now: Date) -> NSAttributedString? {
        let text: String
        if desk.level == .coming, let at = firstTime(desk), !desk.waitsForYou { text = clock(at) } else if more > 0 { text = "+\(more)" } else { return nil }
        let ink: NSColor = desk.level == .live ? flame : desk.level == .unasked ? .white : .labelColor
        return NSAttributedString(string: text, attributes: [.font: NSFont.monospacedDigitSystemFont(ofSize: 11, weight: .semibold), .foregroundColor: ink])
    }

    /// A coal with fire in it. The body is dark so that it stands out on a menu bar
    /// of any colour, a warm wallpaper's included.
    private static func lit(_ shape: NSBezierPath, _ pill: NSRect, _ alarmed: Bool, _ ring: CGFloat?) {
        let fire = alarmed ? alarm : ember
        NSGraphicsContext.saveGraphicsState()
        glow(fire, blur: 5).set()
        (alarmed ? alarm : coal).setFill()
        shape.fill()
        shape.fill()
        NSGraphicsContext.restoreGraphicsState()
        if !alarmed {
            // Warmer towards the foot, as if the heat came from below.
            NSGradient(starting: fire.withAlphaComponent(0.45), ending: fire.withAlphaComponent(0.05))?.draw(in: shape, angle: 90)
        }
        let edge = NSBezierPath(roundedRect: pill.insetBy(dx: 0.75, dy: 0.75), xRadius: 7.25, yRadius: 7.25)
        edge.lineWidth = 1.5
        (alarmed ? NSColor.white.withAlphaComponent(0.9) : fire).setStroke()
        edge.stroke()
        if let ring {
            let out = ring * halo
            let wave = NSBezierPath(roundedRect: pill.insetBy(dx: -out, dy: -min(out, 2.5)), xRadius: 8 + out, yRadius: 8 + min(out, 2.5))
            wave.lineWidth = 1.5
            NSColor.white.withAlphaComponent(1 - ring).setStroke()
            wave.stroke()
        }
    }

    private static func glow(_ colour: NSColor, blur: CGFloat) -> NSShadow {
        let s = NSShadow()
        s.shadowColor = colour
        s.shadowBlurRadius = blur
        return s
    }

    private static func outline(_ shape: NSBezierPath) {
        shape.lineWidth = 1.25
        NSColor.labelColor.withAlphaComponent(0.75).setStroke()
        shape.setLineDash([3, 2.2], count: 2, phase: 0)
        shape.stroke()
    }

    private static func draw(_ symbol: String, _ box: NSRect, _ ink: NSColor) {
        let look = NSImage.SymbolConfiguration(pointSize: 11, weight: .semibold).applying(.init(paletteColors: [ink]))
        guard let s = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)?.withSymbolConfiguration(look) else { return }
        s.draw(in: NSRect(x: box.midX - s.size.width / 2, y: box.midY - s.size.height / 2, width: s.size.width, height: s.size.height))
    }
}
