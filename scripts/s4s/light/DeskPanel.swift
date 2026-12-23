import SwiftUI

/// What the panel shows, and the two things the owner can do in it.
@MainActor
final class DeskModel: ObservableObject {
    @Published var desk = Desk()
    @Published var time = Date()
    var stop: () -> Void = {}
    var stepAway: () -> Void = {}
}

/// The panel under the light: who has the Mac, in which ways and until when,
/// then who is next.
struct DeskPanel: View {
    @ObservedObject var model: DeskModel
    /// Stopping takes two presses.
    @State private var arming: Bool

    init(model: DeskModel, arming: Bool = false) {
        self.model = model
        _arming = State(initialValue: arming)
    }

    var body: some View {
        let desk = model.desk
        VStack(alignment: .leading, spacing: 12) {
            if let t = desk.touch, !t.hasTurn { unasked(t) }
            if !desk.now.isEmpty {
                heading("Using this Mac")
                ForEach(desk.now) { TurnCard(turn: $0, time: model.time, pressed: desk.touch?.who == $0.who) }
            }
            if !desk.next.isEmpty {
                heading("Next 2 hours")
                VStack(spacing: 0) {
                    ForEach(Array(desk.next.enumerated()), id: \.element.id) { i, n in
                        if i > 0 { Divider().opacity(0.5) }
                        NextRow(next: n)
                    }
                }
            }
            if desk.now.isEmpty && desk.next.isEmpty && desk.touch == nil {
                Label("No agent is using this Mac", systemImage: "moon.zzz").foregroundStyle(.secondary).padding(.vertical, 6)
            } else {
                buttons(desk)
            }
        }
        .font(.system(size: 12))
        .padding(14)
        .frame(width: 320, alignment: .leading)
        .fixedSize(horizontal: false, vertical: true)
    }

    private func heading(_ s: String) -> some View {
        Text(s).font(.system(size: 11, weight: .semibold)).foregroundStyle(.secondary).accessibilityAddTraits(.isHeader)
    }

    private func unasked(_ t: Desk.Touch) -> some View {
        HStack(spacing: 8) {
            Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(Color(nsColor: Ember.alarm))
            VStack(alignment: .leading, spacing: 1) {
                Text(t.who).fontWeight(.semibold)
                Text("Mouse or keys, no turn").foregroundStyle(.secondary)
            }
            Spacer()
            Text(t.by).font(.system(size: 11, design: .monospaced)).foregroundStyle(.secondary)
        }
        .padding(10)
        .background(Color(nsColor: Ember.alarm).opacity(0.14), in: .rect(cornerRadius: 10))
    }

    private func buttons(_ desk: Desk) -> some View {
        HStack(spacing: 8) {
            if desk.waitsForYou {
                Button { model.stepAway() } label: { Label("Hand over now", systemImage: "figure.walk") }
                    .buttonStyle(PanelButton(lit: true))
            }
            Spacer()
            Button {
                if arming { model.stop() }
                arming.toggle()
            } label: { Label(arming ? "Confirm stop" : "Stop all", systemImage: "stop.fill") }
                .buttonStyle(PanelButton(warns: arming))
        }
    }
}

/// One agent's turn: the ways it uses the Mac, and the time draining away.
private struct TurnCard: View {
    let turn: Desk.Turn, time: Date, pressed: Bool

    var body: some View {
        let live = turn.ways.contains(where: \.isTouch)
        let part = max(0, min(1, turn.end.timeIntervalSince(time) / max(1, turn.end.timeIntervalSince(turn.start))))
        VStack(alignment: .leading, spacing: 7) {
            HStack(alignment: .firstTextBaseline) {
                Text(turn.who).font(.system(size: 13, weight: .semibold))
                Spacer()
                Text("\(Ember.minutes(turn.end, time)) left").monospacedDigit().foregroundStyle(.secondary)
            }
            if !turn.why.isEmpty { Text(turn.why).foregroundStyle(.secondary).lineLimit(2) }
            Flow(spacing: 5) {
                ForEach(turn.ways, id: \.self) { w in
                    Label(w.word, systemImage: w.symbol)
                        .font(.system(size: 11, weight: .medium))
                        .padding(.horizontal, 7).padding(.vertical, 3)
                        .foregroundStyle(w.isTouch ? Color(nsColor: Ember.coal) : .primary)
                        .background(w.isTouch ? AnyShapeStyle(Self.fire) : AnyShapeStyle(.primary.opacity(0.1)), in: .capsule)
                }
            }
            Capsule().fill(.primary.opacity(0.1)).frame(height: 3).overlay(alignment: .leading) {
                GeometryReader { g in
                    Capsule().fill(live ? AnyShapeStyle(Self.fire) : AnyShapeStyle(.secondary)).frame(width: max(3, g.size.width * part))
                }
            }
            .accessibilityHidden(true)
        }
        .padding(10)
        .background(.primary.opacity(0.05), in: .rect(cornerRadius: 10))
        .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(Color(nsColor: Ember.amber).opacity(pressed ? 0.9 : live ? 0.35 : 0)))
        .accessibilityElement(children: .combine)
    }

    static let fire = LinearGradient(colors: [Color(nsColor: Ember.amber), Color(nsColor: Ember.rose)], startPoint: .leading, endPoint: .trailing)
}

private struct NextRow: View {
    let next: Desk.Next

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Group {
                switch next.when {
                case .at(let d): Text(Ember.clock(d)).monospacedDigit().fontWeight(.semibold)
                case .whenAway: Image(systemName: "figure.walk").help("When you step away").accessibilityLabel("When you step away")
                case .inLine: Text("Next").fontWeight(.semibold)
                }
            }
            .frame(width: 38, alignment: .leading)
            VStack(alignment: .leading, spacing: 1) {
                Text(next.who).fontWeight(.medium)
                if !next.why.isEmpty { Text(next.why).foregroundStyle(.secondary).lineLimit(2) }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            HStack(spacing: 4) {
                ForEach(next.ways, id: \.self) { Image(systemName: $0.symbol).accessibilityLabel($0.word) }
                Text("\(next.minutes)m").monospacedDigit()
            }
            .fixedSize()
            .foregroundStyle(.secondary)
        }
        .padding(.vertical, 6)
        .accessibilityElement(children: .combine)
    }
}

private struct PanelButton: ButtonStyle {
    var lit = false, warns = false
    @State private var over = false

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12, weight: .medium))
            .padding(.horizontal, 10).padding(.vertical, 5)
            .foregroundStyle(warns ? .white : lit ? Color(nsColor: Ember.coal) : .primary)
            .background(warns ? AnyShapeStyle(Color(nsColor: Ember.alarm)) : lit ? AnyShapeStyle(TurnCard.fire) : AnyShapeStyle(.primary.opacity(over ? 0.12 : 0)), in: .rect(cornerRadius: 7))
            .opacity(configuration.isPressed ? 0.7 : 1)
            .contentShape(.rect(cornerRadius: 7))
            .onHover { over = $0 }
    }
}

/// Chips in a line, going on to the next when they do not fit.
private struct Flow: Layout {
    var spacing: CGFloat

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let spots = places(subviews, proposal.width ?? .infinity)
        return CGSize(width: proposal.width ?? spots.width, height: spots.height)
    }
    func placeSubviews(in r: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (v, p) in zip(subviews, places(subviews, r.width).points) { v.place(at: CGPoint(x: r.minX + p.x, y: r.minY + p.y), proposal: .unspecified) }
    }
    private func places(_ views: Subviews, _ limit: CGFloat) -> (points: [CGPoint], width: CGFloat, height: CGFloat) {
        var points: [CGPoint] = [], x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0, widest: CGFloat = 0
        for v in views {
            let s = v.sizeThatFits(.unspecified)
            if x > 0, x + s.width > limit { x = 0; y += line + spacing; line = 0 }
            points.append(CGPoint(x: x, y: y))
            x += s.width + spacing
            line = max(line, s.height)
            widest = max(widest, x - spacing)
        }
        return (points, widest, y + line)
    }
}
