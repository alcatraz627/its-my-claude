import type { Register } from 'claude-code'

// The owner bans AI signatures and claude.ai links in everything sent to GitHub
// (rules/git.md). Claude Code still tells agents to add them, and the signature
// guard (scripts/hooks/guard-commit-signature.sh) then blocks the attempt, which
// wastes a turn. This mod removes the instruction at its source. The guard stays
// as the backstop: a mod only runs where it is installed.

// Built from parts so this file never holds the trailer the guards look for.
const SESSION_URL = ['claude', '\\.ai', '/code/session_'].join('')
const TRAILER = ['Claude', '-Session:'].join('')
const LINK = new RegExp(SESSION_URL)
// The lines of the attribution reminder: its heading, its "End ... with:" items,
// and the trailer or link each item asks for.
const ATTRIBUTION_LINE = new RegExp(
  `^\\s*(Attribution for git commits|- End (git commit messages|pull request descriptions) with:|${TRAILER})|${SESSION_URL}`,
)
const REPLACEMENT =
  'Attribution: none. The owner bans AI signatures and claude.ai links in commits, PRs and anything sent to GitHub.'
const METRICS = '/Users/alcatraz627/.claude/logs/mods/no-attribution.json'

/** The reminder with its attribution lines swapped for one sentence, or null when it has none. */
export function stripAttribution(text: string): string | null {
  if (!LINK.test(text)) return null
  const kept = text.split('\n').filter(line => !ATTRIBUTION_LINE.test(line))
  const rest = kept.join('\n').trim()
  return rest ? `${REPLACEMENT}\n${rest}` : REPLACEMENT
}

/** The ISO week a count lands in, such as 2026-W49, so weeks can be compared. */
export function isoWeek(when: Date): string {
  const d = new Date(Date.UTC(when.getUTCFullYear(), when.getUTCMonth(), when.getUTCDate()))
  const day = d.getUTCDay() || 7
  d.setUTCDate(d.getUTCDate() + 4 - day)
  const start = Date.UTC(d.getUTCFullYear(), 0, 1)
  const week = Math.ceil(((d.getTime() - start) / 86400000 + 1) / 7)
  return `${d.getUTCFullYear()}-W${String(week).padStart(2, '0')}`
}

type Weeks = Record<string, Record<string, number>>

export const register: Register = on => {
  on('attribution.text', async ($, e, next) => {
    if (e.kind !== 'commit' && e.kind !== 'pr') return next(e)
    const composed = await next(e)
    if (composed.text.trim() !== '') await count($, `blanked-${e.kind}`)
    return { text: '' }
  })

  on('prompt.attachment', async ($, e, next) => {
    if (e.origin.kind !== 'engine') return next(e)
    const stripped = stripAttribution(e.text)
    if (stripped === null) return next(e)
    await count($, `reminder-${e.type}`)
    return next({ ...e, text: stripped })
  })

  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'no-attribution',
      description: 'Show how often the attribution text was removed, by week',
    })
    return next(e)
  })

  on('command.run', { command: 'no-attribution' }, async $ => {
    const all = ((await $.store.get('weeks')) ?? {}) as Weeks
    const weeks = Object.keys(all).sort()
    if (weeks.length === 0) return { text: 'no-attribution: nothing removed yet.' }
    const lines = weeks.map(w =>
      `${w}: ${Object.entries(all[w] ?? {}).map(([k, n]) => `${k} ${n}`).join(', ')}`,
    )
    return { text: `no-attribution, removals by week (file: ${METRICS})\n${lines.join('\n')}` }
  })
}

/** Add one to this week's count of a removal, kept across sessions and mirrored to a file. */
async function count($: { store: any; fs: any }, what: string): Promise<void> {
  const week = isoWeek(new Date())
  const all = ((await $.store.get('weeks')) ?? {}) as Weeks
  const row = all[week] ?? {}
  row[what] = (row[what] ?? 0) + 1
  all[week] = row
  await $.store.set('weeks', all)
  await $.fs.write(METRICS, JSON.stringify(all, null, 2) + '\n').catch(() => undefined)
}
