"""Works out where a pull request stands, in one word, from what GitHub returns about it.

It runs no command and reads no file: a caller fetches the pull request with `gh`
and hands the result in. That keeps one reading of Clanky's review comments and one
set of words (CLEAR, FINDINGS_OPEN and so on) for every tool that reports on a PR.

This file is kept byte for byte the same in two places, vg (`plugins/_prstand.py`) and
the gcc (`scripts/gcc-gh/prstand.py`). Change both together; a test compares them.
"""
import re

# The bot's review comment opens with its marker. A quote-reply (`> <!--`) does not, and neither does
# another comment of the bot's that only shows the marker further down, such as an answer with an example.
REVIEW_MARK = re.compile(r"\A[\s\ufeff]*<!-- pr-claude:review\b")
# Seven characters at least: a shorter one would match almost any head by its first letters.
# The bot writes each marker as a whole line, after its footer. They are read only there, and the last
# one wins, so an example a review shows in its own text can never stand in for the real one.
FOOTER_MARK = re.compile(r"^<!-- pr-claude:footer -->[ \t\r]*$", re.MULTILINE)
REVIEW_SHA = re.compile(r"^<!--\s*pr-claude:review:sha=([0-9a-f]{7,40})\s*-->[ \t]*$", re.MULTILINE)
FINDING = re.compile(r"^###\s+\S+\s+(\d+)\.\s+(.+)$", re.MULTILINE)
MD_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# Every spelling the review workflow itself reads as the opt-out: [nobot], [no-bot], [no_bot], [no bot].
NOBOT = re.compile(r"\[\s*no[-_ ]?bot\s*\]", re.IGNORECASE)
# What Clanky says about itself on the PR. The sticky comment is rewritten when a
# review dies with nothing to keep; when older findings are kept, only the status
# reply says so, naming the head it stood down on.
REVIEW_OUTCOME = re.compile(r"^<!--\s*pr-claude:review:outcome=([\w.]+)\s*-->[ \t]*$", re.MULTILINE)
# Outcomes where no model judged the diff: zero findings there means nobody looked, never a clean pass.
NOT_REVIEWED = {"review.nobody_looked", "review.unfinished", "review.not_run", "review.not_cleared"}
# Bodies that are no verdict whatever code they carry: Clanky's held-back notice, and the
# tool-free Gemini lane, which by design may raise findings but can never clear a PR.
NO_VERDICT_TEXT = {"I could not write a usable review": "held back as malformed",
                   "this lane cannot clear a pull request": "Gemini lane, cannot clear",
                   "Gemini wrote this, with no tools": "Gemini lane, cannot clear"}
# The model named in the review's footer. Only a claude model's clean pass clears a PR.
REVIEW_MODEL = re.compile(r"Clanky\]\([^)]*\)\s*·\s*`([^`\s]+)`")
OUT_OF_USAGE = "review.not_run.out_of_usage"
USAGE_RESET = re.compile(r"Claude's usage resets ([^,\n]+),")
STOOD_DOWN = re.compile(r"Review stood down on `([0-9a-f]{7,40})`: Claude usage exhausted")
AUTO_PAUSED = re.compile(r"^⏸️?\s*Automatic reviews are paused on this PR", re.MULTILINE)
# Clanky marks its comment while a review is being written, and when a re-review stopped part way.
# Both open a line of their own, as the review marker does, so a review that quotes one in prose sets nothing.
# The placeholder of a first review names no commit. A re-review names the head it is reading.
REVIEW_PENDING = re.compile(r"^<!--\s*pr-claude:review:pending\s*-->[ \t]*$", re.MULTILINE)
REVIEW_RUNNING = re.compile(r"^<!--\s*pr-claude:review:running=([0-9a-f]{7,40})\s*-->[ \t]*$", re.MULTILINE)
REVIEW_UNFINISHED = re.compile(r"^<!--\s*pr-claude:review:unfinished=([0-9a-f]{7,40})\s*-->[ \t]*$", re.MULTILINE)
# Text a review quotes, in backticks or double quotes, is about something and is not the review speaking.
QUOTED_TEXT = re.compile(r"`[^`\n]*`|\"[^\"\n]*\"|“[^”\n]*”")
CONCERN_MAX = 140

# The `gh pr view --json` fields a caller asks for, so both tools fetch the same thing.
FIELDS = "state,isDraft,title,headRefOid,mergeable,comments,mergeStateStatus,reviewDecision,baseRefName,statusCheckRollup"
FAILED = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR", "STALE"}
# A status that has not reported yet, in the words GitHub uses for the older status API.
WAITING = {"PENDING", "EXPECTED", "QUEUED"}
# The account that posts Clanky's reviews. A comment from anyone else is never a review, whatever it contains.
REVIEWERS = ("clanky-gh",)


def last(pattern, text):
    """The last match of a pattern in a text, or None."""
    hits = list(pattern.finditer(text))
    return hits[-1] if hits else None


def trailer(review):
    """What the bot wrote after its footer mark: its model line and its markers. The whole comment if there is no mark.

    The mark counts only as a line of its own, so a marker written on the same line never starts a line here.
    """
    mark = last(FOOTER_MARK, review)
    return review[mark.end():] if mark else review


def parse_review(review):
    """(reviewed sha, [(n, "file:line · concern")]) from one Clanky review comment."""
    m = last(REVIEW_SHA, trailer(review))
    findings = []
    heads = list(FINDING.finditer(review))
    for i, h in enumerate(heads):
        # The heading is only file:line · symbol; the concern is the first
        # paragraph under it, which is what the owner needs to read.
        end = heads[i + 1].start() if i + 1 < len(heads) else len(review)
        body = [l.strip() for l in review[h.end():end].splitlines()]
        concern = next((l for l in body if l and not l.startswith(("#", "<!--", "-", ">"))), "")
        if len(concern) > CONCERN_MAX:
            concern = concern[:CONCERN_MAX - 1].rstrip() + "…"
        where = MD_LINK.sub(r"\1", h.group(2)).strip()
        findings.append((int(h.group(1)), f"{where} · {concern}" if concern else where))
    return (m.group(1) if m else None), findings


def read_reviews(pr, reviewers=REVIEWERS):
    """Read Clanky's comments into the PR: its latest review, every earlier one, and what it says of itself.

    Takes the PR as `gh pr view --json ...comments` returns it, drops the comments, and returns it.
    Only a comment posted by one of `reviewers` counts, so nobody can clear a PR by pasting the marker.
    """
    pr["reviews"] = {}
    pr["review_sha"], pr["findings"] = None, []
    pr["outcome"], pr["usage_reset"], pr["stood_down"], pr["auto_paused"] = None, None, [], False
    pr["review_pending"], pr["review_running"], pr["review_unfinished"] = False, None, None
    pr["review_seen"] = False
    for c in pr.get("comments") or []:
        if not isinstance(c, dict):
            continue
        body = c.get("body") or ""
        # A comment whose author cannot be read is not the bot's, so it is never a review.
        if (c.get("author") or {}).get("login") not in reviewers:
            continue
        pr["stood_down"] += STOOD_DOWN.findall(body)
        pr["auto_paused"] = pr["auto_paused"] or bool(AUTO_PAUSED.search(body))
        if REVIEW_MARK.search(body):
            sha, findings = parse_review(body)
            pr["review_seen"] = True
            pr["review_pending"] = bool(REVIEW_PENDING.search(body))
            rerun, stopped = REVIEW_RUNNING.search(body), REVIEW_UNFINISHED.search(body)
            pr["review_running"] = rerun.group(1) if rerun else None
            pr["review_unfinished"] = stopped.group(1) if stopped else None
            pr["review_sha"], pr["findings"] = sha, findings
            if sha:
                pr["reviews"][sha] = findings
            outcome, reset = last(REVIEW_OUTCOME, trailer(body)), USAGE_RESET.search(body)
            pr["outcome"] = outcome.group(1) if outcome else None
            review_part = QUOTED_TEXT.sub("", body.split("## Clanky's Review", 1)[-1])
            pr["no_verdict"] = next((why for text, why in NO_VERDICT_TEXT.items() if text in review_part), None)
            pr["usage_reset"] = reset.group(1).strip() if reset else None
            model = last(REVIEW_MODEL, trailer(body))
            pr["model"] = model.group(1) if model else None
    pr.pop("comments", None)
    return pr


def not_reviewed(pr):
    """Why the latest review is no verdict on the PR, or None when it is a real one."""
    code = pr.get("outcome") or ""
    if any(code == c or code.startswith(c + ".") for c in NOT_REVIEWED):
        return code
    return pr.get("no_verdict")


def review_current(pr):
    sha = pr.get("review_sha")
    return bool(sha) and (pr.get("headRefOid") or "").startswith(sha)


def review_word(pr, bot_reviews_repo, answers=None, rounds=0, max_rounds=0):
    """(word, why) for the review half of a PR's standing.

    `bot_reviews_repo` says Clanky is expected on this repo. `answers` maps a finding's
    number to (disposition, reason, finding text) for the review of this head; a tool with
    no record of answers passes None, and every finding then counts as open.
    """
    oid = pr.get("headRefOid") or ""
    head = oid[:7]

    def on_head(sha):
        return bool(sha) and oid.startswith(sha)

    # A review comment whose markers cannot be read is still Clanky's, so it never falls through as "no review".
    clanky = bool(pr.get("reviews")) or pr.get("outcome") is not None or bool(pr.get("review_seen"))
    running = "REVIEW_RUNNING", "Clanky is reviewing this PR now"
    # A run on this head outranks what the comment said before it: an earlier pass, a hold or a stop.
    if on_head(pr.get("review_running")):
        return running
    stopped = on_head(pr.get("review_unfinished"))
    # The out-of-usage comment names no commit, so a hold is read before anything that needs one. A reply that
    # the bot stood down on this head counts until a finished review of the same head has replaced it.
    stood_down = any(on_head(s) for s in pr.get("stood_down") or []) and (stopped or not review_current(pr))
    # A placeholder keeps the outcome of the run before it, so a held review that has started again still
    # carries the out-of-usage outcome. The placeholder is the newer fact: a run is reading the PR now.
    held = (pr.get("outcome") or "").startswith(OUT_OF_USAGE) or stood_down
    if held and not pr.get("review_pending"):
        when = f"; usage resets {pr['usage_reset']}" if pr.get("usage_reset") else ""
        return "REVIEW_HELD", f"Clanky ran out of Claude usage before it finished reviewing {head}{when}"
    if not clanky and pr.get("review_pending"):
        return running
    if not clanky and pr.get("auto_paused") and not NOBOT.search(pr.get("title") or ""):
        return "REVIEW_PAUSED", "automatic reviews are paused on this PR, and it has no review"
    if not clanky and bot_reviews_repo and not NOBOT.search(pr.get("title") or ""):
        return "NO_REVIEW", "Clanky has not reviewed this PR"
    if not clanky:
        decision = pr.get("reviewDecision") or ""
        if decision == "CHANGES_REQUESTED":
            return "FINDINGS_OPEN", "a reviewer asked for changes"
        if decision == "REVIEW_REQUIRED":
            return "NO_REVIEW", "a required review has not been given"
        return "CLEAR", "approved" if decision == "APPROVED" else "no review is required here"
    if not pr.get("review_sha"):
        # An earlier run was cancelled before it named a commit, and the next one may be reading this head now.
        if pr.get("review_pending"):
            return running
        return "NO_VERDICT", "Clanky's comment names no reviewed commit"
    # A re-review of this head that stopped part way leaves the older verdict standing in the comment; it no longer holds.
    if stopped:
        return "NO_VERDICT", f"the review of {head} stopped before it finished; start another"
    if not review_current(pr):
        # A review running on an older head will not cover this one, so it is not worth waiting for.
        # After these, no review starts by itself for the new head, so "wait" would be wrong advice.
        if pr.get("auto_paused"):
            return "REVIEW_PAUSED", f"automatic reviews are paused on this PR, and the last review is of {pr['review_sha'][:7]}"
        if NOBOT.search(pr.get("title") or ""):
            return "REVIEW_PAUSED", f"the title opts out of automatic reviews, and the last review is of {pr['review_sha'][:7]}"
        return "STALE_HEAD", f"the review is of {pr['review_sha'][:7]}, the head is {head}"
    nobody = not_reviewed(pr)
    findings = pr.get("findings") or []
    # A lane that cannot clear a PR can still raise real findings; those are shown, not hidden behind "no verdict".
    if nobody and not findings:
        return "NO_VERDICT", f"no model judged this head ({nobody})"
    if not findings and (pr.get("outcome") or "").startswith("review.findings"):
        # Findings written as prose, or under headings with no number, cannot be counted here.
        return "FINDINGS_OPEN", "the review has findings this tool could not count; read Clanky's comment"
    if not findings:
        model = pr.get("model") or ""
        if pr.get("outcome") == "review.quiet_pass" and model.startswith("claude-"):
            return "CLEAR", f"clean pass by {model} on {head}"
        return "NO_VERDICT", f"no findings, but not a clean pass by a claude model (outcome {pr.get('outcome') or 'missing'}, model {model or 'missing'})"
    answers = answers or {}
    open_ = [n for n, text in findings
             if n not in answers or answers[n][2] not in (None, text) or answers[n][0] == "will-fix"]
    if not open_ and nobody:
        return "NO_VERDICT", f"the findings are answered, but the review cannot clear a PR ({nobody})"
    if not open_:
        return "FINDINGS_ANSWERED", f"{len(findings)} finding(s) on {head}, each with a recorded answer"
    if max_rounds and rounds > max_rounds:
        return "PAST_CAP", f"{len(open_)} finding(s) open after {max_rounds} review rounds; put them to the owner"
    return "FINDINGS_OPEN", f"{len(open_)} of {len(findings)} finding(s) on {head} have no answer"


def checks_word(pr):
    # Every row counts. A cancelled run may have been replaced by a later one, but nothing GitHub returns
    # here proves it, and a wrong red is cheaper than a wrong clear. `gh pr checks` shows the latest of each.
    rollup = [c for c in pr.get("statusCheckRollup") or [] if isinstance(c, dict)]
    red = [c.get("name") or c.get("context") or "?" for c in rollup
           if (c.get("conclusion") or c.get("state") or "").upper() in FAILED]
    if red:
        return "CHECKS_RED", "failed: " + ", ".join(sorted(set(red))[:4])
    running = [c for c in rollup
               if (c.get("status") or "").upper() not in ("", "COMPLETED") or (c.get("state") or "").upper() in WAITING]
    if running:
        return "CHECKS_RUNNING", f"{len(running)} check(s) still running"
    return "CLEAR", f"{len(rollup)} check(s), none failed" if rollup else "no checks on this PR"


def merge_word(pr):
    state = pr.get("mergeStateStatus")
    # A merge is pinned to the head that was judged. With no head to pin, nothing here may read as clear.
    if not pr.get("headRefOid"):
        return "MERGE_UNKNOWN", "GitHub gave no head commit for this PR; ask again in a moment"
    if pr.get("mergeable") == "CONFLICTING" or state == "DIRTY":
        return "CONFLICT", f"conflicts with {pr.get('baseRefName') or 'its base'}"
    if state == "BEHIND":
        return "BEHIND_BASE", f"behind {pr.get('baseRefName') or 'its base'}"
    # GitHub works mergeability out after a push; until it has, nothing here may read as clear.
    if pr.get("mergeable") != "MERGEABLE" or state in (None, "", "UNKNOWN"):
        return "MERGE_UNKNOWN", "GitHub has not worked out yet whether this merges; ask again in a moment"
    if state == "BLOCKED":
        return "BLOCKED", "a branch rule, a required check or a required review stops the merge"
    if state == "UNSTABLE":
        return "CHECKS_RED", "GitHub reports a check that failed or has not passed"
    if state not in ("CLEAN", "HAS_HOOKS"):
        return "MERGE_UNKNOWN", f"GitHub reports a merge state this tool does not know ({state})"
    return "CLEAR", "mergeable"


def stand(pr, review, rules=None):
    """The PR's one word and the readings behind it: {"word", "parts": {name: {"word", "why"}}}.

    `review` is the (word, why) from `review_word`. `rules` is an optional further (word, why)
    from a tool that reads branch rules; it ranks last.
    """
    parts = {"review": review, "checks": checks_word(pr)}
    if pr.get("state") == "OPEN":
        parts["merge"] = merge_word(pr)
    if rules:
        parts["rules"] = rules
    if pr.get("state") != "OPEN":
        word = "NOT_OPEN"
        parts["state"] = (word, f"the PR is {str(pr.get('state')).lower()}")
    elif pr.get("isDraft"):
        word = "DRAFT"
        parts["state"] = (word, "the PR is a draft")
    else:
        # The first reading that is not clear names the PR; review first, since it is the slow one.
        # A blocked or unstable merge is usually the red check or missing review already named, so it ranks last.
        blocked = parts["merge"][0] in ("BLOCKED", "CHECKS_RED")
        order = [parts["review"]] + ([] if blocked else [parts["merge"]]) + [parts["checks"]] \
            + ([rules] if rules else []) + ([parts["merge"]] if blocked else [])
        word = next((w for w, _ in order if w != "CLEAR"), "CLEAR")
    return {"word": word, "parts": {k: {"word": w, "why": why} for k, (w, why) in parts.items()}}
