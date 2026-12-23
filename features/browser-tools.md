---
brief: Which browser tool to use for what, and the chrome-devtools command that runs Lighthouse, performance traces, heap snapshots and CSS rule lookups with no server loaded.
triggers:
  - tool:chrome-devtools
  - topic:lighthouse
  - topic:performance-trace
  - topic:heap-snapshot
  - topic:contrast
  - phrase:"memory leak"
  - phrase:"page speed"
related:
  - rules/browser-mcp-isolation.md
  - rules/browser-mcp-async-eval.md
tier: 2
category: features
updated: 2026-12-23
stale_after_days: 180
---

# Browser tools

| To | Use |
|---|---|
| Drive a page, take pictures, check a flow | playwright, as a tool or in a script |
| Act in the owner's signed-in Chrome | claude-in-chrome |
| Lighthouse, performance traces, heap snapshots, matched CSS rules, network detail | the `chrome-devtools` command below |

## chrome-devtools

It starts its own hidden browser and keeps it between commands. Give every session its own id (hex digits and dashes), or two agents share one browser.

```
chrome-devtools start --sessionId ID --headless --isolated --idleTimeout 10m --no-usageStatistics --no-performanceCrux
chrome-devtools new_page http://127.0.0.1:5127/ --sessionId ID      prints the page number
chrome-devtools lighthouse_audit 2 --sessionId ID                   accessibility, best practices, SEO
chrome-devtools performance_start_trace 2 --sessionId ID            page speed
chrome-devtools take_heapsnapshot 2 FILE --sessionId ID
chrome-devtools take_snapshot 2 --sessionId ID                      names each element, for get_css_styles 2 UID
chrome-devtools stop --sessionId ID
```

- `chrome-devtools --help` lists the rest; `<command> --help` gives its options.
- The two `--no-` flags keep page addresses and usage counts from being sent to Google.
- It writes files only under the temp folder unless `start` gets `--workspace DIR`.
- Installed with `npm install -g chrome-devtools-mcp@1.17.0`.
