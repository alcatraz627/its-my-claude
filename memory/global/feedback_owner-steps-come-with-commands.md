---
name: owner-steps-come-with-commands
description: every step only the owner can do comes with plain instructions plus the exact commands to run, checked first; not a description of the step (owner 2026-12-08)
metadata:
  type: feedback
---

Owner, 2026-12-08, asked for the three HEALTH_KEY production steps: "Give me the instructions + commands to give, remember to do this every time".

**Why:** a step named without its commands ("create the secret, mount it, add it to GitHub") makes the owner work out how, which is the part they delegated. They can run commands; they shouldn't have to compose them.

**How to apply:** whenever something waits on the owner (a production write, a console click, a login, a secret), give: one line on what it does and why, the exact commands in a fenced block in the order to run them (absolute names, no `<placeholders>`, one per line), what they should see when it worked, and the check you will run after. Exercise each command first where you can (a `-n` or dry run, a read of the same resource, `--help`) and mark any you could not run `UNCONFIRMED: not run`. For console-only steps, give the direct link and the clicks. Related: [[decide-reversible-steps-yourself]].
