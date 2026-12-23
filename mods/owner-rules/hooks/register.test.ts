import { expect, test } from 'claude-code/testing'

import { ARTIFACT_RULE, artifactDescription, HELPER_SKILLS, openTasksOnly } from './register'

// Excerpts of the Artifact tool's description as Claude Code 2.1.337 ships it.
const REAL = [
  'The Artifact tool renders an HTML file as an Artifact: a web page hosted on claude.ai that is private by default. ' +
    'Claude may publish its own work without being asked, because artifacts start private. The exception is content ' +
    'that could mislead or cause harm if shared further.',
  '',
  'When a finished piece of work is meant for other people or agents, such as a report for a team, Claude does not ' +
    'treat it as finished while it exists only in terminal scrollback or in a local file. Claude publishes it even ' +
    'when the request is phrased as a question. A recommendation written up for someone else to act on is finished ' +
    'work for that reader, so Claude publishes it.',
  '',
  '**Runtime capabilities**: depending on what is enabled, a published page can read live data.',
].join('\n')

/** Stand in for the engine beneath the mod. */
function engine(on: any) {
  const kept = new Map<string, unknown>()
  on('tool.describe', (_: unknown, e: { description: string }) => ({ description: e.description }))
  on('store.get', (_: unknown, e: { key: string }) => ({ value: kept.get(e.key) }))
  on('store.set', (_: unknown, e: { key: string; value: unknown }) => {
    kept.set(e.key, e.value)
    return { value: undefined }
  })
  on('fs.write', () => ({ value: undefined }))
  on('prompt.attachment', (_: unknown, e: { text: string }) => ({ text: e.text }))
  on('prompt.submit', (_: unknown, e: { text: string }) => ({ text: e.text }))
}

test('the publish-unasked advice goes and the rule leads', async () => {
  const { text, changed } = artifactDescription(REAL)
  expect(changed).toEqual(['unasked-sentence', 'publish-paragraph'])
  expect(text.startsWith(ARTIFACT_RULE)).toBe(true)
  expect(text.includes('without being asked')).toBe(false)
  expect(text.includes('so Claude publishes it')).toBe(false)
  expect(text.includes('phrased as a question')).toBe(false)
})

test('the mechanics and the safety exception stay', async () => {
  const { text } = artifactDescription(REAL)
  expect(text.includes('The Artifact tool renders an HTML file')).toBe(true)
  expect(text.includes('The exception is content that could mislead')).toBe(true)
  expect(text.includes('**Runtime capabilities**')).toBe(true)
})

test('reworded upstream text still gets the rule on top, once', async () => {
  const { text, changed } = artifactDescription('A brand new description.')
  expect(changed).toEqual([])
  expect(text.startsWith(ARTIFACT_RULE)).toBe(true)
  expect(artifactDescription(text).text.split(ARTIFACT_RULE).length).toBe(2)
})

test('the engine hands the model the rewritten description; other tools are untouched', async ($, on) => {
  engine(on)
  const art = await $.tool.describe({ tool: 'Artifact', description: REAL } as any)
  expect(art.description.startsWith(ARTIFACT_RULE)).toBe(true)
  const bash = await $.tool.describe({ tool: 'Bash', description: 'Runs a command.' } as any)
  expect(bash.description).toBe('Runs a command.')
})

// The task reminder as Claude Code 2.1.337 sends it.
const TASKS = [
  "The task tools haven't been used recently. This is just a gentle reminder - ignore if not applicable.",
  '',
  '',
  'Here are the existing tasks:',
  '',
  '#1. [completed] Count a month of transcripts',
  '#2. [in_progress] Trim the reminder, not the word [completed] in a title',
  '#3. [completed] Two blind reads',
  '#4. [pending] Check the hints',
].join('\n')

test('the task reminder keeps open tasks and counts the finished ones', async ($, on) => {
  engine(on)
  const r = await $.prompt.attachment({ type: 'task_reminder', text: TASKS, origin: { kind: 'engine' } } as any)
  expect(r.text!.includes('#1.')).toBe(false)
  expect(r.text!.includes('#3.')).toBe(false)
  expect(r.text!.includes('#2. [in_progress] Trim the reminder, not the word [completed] in a title')).toBe(true)
  expect(r.text!.includes('#4. [pending]')).toBe(true)
  expect(r.text!.includes('2 finished tasks not listed')).toBe(true)
  expect(openTasksOnly('no list here')).toEqual({ text: 'no list here', dropped: 0 })
})

test('the style reminder comes once a turn for each loop', async ($, on) => {
  engine(on)
  const style = (agentId?: string) =>
    $.prompt.attachment({ type: 'output_style', text: 'Be concise.', origin: { kind: 'engine' }, ...(agentId ? { agentId } : {}) } as any)
  expect((await style()).text).toBe('Be concise.')
  expect((await style()).text).toBe(null)
  expect((await style('helper')).text).toBe('Be concise.')
  await $.prompt.submit({ text: 'next' } as any)
  expect((await style()).text).toBe('Be concise.')
  expect((await style('helper')).text).toBe(null)
})

test('a helper gets one line for the skill list; the main session keeps it whole', async ($, on) => {
  engine(on)
  const list = { type: 'skill_listing', text: '- deck: Turns a source document into slides', origin: { kind: 'engine' } }
  expect((await $.prompt.attachment(list as any)).text).toBe(list.text)
  expect((await $.prompt.attachment({ ...list, agentId: 'a1' } as any)).text).toBe(HELPER_SKILLS)
})
