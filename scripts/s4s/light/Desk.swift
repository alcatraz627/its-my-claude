import Foundation

/// One thing of the Mac's that an agent can have a turn on, as s4s names it.
enum Way: String, CaseIterable {
    case screen, still, apps, mic, speaker, webcam, emulator, heavy

    var symbol: String {
        switch self {
        case .screen: "cursorarrow"
        case .still: "hand.raised.fill"
        case .apps: "macwindow"
        case .mic: "mic.fill"
        case .speaker: "speaker.wave.2.fill"
        case .webcam: "video.fill"
        case .emulator: "candybarphone"
        case .heavy: "cpu.fill"
        }
    }

    var word: String {
        switch self {
        case .screen: "Mouse and keys"
        case .still: "Desktop held still"
        case .apps: "Opening apps"
        case .mic: "Microphone"
        case .speaker: "Speakers"
        case .webcam: "Camera"
        case .emulator: "Emulator"
        case .heavy: "Heavy load"
        }
    }

    /// Something the person at the Mac would notice or need. A build is not.
    var isTouch: Bool { self != .heavy }
    /// Waits until the person has left.
    var needsAway: Bool { ![.heavy, .emulator].contains(self) }
}

/// Who uses this Mac now and who will soon, read from the file s4s keeps.
struct Desk: Equatable {
    struct Turn: Equatable, Identifiable {
        var who: String, why: String, ways: [Way], start: Date, end: Date
        var id: String { who + "\(start.timeIntervalSince1970)" }
    }
    struct Next: Equatable, Identifiable {
        enum When: Equatable { case at(Date), inLine, whenAway }
        var who: String, why: String, ways: [Way], minutes: Int, when: When
        var id: String { who }
    }
    /// An agent pressing keys or the mouse. `hasTurn` is false for one that never asked.
    struct Touch: Equatable { var who: String, by: String, at: Date, hasTurn: Bool }

    enum Level: Int { case none, coming, busy, live, unasked }

    var now: [Turn] = [], next: [Next] = [], touch: Touch?, ownerHere = true
    /// s4s is running. Without it nothing here can be trusted.
    var isFresh = false

    static let ahead: TimeInterval = 2 * 3600

    /// Everything in use, in the order the light draws it.
    var ways: [Way] { Way.allCases.filter { w in now.contains { $0.ways.contains(w) } } }
    var level: Level {
        if touch?.hasTurn == false { return .unasked }
        if ways.contains(where: \.isTouch) { return .live }
        if !ways.isEmpty { return .busy }
        return next.isEmpty ? .none : .coming
    }
    /// Somebody could start at once if the person left.
    var waitsForYou: Bool { next.contains { $0.when == .whenAway } }

    // MARK: Reading

    private struct File: Decodable {
        struct Entry: Decodable { var who: String, why: String?, needs: [String]?, secs: Double?, start: Double?, end: Double?, from: Double? }
        struct Owner: Decodable { var here: Bool? }
        struct Watch: Decodable { var beat: Double }
        struct Made: Decodable { var who: String, by: String, at: Double, turn: Bool }
        var slots: [Entry], queue: [Entry], owner: Owner?, watch: Watch?, made: Made?
    }

    init() {}

    init?(_ data: Data, at t: Date = Date()) {
        guard let f = try? JSONDecoder().decode(File.self, from: data) else { return nil }
        isFresh = f.watch.map { t.timeIntervalSince1970 - $0.beat < 20 } ?? false
        guard isFresh else { return }
        ownerHere = f.owner?.here ?? true
        now = f.slots.compactMap { e in
            guard let s = e.start, let end = e.end, end > t.timeIntervalSince1970 else { return nil }
            return Turn(who: e.who, why: e.why ?? "", ways: Self.ways(e.needs), start: Date(timeIntervalSince1970: s), end: Date(timeIntervalSince1970: end))
        }
        next = f.queue.compactMap { e in
            let ways = Self.ways(e.needs)
            var when = ownerHere && ways.contains(where: \.needsAway) ? Next.When.whenAway : .inLine
            if let from = e.from, from > t.timeIntervalSince1970 {
                if from - t.timeIntervalSince1970 > Self.ahead { return nil }
                when = .at(Date(timeIntervalSince1970: from))
            }
            return Next(who: e.who, why: e.why ?? "", ways: ways, minutes: max(1, Int(((e.secs ?? 60) / 60).rounded())), when: when)
        }
        // Clicks come in bursts, so one is kept for a while. With no turn it stays long enough to be seen.
        if let m = f.made, t.timeIntervalSince1970 - m.at < (m.turn ? 2 : 60) {
            touch = Touch(who: m.who, by: m.by, at: Date(timeIntervalSince1970: m.at), hasTurn: m.turn)
        }
    }

    private static func ways(_ needs: [String]?) -> [Way] { Way.allCases.filter { (needs ?? []).contains($0.rawValue) } }
}
