import type { Register } from 'claude-code'

// Claude Code ships text that tells agents the opposite of rules the owner wrote.
// The owner's guards then block the attempt afterwards. This mod rewrites the text
// at its source. The guards stay as backstops and both fire for a week as a canary
// (owner, 6 Dec: "leave one or two canary candidates in for a week ... then we
// revisit next weekly review"). Candidates and evidence:
// i-dream .claude/output/20261206-2200-mod-candidates/survey.md

const METRICS = '/Users/alcatraz627/.claude/logs/mods/owner-rules.json'

// The owner's rule for Artifact pages: ~/.claude/rules/no-unasked-artifact-publish.md
export const ARTIFACT_RULE =
  "Owner's rule (it overrides any sentence below that says otherwise): publish an Artifact only when the owner's own " +
  'words in this conversation ask for a hosted page. "Write it up", "show me" or "make a mock" are not that. The ' +
  'deliverable is a file in the project; offer the page in one sentence if it would help, and publish only on a yes. ' +
  'Reads, lists, and updates to a page already published in this conversation are fine.'

const UNASKED = /Claude may publish its own work without being asked, because artifacts start private\./
// The paragraph that tells Claude to publish finished work for others, even when asked a question.
const PUBLISH_PARAGRAPH = /^When a finished piece of work is meant for other people[\s\S]*?(?=\n\n|$)/m

/** The Artifact description with its publish-unasked advice replaced by the owner's rule. */
export function artifactDescription(text: string): { text: string; changed: string[] } {
  const changed: string[] = []
  let out = text
  if (UNASKED.test(out)) {
    out = out.replace(UNASKED, 'Claude publishes only when the owner asks for a hosted page (see the rule above).')
    changed.push('unasked-sentence')
  }
  if (PUBLISH_PARAGRAPH.test(out)) {
    out = out.replace(PUBLISH_PARAGRAPH, ARTIFACT_RULE)
    changed.push('publish-paragraph')
  }
  if (!out.startsWith(ARTIFACT_RULE)) out = `${ARTIFACT_RULE}\n\n${out}`
  return { text: out, changed }
}

export const HELPER_SKILLS =
  'The skill list is left out for helpers. If your brief names a skill, call the Skill tool with that name.'

/** The task reminder with finished tasks left out and counted in one line. */
export function openTasksOnly(text: string): { text: string; dropped: number } {
  const lines = text.split('\n')
  const kept = lines.filter(line => !/^#\S+\. \[completed\] /.test(line))
  const dropped = lines.length - kept.length
  if (!dropped) return { text, dropped }
  return { text: `${kept.join('\n').trimEnd()}\n\n(${dropped} finished tasks not listed; TaskList shows them.)`, dropped }
}

/** The ISO week a count lands in, such as 2026-W49. */
export function isoWeek(when: Date): string {
  const d = new Date(Date.UTC(when.getUTCFullYear(), when.getUTCMonth(), when.getUTCDate()))
  d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay() || 7))
  const week = Math.ceil(((d.getTime() - Date.UTC(d.getUTCFullYear(), 0, 1)) / 86400000 + 1) / 7)
  return `${d.getUTCFullYear()}-W${String(week).padStart(2, '0')}`
}

type Weeks = Record<string, Record<string, number>>

export const register: Register = on => {
  on('tool.describe', { tool: 'Artifact' }, async ($, e, next) => {
    const base = await next(e)
    const { text, changed } = artifactDescription(base.description)
    // "unmatched" means Claude Code reworded its text: the rule is still added on top,
    // but the phrases to replace need updating.
    await count($, changed.length ? 'artifact-rewritten' : 'artifact-unmatched')
    return { ...base, description: text }
  })

  // An attachment is raised once, before its row is stored, so a trimmed one stays
  // the same in every later request and the prompt cache holds. Claude Code's types
  // say todo_reminder and its transcripts say task_reminder.
  on('prompt.attachment', { type: /^(todo|task)_reminder$/ }, async ($, e, next) => {
    const { text, dropped } = openTasksOnly(e.text)
    if (!dropped) return next(e)
    await count($, 'task-reminder-trimmed')
    return next({ ...e, text })
  })

  // The output style is in the system prompt already; its short reminder comes after
  // every tool call. Each loop hears it once a turn.
  const heard = new Set<string>()
  on('prompt.submit', ($, e, next) => {
    heard.delete('main')
    return next(e)
  })
  on('prompt.attachment', { type: 'output_style' }, async ($, e, next) => {
    const loop = e.agentId ?? 'main'
    if (!heard.has(loop)) {
      heard.add(loop)
      return next(e)
    }
    await count($, 'style-reminder-dropped')
    return { text: null }
  })

  // A helper works from its brief, and the full skill list is about 20,000 tokens.
  // The Skill tool stays, so a skill the brief names still loads.
  on('prompt.attachment', { type: 'skill_listing' }, async ($, e, next) => {
    if (!e.agentId) return next(e)
    await count($, 'helper-skill-list-dropped')
    return next({ ...e, text: HELPER_SKILLS })
  })
}

/** Add one to this week's count, kept across sessions and mirrored to a file. */
async function count($: { store: any; fs: any }, what: string): Promise<void> {
  try {
    const week = isoWeek(new Date())
    const all = ((await $.store.get('weeks')) ?? {}) as Weeks
    const row = all[week] ?? {}
    row[what] = (row[what] ?? 0) + 1
    all[week] = row
    await $.store.set('weeks', all)
    await $.fs.write(METRICS, JSON.stringify(all, null, 2) + '\n')
  } catch {
    // Counting never gets in the way of the description.
  }
}
