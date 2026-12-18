# On-demand services for this Mac and the Pi (r31, prop-20261031-145506-e0)

Owner, weekly page 2026-12-18: "Review for this Mac and the Pi; conditional start (an agent needs redis, it comes up for all), stop after 12h idle unless an expiring override note; in Switchboard."

## What already exists on this Mac

| Piece | Does | Where |
|---|---|---|
| `svc.sh` | Start, stop, per-service idle limit, expiring holds with a reason, reap on a schedule | `~/.claude/scripts/dev-servers/svc.sh` |
| The hub | A page that starts, opens and stops services and changes each idle limit, through svc | `~/Code/Claude/sys-pier/hub`, port 3999 |
| What svc manages | pm2 apps only: 11 today, 5 of them marked never to stop | `svc.sh status` |

## The gap

1. **Databases are not pm2 apps.** redis, postgresql@17 and @18, rabbitmq and nginx are brew services. Nothing starts them when an agent needs one, and nothing stops them when idle. All are stopped now.
2. **Agent use does not count.** svc counts only a person's use, so a redis an agent is using would read as idle. For a shared database, any open connection counts as use.
3. **Default limit.** svc stops a pm2 app after 2 hours unused (owner, 1 Nov). The new ask says 12 hours for these services.
4. **Switchboard shows none of it.**
5. **The Pi.** Its services are run by the home-server dashboard. Owner ruling 2026-12-18: "tailnet name is to be preferred but keep the ssh as a fallback".

## Build, in order

1. `svc need <name>`: start a brew service if it is down, wait for its port, and mark it used. An agent runs this before it uses redis or postgres. Once it is up, every session uses the same copy.
2. Brew services join svc's list from `~/.claude/dev-servers/svc-brew.json` (name, port). Use is an open connection on the port, sampled with the pm2 apps. The limit is 12 hours, set by a new policy key `svc.brew_idle_hours` so Switchboard can change it.
3. An override is the existing `svc hold <name> <length> <why>`: the service stays up until the hold runs out.
4. Switchboard: a Databases section on the Services tab, with each service's state, time unused, any hold and its reason, and Start, Stop and Hold buttons.
5. The Pi: the same svc model on the Pi once the owner says how the Mac reaches it.

## Checks

- `svc need redis` on a stopped redis: it is running and `redis-cli ping` answers.
- A redis with a client connected is not reaped. One with no connection for longer than the limit is, and `svc up redis` brings it back.
- A hold keeps it up past the limit; when the hold ends, the next reap stops it.
- Switchboard pictures of the section in both themes.
