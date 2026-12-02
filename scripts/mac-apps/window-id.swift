// Prints the window ID, title and size of each normal window an app has on
// screen, one per line, so `screencapture -l <id>` can photograph that exact
// window without clicking anything. Usage: swift window-id.swift <process name>
import CoreGraphics
import Foundation

let name = CommandLine.arguments.dropFirst().first ?? ""
// All windows, not only on-screen ones: a window on another Space or display
// still photographs with screencapture -l.
let opts: CGWindowListOption = [.optionAll, .excludeDesktopElements]
let list = (CGWindowListCopyWindowInfo(opts, kCGNullWindowID) as? [[String: Any]]) ?? []
for w in list where (w[kCGWindowOwnerName as String] as? String) == name && (w[kCGWindowLayer as String] as? Int) == 0
    && ((w[kCGWindowBounds as String] as? [String: Double])?["Height"] ?? 0) > 100 {
    let id = w[kCGWindowNumber as String] as? Int ?? 0
    let title = w[kCGWindowName as String] as? String ?? ""
    let b = w[kCGWindowBounds as String] as? [String: Double] ?? [:]
    // Origin and on-screen state tell a window on another Space (photographable,
    // but not clickable or reachable through System Events) from one in view.
    let onscreen = (w[kCGWindowIsOnscreen as String] as? Bool) == true ? "onscreen" : "offscreen"
    print("\(id)\t\(Int(b["Width"] ?? 0))x\(Int(b["Height"] ?? 0))\t\(title)\t@\(Int(b["X"] ?? 0)),\(Int(b["Y"] ?? 0))\t\(onscreen)")
}
