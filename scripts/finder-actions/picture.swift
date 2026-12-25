// The picture work behind Finder's "Image" quick actions: turn, cut out, read text, drop location, make a PDF.
//
// Usage: picture <left|right|cutout|text|no-location|pdf> FILE...
// Prints one line for the notification. Turning changes the file itself, with no loss; everything else writes a new
// file beside it and never replaces one. Exit 1 when nothing could be done.
import AppKit
import CoreImage
import ImageIO
import UniformTypeIdentifiers
import Vision

struct Problem: Error { let words: String }

func fail(_ words: String) -> Never { print(words); exit(1) }

func source(_ file: URL) throws -> CGImageSource {
    guard let s = CGImageSourceCreateWithURL(file as CFURL, nil), CGImageSourceGetCount(s) > 0, CGImageSourceGetType(s) != nil
    else { throw Problem(words: "Not a picture this can read") }
    return s
}

func properties(_ s: CGImageSource) -> [CFString: Any] {
    CGImageSourceCopyPropertiesAtIndex(s, 0, nil) as? [CFString: Any] ?? [:]
}

/// The picture the right way up, no longer on its longest side than `side`.
func upright(_ s: CGImageSource, side: Int? = nil) throws -> CGImage {
    let p = properties(s)
    let long = max(p[kCGImagePropertyPixelWidth] as? Int ?? 0, p[kCGImagePropertyPixelHeight] as? Int ?? 0)
    let options: [CFString: Any] = [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceThumbnailMaxPixelSize: min(long, side ?? long),
    ]
    guard let image = CGImageSourceCreateThumbnailAtIndex(s, 0, options as CFDictionary) else {
        throw Problem(words: "Could not be read")
    }
    return image
}

/// "photo (no location).jpg", or "photo (no location 2).jpg" when that is taken.
func free(_ file: URL, _ tag: String, _ ext: String) -> URL {
    let folder = file.deletingLastPathComponent(), stem = file.deletingPathExtension().lastPathComponent
    var n = 1
    while true {
        let name = n == 1 ? "\(stem) (\(tag))" : "\(stem) (\(tag) \(n))"
        let url = folder.appendingPathComponent(name).appendingPathExtension(ext)
        if !FileManager.default.fileExists(atPath: url.path) { return url }
        n += 1
    }
}

/// Builds the file under a hidden name beside its place, so a failure leaves nothing behind.
func build(_ place: URL, _ make: (URL) throws -> Void) throws {
    let part = place.deletingLastPathComponent().appendingPathComponent(".\(UUID().uuidString).part")
    defer { try? FileManager.default.removeItem(at: part) }
    try make(part)
    if FileManager.default.fileExists(atPath: place.path) {
        _ = try FileManager.default.replaceItemAt(place, withItemAt: part)
    } else {
        try FileManager.default.moveItem(at: part, to: place)
    }
}

func write(_ image: CGImage, as type: UTType, to url: URL, _ options: [CFString: Any] = [:]) throws {
    guard let d = CGImageDestinationCreateWithURL(url as CFURL, type.identifier as CFString, 1, nil) else {
        throw Problem(words: "Could not be written")
    }
    CGImageDestinationAddImage(d, image, options as CFDictionary)
    if !CGImageDestinationFinalize(d) { throw Problem(words: "Could not be written") }
}

/// Copies the picture's own data untouched and changes only what is said about it.
func rewrite(_ s: CGImageSource, to url: URL, _ options: [CFString: Any]) throws {
    guard let type = CGImageSourceGetType(s),
          let d = CGImageDestinationCreateWithURL(url as CFURL, type, CGImageSourceGetCount(s), nil),
          CGImageDestinationCopyImageSource(d, s, options as CFDictionary, nil)
    else { throw Problem(words: "Not possible for this kind of picture") }
}

func turn(_ file: URL, left: Bool) throws {
    let s = try source(file)
    let now = properties(s)[kCGImagePropertyOrientation] as? Int ?? 1
    // The next orientation, a quarter turn on, for each of the eight there are.
    let right = [1: 6, 6: 3, 3: 8, 8: 1, 2: 7, 7: 4, 4: 5, 5: 2]
    let next = left ? right.first { $0.value == now }!.key : right[now]!
    try build(file) { place in
        try rewrite(s, to: place, [kCGImageDestinationOrientation: next])
        // Many programs ignore a PNG's orientation note, and a PNG can be saved again with no loss.
        if CGImageSourceGetType(s) as String? == UTType.png.identifier {
            try write(try upright(try source(place)), as: .png, to: place)
        }
    }
}

func cutout(_ file: URL) throws {
    let image = try upright(try source(file))
    let ask = VNGenerateForegroundInstanceMaskRequest()
    let handler = VNImageRequestHandler(cgImage: image)
    try handler.perform([ask])
    guard let found = ask.results?.first, !found.allInstances.isEmpty else { throw Problem(words: "Nothing stands out from the background") }
    let pixels = try found.generateMaskedImage(ofInstances: found.allInstances, from: handler, croppedToInstancesExtent: false)
    let ci = CIImage(cvPixelBuffer: pixels)
    guard let out = CIContext().createCGImage(ci, from: ci.extent) else { throw Problem(words: "Could not be cut out") }
    try build(free(file, "no background", "png")) { try write(out, as: .png, to: $0) }
}

func words(_ file: URL) throws -> String {
    let ask = VNRecognizeTextRequest()
    ask.recognitionLevel = .accurate
    ask.automaticallyDetectsLanguage = true
    try VNImageRequestHandler(cgImage: try upright(try source(file))).perform([ask])
    return (ask.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
}

func dropLocation(_ file: URL) throws {
    let s = try source(file)
    if properties(s)[kCGImagePropertyGPSDictionary] == nil { throw Problem(words: "No location in it") }
    try build(free(file, "no location", file.pathExtension)) {
        try rewrite(s, to: $0, [kCGImageMetadataShouldExcludeGPS: true, kCGImageDestinationMergeMetadata: true,
                                kCGImageDestinationMetadata: CGImageSourceCopyMetadataAtIndex(s, 0, nil) ?? CGImageMetadataCreateMutable()])
    }
}

func pdf(_ files: [URL]) throws -> URL {
    let images = try files.map { try upright(try source($0)) }
    let place = free(files[0], files.count == 1 ? "page" : "\(files.count) pages", "pdf")
    try build(place) { url in
        guard let c = CGContext(url as CFURL, mediaBox: nil, nil) else { throw Problem(words: "Could not be written") }
        for image in images {
            var box = CGRect(x: 0, y: 0, width: image.width, height: image.height)
            c.beginPage(mediaBox: &box)
            c.draw(image, in: box)
            c.endPage()
        }
        c.closePDF()
    }
    return place
}

let given = Array(CommandLine.arguments.dropFirst())
guard given.count >= 2 else { fail("usage: picture <left|right|cutout|text|no-location|pdf> FILE...") }
let verb = given[0], files = given.dropFirst().map { URL(fileURLWithPath: $0) }

/// Runs one job on each file; one that cannot be done does not stop the others.
func each(_ job: (URL) throws -> Void) -> (done: Int, why: String) {
    var done = 0, why = ""
    for file in files {
        do { try job(file); done += 1 } catch let p as Problem { why = p.words } catch { why = error.localizedDescription }
    }
    return (done, why)
}

func say(_ r: (done: Int, why: String), _ word: String) {
    if r.done == 0 { fail(files.count == 1 ? r.why : "None of \(files.count): \(r.why)") }
    print(files.count == 1 ? word : "\(word): \(r.done) of \(files.count)")
}

switch verb {
case "left", "right":
    say(each { try turn($0, left: verb == "left") }, "Turned \(verb)")
case "cutout":
    say(each(cutout), "Background removed")
case "no-location":
    say(each(dropLocation), "Location removed")
case "text":
    var all: [String] = []
    let r = each { let t = try words($0); if t.isEmpty { throw Problem(words: "No text found") }; all.append(t) }
    if r.done > 0 {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(all.joined(separator: "\n\n"), forType: .string)
    }
    say(r, "Text copied")
case "pdf":
    do { print(try pdf(files).path) } catch let p as Problem { fail(p.words) }
default:
    fail("no picture job named \(verb)")
}
