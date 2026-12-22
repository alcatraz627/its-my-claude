// Tells s4s when a person, not a program, touches this Mac's keyboard or mouse.
//
// Prints one word a line: `act` for typing, clicking or scrolling, `move` for the pointer, `locked` or `open`
// for the screen, and `blind` when macOS will not let it listen. It never reads which key was pressed.
import CoreGraphics
import Foundation

setvbuf(stdout, nil, _IOLBF, 0)

var last: [String: Double] = [:]
/// At most four lines a second for each word, so a fast typist costs nothing.
func say(_ word: String) {
    let now = ProcessInfo.processInfo.systemUptime
    if now - (last[word] ?? 0) < 0.25 { return }
    last[word] = now
    print(word)
}

/// The owner working through Screen Sharing arrives as a program's input, and is still the owner.
var sharing: [Int64: Bool] = [:]
func isPerson(_ pid: Int64) -> Bool {
    if pid == 0 { return true }
    if let known = sharing[pid] { return known }
    var name = [CChar](repeating: 0, count: 256)
    proc_name(Int32(pid), &name, 256)
    let person = String(cString: name).lowercased().hasPrefix("screensharing")
    sharing[pid] = person
    return person
}

let deliberate: [CGEventType] = [.keyDown, .leftMouseDown, .rightMouseDown, .otherMouseDown, .scrollWheel]
let nudges: [CGEventType] = [.mouseMoved, .leftMouseDragged, .rightMouseDragged, .otherMouseDragged, .flagsChanged]
let mask = (deliberate + nudges).reduce(CGEventMask(0)) { $0 | (1 << $1.rawValue) }
var tap: CFMachPort?

let seen: CGEventTapCallBack = { _, type, event, _ in
    if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput {
        if let tap { CGEvent.tapEnable(tap: tap, enable: true) }
    } else if isPerson(event.getIntegerValueField(.eventSourceUnixProcessID)) {
        // Input made by a program carries that program's number; a real key or mouse carries none.
        say(deliberate.contains(type) ? "act" : "move")
    }
    return Unmanaged.passUnretained(event)
}

tap = CGEvent.tapCreate(tap: .cgSessionEventTap, place: .tailAppendEventTap, options: .listenOnly,
                        eventsOfInterest: mask, callback: seen, userInfo: nil)
guard let tap else { print("blind"); exit(1) }
CFRunLoopAddSource(CFRunLoopGetCurrent(), CFMachPortCreateRunLoopSource(nil, tap, 0), .commonModes)

func screen() -> String {
    let session = CGSessionCopyCurrentDictionary() as? [String: Any]
    return session?["CGSSessionScreenIsLocked"] as? Bool == true ? "locked" : "open"
}
var shown = screen()
print(shown)
Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { _ in
    if getppid() == 1 { exit(0) }  // the watcher that started it is gone
    let now = screen()
    if now != shown { shown = now; print(now) }
}
CFRunLoopRun()
