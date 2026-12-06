import type { Register } from 'claude-code'

// Records what Claude Code injects for the model, without changing any of it,
// so the gcc mods can aim at what is really there: every reminder type and who
// wrote it, the system prompt's section ids, and the attribution texts. The
// survey that asked for it: i-dream .claude/output/20261206-2200-mod-candidates.
// Remove its path from CLAUDE_CODE_PLUGIN_DIRS once the facts are in.

const OUT = '/Users/alcatraz627/.claude/logs/mods/mod-probe.json'
// Attachment types that carry file contents or the owner's words: counted, never sampled.
const NO_SAMPLE = new Set(['file', 'edited_text_file', 'queued_command', 'nested_memory'])
const SAMPLE_CHARS = 160
// Phrases of harness text a gcc mod may want to rewrite: which section holds each.
const MARKS = ['bypass permissions mode is active', 'through the Bash tool', 'without being asked']

type Seen = { count: number; origin: string; first: string; sample?: string; marks?: string[] }
type Probe = {
  attachments: Record<string, Seen>
  sections: Record<string, { count: number; scope: string; chars: number; head: string; marks?: string[] }>
  attribution: Record<string, { count: number; empty: number; sample: string }>
}

/** The text's first characters on one line, for a sample a person can read. */
export function head(text: string, n = SAMPLE_CHARS): string {
  return text.replace(/\s+/g, ' ').trim().slice(0, n)
}

export const register: Register = on => {
  on('prompt.attachment', async ($, e, next) => {
    const out = await next(e)
    await record($, p => {
      const key = `${e.type} (${e.origin.kind})`
      const seen = p.attachments[key] ?? { count: 0, origin: e.origin.kind, first: new Date().toISOString() }
      seen.count += 1
      if (!seen.sample && !NO_SAMPLE.has(e.type)) seen.sample = head(e.text)
      const marks = MARKS.filter(m => e.text.includes(m))
      if (marks.length) seen.marks = marks
      p.attachments[key] = seen
    })
    return out
  })

  on('prompt.compose', async ($, e, next) => {
    const out = await next(e)
    await record($, p => {
      for (const s of out.sections) {
        const was = p.sections[s.id]
        const marks = MARKS.filter(m => s.text.includes(m))
        p.sections[s.id] = {
          count: (was?.count ?? 0) + 1, scope: s.scope, chars: s.text.length, head: head(s.text, 100),
          ...(marks.length ? { marks } : {}),
        }
      }
    })
    return out
  })

  on('attribution.text', async ($, e, next) => {
    const out = await next(e)
    await record($, p => {
      const was = p.attribution[e.kind] ?? { count: 0, empty: 0, sample: '' }
      was.count += 1
      if (e.text.trim() === '') was.empty += 1
      else if (!was.sample) was.sample = head(e.text, 80)
      p.attribution[e.kind] = was
    })
    return out
  })
}

/** Apply one change to the stored record and mirror it to the log file. */
async function record($: { store: any; fs: any }, change: (p: Probe) => void): Promise<void> {
  try {
    const p = ((await $.store.get('probe')) ?? { attachments: {}, sections: {}, attribution: {} }) as Probe
    change(p)
    await $.store.set('probe', p)
    await $.fs.write(OUT, JSON.stringify(p, null, 2) + '\n')
  } catch {
    // A probe never gets in the way of the turn.
  }
}
