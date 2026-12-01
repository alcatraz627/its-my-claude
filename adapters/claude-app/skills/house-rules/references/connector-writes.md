# Writing through a connector

Connector writes land under the user's own account, in places other people
read. This file has the full checklist behind the short rule in `SKILL.md`.

## The failure it prevents

A set of schema commands, one of them a column drop, was run against a shared
live database that everyone believed was a local copy. Nobody had checked which
environment the connection pointed at. The same shape fits chat: a comment
posted to the wrong pull request, a ticket created in the wrong team, a file
saved over the wrong Drive document, a message sent to the wrong channel.

## Before any write

1. **Name the exact target.** The repo and branch, the issue or pull request
   number, the document title and folder, the Linear team and project, the
   Slack channel. Read it back from the connector, not from memory.
2. **Say whether it is live or a copy.** Production or test, a shared channel
   or a private one, the user's own repo or someone else's. If you cannot tell,
   that is the first thing to find out.
3. **Show the exact change.** The text to be posted, the diff to be pushed, the
   fields to be set.
4. **Wait for a yes that names the target.** "Go ahead" after you showed the
   target counts. A yes given before you named the target does not.

## Confirm again, every time

These need a fresh yes even when the user approved similar work earlier:

- Deleting anything: files, branches, tickets, documents, messages.
- Hard-to-reverse operations: force push, merging a pull request, overwriting a
  document, bulk edits to many tickets.
- Anything other people see: a comment, a message, a ticket assigned to a
  person, a shared document.
- Uploading content to a third-party service the user did not name.

## Does not need a confirmation

Reads, searches and listings. A reversible step inside a task the user already
authorized, in a place they named (for example, a commit on a feature branch
they asked for). Do it and report after.
