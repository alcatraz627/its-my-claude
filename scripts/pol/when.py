#!/usr/bin/env python3
"""Answer when an owner's setting applies."""
import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import math
import operator
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from typing import NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "."))
import when_on  # noqa: E402

VERSION = 1
HOLD = 1800      # a meter must be read more often than this, or the rules on it go blind between reads
UTC = dt.timezone.utc
DAY = 86400
DAYS = dict(zip(("mon", "tue", "wed", "thu", "fri", "sat", "sun"), range(7)))
OPS = {"lt": operator.lt, "lte": operator.le, "gt": operator.gt, "gte": operator.ge}
METERS = {
    "claude.week": "Claude week", "claude.five_hour": "Claude 5 hours",
    "codex.week": "Codex week", "codex.five_hour": "Codex 5 hours",
    "claude.week.fable": "Fable week", "codex.week.astra": "Astra week",
}
ACCOUNT = "claude.account"
AGENT = ("CLAUDECODE", "AI_AGENT", "CODEX_SANDBOX", "CODEX_THREAD_ID", "GCC_DISPATCH")
ID = re.compile(r"[a-zA-Z0-9_.-]{1,80}\Z")
METER = re.compile(r"(?:codex|claude|gemini)\.(?:week|five_hour)(?:\.[a-z0-9-]{1,48})?\Z")
HOUR = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]\Z")
AUTHORITY = {
    "hook": ("suppressed", "enabled"),
    "job": ("admit", "defer"),
    "device": ("allow", "block"),
    "lease": ("allow", "block"),
}
ORDERINGS = (
    ("encourage", "allow", "ask", "warn", "block"),
    ("off", "nudge", "warn", "enforce", "block"),
    ("allow", "hold"), ("always", "smart", "never"),
)


class Invalid(ValueError):
    pass


class Conflict(Invalid):
    pass


class OwnerOnly(Invalid):
    pass


class Match(NamedTuple):
    applies: object = True
    reason: str = "Always"
    next_change: object = None
    stale: bool = False
    clock_change: object = None
    start: object = None
    end: object = None
    reading_change: object = None


def enabled():
    return when_on.on()


def number(value):
    return type(value) in (float, int) and abs(value) <= 1e15


def sooner(*values):
    return min((value for value in values if value is not None), default=None)


def instant(value):
    if number(value) and -62135596800 <= value <= 253402300799:
        return value
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() is not None:
            return parsed.timestamp()
    except (AttributeError, TypeError, ValueError, OverflowError):
        pass
    raise Invalid("Expected a timestamp with an offset or epoch seconds")


def fmt_instant(epoch):
    """A moment as the owner would say it on this Mac: the day and the clock, with a date once the day is ambiguous."""
    when = dt.datetime.fromtimestamp(epoch)
    near = abs(epoch - clock()) < 6 * DAY
    return when.strftime("%a %H:%M" if near else "%-d %b %Y %H:%M")


def meter_name(name):
    return METERS.get(name, "Usage meter")


def civil_endpoint(day, minute, zone):
    """Resolve a civil time, choosing the first occurrence or the first instant after a gap."""
    civil = dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=minute)
    attempts = [civil.replace(tzinfo=zone, fold=fold).timestamp() for fold in (0, 1)]
    earlier, later = sorted(attempts)
    if dt.datetime.fromtimestamp(earlier, zone).replace(tzinfo=None) == civil:
        return earlier
    while earlier < later:
        mid = (int(earlier) + int(later)) // 2
        if dt.datetime.fromtimestamp(mid, zone).replace(tzinfo=None) < civil:
            earlier = mid + 1
        else:
            later = mid
    return later


def minutes(text):
    hour, minute = text.split(":")
    return int(hour) * 60 + int(minute)


def span(seconds):
    """A length of time as a person says it: 2d 12h, 3h, 45m."""
    minutes_ = int(abs(seconds)) // 60
    parts = (minutes_ // 1440, "d"), (minutes_ // 60 % 24, "h"), (minutes_ % 60, "m")
    return " ".join("%d%s" % part for part in parts if part[0]) or "0m"


def reset_words(spec, name):
    """Why a reset comparison holds, from the reader's side: how far off the reset is."""
    offset, before = spec.get("offset_s", 0), spec.get("test", "before") == "before"
    if spec.get("edge", "end") == "start" or offset > 0:
        return "%s %s after %s reset" % ("less than" if before else "more than", span(offset), name)
    if not offset:
        return ("before %s resets" if before else "since %s reset") % name
    return "%s %s before %s resets" % ("more than" if before else "less than", span(offset), name)


def match_schedule(schedule, at):
    """Find the current or next civil span, including its actual elapsed endpoints."""
    zone = ZoneInfo(schedule["zone"])
    today = dt.datetime.fromtimestamp(at, zone).date()
    dates = [dt.date.fromisoformat(d) for d in schedule.get("dates", [])]
    day = max(today - dt.timedelta(days=1), dates[0]) if dates else today - dt.timedelta(days=1)
    weekdays = {DAYS[d] for d in schedule.get("weekdays", DAYS)}
    start_min, end_min = (0, 1440) if schedule.get("all_day") else map(minutes, schedule["hours"])
    for offset in range(9):
        anchor = day + dt.timedelta(days=offset)
        if dates and anchor > dates[1]:
            break
        if anchor.weekday() not in weekdays:
            continue
        start = civil_endpoint(anchor, start_min, zone)
        end = civil_endpoint(anchor, end_min + (1440 if end_min < start_min else 0), zone)
        if end <= start or end <= at:
            continue
        live = start <= at
        edge = end if live else start
        hours = "" if schedule.get("all_day") else " %s to %s" % tuple(schedule["hours"])
        day_name = anchor.strftime("%a") if schedule.get("weekdays") or dates else ""
        return Match(live, (day_name + hours).strip() or "All day" if live else "Outside its hours",
                     edge, False, edge, start, end)
    return Match(False, "Outside its hours")


def observation(fact, at):
    """Return the reading's freshness cutoff and whether it can be used now."""
    if not isinstance(fact, dict) or fact.get("shape") != 1:
        return None, False
    observed = fact.get("at")
    if not number(observed) or not number(fact.get("good_until")):
        return None, False
    cutoff = sooner(observed + HOLD, *(fact[k] for k in ("good_until", "resets_at") if number(fact.get(k))))
    return cutoff, fact.get("state") == "good" and observed <= at < cutoff


def match_reset(spec, fact, at):
    """Match a reset comparison inside the currently confirmed window."""
    freshness, fresh = observation(fact, at)
    name = meter_name(spec["id"])
    if not fresh:
        return Match(None, "Waits for " + name if freshness is not None else name + " has no reading",
                     stale=freshness is not None)
    end = fact.get("resets_at")
    more = fact.get("more") or {}
    duration = 18000 if ".five_hour" in spec["id"] else 604800
    start = more.get("window_start", end - duration if number(end) else None)
    if not number(start) or not number(end) or not start <= at < end:
        return Match(None, name + " reset is unknown", freshness)
    offset = spec.get("offset_s", 0)
    if spec.get("edge", "end") == "start":
        cutoff = start + offset
    elif offset > 0:
        if more.get("previous_reset") != start:
            return Match(None, name + " previous reset is unconfirmed", freshness)
        cutoff = start + offset
    else:
        cutoff = end + offset
    if not start <= cutoff <= end:
        return Match(None, name + " reset is outside the window", freshness)
    edge = sooner(end, cutoff if cutoff > at else None)
    test = spec.get("test", "before")
    if test == "after":
        cutoff = math.nextafter(cutoff, math.inf)
        edge = sooner(end, cutoff if cutoff > at else None)
    live = at < cutoff if test == "before" else at >= cutoff
    return Match(live, reset_words(spec, name), sooner(edge, freshness), False, edge, start, end, freshness)


def match_account(spec, seen):
    if not seen:
        return Match(None, "Signed-in account is unknown")
    wanted = spec.get("is") or spec.get("not")
    name = spec.get("name") or (seen["name"] if seen["id"] == wanted else "the other account")
    if "is" in spec:
        return Match(seen["id"] == wanted, "Signed in as " + name)
    return Match(seen["id"] != wanted, "Not signed in as " + name)


def match_when(condition, facts, at):
    if condition is None:
        return Match()
    kind, spec = next(iter(condition.items()))
    if kind in ("all", "any"):
        results = [match_when(child, facts, at) for child in spec]
        decisive = False if kind == "all" else True
        material = next((r for r in results if r.applies is decisive), None)
        unknown = next((r for r in results if r.applies is None), None)
        if material:
            value, reason = decisive, material.reason
        elif unknown:
            value, reason = None, unknown.reason
        else:
            value = not decisive
            reasons = list(dict.fromkeys(r.reason for r in results))
            reason = (", " if value else " or ").join(reasons)
        return Match(value, reason, sooner(*(r.next_change for r in results)),
                     any(r.stale for r in results), sooner(*(r.clock_change for r in results)),
                     reading_change=sooner(*(r.reading_change for r in results)))
    if kind == "schedule":
        return match_schedule(spec, at)
    if kind == "account":
        return match_account(spec, facts.get(ACCOUNT))
    if kind in ("until", "from"):
        edge = instant(spec)
        live = at < edge if kind == "until" else at >= edge
        boundary = edge if at < edge else None
        return Match(live, "Until " + fmt_instant(edge) if kind == "until" else "From " + fmt_instant(edge),
                     boundary, False, boundary)
    fact = facts.get(spec["id"])
    if kind == "reset":
        return match_reset(spec, fact, at)
    freshness, fresh = observation(fact, at)
    name = meter_name(spec["id"])
    value = (fact.get("more") or {}).get("raw_percent", fact.get("value")) if fresh else None
    if not number(value):
        return Match(None, "Waits for " + name if freshness is not None and not fresh else name + " has no reading",
                     freshness if fresh else None, freshness is not None and not fresh)
    if spec.get("truncate"):
        value = int(value)
    comparison, threshold = next((key, spec[key]) for key in OPS if key in spec)
    return Match(OPS[comparison](value, threshold), "%s at %s%%" % (name, format(value, "g")), freshness,
                 clock_change=fact.get("resets_at"), reading_change=freshness)


def deadline(timer, facts, at):
    if not timer:
        return None
    if "until" in timer:
        return instant(timer["until"])
    anchor = timer.get("anchor")
    if not anchor:
        return None
    spec = timer["reset"]
    fact = facts.get(spec["id"]) or {}
    _, fresh = observation(fact, at)
    window = (fact.get("more") or {}).get("window_id")
    if fresh and fact["at"] < anchor["deadline"] and window and anchor.get("window_id") == window:
        reset = fact.get("resets_at")
        if number(reset) and reset > at:
            return reset + spec.get("offset_s", 0)
    return anchor["deadline"]


def arm(timer, facts, at, previous=None):
    """Bind a reset timer to a reading that can establish its next deadline."""
    if "until" in timer:
        if instant(timer["until"]) <= at:
            raise Invalid("Choose a new end time")
        return timer
    spec = timer["reset"]
    fact = facts.get(spec["id"]) or {}
    _, fresh = observation(fact, at)
    reset = fact.get("resets_at")
    window = (fact.get("more") or {}).get("window_id")
    if not fresh or not number(reset) or reset + spec.get("offset_s", 0) <= at:
        raise Invalid("Wait for a fresh reset reading")
    if previous and (reset == previous["reset_at"] or (window and window == previous.get("window_id"))):
        raise Invalid("The next reset has not been reported yet")
    return {**timer, "anchor": {"reset_at": reset, "window_id": window, "deadline": reset + spec.get("offset_s", 0)}}


def update_timers(doc, facts, at):
    """Record completions under the same lock that protects owner edits."""
    changed = False
    for row in doc["rows"]:
        for item in [row, *[rule for rule in row["rules"] if rule.get("enabled", True)]]:
            for key in ("end", "snooze"):
                timer = item.get(key)
                end = deadline(timer, facts, at)
                if end is None:
                    continue
                if end <= at:
                    if key == "end":
                        item.update(enabled=False, ended_at=end)
                    else:
                        item.pop(key)
                    changed = True
                if timer.get("anchor") and end != timer["anchor"]["deadline"]:
                    timer["anchor"].update(deadline=end, reset_at=end - timer["reset"].get("offset_s", 0))
                    changed = True
    return changed


def evaluate_row(row, facts, at, previous=None):
    """Choose the first matching rule and return the reason and next possible change."""
    target = row["target"]
    row_pause = deadline(row.get("snooze"), facts, at)
    next_change = hard_edge = row_pause if row_pause is not None and row_pause > at else None
    result = {"value": row.get("base"), "rule": None, "reason": "Plain value", "stale": False, "uncertain": False}
    if next_change is not None:
        result["reason"] = "Snoozed until " + fmt_instant(next_change)
        return dict(result, next_change=next_change, retain_until=None, clock_change=hard_edge, reading_change=None)

    unknown = None
    unknown_ids = set()
    reading_edge = None
    for rule in row["rules"]:
        if not rule.get("enabled", True):
            continue
        end = deadline(rule.get("end"), facts, at)
        if end is not None and at >= end:
            continue
        pause = deadline(rule.get("snooze"), facts, at)
        edge = sooner(end, pause if pause is not None and at < pause else None)
        hard_edge, next_change = sooner(hard_edge, edge), sooner(next_change, edge)
        if pause is not None and at < pause:
            continue
        match = match_when(rule.get("when"), facts, at)
        next_change = sooner(next_change, match.next_change)
        hard_edge = sooner(hard_edge, match.clock_change)
        reading_edge = sooner(reading_edge, match.reading_change)
        if match.applies is None:
            unknown = unknown or match
            unknown_ids.add(rule["id"])
        if match.applies is True:
            why = match.reason if rule.get("when") or end is None else "Until " + fmt_instant(end)
            result.update(value=rule["value"], rule=rule["id"], reason=why, stale=match.stale)
            break
    retain_until = None
    if unknown:
        result.update(stale=unknown.stale, uncertain=True,
                      reason=unknown.reason if result["rule"] is None else result["reason"])
        if (advice(target) and previous and previous.get("rule") in unknown_ids
                and previous.get("reading_change") is not None):
            gap_end = sooner(previous["reading_change"] + HOLD, previous.get("clock_change"), hard_edge)
            eligible = previous.get("retain_until") or previous.get("next_change") == previous["reading_change"]
            if gap_end is not None and at < gap_end and eligible:
                retain_until = gap_end
                hard_edge = sooner(hard_edge, previous.get("clock_change"))
                result.update(value=previous["value"], rule=previous["rule"],
                              reason=previous["reason"] if previous.get("retain_until") else previous["reason"] + " (last reading)")
                reading_edge = previous["reading_change"]
                next_change = sooner(next_change, gap_end)
    return dict(result, next_change=next_change, retain_until=retain_until, clock_change=hard_edge,
                reading_change=reading_edge)


def evaluate(rules, facts, at, previous=None):
    """Evaluate all settings against the same facts and instant."""
    previous = previous or {}
    return {row["id"]: evaluate_row(row, facts, at, previous.get(row["id"])) for row in rules}


def read_json(path, default=None):
    try:
        with path.open() as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return default


def atomic(path, value):
    fd, name = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, separators=(",", ":"), allow_nan=False)
            stream.write("\n")
        os.replace(name, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(name)


def root():
    return Path(os.environ.get("POL_ROOT", str(Path.home() / ".claude" / "policy")))


def facts_root():
    return Path(os.environ.get("FACTS_ROOT", str(Path.home() / ".claude" / "facts")))


def clock():
    return float(os.environ.get("POL_NOW") or time.time())


def owner_only(path):
    if any(os.environ.get(k) for k in AGENT) and path.resolve() == (Path.home() / ".claude/policy").resolve():
        raise OwnerOnly("When rules are owner-set only")


@contextlib.contextmanager
def locked(path):
    path.mkdir(parents=True, exist_ok=True)
    with (path / ".when.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def document(path):
    source = path / "when.json"
    doc = read_json(source, {"version": VERSION, "revision": 0, "rows": []} if not source.exists() else None)
    if not isinstance(doc, dict) or doc.get("version") != VERSION or not isinstance(doc.get("rows"), list):
        raise Invalid("The rule file could not be read")
    return doc


def signed_in():
    """Which claude.ai account this Mac is signed in to, or None when that cannot be read.

    Claude Code writes it at sign-in. A limit belongs to the organization, so that is the identity; the
    email is only its name. A session started before a switch still spends from the account it began on."""
    file = Path(os.environ.get("USAGE5H_CLAUDE_JSON", str(Path.home() / ".claude.json")))
    found = (read_json(file, {}) or {}).get("oauthAccount")
    if not isinstance(found, dict) or not found.get("organizationUuid"):
        return None
    return {"id": found["organizationUuid"], "name": found.get("emailAddress") or "this account"}


def load_facts(rows, path):
    """The readings these rows ask about, and the signed-in account when a rule names one."""
    names = set()

    def visit(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in ("meter", "reset") and isinstance(child, dict) and METER.fullmatch(child.get("id", "")):
                    names.add(child["id"])
                elif key == "account":
                    names.add(ACCOUNT)
                elif isinstance(child, (dict, list)):
                    visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(rows)
    return {name: signed_in() if name == ACCOUNT else read_json(path / "now" / (name + ".json")) for name in names}


def snapshot_valid(snapshot, at):
    return bool(isinstance(snapshot, dict) and snapshot.get("version") == VERSION
                and isinstance(snapshot.get("targets"), dict) and isinstance(snapshot.get("answers"), dict)
                and number(snapshot.get("valid_from")) and number(snapshot.get("valid_until"))
                and snapshot["valid_from"] <= at < snapshot["valid_until"])


def previous_answers(snapshot, doc, at):
    if (not isinstance(snapshot, dict) or snapshot.get("revision") != doc["revision"]
            or not number(snapshot.get("valid_from")) or at < snapshot["valid_from"]):
        return {}
    return snapshot.get("answers", {})


def compiled(doc, facts, at, old):
    rows = doc["rows"]
    answers = evaluate(rows, facts, at, previous_answers(old, doc, at))
    by_target = {}
    for row in rows:
        by_target.setdefault(row["target"], {})[row.get("scope", "global")] = row["id"]
    edge = sooner(*(answer["next_change"] for answer in answers.values()))
    return {"version": VERSION, "revision": doc["revision"], "valid_from": at,
            "valid_until": sooner(edge, at + 60), "answers": answers, "targets": by_target}


def commit(path, doc, old, facts, at, changed):
    if changed:
        # Invalidate before an owner revision can become visible on disk.
        atomic(path / "when.answers.json", {})
        atomic(path / "when.json", doc)
    result = compiled(doc, facts, at, old)
    atomic(path / "when.answers.json", result)
    return result


def refresh(path, facts_path, at, force=False):
    """Publish updated inputs, or repair an overdue snapshot on the minute tick."""
    if not (path / "when.json").is_file():
        return
    with locked(path):
        snapshot = read_json(path / "when.answers.json")
        if not force and snapshot_valid(snapshot, at):
            return
        doc = document(path)
        facts = load_facts(doc["rows"], facts_path)
        changed = update_timers(doc, facts, at)
        return commit(path, doc, snapshot, facts, at, changed)


def safe_value(target, plain, candidate):
    if candidate == plain:
        return plain
    kind = target.partition(".")[0]
    if kind in AUTHORITY:
        ranking = target_options(target)
        return candidate if candidate in ranking and plain in ranking and ranking.index(candidate) > ranking.index(plain) else plain
    if target in ("ops.usage_gate_pct", "ops.codex_gate_pct") and number(plain) and number(candidate):
        return min(plain, candidate)
    ranking = next((order for order in ORDERINGS if plain in order and candidate in order), ())
    return candidate if ranking and ranking.index(candidate) > ranking.index(plain) else plain


def target_options(target):
    if target.startswith("hook.fable-restrict-") and target.endswith(".restriction"):
        return ("disabled", "enabled")
    return AUTHORITY.get(target.partition(".")[0], ())


def advice(target):
    return target.startswith(("appetite.", "advice.", "ops.weekpace", "keepwarm.band_"))


def select(snapshot, target, scope, plain, source, trusted, other_scopes=()):
    scoped = snapshot.get("targets", {}).get(target, {})
    for name in dict.fromkeys((scope, *other_scopes, "global")):
        if name == "global" and scope != "global" and source == "project":
            break
        row = snapshot.get("answers", {}).get(scoped.get(name))
        if not row or row["value"] is None:
            continue
        candidate = row["value"]
        if (not trusted or row.get("uncertain")) and not advice(target):
            candidate = safe_value(target, plain, candidate)
            if candidate != row["value"]:
                return dict(row, value=candidate, rule=None, reason="Using the plain value while answers refresh")
        return dict(row, value=candidate, source="global" if name == "global" else "project")
    return {"value": plain, "rule": None, "reason": "Plain value", "stale": False, "next_change": None}


def read_answers(path=None, at=None):
    """Read a finished answer file, recalculating overdue answers in this process."""
    path = root() if path is None else path
    at = clock() if at is None else at
    snapshot = read_json(path / "when.answers.json", {})
    trusted = snapshot_valid(snapshot, at)
    if not trusted:
        try:
            doc = document(path)
            facts = load_facts(doc["rows"], facts_root())
            snapshot = compiled(doc, facts, at, snapshot)
        except (Invalid, KeyError, TypeError, ValueError):
            snapshot = {}
    return snapshot or {}, trusted


def resolve(target, plain=None, *, scope="global", source=None, path=None, at=None, other_scopes=()):
    snapshot, trusted = read_answers(path, at)
    return select(snapshot, target, scope, plain, source, trusted, other_scopes)


def require(ok, message):
    if not ok:
        raise Invalid(message)


def fields(value, accepted, field):
    require(isinstance(value, dict) and value.keys() <= set(accepted.split()), "Invalid fields in " + field)


def validate_schedule(spec):
    fields(spec, "zone dates weekdays hours all_day", "schedule")
    try:
        ZoneInfo(spec.get("zone", ""))
    except (ZoneInfoNotFoundError, TypeError, ValueError):
        raise Invalid("Schedule needs a named time zone") from None
    days = spec.get("weekdays", list(DAYS))
    require(isinstance(days, list) and days and all(isinstance(day, str) and day in DAYS for day in days),
            "Choose valid weekdays")
    if "dates" in spec:
        dates = spec["dates"]
        require(isinstance(dates, list) and len(dates) == 2, "Choose a first and last schedule date")
        dates = [dt.date.fromisoformat(day) for day in dates]
        require(dates[0] <= dates[1], "Schedule dates must be in order")
    span = spec.get("hours")
    if spec.get("all_day") is True:
        require(span is None, "Choose all day or a pair of hours")
    else:
        require(isinstance(span, list) and len(span) == 2 and all(isinstance(t, str) and HOUR.fullmatch(t) for t in span),
                "Use two HH:MM times")


def validate_reset(spec, timer=False):
    fields(spec, "id offset_s" if timer else "id offset_s edge test", "reset")
    name = spec.get("id")
    require(isinstance(name, str) and METER.fullmatch(name), "Unknown reset meter")
    duration = 18000 if ".five_hour" in name else 604800
    offset = spec.get("offset_s", 0)
    require(type(offset) is int and -duration < offset < duration, "Reset offset must fit inside its window")
    if timer:
        return
    edge, test = spec.get("edge", "end"), spec.get("test", "before")
    require(edge in ("start", "end") and test in ("before", "from", "after"), "Invalid reset comparison")
    require(not (edge == "start" and offset < 0 or edge == "end" and offset > 0 and test == "before"),
            "Reset comparison points outside its window")


def validate_condition(condition, depth=0):
    if condition is None:
        return 0
    fields(condition, "all any meter reset schedule until from account", "condition")
    require(len(condition) == 1, "A condition needs exactly one comparison or group")
    kind, spec = next(iter(condition.items()))
    if kind in ("all", "any"):
        require(depth < 2 and isinstance(spec, list) and 1 <= len(spec) <= 8 and None not in spec,
                "A condition supports two levels of nonempty groups")
        return sum(validate_condition(child, depth + 1) for child in spec)
    if kind == "schedule":
        validate_schedule(spec)
    elif kind == "meter":
        fields(spec, "id lt lte gt gte truncate", "meter")
        name = spec.get("id")
        tests = spec.keys() & OPS.keys()
        require(isinstance(name, str) and METER.fullmatch(name) and len(tests) == 1
                and all(number(spec[key]) and 0 <= spec[key] <= 100 for key in tests)
                and type(spec.get("truncate", False)) is bool, "Meter needs one percentage comparison")
    elif kind == "reset":
        validate_reset(spec)
    elif kind == "account":
        fields(spec, "is not name", "account")
        wanted = [spec[k] for k in ("is", "not") if k in spec]
        require(len(wanted) == 1 and isinstance(wanted[0], str) and ID.fullmatch(wanted[0]), "Choose one account")
        name = spec.get("name", "")
        require(isinstance(name, str) and len(name) <= 120 and not any(ord(c) < 32 for c in name), "Invalid account name")
    else:
        instant(spec)
    return 1


def prepare_timer(value, facts, at, active=True):
    fields(value, "until reset for_s", "timer")
    require(len(value) == 1, "Choose one time or reset")
    if "for_s" in value:
        duration = value["for_s"]
        require(type(duration) is int and 0 < duration <= 366 * DAY, "Duration must be between one second and one year")
        value = {"until": at + duration}
    if "reset" in value:
        validate_reset(value["reset"], timer=True)
    else:
        instant(value["until"])
    return arm(value, facts, at) if active else value


def typed(target, value, registry):
    if target in registry:
        entry = registry[target]
        kind = entry["type"]
        if kind == "bool":
            return value in ("allow", "block")
        if kind == "enum":
            return value in entry["options"]
        if kind == "number":
            return number(value) and entry["min"] <= value <= entry["max"]
        if kind == "hours":
            return isinstance(value, str) and len(value) <= 200 and HOURS.fullmatch(value) is not None
        return False
    kind = target.partition(".")[0]
    if kind == "appetite":
        return value in ("usual", "ask", "less", "more")
    if kind == "advice":
        return type(value) in (str, bool) or number(value)
    return value in target_options(target)


HOURS_BLOCK = (r"(?:[01]?[0-9]|2[0-3])-(?:[01]?[0-9]|2[0-3]):"
               r"(?:(?:100|[1-9]?[0-9])(?:>(?:100|[1-9]?[0-9]))?|w[0-9]{1,2})"
               r"(?:/[1-9][0-9]?)?(?:@(?:wd|20[0-9]{2}-(?:0[1-9]|1[0-2])-(?:[0-2][0-9]|3[01])))?")
HOURS = re.compile(fr"(?:none|{HOURS_BLOCK}(?:,{HOURS_BLOCK})*)\Z")


def prepare_rule(rule, target, registry, facts, at):
    fields(rule, "id name value when enabled end", "rule")
    require(isinstance(rule.get("id"), str) and ID.fullmatch(rule["id"]), "Invalid rule ID")
    require(type(rule.get("enabled", True)) is bool, "Enabled must be true or false")
    require(typed(target, rule.get("value"), registry), "Invalid value for this setting")
    require(isinstance(rule.get("name", ""), str) and len(rule.get("name", "")) <= 80, "Rule name is too long")
    require(validate_condition(rule.get("when")) <= 8, "A rule supports at most eight comparisons")
    if "end" not in rule and "until" in (rule.get("when") or {}):
        rule["end"] = rule.pop("when")
    if "end" in rule and rule["end"] is None:
        rule.pop("end")
    if "end" in rule:
        rule["end"] = prepare_timer(rule["end"], facts, at, active=rule.get("enabled", True))
    require(len(json.dumps(rule, ensure_ascii=False).encode()) <= 2048, "Rule is too large")
    return rule


def prepare_row(row, registry):
    fields(row, "id target scope base about words", "row")
    require(isinstance(row.get("id"), str) and ID.fullmatch(row["id"]), "Invalid row ID")
    target = row.get("target")
    require(isinstance(target, str) and ID.fullmatch(target)
            and (target in registry or "." in target and target.partition(".")[0] in {*AUTHORITY, "appetite", "advice"}),
            "Unknown setting")
    require(row.get("base") is None or typed(target, row["base"], registry), "Invalid plain value")
    scope = row.get("scope", "global")
    require(isinstance(scope, str) and len(scope) <= 1024
            and (scope == "global" or scope.startswith(("/", "session:", "machine:"))), "Invalid scope")
    if target in registry and scope != "global":
        require(scope.startswith("/") and "project" in registry[target].get("scopes", []),
                "This policy cannot be set at that scope")
    for key, limit in (("about", 60), ("words", 240)):
        if key in row:
            require(target.startswith("appetite.") and isinstance(row[key], str) and len(row[key]) <= limit
                    and not any(ord(c) < 32 for c in row[key]), "Invalid Appetite text")
    return {**row, "scope": scope}


def get_row(doc, row_id):
    row = next((r for r in doc["rows"] if r["id"] == row_id), None)
    require(row is not None, "Unknown row")
    return row


def get_rule(row, rule_id):
    rule = next((r for r in row["rules"] if r["id"] == rule_id), None)
    require(rule is not None, "Unknown rule")
    return rule


def parse_json(text):
    try:
        return json.loads(text, parse_constant=lambda _: None)
    except (ValueError, TypeError):
        raise Invalid("Invalid JSON") from None


def edit(doc, args, registry, path, at):
    rows = doc["rows"]
    cmd = args.command
    body = parse_json(args.data) if getattr(args, "data", None) is not None else None
    facts = load_facts([rows, body], facts_root())
    if cmd == "add" and args.row is None:
        row = prepare_row(body, registry)
        require(not any(row["id"] == r["id"] or (row["target"], row["scope"]) ==
                        (r["target"], r.get("scope", "global")) for r in rows), "This row or setting already exists")
        require(len(rows) < 256, "Too many settings")
        if row["target"].startswith("appetite."):
            require(sum(r["target"].startswith("appetite.") for r in rows) < 20, "Appetite supports 20 rows")
        rows.append(dict(row, rules=[]))
        return
    row = get_row(doc, args.row)
    if cmd == "add":
        rule = prepare_rule(body, row["target"], registry, facts, at)
        require(len(row["rules"]) < 16 and not any(r["id"] == rule["id"] for r in row["rules"]),
                "Rule ID already exists or the row has 16 rules")
        row["rules"].append(rule)
        return
    if cmd == "reorder":
        by_id = {rule["id"]: rule for rule in row["rules"]}
        require(len(args.order) == len(by_id) and set(args.order) == by_id.keys(), "Give each rule ID once")
        row["rules"] = [by_id[id_] for id_ in args.order]
        return
    rule = get_rule(row, args.rule) if args.rule else None
    item = row if rule is None else rule
    if cmd == "change":
        if rule is None:
            require(isinstance(body, dict) and body.keys() <= {"base", "about", "words"}, "Change the row's value or text")
            replacement = prepare_row({**{k: v for k, v in row.items() if k not in ("rules", "snooze")}, **body}, registry)
            row.update(replacement)
        else:
            require(isinstance(body, dict) and body.keys() <= {"name", "value", "when", "end", "enabled"},
                    "Change a rule's name, value, condition, end or switch")
            core = {k: v for k, v in rule.items() if k not in ("snooze", "ended_at", "end")}
            replacement = prepare_rule({**core, **body}, row["target"], registry, facts, at)
            if body.get("enabled") is True and "end" not in body and "end" in rule:
                old_end = rule["end"]
                replacement["end"] = arm(old_end, facts, at, old_end.get("anchor") if "ended_at" in rule else None)
            if "end" in body or "end" in replacement:
                rule.pop("ended_at", None)
                rule.pop("end", None)
            rule.update(replacement)
    elif cmd == "off":
        rule["enabled"] = False
    elif cmd == "on":
        timer = rule.get("end")
        cutoff = deadline(timer, facts, at)
        ended = "ended_at" in rule or (cutoff is not None and cutoff <= at)
        if timer and (ended or not rule.get("enabled", True)):
            rule["end"] = arm(timer, facts, at, timer.get("anchor") if ended else None)
        rule.pop("ended_at", None)
        rule["enabled"] = True
    elif cmd == "snooze":
        item["snooze"] = prepare_timer(body, facts, at)
    elif cmd == "wake":
        item.pop("snooze", None)
    elif cmd == "remove":
        (rows if rule is None else row["rules"]).remove(item)


def release(doc, target, scope):
    """Let go of the plain value kept with a setting's rules, so the one the owner just set is the one that stands."""
    row = next((r for r in doc["rows"] if (r["target"], r.get("scope", "global")) == (target, scope)), None)
    if row is None:
        return False
    # a timed switch copied from the policy file ends with the value it belonged to
    rules = [rule for rule in row["rules"] if rule["id"] != "legacy"]
    if row.get("base") is None and len(rules) == len(row["rules"]):
        return False
    row.pop("base", None)
    row["rules"] = rules
    if not rules and "snooze" not in row:
        doc["rows"].remove(row)
    return True


LEGACY_METERS = {"week": "claude.week", "5h": "claude.five_hour", "codex": "codex.week"}


def legacy_lean(row):
    when = row.get("when") or {}
    rule = {"id": "legacy", "value": row["way"]}
    if "until" in when:
        rule["when"] = {"until": when["until"]}
    elif when.get("meter") in LEGACY_METERS:
        rule["when"] = {"meter": {"id": LEGACY_METERS[when["meter"]], "gt": when["above"], "truncate": True}}
    return {"id": "lean." + row["id"], "target": "appetite." + row["id"], "scope": "global",
            "base": "usual", "about": row["about"], "words": row.get("words", ""), "rules": [rule]}


def legacy_policy(store, registry):
    """Represent stored values and timed flips without changing their old files."""
    scopes = {"global": store.get("global", {}), **store.get("projects", {})}
    for scope, entries in scopes.items():
        for key, entry in entries.items():
            if key not in registry or not isinstance(entry, dict):
                continue
            if scope != "global" and "project" not in registry[key].get("scopes", []):
                continue
            before = entry.get("value")
            value = entry.get("then") if entry.get("until") is not None else before
            rules = []
            if number(entry.get("until")) and typed(key, before, registry):
                rules.append({"id": "legacy", "value": before, "when": {"until": entry["until"]}})
            yield {"target": key, "scope": scope, "base": value if typed(key, value, registry) else None, "rules": rules}


def legacy_rows(path, registry):
    policies = read_json(path / "policy.json", {}) or {}
    leans = read_json(path / "leans.json", {}) or {}
    return [*legacy_policy(policies, registry),
            *(legacy_lean(row) for row in leans.get("leans", []) if isinstance(row, dict)
              and {"id", "about", "way"} <= row.keys())]


def import_legacy(doc, path, registry):
    """Copy policy rows while leaving the legacy files available for rollback."""
    require("legacy" not in doc, "Legacy rules have already been copied")
    old_rows = legacy_rows(path, registry)
    occupied = {(row["target"], row.get("scope", "global")) for row in doc["rows"]}
    adopted = []
    for row in old_rows:
        key = row["target"], row["scope"]
        if key[0] not in registry or key in occupied:
            continue
        suffix = hashlib.sha256(json.dumps(key).encode()).hexdigest()[:16]
        adopted.append(dict(row, id="policy." + suffix))
    require(len(doc["rows"]) + len(adopted) <= 256, "Too many settings to migrate in one store")
    doc["rows"].extend(adopted)
    doc["legacy"] = old_rows
    doc["legacy_applied"] = adopted


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--json", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--revision", type=int)
    sub = p.add_subparsers(dest="command", required=True)
    ls = sub.add_parser("list")
    ls.add_argument("--legacy", action="store_true")
    why = sub.add_parser("why")
    why.add_argument("target")
    why.add_argument("--scope", default="global")
    why.add_argument("--also-scope", action="append", default=[])
    why.add_argument("--plain", type=parse_json)
    why.add_argument("--source")
    why.add_argument("--value-only", action="store_true")
    why.add_argument("--decision", action="store_true")
    refresh_cmd = sub.add_parser("refresh")
    refresh_cmd.add_argument("--force", action="store_true")
    sub.add_parser("policy-json", help=argparse.SUPPRESS)
    add = sub.add_parser("add")
    add.add_argument("data")
    add.add_argument("--row")
    reorder = sub.add_parser("reorder")
    reorder.add_argument("row")
    reorder.add_argument("order", nargs="*")
    for name in ("change", "on", "off", "snooze", "wake", "remove"):
        command = sub.add_parser(name)
        command.add_argument("row")
        command.add_argument("--rule", required=name in ("on", "off"))
        if name in ("change", "snooze"):
            command.add_argument("data")
    release_cmd = sub.add_parser("release", help=argparse.SUPPRESS)
    release_cmd.add_argument("target")
    release_cmd.add_argument("--scope", default="global")
    sub.add_parser("migrate")
    sub.add_parser("rollback")
    return p


def print_output(args, value):
    if args.json:
        print(json.dumps(value, ensure_ascii=False, allow_nan=False))
    elif args.command == "why":
        shown = value["value"]
        if type(shown) is float and shown.is_integer():
            shown = int(shown)
        if args.decision:
            print("%s\t%s" % (shown, value["reason"] if value["rule"] else ""))
        elif args.value_only:
            if shown is not None:
                print(shown)
        else:
            print("%s: %s" % (value["value"], value["reason"]))
    elif args.command == "list":
        for row in value.get("rows", []):
            print("%s (%s)" % (row["target"], row.get("scope", "global")))
            for rule in row["rules"]:
                status = "ended " + fmt_instant(rule["ended_at"]) if "ended_at" in rule else (
                    "on" if rule.get("enabled", True) else "off")
                print("  %s %s" % (rule["id"], status))
    else:
        print(("Preview revision " if args.dry_run else "Saved revision ") + str(value["revision"]))


def main(argv=None):
    args = parser().parse_args(argv)
    path, at = root(), clock()
    try:
        registry = {entry["key"]: entry for entry in read_json(path / "registry.json", [])}
        if args.command == "refresh":
            if enabled():
                # Agents may trigger the collector, but cannot choose its clock for the real store.
                if any(os.environ.get(key) for key in AGENT) and path.resolve() == (Path.home() / ".claude/policy").resolve():
                    raise OwnerOnly("Only the owner or scheduler can refresh this store")
                refresh(path, facts_root(), at, args.force)
            return 0
        if args.command == "why":
            print_output(args, resolve(args.target, args.plain, scope=args.scope, source=args.source,
                                       path=path, at=at, other_scopes=args.also_scope))
            return 0
        if args.command == "policy-json":
            data = json.load(sys.stdin)
            snapshot, trusted = read_answers(path, at)
            for policy in data["policies"]:
                answer = select(snapshot, policy["key"], data["project"] or "global",
                                policy["value"], policy["source"], trusted)
                if typed(policy["key"], answer["value"], registry):
                    policy["value"] = answer["value"]
                    if answer["rule"]:
                        policy["when_reason"] = answer["reason"]
            print(json.dumps(data))
            return 0
        if args.command == "list":
            doc = document(path)
            if args.legacy:
                doc = dict(doc, rows=legacy_rows(path, registry))
            else:
                facts = load_facts(doc["rows"], facts_root())
                update_timers(doc, facts, at)
                old = read_json(path / "when.answers.json")
                doc["answers"] = compiled(doc, facts, at, old)["answers"]
            print_output(args, doc)
            return 0
        if not args.dry_run:
            owner_only(path)
        with (contextlib.nullcontext() if args.dry_run else locked(path)):
            doc = document(path)
            current = doc["revision"]
            if args.revision is not None and current != args.revision:
                raise Conflict("Rules changed. Reload before applying")
            if args.command == "release":
                if not release(doc, args.target, args.scope):
                    return 0
            elif args.command == "migrate":
                import_legacy(doc, path, registry)
                if not args.dry_run:
                    atomic(path / "when.json.bak", document(path))
            elif args.command == "rollback":
                backup = read_json(path / "when.json.bak")
                require(isinstance(backup, dict) and "legacy" in doc, "No migration backup")
                applied = {row["id"]: row for row in doc.pop("legacy_applied", [])}
                doc["rows"] = [row for row in doc["rows"] if row != applied.get(row["id"])]
                doc.pop("legacy")
            else:
                edit(doc, args, registry, path, at)
            doc["revision"] = current + 1
            facts = load_facts(doc["rows"], facts_root())
            update_timers(doc, facts, at)
            if not args.dry_run:
                commit(path, doc, None, facts, at, True)
        print_output(args, doc)
        return 0
    except (Invalid, OSError, ValueError, KeyError, TypeError, OverflowError) as error:
        message = str(error) if isinstance(error, Invalid) else "Could not read or update When"
        print("when: " + message, file=sys.stderr)
        return 4 if isinstance(error, OwnerOnly) else 3 if isinstance(error, Conflict) else 2


if __name__ == "__main__":
    sys.exit(main())
