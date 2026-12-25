---
reader: developer
---

# `zreclaim home` and `zreclaim clear`: the JSON

Read this before building a screen over these commands. The command owns every fact and every
deletion: a caller shows what is here and runs the `command` strings, and has no rule of its own.

`schema` is 1. It goes up when a field is removed or changes meaning. The test in
`zreclaim.test.sh` reads the block below and fails when the output and this list differ, and an
app's test should read the same block.

```json
{
  "schema": 1,
  "start": ["schema", "type", "home", "by", "scanned_at", "free_bytes", "disk_bytes", "groups"],
  "start_group": ["id", "name"],
  "result": ["schema", "type", "scanned_at", "home", "by", "free_bytes", "disk_bytes", "groups", "kinds", "unseen", "errors"],
  "group": ["id", "name", "bytes"],
  "kind": ["id", "name", "owner", "group", "bytes", "bytes_clearable", "lost", "clear", "open", "note", "in_use",
           "items", "items_total", "measured_at"],
  "clear": ["command", "tool", "pick", "bulk", "to", "frees"],
  "item": ["id", "name", "path", "bytes", "last_used", "changed", "in_use", "command"],
  "cleared": ["schema", "type", "ok", "kind", "dry_run", "command", "to", "planned", "refused", "done", "failed",
              "freed_bytes", "trashed_bytes", "free_before", "free_bytes"],
  "refusal": ["schema", "ok", "code", "error"]
}
```

## Verbs

| Command | Does | Exit |
|---|---|---|
| `zreclaim home --json` | kept result when under 24 hours old, else a scan | 0 |
| `zreclaim home --json --fresh` | scan now | 0 |
| `zreclaim home --json --kept` | kept result of any age, never a scan | 1 when there is none |
| `zreclaim clear KIND [ITEM...] [--all] [--dry-run] -y --json` | clear | 0 all done, 1 refused or failed, 2 typed wrong |

Items after `--` are never read as options, for a name that starts with a dash. SIGTERM stops a `home` scan and
every process it started (exit 143). A clear is never stopped half way by a caller.

## Lines

`home --json` prints one JSON object a line.

| Line | When |
|---|---|
| `{"schema", "type": "start", ...}` | first line of a scan: the disk and the group names, before anything is measured |
| `{"schema", "type": "kind", "kind"}` | during a scan, once for each kind as it is measured |
| the `result` object | always last. A kept result is this line alone |
| `{"schema", "ok": false, "code", "error"}` | a refusal under `--json`, as the last line of stdout |

## Fields

| Field | Meaning |
|---|---|
| `bytes`, `disk_bytes` | bytes on disk. A kind's `bytes` is null when macOS would not say (Trash) |
| `free_bytes`, `free_before` | free room as Finder shows it: empty room plus what macOS clears on demand. The printed sizes count 1000 to the unit |
| `bytes_clearable` | `bytes` less the items in use; 0 for a kind with no clear. An upper bound when `frees` is `part` |
| `group` | `dead`, `comes_back`, `download_again`, `only_copy`, `not_known`; `groups` is in that order |
| `lost` | what clearing it costs, short words to show as they are |
| `clear` | null: the kind can only be opened (`open`) |
| `clear.command` | the command to run and to show. Add `-y --json` to run it |
| `clear.tool` | the owning tool's command underneath, or null when zreclaim removes the files itself |
| `clear.pick` | true: name items, or pass `--all` |
| `clear.bulk` | true: may go with a "clear this group" button. False kinds are cleared one at a time |
| `clear.to` | `gone`, or `trash` (room comes back only when the Trash is emptied) |
| `clear.frees` | `all`, or `part` (`uv cache prune`, `pnpm store prune` keep what is still linked) |
| `item.command` | clears that one item; null when the kind has no clear |
| `item.id` | what to pass as ITEM |
| `item.bytes` | the item alone. Ollama tags that share layers each count them, so items can add up to more than the kind |
| `last_used` | epoch seconds of the newest write inside, or null. macOS keeps no reliable last-read time |
| `changed` | models only: when the model was last pulled or written, as the tool words it (Ollama) or a date |
| `in_use` | why it is kept, or null. Asked again on every run, never kept. `"cannot tell"` refuses too |
| `items` | largest first, at most 500; `items_total` is the real count |
| `note` | Trash: the item count. Ollama: `Ollama not running`, when no model can be listed |
| `measured_at`, `scanned_at` | epoch seconds. After a clear, that kind is measured again; the rest keep their time |
| `unseen` | `[{"path", "folders"}]`, places macOS refused to show |
| `errors` | `[{"kind", "message"}]`, rules that failed; the others still answer |
| `by` | who asked for the scan: `ZRECLAIM_BY`, else `terminal`. What macOS shows can differ between them |
| `code` | a refusal's fixed name: `usage`, `no-kept`, `locked`, `no-clear`, `unknown-kind`, `unknown-item`, `needs-item`, `not-here`, `aborted`, `failed`. Switch on it; show `error` |
| `planned`, `done` | `[{"id", "bytes"}]` and `[id]` |
| `refused`, `failed` | `[{"id", "why"}]` |
| `freed_bytes` | change in empty room across the clear. Not the sum of sizes, and it can be negative or 0 |

## State

The folder is `~/.local/state/zcmd/zreclaim/`.

| File | What it is |
|---|---|
| `home.json` | the one kept result, shared by every caller |
| `clear.lock` | held for the length of a clear. A second clear exits 1 |
| `cleared` | time of the last clear. A scan that a clear ran across is printed, not kept |

| Variable | Overrides |
|---|---|
| `ZRECLAIM_HOME` | the home folder read. For tests: the owner's tool variables are then ignored |
| `ZRECLAIM_STATE` | the state folder |
| `ZRECLAIM_PROJECTS` | project folders, `:` between several. Default `~/Code` |
| `ZRECLAIM_PYCACHE` | compiled Python folders, `:` between several |
| `ZRECLAIM_BIG` | bytes of the smallest row in `other`. Default 1 GB (1,000,000,000) |
| `ZRECLAIM_BY` | the name kept in `by` |

## For a caller

- Do not clear while a scan runs: the scan holds folders open, and they read as in use.
- The report is printed when the clear is done. The process then brings the kept result up to date, so wait for it to exit before reading `home`.
- `clear KIND` measures that kind again first, so it takes as long as that rule takes
  (`build-output` and `project-packages`: a whole project scan, about 20 seconds).
- A full scan shows its first kinds in about 1 second and ends in about 50.
