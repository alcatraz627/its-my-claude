import { atom, read, update } from 'claude-code'
import type { EngineInterface } from 'claude-code'

import type { Desk, DeskCards, DeskState } from '../types'
import { emptyDeskCards, recentCards, waitingCards } from './lib'

// How many frontdesk cards have an answer waiting on the owner, read from the
// desk's own HTTP API. The count feeds the mod's status line; every poll also
// leaves one probe row (only when the count changes, plus one every half hour)
// so a week of rows shows whether cards get cleared sooner. It only reads: no
// write to frontdesk, no wake, nothing typed into the prompt, nothing focused.

type $T = EngineInterface

const HOME = '/Users/alcatraz627'
const PORT_FILE = HOME + '/.frontdesk/port'
const PROBE_FILE = HOME + '/.claude/logs/mods/gcc-desk-probe.json'
const TIMEOUT_MS = 1_500
const POLL_MS = 60_000
// A poll newer than this is reused, so back-to-back turns do not each ask the desk.
const FRESH_MS = 20_000
// A turn that never reported completing stops holding the timer back after this long.
const BUSY_MAX_MS = 15 * 60_000
const ROW_GAP_MS = 30 * 60_000
const MAX_ROWS = 500

type DeskRow = { at: number; n: number | null; state: DeskState }

export const emptyDesk: Desk = { state: 'reading', count: 0, at: 0, good: null }

export const deskAtom = atom({ plugin: 'gcc-mods', key: 'desk' } as const, emptyDesk)
// The cards behind the count, for the desk tab: the same /api/waiting answer the
// poll reads, kept as lines, and the desk's recent events asked for on demand.
export const deskCardsAtom = atom({ plugin: 'gcc-mods', key: 'deskCards' } as const, emptyDeskCards)

// Only cards in the answered state count; a card the owner closed leaves the
// desk's open list, and any other state is not waiting on an answer to read.
export function countAnswered(body: string): number | null {
  try {
    const j = JSON.parse(body) as { replies?: { card?: { state?: string } }[] }
    if (!Array.isArray(j.replies)) return null
    return j.replies.filter(r => r?.card?.state === 'answered').length
  } catch {
    return null
  }
}

function age(now: number, at: number): string {
  const m = Math.floor((now - at) / 60_000)
  if (m < 1) return 'just now'
  if (m < 60) return m + 'm ago'
  if (m < 48 * 60) return Math.floor(m / 60) + 'h ago'
  return Math.floor(m / 1440) + 'd ago'
}

// The desk's state as one worded line. Every state has words: a blank is a bug.
export function deskWords(d: Desk, now: number): string {
  const was = d.good ? ' · last ' + d.good.count + ', ' + age(now, d.good.at) : ''
  switch (d.state) {
    case 'reading':
      return 'desk: reading'
    case 'none':
      return 'desk: none waiting'
    case 'waiting':
      return 'desk ' + d.count
    case 'no-port':
      return 'desk: not running (no port file)'
    case 'timeout':
      return 'desk: not answering (timeout)' + was
    case 'bad-reply':
      return 'desk: not answering (bad reply)' + was
  }
}

// What the status line shows: the count, or the worded problem. A true zero
// shows nothing, like the other counts on that line.
export function deskSegment(d: Desk, now: number): string {
  return d.state === 'none' ? '' : deskWords(d, now)
}

// The status line's desk part as of now: empty, or the count, or the worded problem.
export async function deskLine($: $T): Promise<string> {
  return deskSegment(await read($, deskAtom), await $.clock.now())
}

// The desk's state and cards, for the desk tab.
export async function deskView($: $T): Promise<{ desk: Desk; cards: DeskCards }> {
  return { desk: await read($, deskAtom), cards: await read($, deskCardsAtom) }
}

async function readPort($: $T): Promise<string | null> {
  try {
    const port = (await $.fs.read(PORT_FILE)).trim()
    return /^\d{2,5}$/.test(port) ? port : null
  } catch {
    return null
  }
}

// One plain GET to the desk, or null when it is not running or does not answer.
export async function deskGet($: $T, path: string): Promise<string | null> {
  const port = await readPort($)
  if (!port) return null
  try {
    const res = await $.http.fetch('http://127.0.0.1:' + port + path, { timeoutMs: TIMEOUT_MS })
    return res.ok ? res.text : null
  } catch {
    return null
  }
}

// The desk's recent events for the desk tab: asked when the tab is read, never on
// a timer, and not again within FRESH_MS.
export async function refreshDeskRecent($: $T) {
  const now = await $.clock.now()
  const have = await read($, deskCardsAtom)
  if (now - have.recentAt < FRESH_MS) return
  await update($, deskCardsAtom, c => ({ ...c, recentAt: now }))
  const text = await deskGet($, '/api/recent')
  if (text === null) return
  await update($, deskCardsAtom, c => ({ ...c, recent: recentCards(text) }))
}

async function recordRow($: $T, row: DeskRow) {
  try {
    const saved = ((await $.store.get('desk-probe')) ?? { rows: [] }) as { rows: DeskRow[] }
    const last = saved.rows[saved.rows.length - 1]
    if (last && last.n === row.n && last.state === row.state && row.at - last.at < ROW_GAP_MS) return
    const rows = [...saved.rows, row].slice(-MAX_ROWS)
    await $.store.set('desk-probe', { rows })
    await $.fs.write(PROBE_FILE, JSON.stringify({ note: 'frontdesk answered-card count over time; one row per change, plus one per half hour', rows }, null, 2) + '\n')
  } catch {
    // A probe never gets in the way of the turn.
  }
}

let inflight: Promise<void> | null = null

// One poll of the desk. Never throws, and a second ask while one is out shares it.
export function refreshDesk($: $T, force = false): Promise<void> {
  if (inflight) return inflight
  inflight = poll($, force).finally(() => {
    inflight = null
  })
  return inflight
}

async function poll($: $T, force: boolean) {
  const now = await $.clock.now()
  const prev = await read($, deskAtom)
  if (!force && prev.state !== 'reading' && now - prev.at < FRESH_MS) return
  let next: Desk = { ...prev, at: now }
  let answer: string | null = null
  const port = await readPort($)
  if (!port) {
    next = { ...next, state: 'no-port', count: 0 }
  } else {
    try {
      const res = await $.http.fetch('http://127.0.0.1:' + port + '/api/waiting', { timeoutMs: TIMEOUT_MS })
      const n = res.ok ? countAnswered(res.text) : null
      next = n === null ? { ...next, state: 'bad-reply' } : { ...next, state: n > 0 ? 'waiting' : 'none', count: n, good: { count: n, at: now } }
      if (n !== null) answer = res.text
    } catch {
      next = { ...next, state: 'timeout' }
    }
  }
  await update($, deskAtom, () => next)
  if (answer !== null) await update($, deskCardsAtom, (c: DeskCards) => ({ ...c, waiting: waitingCards(answer!), at: now }))
  // The status line is drawn by the caller, so tell it when the words changed.
  if (redraw && (prev.state !== next.state || prev.count !== next.count)) await redraw().catch(() => {})
  await recordRow($, { at: now, n: next.state === 'waiting' || next.state === 'none' ? next.count : null, state: next.state })
}

// A main-agent turn is running between a submitted prompt and its completion.
let busySince: number | null = null
// Redraws the status line; the caller knows whether the mod is on.
let redraw: (() => Promise<void>) | null = null

// Called from the session.start hook. The first look and the minute timer run
// whether or not the mod is on, so the probe has rows from the first day; only
// the status line is switched, and `onChange` is what redraws it.
export function startDeskPoll($: $T, onChange: () => Promise<void>) {
  redraw = onChange
  $.clock.after(1_000, () => refreshDesk($, true))
  $.clock.every(POLL_MS, async () => {
    if (busySince !== null && (await $.clock.now()) - busySince < BUSY_MAX_MS) return
    await refreshDesk($)
  })
}

// Called from the prompt.submit hook: a turn starts, and the timer holds back until it ends.
export async function deskTurnStarted($: $T) {
  busySince = await $.clock.now()
}

// Called from the turn.complete hook for the main agent: the turn ended, so look once.
export async function deskTurnEnded($: $T) {
  busySince = null
  await refreshDesk($)
}

