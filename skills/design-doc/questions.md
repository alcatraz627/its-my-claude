# Ideation question bank

The agent answers every question in `ideation.md` before drafting tabs, one row each:
the answer, its source (file:line, doc, run, or the owner's words), a confidence, and a
state: **answered**, **assumed** (goes to "What must be confirmed" with a check and a
fallback) or **owner** (only the owner can answer; batched onto one decision surface).
Skip a question only by writing why it does not apply.

## Goal and scope

| # | Question |
|---|---|
| G1 | What outcome does this design produce, in one sentence a non-engineer understands? |
| G2 | Why now: what breaks, costs or blocks today if nothing changes? |
| G3 | What is in scope, and what is deliberately out (non-goals), each with how it would be added later? |
| G4 | What would make this design a failure even if it ships? |
| G5 | Which earlier decisions or owner rulings bind it? |

## Readers and use

| # | Question |
|---|---|
| R1 | Who reads the doc, and what does each reader decide or do after reading? |
| R2 | Who uses the system, in what roles, and how often? |
| R3 | What does each role need from it, and what do they do today instead? |
| R4 | What scale: users, requests, data volume, regions, now and in a year? |
| R5 | Which teams or systems integrate with it, and in what languages or stacks? |

## Today

| # | Question |
|---|---|
| T1 | What exists now, with file:line or doc evidence for each claim? |
| T2 | What already works and must keep working (the parity list)? |
| T3 | What are the known defects, workarounds and duplicated pieces? |

## Constraints and assumptions

| # | Question |
|---|---|
| C1 | What are the hard limits: budget, compliance, data residency, team size, deadlines, platforms already chosen? |
| C2 | What must be assumed for any solution to work, and how will each assumption be checked? |
| C3 | For each assumption, what is the fallback if it fails? |
| C4 | What can only the owner decide (priority, taste, authorisation)? |

## Options and trade-offs

| # | Question |
|---|---|
| O1 | What are at least two real alternatives, including doing less or nothing? |
| O2 | For each: what it gives, what it costs, what it gives up, what it rules out later? |
| O3 | Which criteria decide between them, in the owner's priorities? |
| O4 | Which option is chosen, and what would change the choice? |

## Optionality

| # | Question |
|---|---|
| P1 | Which future needs are plausible (new clients, regions, platforms, products, scale)? |
| P2 | Where does the design keep room for them: versioned interfaces, ownership fields, swappable parts, extension points? |
| P3 | Which future need would force a redesign, and is that acceptable? |
| P4 | What is reserved now but deliberately not built? |

## Failure, security and operations

| # | Question |
|---|---|
| F1 | What fails, how is it noticed, and what does each user see? |
| F2 | What does an attacker gain from each part (read access, write access, a stolen credential)? |
| F3 | How is it backed up, restored, monitored and moved to another platform? |
| F4 | What does it cost to run, and what human work does it need, at what cadence? |
| F5 | What performance does each user need, as recommended values to be measured? |

## Delivery

| # | Question |
|---|---|
| D1 | In what waves is it built, and where can work pause for weeks safely? |
| D2 | What are each wave's entry conditions, exit checks and rollback? |
| D3 | Who or what moves first, and why that order? |
| D4 | What do users see at each step? |
