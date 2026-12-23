// Shared ground for the gcc-mods surfaces: the gcc paths, the switches, and the
// small pure helpers. Nothing here takes `$`: the validator follows `$` only
// into functions declared in the module's own file, so everything that touches
// the engine lives in register.tsx.

import type { PluginOptions } from 'claude-code'

import type { CtxBreakdown, Decide, DeliveryState, DeskCard, DeskCards, FileRow, FileSrc, GoalView, GoalsSnap, Idle, Images, Mail, McpRow, Meter, ModRow, Msg, Picture, PictureItem, Place, PlugFire, PluginRow, Side, SideCost, SideTab, SideTask, TaskRow, View } from '../types'

export type El = Record<string, any>

export const HOME = '/Users/alcatraz627'
export const GCC = HOME + '/.claude'
export const VIEWS = GCC + '/scripts/goals/views'
export const DP_REG = GCC + '/assets/decision-pages'
export const DP_URL = 'http://localhost:5106/dp/'
export const CLAUDE_BIN = HOME + '/.local/bin/claude'
export const SIDE_ID = 'gcc-side'
export const IMAGE_ID = 'gcc-image'
export const TASK_ID = 'gcc-task'

export const initialView: View = { isBandHidden: false, preset: 'S1' }
export const emptyMeter: Meter = { ctx: null, week: null, tokens: null, window: null, at: 0 }
export const emptyMail: Mail = { messages: [], at: 0, lastWakeAt: 0, enabledAt: 0, error: null }
export const emptySide: Side = {
  isOpen: false,
  tab: 'overview',
  tasks: { store: null, rows: [], at: 0, triedAt: 0, error: null },
  mcp: { rows: [], at: 0, error: null },
  plugins: { rows: [], at: 0 },
  mods: { rows: [], at: 0, error: null },
  files: { root: '', name: '', rows: [], filter: '', places: [], placesAt: 0, at: 0, error: null },
  fires: { rows: [], at: 0, error: null },
  cost: { servers: {}, skills: {}, at: 0, ok: false },
  context: { breakdown: null, at: 0 },
}
export const emptyImages: Images = { nums: [], sid: '', dir: null, files: {}, dismissed: '' }
export const emptyDeskCards: DeskCards = { waiting: [], recent: [], at: 0, recentAt: 0 }
export const emptyIdle: Idle = { since: null, openRows: 0, continueOfferedAt: null }
export const emptyDecide: Decide = { pending: [], answered: [], dismissed: [], at: 0 }

// The switches from plugin.json's userConfig, read once at register time.
export type Switches = {
  startOn: boolean
  hygiene: boolean
  continuity: boolean
  tasks: boolean
  fleet: boolean
  wake: boolean
  mailWake: boolean
}
export function switchesOf(options: PluginOptions): Switches {
  const on = (k: keyof Switches, dflt = true) => (typeof options[k] === 'boolean' ? (options[k] as boolean) : dflt)
  return {
    startOn: on('startOn', false),
    hygiene: on('hygiene'),
    continuity: on('continuity'),
    tasks: on('tasks'),
    fleet: on('fleet'),
    wake: on('wake'),
    mailWake: on('mailWake', false),
  }
}

export function ago(now: number, at: number): string {
  const m = Math.floor((now - at) / 60_000)
  if (m < 1) return 'now'
  if (m < 60) return m + 'm'
  if (m < 48 * 60) return Math.floor(m / 60) + 'h'
  return Math.floor(m / 1440) + 'd'
}

// How long ago, as a phrase that stands alone: "just now", "5m ago".
export const agoPhrase = (now: number, at: number) => (ago(now, at) === 'now' ? 'just now' : ago(now, at) + ' ago')

export function dur(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  if (s < 60) return s + 's'
  return Math.floor(s / 60) + 'm' + String(s % 60).padStart(2, '0') + 's'
}

export const abs = (p: string) => (p.startsWith('~') ? HOME + p.slice(1) : p)
export const tilde = (p: string) => (p.startsWith(HOME) ? '~' + p.slice(HOME.length) : p)
export const clip = (text: string, n: number) => (text.length > n ? text.slice(0, n - 1) + '…' : text)
export const firstLine = (text: string) => text.split('\n').find(l => l.trim())?.trim() ?? ''

export function jsonOr<T>(text: string | null | undefined, fallback: T): T {
  if (!text) return fallback
  try {
    return JSON.parse(text) as T
  } catch {
    return fallback
  }
}

export const sid8 = (sid: string) => sid.slice(0, 8)

// The two ways to pick a dumped session back up: /catchup after a /clear here,
// or a fresh opus session (clo is the owner's alias) named after this one.
export const resumeLines = (name: string, path: string) => ({
  catchup: '/catchup at ' + path,
  clo: 'clo -n ' + name + ' "/catchup at ' + path + '"',
})

export function plural(n: number, one: string, many = one + 's') {
  return n + ' ' + (n === 1 ? one : many)
}

// Goal record derivations the band and the status line share.
export const isGate = (a: GoalView['accept'][number]) => a.status !== 'proven' && a.kind !== 'functional' && a.kind !== 'deployed'
export const rowIsReady = (t: TaskRow) => !t.gate && t.blockedBy.length === 0 && /^(todo|ready|active|doing|open)$/.test(t.state)
const gatedRows = (g: GoalView) => g.tasks.filter(t => t.gate && !/^(done|dropped)$/.test(t.state))

export function goalCounts(snap: GoalsSnap | null) {
  const goals = snap?.goals ?? []
  return {
    gates: goals.reduce((n, g) => n + g.accept.filter(isGate).length + gatedRows(g).length, 0),
    ready: goals.reduce((n, g) => n + g.tasks.filter(rowIsReady).length, 0),
  }
}

// A path-looking token: home-relative, absolute, or relative with a folder in it, which
// the caller checks on disk. The boundary before it keeps URLs out.
export const PATH_RE =
  /(^|[\s(\[{'"<])((?:~|\.\.?)?\/(?:[\w.@+%-]+\/)*[\w.@+%-]+|(?:[\w.@+%-]+\/)+[\w.@+%-]+)/g
export const TRAIL_RE = /[.,;:)\]'"]+$/

// Mail: only what the broker has not yet put in front of the agent is news.
export function deliveryStateOf(raw: unknown): DeliveryState | null {
  return raw === 'queued' || raw === 'delivered' || raw === 'surfaced' ? raw : null
}

// A queued or delivered message is new. A surfaced one was already shown to the
// agent by the ipc hook. With no state (an older broker), only a message that
// arrived after the mod switched on counts, so old mail never wakes a session.
export function isNewMail(m: Msg, enabledAt: number): boolean {
  if (m.isRead) return false
  if (m.deliveryState) return m.deliveryState !== 'surfaced'
  return m.at >= enabledAt
}

// Every path opens natively as a file, notes included; the OS default handler decides.
export const linkFor = (full: string) => 'file://' + encodeURI(full).replace(/#/g, '%23').replace(/\?/g, '%3F').replace(/\(/g, '%28').replace(/\)/g, '%29')

// The images a draft names, in order and without repeats.
export function imageNumsOf(draft: string): number[] {
  const found: number[] = []
  for (const m of draft.matchAll(/\[Image #(\d+)\]/g)) {
    const n = Number(m[1])
    if (!found.includes(n)) found.push(n)
  }
  return found.sort((a, b) => a - b)
}

// 1234 -> 1.2K, 1500000 -> 1.5M.
export function human(n: number): string {
  if (n < 1000) return String(n)
  if (n < 1_000_000) return (n / 1000).toFixed(n < 10_000 ? 1 : 0).replace(/\.0$/, '') + 'K'
  return (n / 1_000_000).toFixed(1).replace(/\.0$/, '') + 'M'
}

// Side pane sources.

export const SIDE_TABS: SideTab[] = ['overview', 'tasks', 'decisions', 'files', 'desk', 'inbox', 'mcp', 'plugins', 'mods', 'injections', 'context']
export const isSideTab = (word: string): word is SideTab => (SIDE_TABS as string[]).includes(word)

// Hard-cut a row at the pane width. No ellipsis: a row is one item, and it
// simply ends where the pane does.
export const cut = (text: string, n: number) => (text.length > n ? text.slice(0, n) : text)

// Anything that looks like a credential. Used on every command, URL and
// argument the side pane draws, because the MCP lines come from places that can
// hold connection strings and keys.
const SECRET_WORD = /(token|secret|passw|apikey|api[-_]?key|auth|bearer|credential|private[-_]?key|\bkey\b)/i
const SECRET_SHAPE = /^(?:sk|pk|rk|ghp|gho|ghs|ghu|github_pat|glpat|xox[a-z]|ya29|AKIA|AIza)[-_A-Za-z0-9.]{8,}$/
const RANDOM_SHAPE = /^[A-Za-z0-9_-]{24,}$/
export const REDACTED = '<hidden>'

export function looksSecret(word: string): boolean {
  if (SECRET_SHAPE.test(word)) return true
  return RANDOM_SHAPE.test(word) && /\d/.test(word) && /[A-Za-z]/.test(word)
}

// scheme://host/path with the userinfo, the query and the fragment dropped, and
// any path piece that looks like a key hidden.
export function safeUrl(url: string): string {
  const m = url.match(/^([a-z][a-z0-9+.-]*):\/\/(?:[^\/@?#]*@)?([^\/?#]*)([^?#]*)(\?[^#]*)?/i)
  if (!m) return looksSecret(url) ? REDACTED : url
  const path = (m[3] ?? '').split('/').map(seg => (looksSecret(seg) ? REDACTED : seg)).join('/')
  return m[1] + '://' + m[2] + path + (m[4] ? '?' + REDACTED : '')
}

// A command line as `claude mcp list` prints it, kept readable but never
// carrying a secret: URLs go through safeUrl, KEY=value with a secret-sounding
// key and the word after --token style flags are hidden, and anything shaped
// like a key is hidden.
export function safeCommand(line: string): string {
  const out: string[] = []
  let hideNext = false
  for (const word of line.split(/\s+/).filter(Boolean)) {
    if (hideNext) {
      out.push(REDACTED)
      hideNext = false
      continue
    }
    const eq = word.indexOf('=')
    if (/^[a-z][a-z0-9+.-]*:\/\//i.test(word)) out.push(safeUrl(word))
    else if (word.startsWith('-') && eq < 0 && SECRET_WORD.test(word)) {
      out.push(word)
      hideNext = true
    } else if (eq > 0 && (SECRET_WORD.test(word.slice(0, eq)) || looksSecret(word.slice(eq + 1)))) out.push(word.slice(0, eq + 1) + REDACTED)
    else if (eq > 0 && /^[a-z][a-z0-9+.-]*:\/\//i.test(word.slice(eq + 1))) out.push(word.slice(0, eq + 1) + safeUrl(word.slice(eq + 1)))
    else out.push(looksSecret(word) ? REDACTED : word)
  }
  return out.join(' ')
}

// `claude mcp list` prints "name: command args - state" or "name: url (HTTP) - state".
// The command part is passed through safeCommand before it is kept.
export function parseMcpList(text: string): Omit<McpRow, 'file'>[] {
  const rows: Omit<McpRow, 'file'>[] = []
  for (const line of text.split('\n')) {
    const i = line.indexOf(': ')
    const j = line.lastIndexOf(' - ')
    if (i < 1 || j < i) continue
    const state = line.slice(j + 3)
    if (!/connected|failed|authentication|needs/i.test(state)) continue
    const rest = line.slice(i + 2, j).trim()
    const remote = rest.match(/^(.*?)\s*\((HTTP|SSE)\)$/i)
    rows.push({
      name: line.slice(0, i),
      state: /connected/i.test(state) ? 'ok' : /auth/i.test(state) ? 'auth' : 'failed',
      transport: remote ? remote[2]!.toLowerCase() : 'stdio',
      target: remote ? safeUrl(remote[1]!) : safeCommand(rest),
    })
  }
  return rows
}

// The server names a config object declares. Only the names are kept, so an
// env block or a header in the file never leaves the function.
export function serverNames(obj: unknown): string[] {
  if (!obj || typeof obj !== 'object') return []
  return Object.entries(obj as Record<string, unknown>).filter(([, v]) => v && typeof v === 'object' && !Array.isArray(v)).map(([k]) => k)
}

// Which config file declares which server, from the files' text. `.mcp.json` may
// hold the servers at the top or under `mcpServers`; ~/.claude.json holds user
// servers at `mcpServers` and this folder's under `projects[cwd].mcpServers`.
export function mcpFileMap(files: { label: string; text: string | null; kind: 'dotmcp' | 'claudejson' }[], cwd: string): Record<string, string> {
  const map: Record<string, string> = {}
  const put = (names: string[], label: string) => {
    for (const n of names) if (!(n in map)) map[n] = label
  }
  for (const f of files) {
    const j = jsonOr<Record<string, any>>(f.text, {})
    if (f.kind === 'dotmcp') put(serverNames(j.mcpServers ?? j), f.label)
    else {
      put(serverNames(j.projects?.[cwd]?.mcpServers), f.label + ' (this folder)')
      put(serverNames(j.mcpServers), f.label + ' (user)')
    }
  }
  return map
}

// The same server spelled as `plugin:foo:bar`, `plugin_foo_bar` or `Plugin foo bar`.
export const norm = (name: string) => name.toLowerCase().replace(/[^a-z0-9]/g, '')

// Token estimates from the engine's context breakdown: tool schemas by server,
// skill listings by plugin.
export function costFrom(
  tools: { serverName: string; tokens: number; isLoaded: boolean }[],
  skills: { pluginName?: string; tokens: number }[],
): Pick<SideCost, 'servers' | 'skills'> {
  const servers: SideCost['servers'] = {}
  for (const t of tools) {
    const e = (servers[t.serverName] ??= { total: 0, loaded: 0 })
    e.total += t.tokens
    if (t.isLoaded) e.loaded += t.tokens
  }
  const bySkill: Record<string, number> = {}
  for (const k of skills) if (k.pluginName) bySkill[k.pluginName] = (bySkill[k.pluginName] ?? 0) + k.tokens
  return { servers, skills: bySkill }
}

export function serverCost(cost: SideCost, name: string): { total: number; loaded: number } | null {
  if (!cost.ok) return null
  const hit = Object.entries(cost.servers).find(([k]) => norm(k) === norm(name))
  return hit ? hit[1] : { total: 0, loaded: 0 }
}

// A plugin's share of the context: its skill listings plus the schemas of the
// MCP servers it ships. Its agents, commands and hooks are not itemized by the
// engine, so this is a floor and the column says so.
export function pluginCost(cost: SideCost, name: string): number | null {
  if (!cost.ok) return null
  const colon = 'plugin:' + name + ':'
  const under = 'plugin_' + name.replace(/[^A-Za-z0-9]/g, '_') + '_'
  let n = cost.skills[name] ?? 0
  for (const [k, v] of Object.entries(cost.servers)) if (k.startsWith(colon) || k.startsWith(under)) n += v.total
  return n
}

// plugin:chrome-devtools-mcp:chrome-devtools -> chrome-devtools
export const shortName = (name: string) => name.replace(/@[\w.-]+$/, '').split(':').pop() || name

// Plugins: enabledPlugins from settings joined with installed_plugins.json.
export function pluginRows(enabledPlugins: Record<string, unknown>, installedText: string | null): PluginRow[] {
  const installed = jsonOr<{ plugins?: Record<string, { installPath?: string; version?: string }[]> }>(installedText, {}).plugins ?? {}
  const ids = [...new Set([...Object.keys(enabledPlugins), ...Object.keys(installed)])]
  return ids
    .map((id): PluginRow => {
      const at = id.lastIndexOf('@')
      const info = installed[id]?.[0]
      return {
        id,
        name: at > 0 ? id.slice(0, at) : id,
        marketplace: at > 0 ? id.slice(at + 1) : 'n/a',
        enabled: enabledPlugins[id] !== undefined && enabledPlugins[id] !== false,
        version: info?.version ?? 'n/a',
        path: info?.installPath ?? 'n/a',
      }
    })
    .sort((a, b) => Number(b.enabled) - Number(a.enabled) || a.name.localeCompare(b.name))
}

// The hook scripts registered in settings, with the event each runs on, so a
// ledger name can be given the file that wrote it.
export function hookScripts(hooks: unknown): { event: string; script: string }[] {
  const found: { event: string; script: string }[] = []
  if (!hooks || typeof hooks !== 'object') return found
  for (const [event, groups] of Object.entries(hooks as Record<string, unknown>)) {
    if (!Array.isArray(groups)) continue
    for (const g of groups) {
      for (const h of (g as { hooks?: { command?: unknown }[] }).hooks ?? []) {
        const cmd = typeof h.command === 'string' ? h.command : ''
        for (const m of cmd.matchAll(/(?:^|\s)((?:~|\/)[^\s"']+\.(?:sh|py|js|mjs|ts))/g)) found.push({ event, script: abs(m[1]!) })
      }
    }
  }
  return found
}

// The script for a ledger name: the same base name, then a name that starts with
// it, then the only script sharing its first word (marked `(guess)`).
export function scriptFor(plug: string, scripts: { event: string; script: string }[]): { event: string; script: string } | null {
  const base = (s: string) => (s.split('/').pop() ?? s).replace(/\.[a-z]+$/, '')
  const shown = (s: { event: string; script: string }, guess = false) => ({ event: s.event, script: tilde(s.script) + (guess ? ' (guess)' : '') })
  const exact = scripts.find(s => base(s.script) === plug)
  if (exact) return shown(exact)
  const prefix = scripts.find(s => base(s.script).startsWith(plug) || plug.startsWith(base(s.script)))
  if (prefix) return shown(prefix)
  const word = plug.split('-')[0]!
  const same = scripts.filter(s => base(s.script).split('-')[0] === word)
  return same.length === 1 ? shown(same[0]!, true) : null
}

// What the hooks injected into this session, from the plug-events ledger lines.
export function summarizeFires(text: string, sid: string, scripts: { event: string; script: string }[] = []): PlugFire[] {
  const by = new Map<string, PlugFire>()
  for (const line of text.split('\n')) {
    if (!line.includes(sid)) continue
    const j = jsonOr<{ plug?: string; session_id?: string; chars?: number; ts?: string; lifecycle?: string }>(line, {})
    if (j.session_id !== sid || !j.plug) continue
    const found = scriptFor(j.plug, scripts)
    const row = by.get(j.plug) ?? { plug: j.plug, fired: 0, chars: 0, last: 0, event: found?.event ?? j.lifecycle ?? 'n/a', script: found?.script ?? 'n/a' }
    row.fired += 1
    row.chars += typeof j.chars === 'number' ? j.chars : 0
    const at = j.ts ? Date.parse(j.ts) : NaN
    if (Number.isFinite(at) && at > row.last) row.last = at
    by.set(j.plug, row)
  }
  return [...by.values()].sort((a, b) => b.chars - a.chars || b.fired - a.fired)
}

// Characters to tokens, the usual rough four to one.
export const estTokens = (chars: number) => Math.round(chars / 4)

// Rows as aligned columns: each column as wide as its widest cell, two spaces
// apart, every row hard-cut at the pane width. The header comes first.
export function alignRows(head: string[], rows: string[][], width: number): string[] {
  const all = [head, ...rows]
  const widths = head.map((_, c) => Math.max(...all.map(r => (r[c] ?? '').length)))
  return all.map(r => cut(r.map((cell, c) => (c === head.length - 1 ? cell : cell.padEnd(widths[c]!))).join('  ').trimEnd(), width))
}

// The context tab. Every figure from the engine's breakdown is an estimate, so
// each is drawn with a `~`; the real total comes from session.measure.

export const BAR_COLS = 30
const BAR_FULL = '█'

// A block bar scaled so the whole window is BAR_COLS wide; a nonzero slice is
// at least one block so it never vanishes.
export function blockBar(tokens: number, window: number, cols = BAR_COLS): string {
  if (tokens <= 0 || window <= 0) return ''
  return BAR_FULL.repeat(Math.min(cols, Math.max(1, Math.round((tokens / window) * cols))))
}

export const sharePct = (tokens: number, window: number) => (window > 0 ? Math.round((tokens / window) * 100) + '%' : 'n/a')

// One row per engine category, in the engine's order. Only `used` rows get a bar;
// a `deferred` row is outside the window, so it has no share.
export function contextCategoryRows(b: CtxBreakdown): string[][] {
  const window = b.rawMaxTokens
  return (b.categories ?? []).map(c => [
    c.name + (c.kind === 'deferred' && !/deferred/i.test(c.name) ? ' (deferred)' : ''),
    '~' + human(c.tokens),
    c.kind === 'deferred' ? '-' : sharePct(c.tokens, window),
    c.kind === 'used' ? blockBar(c.tokens, window) : '',
  ])
}

// The memory files that weigh most, biggest first.
export function topMemoryFiles(b: CtxBreakdown, n = 5): { path: string; type: string; tokens: number }[] {
  return [...(b.memoryFiles ?? [])].sort((x, y) => y.tokens - x.tokens || x.path.localeCompare(y.path)).slice(0, n)
}

export const OVERVIEW_ITEMS = 4

// The Overview rule: a section is a heading, at most four item lines and a
// pointer to its tab. Over four items, the first three and one line that folds
// the rest into a count.
export function overviewItems<T>(items: T[], fold: (rest: T[]) => string): { shown: T[]; fold: string | null } {
  if (items.length <= OVERVIEW_ITEMS) return { shown: items, fold: null }
  return { shown: items.slice(0, OVERVIEW_ITEMS - 1), fold: fold(items.slice(OVERVIEW_ITEMS - 1)) }
}

export const PICTURE_GROUPS = [
  { key: 'needs_you', title: 'Needs you' },
  { key: 'doing', title: 'Now' },
  { key: 'left', title: 'Left' },
  { key: 'done', title: 'Done' },
] as const

// The script's answer, or null when it is not one, so a failed read never draws an empty session.
export function pictureFrom(text: string): Picture | null {
  const d = jsonOr<Record<string, unknown> | null>(text, null)
  if (!d || typeof d !== 'object' || !PICTURE_GROUPS.every(g => Array.isArray(d[g.key]))) return null
  const items = (v: unknown): PictureItem[] =>
    (v as Record<string, unknown>[]).filter(i => typeof i?.text === 'string' && i.text).map(i => ({ text: String(i.text), ...(i.do ? { do: String(i.do) } : {}) }))
  const done = items(d.done)
  return { headline: String(d.headline ?? ''), needs_you: items(d.needs_you), doing: items(d.doing), left: items(d.left), done, done_count: Number(d.done_count) || done.length, note: String(d.note ?? '') }
}

// The task rows in the order the pane draws them: running first, then blocked,
// then waiting, then finished.
export function taskView(rows: SideTask[]) {
  const live = rows.filter(t => t.status !== 'completed' && t.status !== 'deleted')
  const openIds = new Set(live.map(t => t.id))
  const isBlocked = (t: SideTask) => t.blockedBy.some(id => openIds.has(id))
  const rank = (t: SideTask) => (t.status === 'in_progress' ? 0 : isBlocked(t) ? 1 : 2)
  const ordered = [...live].sort((a, b) => rank(a) - rank(b) || Number(a.id) - Number(b.id)).map(t => ({ ...t, blocked: isBlocked(t) }))
  const finished = rows.filter(t => t.status === 'completed').sort((a, b) => Number(a.id) - Number(b.id)).map(t => ({ ...t, blocked: false }))
  return { done: finished.length, open: live.length, ordered, finished }
}

// Fire counts, one row per week: the same shape no-attribution and owner-rules
// keep in logs/mods/<mod>.json, so one reader serves every mod.

export const LOGS = GCC + '/logs/mods'
export const WEEK_RE = /^\d{4}-W\d{2}$/
export type FireWeeks = Record<string, Record<string, number>>

// The ISO week a moment falls in, such as 2026-W50.
export function isoWeek(ms: number): string {
  const when = new Date(ms)
  const d = new Date(Date.UTC(when.getUTCFullYear(), when.getUTCMonth(), when.getUTCDate()))
  d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay() || 7))
  const week = Math.ceil(((d.getTime() - Date.UTC(d.getUTCFullYear(), 0, 1)) / 86_400_000 + 1) / 7)
  return d.getUTCFullYear() + '-W' + String(week).padStart(2, '0')
}

// What is on file plus what this process counted since its last flush, kept to
// the newest `keep` weeks.
export function mergeFires(base: unknown, deltas: Map<string, number>, week: string, keep = 12): FireWeeks {
  const all: FireWeeks = {}
  if (base && typeof base === 'object') {
    for (const [w, row] of Object.entries(base)) if (row && typeof row === 'object' && !Array.isArray(row)) all[w] = { ...(row as Record<string, number>) }
  }
  const row = (all[week] ??= {})
  for (const [k, n] of deltas) row[k] = (typeof row[k] === 'number' ? row[k]! : 0) + n
  return Object.fromEntries(Object.keys(all).sort().slice(-keep).map(w => [w, all[w]!]))
}

// Peer mail seen on the wire: one row per delivery or send, never its whole text.
export type WireRow = { at: string; dir: 'receive' | 'send'; kind: string; agent: string | null; to?: string; head: string }
export const headOf = (text: string, n = 80) => text.replace(/\s+/g, ' ').trim().slice(0, n)

// Rows added under the week each happened in, a week capped at `cap` rows, and
// the newest `keep` weeks kept.
export function appendWire(base: unknown, rows: WireRow[], cap = 500, keep = 8): Record<string, WireRow[]> {
  const all: Record<string, WireRow[]> = {}
  if (base && typeof base === 'object') {
    for (const [w, list] of Object.entries(base)) if (Array.isArray(list)) all[w] = list as WireRow[]
  }
  for (const r of rows) {
    const w = isoWeek(Date.parse(r.at))
    all[w] = [...(all[w] ?? []), r].slice(-cap)
  }
  return Object.fromEntries(Object.keys(all).sort().slice(-keep).map(w => [w, all[w]!]))
}

// Seat output files, for the parent's report.

// The file a dispatch prompt says the agent writes: of the absolute paths with
// an extension within 200 characters after "write" or "output", the one closest
// to its word. A URL or a bare file name is not one.
// The extension must end the path: in /Users/me/.claude/scripts/ the ".claude" is a folder.
const ABS_FILE = /(?<![\w:./~-])(?:~|\/)[\w.@+%\-/]+\.[A-Za-z0-9]{1,8}\b(?![\w/-]|\.\w)/
export function outputPathIn(prompt: string): string | null {
  // The word must stand alone: "output" inside a path such as .claude/output/x is not
  // an instruction, and reading on from it returned a cut-off path (11 Dec 2026).
  // Closest wins because a brief often says "your output file" well before naming
  // it, and the first path after that mention is usually a source to read.
  let best: { gap: number; path: string } | null = null
  for (const k of prompt.matchAll(/(?<![\w./~-])(?:write|writes|written|output)\b(?![/.\w-])/gi)) {
    const from = k.index! + k[0].length
    const hit = prompt.slice(from, from + 200).match(ABS_FILE)
    if (hit && (!best || hit.index! < best.gap)) best = { gap: hit.index!, path: hit[0] }
  }
  return best ? abs(best.path) : null
}

export function fileSize(n: number): string {
  if (n < 1024) return n + ' B'
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB'
  return (n / 1024 / 1024).toFixed(1) + ' MB'
}

// The mods tab.

const MOD_DOES: Record<string, string> = {
  'gcc-mods': 'band, side pane, paths, wakes',
  'no-attribution': 'blanks commit/PR link text',
  'owner-rules': 'rewrites Artifact tool advice',
  'mod-probe': 'records injected text, no change',
}

// A mod's name: its manifest's, else its folder's.
export function modNameOf(dir: string, manifest: string | null): string {
  return jsonOr<{ name?: string }>(manifest, {}).name || dir.replace(/\/+$/, '').split('/').pop() || dir
}

// One row per loaded mod. Only gcc-mods has an off switch; every other loaded
// mod is on. A log with no week-keyed counts reads n/a, never zero.
export function modRows(inputs: { dir: string; manifest: string | null; log: string | null }[], week: string, selfOn: boolean, self = 'gcc-mods'): ModRow[] {
  return inputs.map(({ dir, manifest, log }): ModRow => {
    const name = modNameOf(dir, manifest)
    const desc = jsonOr<{ description?: string }>(manifest, {}).description ?? ''
    const logged = jsonOr<Record<string, unknown>>(log, {})
    const isWeekly = Object.keys(logged).some(k => WEEK_RE.test(k))
    const now = logged[week]
    const handlers = isWeekly && now && typeof now === 'object'
      ? Object.entries(now as Record<string, unknown>).filter((e): e is [string, number] => typeof e[1] === 'number').map(([k, n]) => ({ name: k, n })).sort((a, b) => b.n - a.n || a.name.localeCompare(b.name))
      : []
    return {
      name,
      state: name === self && !selfOn ? 'OFF' : 'ON',
      does: MOD_DOES[name] ?? (clip(desc.split(/[.,;:]/)[0]!.trim(), 40) || 'n/a'),
      fires: isWeekly ? handlers.reduce((s, h) => s + h.n, 0) : null,
      handlers,
    }
  })
}

// The files tab: every file Claude wrote, edited or named, kept per project in a
// ledger so a /clear or a new session in the same folder still has them.

export const FILES_LEDGER = LOGS + '/gcc-mods-files.json'

export type FileStamp = { at: number; src: FileSrc; n: number; sid: string }
export type Ledger = {
  projects: Record<string, { files: Record<string, FileStamp> }>
  pins: { global: string[]; projects: Record<string, string[]> }
}
export const emptyLedger = (): Ledger => ({ projects: {}, pins: { global: [], projects: {} } })

// How much a source says about a file: a tool wrote it, a tool edited it, a reply
// named it, a person pinned it.
const SRC_RANK: Record<FileSrc, number> = { write: 3, edit: 2, text: 1, pin: 0 }
export const betterSrc = (a: FileSrc, b: FileSrc): FileSrc => (SRC_RANK[a] >= SRC_RANK[b] ? a : b)

const strings = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [])

// What is on file, made safe to use: anything the wrong shape is dropped.
export function normalizeLedger(raw: unknown): Ledger {
  const out = emptyLedger()
  if (!raw || typeof raw !== 'object') return out
  const r = raw as { projects?: unknown; pins?: { global?: unknown; projects?: unknown } }
  if (r.projects && typeof r.projects === 'object') {
    for (const [root, p] of Object.entries(r.projects as Record<string, { files?: unknown }>)) {
      const files: Record<string, FileStamp> = {}
      if (p && typeof p.files === 'object' && p.files) {
        for (const [path, s] of Object.entries(p.files as Record<string, Partial<FileStamp>>)) {
          if (!s || typeof s.at !== 'number') continue
          files[path] = { at: s.at, n: typeof s.n === 'number' ? s.n : 1, src: s.src && s.src in SRC_RANK ? s.src : 'text', sid: typeof s.sid === 'string' ? s.sid : '' }
        }
      }
      out.projects[root] = { files }
    }
  }
  out.pins.global = strings(r.pins?.global)
  if (r.pins?.projects && typeof r.pins.projects === 'object') {
    for (const [root, list] of Object.entries(r.pins.projects as Record<string, unknown>)) out.pins.projects[root] = strings(list)
  }
  return out
}

// Absolute paths in free text, `~/` resolved to the home folder. A path under `/`
// needs two parts (so `/hub` and `/tmp` alone are not files), a URL is never
// one, and a `..` part is refused.
const FILE_PATH_RE = /(^|[\s(\[{'"<`])((?:~\/|\/)(?:[\w.@+%-]+\/)*[\w.@+%-]+)/g
export function pathsIn(text: string, cap = 40): string[] {
  const found: string[] = []
  for (const m of text.matchAll(FILE_PATH_RE)) {
    const raw = (m[2] ?? '').replace(TRAIL_RE, '')
    const parts = raw.replace(/^(~)?\//, '').split('/')
    if (parts.some(p => p === '..' || p === '.' || !p)) continue
    if (!raw.startsWith('~/') && parts.length < 2) continue
    const full = abs(raw)
    if (!found.includes(full)) found.push(full)
    if (found.length >= cap) break
  }
  return found
}

// A path pressed on or typed: absolute, or `~/`, else null.
export const absPathOf = (word: string): string | null => (word.startsWith('/') || word.startsWith('~/') ? abs(word).replace(/\/+$/, '') : null)

// The folder a path or a cwd sits in, as a prefix test that respects `/`.
export const within = (path: string, root: string) => path === root || path.startsWith(root.replace(/\/$/, '') + '/')

// The frontdesk place holding a folder: the longest known place that contains it.
// With no place, the folder is its own project.
export function rootOf(cwd: string, places: Place[]): string {
  const hits = places.filter(p => within(cwd, p.path)).sort((a, b) => b.path.length - a.path.length)
  return hits[0]?.path ?? cwd
}

export function projectName(root: string, places: Place[]): string {
  return places.find(p => p.path === root)?.slug ?? (root.replace(/\/+$/, '').split('/').pop() || root)
}

// GET /api/projects: the places, as slug and folder.
export function placesFrom(body: string): Place[] {
  const j = jsonOr<{ projects?: { slug?: unknown; path?: unknown }[] }>(body, {})
  return (j.projects ?? []).filter(p => typeof p?.slug === 'string' && typeof p?.path === 'string').map(p => ({ slug: p.slug as string, path: abs(p.path as string).replace(/\/+$/, '') }))
}

export type FoundFile = { path: string; root: string; at: number; sid: string; src: FileSrc; soft?: boolean }

// Add what was found to the ledger: one stamp per path under its project, the
// newest 300 files per project and the 40 busiest projects kept.
export function mergeFiles(base: Ledger, found: FoundFile[], cap = 300, keep = 40): Ledger {
  const projects = { ...base.projects }
  for (const f of found) {
    const proj = (projects[f.root] = { files: { ...(projects[f.root]?.files ?? {}) } })
    const had = proj.files[f.path]
    if (had && f.soft) continue
    proj.files[f.path] = had ? { at: Math.max(had.at, f.at), n: had.n + 1, src: betterSrc(had.src, f.src), sid: f.at >= had.at ? f.sid : had.sid } : { at: f.at, n: 1, src: f.src, sid: f.sid }
  }
  const newest = (root: string) => Math.max(0, ...Object.values(projects[root]!.files).map(s => s.at))
  const roots = Object.keys(projects).sort((a, b) => newest(b) - newest(a)).slice(0, keep)
  const trimmed: Ledger['projects'] = {}
  for (const root of roots) {
    const entries = Object.entries(projects[root]!.files).sort((a, b) => b[1].at - a[1].at).slice(0, cap)
    trimmed[root] = { files: Object.fromEntries(entries) }
  }
  return { ...base, projects: trimmed }
}

// A project's files as the tab lists them: every stamp under the project (a
// folder inside a place counts as the place), then the pins that name a file the
// ledger never saw. Pinned first (this project's, then global), the rest newest first.
export function fileRows(ledger: Ledger, root: string): FileRow[] {
  const by = new Map<string, FileRow>()
  for (const [key, proj] of Object.entries(ledger.projects)) {
    if (!within(key, root)) continue
    for (const [path, s] of Object.entries(proj.files)) {
      const had = by.get(path)
      by.set(path, had ? { ...had, at: Math.max(had.at, s.at), n: had.n + s.n, src: betterSrc(had.src, s.src) } : { path, at: s.at, n: s.n, src: s.src, pin: null })
    }
  }
  const mine = new Set(Object.entries(ledger.pins.projects).filter(([key]) => within(key, root)).flatMap(([, list]) => list))
  const global = new Set(ledger.pins.global)
  for (const path of [...mine, ...global]) if (!by.has(path)) by.set(path, { path, at: 0, n: 0, src: 'pin', pin: null })
  const rank = (r: FileRow) => (r.pin === 'project' ? 0 : r.pin === 'global' ? 1 : 2)
  return [...by.values()]
    .map((r): FileRow => ({ ...r, pin: mine.has(r.path) ? 'project' : global.has(r.path) ? 'global' : null }))
    .sort((a, b) => rank(a) - rank(b) || b.at - a.at || a.path.localeCompare(b.path))
}

// The rows a search leaves: every word has to be in the path, any case.
export function filesView(rows: FileRow[], filter: string): FileRow[] {
  const words = filter.toLowerCase().split(/\s+/).filter(Boolean)
  return words.length ? rows.filter(r => words.every(w => r.path.toLowerCase().includes(w))) : rows
}

export type PinScope = 'project' | 'global'

// `/hub pin 3 global`, `/hub pin ~/a b.md`: the scope is the last word when it is
// one, the target is everything before it (a path may hold spaces).
export function parsePinArgs(rest: string): { target: string; scope: PinScope | null } {
  const words = rest.trim().split(/\s+/).filter(Boolean)
  const last = words[words.length - 1]
  const scope = last === 'project' || last === 'global' ? last : null
  return { target: (scope ? words.slice(0, -1) : words).join(' '), scope }
}

export function pinPath(base: Ledger, path: string, scope: PinScope, root: string): Ledger {
  if (scope === 'global') return { ...base, pins: { ...base.pins, global: base.pins.global.includes(path) ? base.pins.global : [...base.pins.global, path] } }
  const list = base.pins.projects[root] ?? []
  return { ...base, pins: { ...base.pins, projects: { ...base.pins.projects, [root]: list.includes(path) ? list : [...list, path] } } }
}

// Which scopes the path was pinned in is returned with the new ledger; scope null clears both.
export function unpinPath(base: Ledger, path: string, scope: PinScope | null, root: string): { ledger: Ledger; was: PinScope[] } {
  const was: PinScope[] = []
  let global = base.pins.global
  const projects: Record<string, string[]> = { ...base.pins.projects }
  if (scope !== 'project' && global.includes(path)) {
    was.push('global')
    global = global.filter(p => p !== path)
  }
  if (scope !== 'global') {
    for (const [key, list] of Object.entries(projects)) {
      if (within(key, root) && list.includes(path)) {
        if (!was.includes('project')) was.push('project')
        projects[key] = list.filter(p => p !== path)
      }
    }
  }
  return { ledger: { ...base, pins: { global, projects } }, was }
}

// A picture, by its file name. A click on one shows it selected in Finder, where it
// can be looked at full size, instead of opening it as a page.
const IMAGE_EXT = '\\.(?:png|jpe?g|gif|webp|heic|tiff?|bmp|svg)'
export const isImagePath = (path: string) => new RegExp(IMAGE_EXT + '$', 'i').test(path)
// Text that may name a picture somewhere, a cheap check before any path work.
export const IMAGE_NAME_RE = new RegExp(IMAGE_EXT + '\\b', 'i')

// A link in a reply that is a file: its absolute path, or null for anything else.
export function pathOfHref(href: string): string | null {
  if (!href.startsWith('file://')) return null
  try {
    const path = decodeURIComponent(href.slice('file://'.length))
    return path.startsWith('/') ? path : null
  } catch {
    return null
  }
}

// A link to one task of a task list, as a reply's `#63` carries it.
export const isTaskPath = (path: string) => /\/tasks\/[^/]+\/\d+\.json$/.test(path)

// `#63` on its own, in plain text or as inline code. `PR #63` and `issue #63` are not
// tasks, and neither is a number inside a link or a code block.
const TASK_REF = /```[\s\S]*?```|\[[^\]\n]*\]\([^)\s]*\)|(?:\b(?:PRs?|pull requests?|issues?|MRs?)\s+)`?#\d+(?:(?:\s*(?:,|and|or|&)\s*)`?#\d+)*|(^|[\s(,/·:;"'*])(`?)#(\d{1,4})\2(?![\w#-])/gi
export const taskIdsIn = (text: string): string[] => [...new Set([...text.matchAll(TASK_REF)].flatMap(m => (m[3] ? [m[3]] : [])))]
export const linkTaskIds = (text: string, store: string, known: Set<string>): string =>
  text.replace(TASK_REF, (all: string, lead: string | undefined, _tick: string, id: string | undefined) => (id && known.has(id) ? (lead ?? '') + '[#' + id + '](' + linkFor(store + '/' + id + '.json') + ')' : all))

export type TaskCard = { id: string; state: string; title: string; notes: string; waits: string[] }
const TASK_STATE: Record<string, string> = { pending: 'Not started', in_progress: 'In progress', completed: 'Done' }

// One task in words, from its file; `titles` names the tasks it waits for.
export function taskCard(raw: string | null, titles: Record<string, string> = {}): TaskCard | null {
  const j = jsonOr<Record<string, any> | null>(raw, null)
  if (!j || j.id === undefined) return null
  const waits = (Array.isArray(j.blockedBy) ? j.blockedBy : []).map((id: unknown) => '#' + id + (titles[String(id)] ? ' ' + titles[String(id)] : ''))
  if (typeof j.metadata?.blocked === 'string') waits.push(j.metadata.blocked)
  const isOpen = j.status !== 'completed'
  return { id: String(j.id), state: isOpen && waits.length ? 'Waiting' : (TASK_STATE[String(j.status)] ?? 'State unknown'), title: String(j.subject ?? ''), notes: String(j.description ?? '').trim(), waits: isOpen ? waits : [] }
}

// A file as a tool row names it: relative inside the session's folder, else from home.
function fileLinkIn(path: string, cwd: string): { link: string; href: string } {
  const full = path.startsWith('/') || path.startsWith('~') ? abs(path) : cwd + '/' + path
  const name = within(full, cwd) && full !== cwd ? full.slice(cwd.replace(/\/$/, '').length + 1) : tilde(full)
  const href = linkFor(full)
  return { link: '[' + name.replace(/([\\[\]*_`])/g, '\\$1') + '](' + href + ')', href }
}

const ROW_NAME: Record<string, string> = { Write: 'Write', Edit: 'Update', NotebookEdit: 'Edit Notebook', Read: 'Read' }

// The row of a tool that works on one file, or null when its input names none.
export function fileRowOf(tool: string, input: unknown, cwd: string): { text: string; href: string } | null {
  const i = (input ?? {}) as { file_path?: unknown; notebook_path?: unknown; offset?: unknown; limit?: unknown; pages?: unknown }
  const path = i.file_path ?? i.notebook_path
  if (typeof path !== 'string' || !path) return null
  const { link, href } = fileLinkIn(path, cwd)
  const from = typeof i.offset === 'number' ? i.offset : 1
  const part = typeof i.pages === 'string' ? ' · pages ' + i.pages : typeof i.limit === 'number' ? ' · lines ' + from + '-' + (from + i.limit - 1) : from > 1 ? ' · from line ' + from : ''
  return { text: '**' + (ROW_NAME[tool] ?? tool) + '**(' + link + part + ')', href }
}

// One row per file an agent sent.
export function sentFileRows(output: unknown, cwd: string): { text: string; href: string }[] {
  const files = ((output ?? {}) as { attachments?: { path?: unknown; size?: unknown; isImage?: unknown; upload_error?: unknown }[] }).attachments
  if (!Array.isArray(files)) return []
  return files.flatMap(f => {
    if (typeof f.path !== 'string' || !f.path) return []
    const { link, href } = fileLinkIn(f.path, cwd)
    const size = typeof f.size === 'number' ? ' (' + fileSize(f.size) + ')' : ''
    return [{ text: '› ' + link + size + (f.upload_error ? ' · upload failed' : ''), href }]
  })
}


// The desk tab. GET /api/waiting holds answered cards (replies), questions asked
// of the owner, cards no project claims, and cards an agent says wait on the owner.
// Times from the desk are in seconds.

type RawCard = { id?: unknown; ref?: unknown; state?: unknown; project?: unknown; text?: unknown; updated?: unknown; created?: unknown }

const deskCard = (c: RawCard | undefined, state: string, head: unknown, at: unknown, fallbackId: string): DeskCard => ({
  id: typeof c?.id === 'string' ? c.id : fallbackId,
  ref: typeof c?.ref === 'number' ? c.ref : null,
  state,
  project: typeof c?.project === 'string' ? c.project : '',
  head: headOf(typeof head === 'string' ? head : '', 90),
  at: typeof at === 'number' ? (at > 1e12 ? at : at * 1000) : 0,
})

export function waitingCards(body: string): DeskCard[] {
  const j = jsonOr<{ replies?: { card?: RawCard; last?: { body?: unknown } | null }[]; asks?: { msgId?: unknown; from?: unknown; body?: unknown; ts?: unknown }[]; unsorted?: RawCard[]; gates?: RawCard[] }>(body, {})
  return [
    ...(j.replies ?? []).filter(r => r?.card?.state === 'answered').map(r => deskCard(r.card, 'answered', r.last?.body ?? r.card?.text, r.card?.updated, 'reply')),
    ...(j.asks ?? []).map(a => ({ ...deskCard(undefined, 'asked', a?.body, a?.ts, String(a?.msgId ?? 'ask')), project: typeof a?.from === 'string' ? a.from : '' })),
    ...(j.unsorted ?? []).map(c => deskCard(c, 'unsorted', c?.text, c?.updated, 'unsorted')),
    ...(j.gates ?? []).map(c => deskCard(c, 'gate', c?.text, c?.updated, 'gate')),
  ]
}

// GET /api/recent: the desk's newest events, each named by what happened.
export function recentCards(body: string, cap = 12): DeskCard[] {
  const j = jsonOr<{ recent?: { card?: RawCard; kind?: unknown; body?: unknown; ts?: unknown }[] }>(body, {})
  return (j.recent ?? []).slice(0, cap).map(r => deskCard(r.card, typeof r.kind === 'string' ? r.kind : 'event', r.body ?? r.card?.text, r.ts, 'recent'))
}

// The inbox tab: the mail this session can see, unread first and newest first,
// then what it already saw, then what it sent.
export type MailRow = { state: 'new' | 'seen' | 'sent'; from: string; kind: string; at: number; head: string }
export function mailRows(mail: Mail): MailRow[] {
  const rows = mail.messages.map((m): MailRow => ({ state: m.isRead ? 'sent' : isNewMail(m, mail.enabledAt) ? 'new' : 'seen', from: m.from, kind: m.kind, at: m.at, head: m.head ?? '' }))
  const rank = { new: 0, seen: 1, sent: 2 }
  return rows.sort((a, b) => rank[a.state] - rank[b.state] || b.at - a.at)
}
