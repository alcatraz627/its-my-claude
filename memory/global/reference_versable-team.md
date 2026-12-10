---
name: versable-team
description: Who is on the Versable team, their role and technical level, and what that means for onboarding; read before writing setup docs or answering a teammate's how-to
metadata:
  type: reference
---

The owner's org record. Roles, not assignments: never tie work to a named person (workspace `CLAUDE.md`).

| Person | Role | Technical level | Since | Access set up |
| --- | --- | --- | --- | --- |
| Divyam (`divyam@versable.ai`, GitHub `divyam`) | Product Manager | Somewhat technical; not an experienced engineer in the org | Onboarded 2026-11-30 | winhere-pim staging local dev (`scripts/grant-staging-access.sh`) |
| Aakarsh (the owner) | Lead Engineer | Engineer | | |
| Von, Prajwal, Sai | Engineers on the owner's team | Engineers | | |
| AT (Anh-Tuan Bui) | Product Manager | Writes product docs | July 2026 | |
| Tina (Christina Seong) | CEO | | | |

Customers (owner, 2026-12-09): Winhere (winhere-pim is built custom for them), JEGS (the JEGS PIM; heavy users of enhancement and scrape in app v5), AEP (the AEP PIM, plus data refinement with files in #versable-engineering).

Never have Clanky or any agent volunteer a person's tenure, departure or standing (owner, 2026-12-09: "that would be straight up rude").

**Why:** Divyam's first local setup of winhere-pim (2026-11-30) took a call and several rounds. The owner calls it "a good benchmark": a setup doc or a bot answer is done when someone at his level can follow it alone.

**How to apply:**
- Write onboarding for this reader: who does what (owner vs newcomer) up front, one check after each step, the exact error text in a troubleshooting table, and a self-check command (`npm run doctor` in winhere-pim) that prints the fix.
- What tripped him, so other repos can avoid it: running the owner's IAM grant commands himself; Google billing to the wrong quota project; a hand-shortened `INSTANCE_CONNECTION_NAME`; a how-to answered with a menu of routes. Detail: winhere-pim `docs/018`, PR #82.
- Related: [[test-logins]], [[feedback_no_routing_through_people]].
