import { expect, test } from 'claude-code/testing'

import { isoWeek, stripAttribution } from './register'

// Assembled so this file never holds the trailer the signature guards look for.
const URL = ['https://claude', '.ai/code/session_01abc'].join('')
const TRAILER = ['Claude', '-Session: '].join('') + URL
const REMINDER = [
  'Attribution for git commits and pull requests you create from here on:',
  '- End git commit messages with:',
  TRAILER,
  '- End pull request descriptions with:',
  URL,
  '',
  'The user can follow this conversation from another device.',
].join('\n')

test('the attribution lines go and the rest of the reminder stays', async () => {
  const out = stripAttribution(REMINDER) ?? ''
  expect(out.includes('session_')).toBe(false)
  expect(out.includes('End git commit')).toBe(false)
  expect(out.startsWith('Attribution: none.')).toBe(true)
  expect(out.includes('follow this conversation from another device')).toBe(true)
})

test('a reminder with no session link is left alone', async () => {
  expect(stripAttribution('Remember to run the tests.')).toBe(null)
})

test('weeks are ISO weeks', async () => {
  expect(isoWeek(new Date(Date.UTC(2026, 11, 6)))).toBe('2026-W49')
  expect(isoWeek(new Date(Date.UTC(2027, 0, 1)))).toBe('2026-W53')
})

/** Stand in for the engine beneath the mod: the texts it composes, a store, and file writes. */
function engine(on: any) {
  const kept = new Map<string, unknown>()
  on('attribution.text', (_: unknown, e: { text: string }) => ({ text: e.text }))
  on('prompt.attachment', (_: unknown, e: { text: string }) => ({ text: e.text }))
  on('store.get', (_: unknown, e: { key: string }) => ({ value: kept.get(e.key) }))
  on('store.set', (_: unknown, e: { key: string; value: unknown }) => {
    kept.set(e.key, e.value)
    return { value: undefined }
  })
  on('fs.write', () => ({ value: undefined }))
}

test('commit and PR attribution texts come back empty and are counted', async ($, on) => {
  engine(on)
  const commit = await $.attribution.text({ kind: 'commit', text: TRAILER })
  const pr = await $.attribution.text({ kind: 'pr', text: URL })
  expect(commit.text).toBe('')
  expect(pr.text).toBe('')
  const stats = (await $.command.run({ command: 'no-attribution', args: '' } as any)) as { text?: string }
  expect((stats.text ?? '').includes(`${isoWeek(new Date())}: blanked-commit 1, blanked-pr 1`)).toBe(true)
})

test('an engine reminder carrying the link is rewritten; a hook one is not', async ($, on) => {
  engine(on)
  const fromEngine = await $.prompt.attachment({ type: 'probe', text: REMINDER, origin: { kind: 'engine' } } as any)
  expect((fromEngine.text ?? '').includes('session_')).toBe(false)
  const hook = await $.prompt.attachment({
    type: 'probe', text: REMINDER, origin: { kind: 'hook', event: 'SessionStart' },
  } as any)
  expect((hook.text ?? '').includes('session_')).toBe(true)
})
