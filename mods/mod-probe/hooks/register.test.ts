import { expect, test } from 'claude-code/testing'

import { head } from './register'

/** Stand in for the engine beneath the mod: the events it answers, a store, and file writes. */
function engine(on: any, written: string[]) {
  const kept = new Map<string, unknown>()
  on('prompt.attachment', (_: unknown, e: { text: string }) => ({ text: e.text }))
  on('attribution.text', (_: unknown, e: { text: string }) => ({ text: e.text }))
  on('store.get', (_: unknown, e: { key: string }) => ({ value: kept.get(e.key) }))
  on('store.set', (_: unknown, e: { key: string; value: unknown }) => {
    kept.set(e.key, e.value)
    return { value: undefined }
  })
  on('fs.write', (_: unknown, e: { data?: string; content?: string; text?: string }) => {
    written.push(String(e.data ?? e.content ?? e.text ?? JSON.stringify(e)))
    return { value: undefined }
  })
}

test('a sample is one line and short', async () => {
  expect(head('a\n\n  b   c', 3)).toBe('a b')
})

test('the probe changes nothing it sees', async ($, on) => {
  engine(on, [])
  const att = await $.prompt.attachment({ type: 'todo_reminder', text: 'keep going', origin: { kind: 'engine' } } as any)
  expect(att.text).toBe('keep going')
  const attr = await $.attribution.text({ kind: 'pr', text: 'footer' })
  expect(attr.text).toBe('footer')
})

test('it records each type with who wrote it, and never samples a file', async ($, on) => {
  const written: string[] = []
  engine(on, written)
  await $.prompt.attachment({ type: 'todo_reminder', text: 'keep going', origin: { kind: 'engine' } } as any)
  await $.prompt.attachment({ type: 'file', text: 'SECRET FILE BODY', origin: { kind: 'engine' } } as any)
  const last = written[written.length - 1] ?? ''
  expect(last.includes('todo_reminder (engine)')).toBe(true)
  expect(last.includes('keep going')).toBe(true)
  expect(last.includes('file (engine)')).toBe(true)
  expect(last.includes('SECRET FILE BODY')).toBe(false)
})
