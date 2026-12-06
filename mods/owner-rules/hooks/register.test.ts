import { expect, test } from 'claude-code/testing'

import { ARTIFACT_RULE, artifactDescription } from './register'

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
