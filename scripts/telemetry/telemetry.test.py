"""Checks that telemetry tells a keep-warm wake from the owner coming back.

Run: python3 ~/.claude/scripts/telemetry/telemetry.test.py
"""
import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "zrecover"))
from testlib import expect, finish  # noqa: E402

spec = importlib.util.spec_from_file_location("telemetry", os.path.join(HERE, "telemetry.py"))
telemetry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(telemetry)

# Copied from a real transcript of 2026-12-17.
WAITER_WAKE = ("<task-notification>\n<summary>Stop hook feedback</summary>\n</task-notification>\n<system-reminder>\n"
               "Stop hook blocking error from command \"Stop\": Keep-warm wake 1: the owner is away")
JOB_DONE = "<task-notification>\n<task-id>bums9h6ke</task-id>\n<summary>Background command finished</summary>"


def user(clock, text):
    return {"type": "user", "timestamp": "2026-12-17T%s:00.000Z" % clock, "message": {"role": "user", "content": text}}


def reply(clock, read=90000, created=1000):
    return {"type": "assistant", "timestamp": "2026-12-17T%s:00.000Z" % clock, "message": {"model": "m", "usage": {
        "input_tokens": 10, "output_tokens": 10, "cache_read_input_tokens": read, "cache_creation_input_tokens": created}}}


def scan(*records):
    folder = tempfile.mkdtemp(prefix="telemetry-")
    p = os.path.join(folder, "sess.jsonl")
    with open(p, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in records)
    day = telemetry.local_day("2026-12-17T06:00:00")[0]
    return telemetry.scan_session(p, {day})[day]


for name, wake in (("the idle waiter's wake", WAITER_WAKE), ("the older cron wake", "[keepwarm] idle check")):
    row = scan(user("06:00", "do the work"), reply("06:01"), user("06:56", wake), reply("06:57"),
               user("07:40", "I am back"), reply("07:41"))
    expect(name + " counts as a wake", row["keepwarm"]["wakes"] == 1)
    expect(name + " makes the warm return a saved one", [r["verdict"] for r in row["returns"]] == ["saved"])

row = scan(user("06:00", "do the work"), reply("06:01"), user("06:56", WAITER_WAKE), reply("06:57"))
expect("a wake nobody came back to is wasted", row["keepwarm"]["wasted_wakes"] == 1)
row = scan(user("06:00", "do the work"), reply("06:01"), user("06:10", JOB_DONE), reply("06:11"),
           user("06:20", "why did Keep-warm wake 3 fire?"), reply("06:21"))
expect("a finished job or the owner naming a wake is not a wake", row["keepwarm"]["wakes"] == 0)

# One reply on three transcript lines, the last with the full output count.
lines = [reply("06:01") for _ in range(3)]
for n, line in enumerate(lines):
    line["message"]["id"] = "msg_1"
    line["message"]["usage"]["output_tokens"] = 10 + n * 20
row = scan(user("06:00", "do the work"), *lines)
expect("a reply written as several lines is one turn", row["turns"] == 1)
expect("its usage is counted once, at its final size", row["tokens"] == {
    "input": 10, "output": 50, "cache_read": 90000, "cache_created": 1000})
finish()
