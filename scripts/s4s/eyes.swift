// Tells s4s when a person, not a program, touches this Mac's keyboard or mouse.
//
// Prints one word a line: `act` for typing, clicking or scrolling, `move` for the pointer, `locked` or `open`
// for the screen, and `blind` when macOS will not let it listen. It never reads which key was pressed.
//
// `look` instead takes one picture, says `face` or `nobody`, and keeps nothing. s4s runs it only when the owner has
// switched the camera on. `look ask` is that switch: it may put up macOS's own question.
//
// `letgo` lets go of the modifier keys the Mac thinks are down, or only of the ones named, and says which they were.
// A program that pressed ⌘ and never let go leaves it down for whoever clicks next, the owner included.
// The listener says `keys cmd` when a program holds one, and `keys` alone once none does.
import AVFoundation
import CoreGraphics
import Foundation
import Vision

setvbuf(stdout, nil, _IOLBF, 0)

// ── the keys ──

let modifiers: [(name: String, mask: CGEventFlags, codes: [CGKeyCode])] = [
    ("cmd", .maskCommand, [55, 54]), ("shift", .maskShift, [56, 60]), ("option", .maskAlternate, [58, 61]),
    ("control", .maskControl, [59, 62]), ("fn", .maskSecondaryFn, [63]),
]
func down() -> [String] {
    let flags = CGEventSource.flagsState(.combinedSessionState).union(CGEventSource.flagsState(.hidSystemState))
    return modifiers.filter { flags.contains($0.mask) }.map(\.name)
}
if CommandLine.arguments.dropFirst().first == "letgo" {
    let only = CommandLine.arguments.dropFirst(2)
    let held = down().filter { only.isEmpty || only.contains($0) }
    for key in modifiers where held.contains(key.name) {
        for code in key.codes {
            guard let up = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: false) else { continue }
            up.flags = []
            up.post(tap: .cghidEventTap)
            usleep(20_000)
        }
    }
    let left = held.isEmpty ? [] : down().filter(held.contains)
    print(held.joined(separator: " "))
    if !left.isEmpty { print("still " + left.joined(separator: " ")) }
    exit(left.isEmpty ? 0 : 1)
}

// ── the pointer ──

// `pointer` says where it is, `pointer X Y` puts it there. Moving it this way makes no input, so nobody is taken for back.
if CommandLine.arguments.dropFirst().first == "pointer" {
    let to = CommandLine.arguments.dropFirst(2).compactMap(Double.init)
    if to.count == 2 { CGWarpMouseCursorPosition(CGPoint(x: to[0], y: to[1])) }
    let at = CGEvent(source: nil)?.location ?? .zero
    print("\(at.x) \(at.y)")
    exit(0)
}

// ── one look ──

final class Look: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate {
    let session = AVCaptureSession()
    var frames = 0

    /// The first frames are dark while the camera settles, so a later one is looked at.
    func captureOutput(_ output: AVCaptureOutput, didOutput buffer: CMSampleBuffer, from connection: AVCaptureConnection) {
        frames += 1
        guard frames == 12, let pixels = CMSampleBufferGetImageBuffer(buffer) else { return }
        let faces = VNDetectFaceRectanglesRequest()
        try? VNImageRequestHandler(cvPixelBuffer: pixels).perform([faces])
        print(faces.results?.isEmpty == false ? "face" : "nobody")
        exit(0)
    }

    func start() {
        let found = AVCaptureDevice.DiscoverySession(deviceTypes: [.external, .builtInWideAngleCamera], mediaType: .video, position: .unspecified).devices
        guard let camera = found.first(where: { !$0.isSuspended }), let input = try? AVCaptureDeviceInput(device: camera), session.canAddInput(input) else { print("no camera"); exit(1) }
        let output = AVCaptureVideoDataOutput()
        output.setSampleBufferDelegate(self, queue: DispatchQueue(label: "look"))
        session.addInput(input)
        session.addOutput(output)
        session.startRunning()
        DispatchQueue.main.asyncAfter(deadline: .now() + 6) { print("no picture"); exit(1) }
    }
}

if CommandLine.arguments.dropFirst().first == "look" {
    let one = Look()
    switch AVCaptureDevice.authorizationStatus(for: .video) {
    case .authorized: one.start()
    case .notDetermined where CommandLine.arguments.contains("ask"):
        AVCaptureDevice.requestAccess(for: .video) { yes in DispatchQueue.main.async { if yes { one.start() } else { print("refused"); exit(1) } } }
    default: print("not allowed"); exit(1)
    }
    RunLoop.main.run()
}

// ── who touches the Mac ──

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

/// Which program made this input, and the programs that started it, nearest first: `by 812,790,50 cliclick`.
/// s4s knows the agents among those numbers, so it can tell one that clicks from any other program.
func sayMaker(_ pid: Int64) {
    let now = ProcessInfo.processInfo.systemUptime
    if now - (last["by"] ?? 0) < 0.25 { return }
    last["by"] = now
    var chain: [Int32] = [], at = Int32(pid), name = [CChar](repeating: 0, count: 256)
    proc_name(at, &name, 256)
    while at > 1, chain.count < 24 {
        chain.append(at)
        var info = proc_bsdinfo()
        guard proc_pidinfo(at, PROC_PIDTBSDINFO, 0, &info, Int32(MemoryLayout<proc_bsdinfo>.size)) > 0 else { break }
        at = Int32(info.pbi_ppid)
    }
    print("by \(chain.map(String.init).joined(separator: ",")) \(String(cString: name))")
}

/// The modifier keys a program is holding. One the owner touches is theirs again.
var programs: Set<String> = []
func note(_ event: CGEvent, person: Bool) {
    let code = CGKeyCode(event.getIntegerValueField(.keyboardEventKeycode))
    guard let key = modifiers.first(where: { $0.codes.contains(code) }) else { return }
    let was = programs
    if !person && event.flags.contains(key.mask) { programs.insert(key.name) } else { programs.remove(key.name) }
    if programs != was { print((["keys"] + programs.sorted()).joined(separator: " ")) }
}

let seen: CGEventTapCallBack = { _, type, event, _ in
    if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput {
        if let tap { CGEvent.tapEnable(tap: tap, enable: true) }
    } else {
        // Input made by a program carries that program's number; a real key or mouse carries none.
        let person = isPerson(event.getIntegerValueField(.eventSourceUnixProcessID))
        if type == .flagsChanged { note(event, person: person) }
        if person { say(deliberate.contains(type) ? "act" : "move") }
        else if deliberate.contains(type) { sayMaker(event.getIntegerValueField(.eventSourceUnixProcessID)) }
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
