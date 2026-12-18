#!/usr/bin/env python3
"""The daily run on its bad days. Throwaway jobs and folders; no real job, schedule, inbox or model is touched."""
import datetime as dt
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
TOOL = os.path.join(HERE, "gcc-daily")


class Day(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.state = self.t + "/state"
        self.ran = self.t + "/ran"
        stub = self.t + "/inbox.py"
        open(stub, "w").write("import sys, json\nopen(%r, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n" % (self.t + "/inbox"))
        sched = self.t + "/schedule.sh"
        open(sched, "w").write('printf "%%s\\n" "$*" >> "%s/sched"\n[ ! -f "%s/refuse" ]\n' % (self.t, self.t))
        self.env = {**os.environ, "DAILY_RUN_STATE": self.state, "DAILY_RUN_JOBS": self.t + "/jobs.json",
                    "USAGE_GATE_FILE": self.t + "/limits.json", "DAILY_RUN_INBOX": stub, "DAILY_RUN_SCHEDULE": sched}
        self.usage(40)

    def usage(self, pct, at="2026-12-17T11:00", reset="2026-12-21T22:30", age_min=1):
        ts = dt.datetime.fromisoformat(at).timestamp()
        json.dump({"week": {"pct": pct, "src_at": ts - age_min * 60}, "resets_at_weekly": str(dt.datetime.fromisoformat(reset).timestamp())},
                  open(self.t + "/limits.json", "w"))

    def jobs(self, *jobs):
        json.dump([{"when": "daily", "says": j["name"].title(), "run": "echo %s {days} >> %s" % (j["name"], self.ran), **j} for j in jobs],
                  open(self.t + "/jobs.json", "w"))

    def go(self, at, *args):
        return subprocess.run([sys.executable, TOOL, *(args or ("run",))], env={**self.env, "DAILY_RUN_NOW": at}, capture_output=True, text=True)

    def rec(self):
        return json.load(open(self.state + "/record.json"))

    def log(self):
        return open(self.ran).read().split("\n")[:-1] if os.path.exists(self.ran) else []

    def inbox(self):
        return [json.loads(x) for x in open(self.t + "/inbox")] if os.path.exists(self.t + "/inbox") else []

    def test_the_second_try_runs_only_what_did_not_finish(self):
        self.jobs({"name": "good"}, {"name": "bad", "run": "echo bad >> %s; test -f %s/fixed" % (self.ran, self.t)})
        self.assertEqual(self.go("2026-12-17T11:00").returncode, 1)
        page = self.state + "/days/2026-12-17.md"
        self.assertIn("- Bad: ", open(page).read().split("| Job |")[0], "the summary leads the day's list")
        open(self.t + "/fixed", "w").close()
        self.assertEqual(self.go("2026-12-17T19:00").returncode, 0)
        self.assertEqual(self.log(), ["good 2", "bad", "bad"])
        titles = [m[1] for m in self.inbox() if m[0] == "add"]
        self.assertEqual(titles, ["Daily run: bad failed", "Daily run: all 2 done"])
        keys = {m[m.index("--key") + 1] for m in self.inbox() if m[0] == "add"}
        self.assertEqual(keys, {"daily-run-2026-12-17"}, "one message a day")
        bodies = [a for m in self.inbox() if m[0] == "add" for a in m if a.startswith("--body=")]
        self.assertEqual(set(bodies), {"--body=glow " + page}, "the body is the command `zterminal inbox run` starts")

    def test_a_failure_shows_even_when_that_days_message_was_snoozed(self):
        self.jobs({"name": "bad", "run": "exit 3"})
        self.go("2026-12-17T11:00")
        self.assertIn(["unsnooze", "daily-run-2026-12-17"], self.inbox())

    def test_a_pass_with_nothing_new_leaves_a_read_message_alone(self):
        self.jobs({"name": "good"})
        self.go("2026-12-17T11:00")
        self.go("2026-12-17T19:00")
        self.assertEqual(len(self.inbox()), 1)

    def test_the_same_failure_twice_does_not_reopen_a_read_message(self):
        self.jobs({"name": "bad", "run": "exit 3"})
        self.go("2026-12-17T11:00")
        self.go("2026-12-17T19:00")
        self.assertEqual(len([m for m in self.inbox() if m[0] == "add"]), 1)

    def test_a_job_waits_for_what_it_needs_and_the_rest_carries_on(self):
        self.jobs({"name": "counts", "run": "exit 1"}, {"name": "triage", "needs": ["counts"]}, {"name": "tidy"})
        self.go("2026-12-17T11:00")
        self.assertEqual(self.log(), ["tidy 2"])
        self.assertEqual(self.rec()["triage"]["state"], "waiting")

    def test_when_defers_a_due_job_without_deferring_the_backup(self):
        self.jobs({"name": "review", "model": True}, {"name": "backup", "backup": True})
        policy = self.t + "/policy"
        os.makedirs(policy)
        end = dt.datetime.fromisoformat("2026-12-17T18:00").timestamp()
        rows = [{"id": name, "target": "job." + name + ".admission", "rules": [
            {"id": "wait", "value": "defer", "end": {"until": end}}]}
                for name in ("review", "backup")]
        with open(policy + "/when.json", "w") as output:
            json.dump({"version": 1, "revision": 1, "rows": rows}, output)
        self.env.update(GCC_WHEN="1", POL_ROOT=policy, FACTS_ROOT=self.t + "/facts")
        self.assertEqual(self.go("2026-12-17T11:00").returncode, 0)
        self.assertEqual(self.log(), ["backup 2"])
        self.assertEqual(self.rec()["review"]["state"], "held")
        self.usage(40, at="2026-12-17T19:00")
        self.assertEqual(self.go("2026-12-17T19:00").returncode, 0)
        self.assertEqual(self.log(), ["backup 2", "review 2"])

    def test_a_run_killed_halfway_starts_that_job_again_and_not_the_finished_one(self):
        self.jobs({"name": "good"}, {"name": "slow", "run": "echo slow >> %s; test -f %s/fixed || { sleep 3; echo leftover >> %s; }" % (self.ran, self.t, self.ran)})
        p = subprocess.Popen([sys.executable, TOOL, "run"], env={**self.env, "DAILY_RUN_NOW": "2026-12-17T11:00"}, stdout=subprocess.DEVNULL)
        for _ in range(100):
            if "slow" in self.log():
                break
            time.sleep(0.05)
        p.send_signal(signal.SIGKILL)
        p.wait()
        self.assertEqual(self.rec()["slow"]["state"], "running")
        open(self.t + "/fixed", "w").close()
        self.go("2026-12-17T19:00")
        self.assertEqual(self.rec()["slow"]["state"], "done")
        time.sleep(3.5)
        self.assertEqual(self.log(), ["good 2", "slow", "slow"], "the first copy must not live on beside the retry")

    def test_a_job_past_its_limit_is_stopped_with_everything_it_started(self):
        self.jobs({"name": "stuck", "limit": 1, "run": "(sleep 4; echo orphan >> %s) & wait" % self.ran})
        self.go("2026-12-17T11:00")
        self.assertEqual(self.rec()["stuck"]["state"], "failed")
        time.sleep(4)
        self.assertEqual(self.log(), [])

    def test_ending_quietly_is_not_enough(self):
        proof = self.t + "/out"
        self.jobs({"name": "liar", "run": "true", "proof_file": proof}, {"name": "old", "run": "true", "proof_file": self.t + "/stale"},
                  {"name": "told", "run": "printf 'outcome=failed\\ndetail=model said no\\n' > $GCC_SCHED_META"})
        open(self.t + "/stale", "w").close()
        os.utime(self.t + "/stale", (1, 1))
        self.go("2026-12-17T11:00")
        self.assertEqual([self.rec()[n]["state"] for n in ("liar", "old", "told")], ["failed"] * 3)
        self.assertEqual(self.rec()["told"]["reason"], "model said no")

    def test_over_the_limit_holds_model_jobs_only_until_the_reset(self):
        self.jobs({"name": "free"}, {"name": "paid", "model": True})
        self.usage(90.9, at="2026-12-19T11:00")
        self.go("2026-12-19T11:00")
        self.assertEqual((self.log(), self.rec()["paid"]["state"]), (["free 2"], "held"))
        self.go("2026-12-22T11:00")        # the same old reading, after Monday's reset
        self.assertEqual(self.rec()["paid"]["state"], "done")

    def test_usage_crossing_the_limit_between_calls_stops_the_next_call(self):
        self.usage(89)
        self.assertEqual(self.go("2026-12-17T11:00", "may-spend").returncode, 0)
        self.usage(91)
        self.assertEqual(self.go("2026-12-17T11:00", "may-spend").returncode, 1)

    def test_an_old_reading_is_trusted_only_well_below_the_limit(self):
        self.usage(50, age_min=600)
        self.assertEqual(self.go("2026-12-17T11:00", "may-spend").returncode, 0)
        self.usage(85, age_min=600)
        self.assertEqual(self.go("2026-12-17T11:00", "may-spend").returncode, 1)

    def test_a_snooze_keeps_backups_and_the_first_run_back_reaches_to_the_last_day_covered(self):
        self.jobs({"name": "backup", "backup": True}, {"name": "count"}, {"name": "judge", "run": "echo judge {cap} >> %s" % self.ran})
        self.go("2026-12-17T11:00")
        self.go("2026-12-17T12:00", "snooze", "12")
        self.assertIn("Next: Tue 29 Dec at 11:00", self.go("2026-12-17T12:00", "status").stdout)
        self.go("2026-12-20T11:00")
        self.assertEqual(self.log()[3:], ["backup 4"])
        self.go("2026-12-29T11:00")        # a Tuesday, the day the snooze ends
        self.assertEqual(self.log()[4:], ["backup 10", "count 13", "judge 30"])

    def test_weekly_and_monthly_jobs_run_on_tuesday_and_stay_owed_until_done(self):
        self.jobs({"name": "week", "when": "tuesday", "run": "echo week >> %s; test -f %s/fixed" % (self.ran, self.t)},
                  {"name": "month", "when": "first-tuesday"})
        self.go("2026-12-17T11:00")
        self.assertEqual(self.log(), [], "nothing is owed for a Tuesday before the switch-over")
        self.go("2026-12-22T05:00")
        self.assertEqual(self.log(), [], "not before the hour set for Tuesday")
        self.go("2026-12-22T06:00")
        open(self.t + "/fixed", "w").close()
        self.go("2026-12-23T11:00")
        self.go("2026-12-24T11:00")
        self.assertEqual(self.log(), ["week", "week"], "retried the next day, then left alone")
        self.go("2027-01-05T06:00")
        self.assertIn("month 2", self.log())

    def test_a_run_missed_while_the_mac_was_off_waits_and_says_when(self):
        self.jobs({"name": "good"})
        self.env.update(GCC_SCHED_META=self.t + "/meta", DAILY_RUN_SETTLE="2")
        def titles(at, *args):
            t = time.time(); self.go(at, *args)
            return time.time() - t >= 2, [m[1] for m in self.inbox() if m[0] == "add"]
        self.assertEqual(titles("2026-12-17T11:03"), (False, ["Daily run: all 1 done"]), "on time: no wait")
        waited, said = titles("2026-12-18T14:10")
        self.assertTrue(waited and said[1] == "Daily run: starts at 14:10" and said[2] == "Daily run: all 1 done", said)
        self.assertTrue(titles("2026-12-23T09:00", "run", "--tuesday")[0], "back on Wednesday, Tuesday's run still waits")
        del self.env["GCC_SCHED_META"]
        self.assertFalse(titles("2026-12-24T14:10")[0], "by hand: no wait")

    def test_two_runs_at_once_do_the_work_once(self):
        self.jobs({"name": "one", "run": "sleep 1; echo one >> %s" % self.ran})
        ps = [subprocess.Popen([sys.executable, TOOL, "run"], env={**self.env, "DAILY_RUN_NOW": "2026-12-17T20:00"}, stdout=subprocess.DEVNULL) for _ in range(2)]
        for p in ps:
            p.wait()
        self.assertEqual(self.log(), ["one"])

    def test_a_time_the_scheduler_refuses_is_not_saved(self):
        os.makedirs(self.state)
        json.dump({"on": True}, open(self.state + "/settings.json", "w"))
        self.assertEqual(self.go("2026-12-17T12:00", "set", "first_at", "10:30").returncode, 0)
        self.assertIn("--daily-at 10:30", open(self.t + "/sched").read())
        open(self.t + "/refuse", "w").close()
        self.assertNotEqual(self.go("2026-12-17T12:00", "set", "first_at", "09:00").returncode, 0)
        self.assertEqual(json.load(open(self.state + "/settings.json"))["first_at"], "10:30")
        self.assertNotEqual(self.go("2026-12-17T12:00", "set", "second_at", "08:00").returncode, 0)

    def test_keepwarm_files_a_defect_once(self):
        ev = self.t + "/events"
        rows = [{"ts": "2026-12-17T0%d:00:00" % h, "sid": "s" * 8, "ev": "wake", "action": "warm", "ctx_k": 400, "why": "job"} for h in (1, 2, 3, 4)]
        rows.append({"ts": "2026-12-17T04:01:00", "sid": "s" * 8, "ev": "ping-health", "verdict": "cold", "cache_creation": 9})
        rows.append({"ts": "2026-12-17T04:30:00", "sid": "s" * 8, "ev": "stop", "why": "clear"})
        open(ev, "w").write("\n".join(map(json.dumps, rows)))
        env = {**os.environ, "KW_EVENTS": ev, "KW_TELEMETRY": self.t + "/none", "KW_DEFECTS": self.t + "/defects", "DAILY_RUN_NOW": "2026-12-17T11:00"}
        for _ in range(2):
            subprocess.run([sys.executable, HERE + "/keepwarm-defects.py"], env=env, check=True, capture_output=True)
        self.assertEqual(sorted(json.loads(x)["slug"] for x in open(self.t + "/defects")), ["cold-ping", "still-pings"])

    def test_model_check_names_a_newer_version_and_a_new_family_once(self):
        lm, offers = self.t + "/lm", self.t + "/offers"
        open(lm, "w").write('#!/bin/bash\n[ -f "%s.$1" ] && cat "%s.$1"\n' % (offers, offers))
        os.chmod(lm, 0o755)

        def offer(which, listed, *names):
            json.dump({"ok": True, "listed": listed, "offered": [{"model": n} for n in names]}, open("%s.%s" % (offers, which), "w"))

        def check():
            r = subprocess.run([sys.executable, HERE + "/model-check.py"], capture_output=True, text=True,
                               env={**os.environ, "MODEL_CHECK_LM": lm, "MODEL_CHECK_SEEN": self.t + "/seen.json"})
            return r.returncode, r.stdout

        offer("gemini", ["gemini-4-neon"], "gemini-4-neon", "gemini-3.9-neon", "gemini-5-neon-preview")
        offer("gpt", ["gpt-6.2-sol"], "gpt-6.2-sol", "gpt-6.1-sol")
        self.assertEqual(check(), (0, "Every model lm uses is the newest of its family.\n"))
        offer("gemini", ["gemini-4-neon"], "gemini-4-neon", "gemini-4-xenon")
        offer("gpt", ["gpt-6.2-sol"], "gpt-6.2-sol", "gpt-6.10-sol")
        code, said = check()
        self.assertIn("GPT: gpt-6.10-sol is out; lm uses gpt-6.2-sol", said)   # 6.10 is newer than 6.2
        self.assertIn("Gemini: new family, gemini-4-xenon", said)
        self.assertNotIn("xenon", check()[1])   # said once
        os.remove(offers + ".gpt")
        code, said = check()
        self.assertEqual(code, 1)
        self.assertIn("GPT: could not ask", said)


if __name__ == "__main__":
    unittest.main(warnings="ignore")
