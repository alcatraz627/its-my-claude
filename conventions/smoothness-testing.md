---
brief: How to test whether a UI is smooth. Record every frame on an unseen screen, have a model that watches video judge it, and prove both with a planted-fault clip first.
triggers:
  - topic:smoothness
  - topic:stutter
  - topic:ui-performance
  - topic:screen-recording
  - phrase:"stutter"
  - phrase:"loading issues"
related:
  - rules/ui-visual-verification.md
  - rules/exercise-based-verification.md
  - conventions/ui-brief.md
tier: 2
category: conventions
updated: 2026-12-16
stale_after_days: 120
---

# Testing whether a UI is smooth

Two screenshots seconds apart say nothing about stutter. Record the real window at full frame rate, then have something watch it. The owner set this as the standard way on 2026-12-16.

## The order

1. **Prove the watcher.** Show it a clip with planted faults and score the answer.
2. **Prove the recorder.** A still window must give about no new frames, a moving one about 60 a second, and a planted 200 ms freeze exactly one gap of that length.
3. **Record the real app**, one short clip per action, with each frame's time written beside it.
4. **Have the watcher judge the clips** without seeing the timings. Then compare the two.
5. **Fix, record again the same way, compare.**

`lm see video FILE` measures stalls, jumps and jolts in a recording on this Mac and lays the moments out as stills. It uploads nothing, so it comes first, and it suits a private recording. It passes the planted-fault clip first, like any watcher.

A watcher or recorder that has not passed its check this session gives no evidence.

## The planted-fault clip

```bash
python3 ~/.claude/scripts/smoothness/canary.py make DIR
python3 ~/.claude/scripts/smoothness/canary.py prompt
python3 ~/.claude/scripts/smoothness/canary.py score DIR/key.json ANSWER.md
```

It draws a pretend panel with eleven faults of uneven length: freezes, choppy scrolling, a backwards jerk, late, uneven and wrong content, a shifted layout, a lagging slider. Five clean scenes are mixed in as traps. Each run moves everything unless `--seed` is given.

- Show the watcher a folder that holds only the clip. Read its log after, to confirm that it used nothing but the video tool.
- A false alarm on a trap counts as much as a miss.
- A fault kind it missed here is one you must measure some other way on the real recording.

## Who watches

Codex astra 6.3 watches video natively (`codex-gcc exec --no-brief -m gpt-6.3-astra`, high effort). The clip is uploaded to OpenAI, so keep private content out of the recording.

On 2026-12-16 it found 10 of 11 with no false alarms, down to a 50 ms hitch. It missed a list jerking backwards for two frames in mid-scroll. One run is not a score to lean on: run the check again each time.

What it gets from the tool is timed stills, so a fault shorter than the gap between them is invisible. It missed that jerk because it looked at that scroll at 30 a second. Ask for 60 on every scroll and drag. It reads wrong words and double content better than any timing does, and it cannot judge the wait after a click or how far a control lags an unseen pointer.

Made-up data loads at once, so clips cannot show slow loading. For that, read the app's own log of stuck moments on the real data.

## Recording on macOS

- `CGVirtualDisplay` makes a screen that nobody sees. The owner's main display stays as it is.
- Record the window alone (`SCContentFilter(desktopIndependentWindow:)`). Recording the whole unseen screen films its moving wallpaper, which looks like constant activity.
- Place the window by CoreGraphics bounds. `NSScreen.screens` is stale in a process that has not run its event loop.
- The recorder needs Screen Recording permission, which a terminal here has and the Codex sandbox does not. Codex writes the recorder, and the main session reads it and runs it.
- A working sample is in `~/.claude/scripts/smoothness/record-sample.m`
