// Drives the surfaces (band, side pane, status line, wakes, path links) with the
// engine beneath answered from memory: a fixed clock, canned output for the gcc
// commands, a prompt box modelled as text plus a cursor, and quiet side effects.

import type { On } from 'claude-code'
import { describe, expect, mock, test } from 'claude-code/testing'

import { deskWords } from './desk'
import { FILES_LEDGER, fileRows, filesView, isoWeek, modRows, normalizeLedger, outputPathIn, pathOfHref, pathsIn, linkFor } from './lib'

const NOW = 1_790_000_000_000
// The mod starts off by default; most tests drive it on.
const ON = { options: { startOn: true } }
const CWD = '/Users/alcatraz627/.claude'
const DP = CWD + '/assets/decision-pages'
const CKPT = CWD + '/_20261015-probe-aa.claude.md'
const ok = (stdout: string) => ({ value: { exitCode: 0, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } })
const miss = { value: { exitCode: 3, stdout: '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }

const goalJson = (gate: unknown, readyRows = 0) =>
  JSON.stringify({
    goals: [
      {
        id: 'g1',
        outcome: 'The band offers what waits',
        accept: [
          { id: 'a1', kind: 'functional', text: 'views render', status: 'proven' },
          { id: 'a2', kind: 'reviewed', text: 'owner reads it', status: 'open' },
        ],
        tasks: [
          { id: '1', subject: 'gated row', state: 'owner-gate', gate, blocked_by: [] },
          ...Array.from({ length: readyRows }, (_, i) => ({ id: 'r' + i, subject: 'ready row', state: 'todo', gate: null, blocked_by: [] })),
        ],
      },
    ],
  })

type World = {
  toasts: string[]
  fills: { text: string; mode: string }[]
  copies: string[]
  submitted: string[]
  commands: string[]
  rendered: string[]
  statuses: (string | undefined)[]
  runs: string[][]
  // Transcript lines the mod logged, what the creation-box gate's --show answers, and the stdin it was given.
  logs: string[]
  boxes: () => string
  stdins: string[]
  // The --mark calls the mod made, with how many boxes had been logged by then.
  marks: { argv: string[]; logged: number }[]
  box: { text: string; cursor: number }
  files: Record<string, string>
  exists: Set<string>
  pathPy: () => ReturnType<typeof ok>
  resolve: () => ReturnType<typeof ok> | typeof miss
  inbox: () => string
  store: Record<string, unknown>
  storeSets: string[]
  storeDeletes: string[]
  dirs: Record<string, { name: string; kind: 'file' | 'dir' }[]>
  opens: Record<string, unknown>[]
  listed: string[]
  closes: string[]
  taskStore: string | null
  // What scripts/goals/session_status.py answers; empty is a read that failed.
  picture: (isCached: boolean) => string
  mcp: string
  // What scripts/pr-links/pr_links.py answers for the text it is given.
  prLinks: (text: string) => string
  ledger: string
  plugins: Record<string, boolean>
  hooks: Record<string, unknown>
  usage: unknown
  usageAsks: unknown[]
  focuses: string[]
  // The frontdesk: what GET /api/waiting answers, how it fails, and what was asked.
  deskBody: () => string
  deskFail: string | null
  deskAsks: { url: string; method?: string; body?: unknown }[]
  writes: Record<string, string>
  // The mods this session loads (CLAUDE_CODE_PLUGIN_DIRS), the byte size of a file stat answers, and how stat fails.
  env: Record<string, string>
  sizes: Record<string, number>
  statFail: string | null
  envFail: boolean
  agents: number
  // What GET /api/recent and /api/projects answer.
  recentBody: () => string
  projectsBody: () => string
}

const DESK_PORT_FILE = '/Users/alcatraz627/.frontdesk/port'
const HOME_LOGS = '/Users/alcatraz627/.claude/logs/mods'
const deskCard = (state: string, ref = 1) => ({ card: { id: 'c' + ref, ref, state }, last: null, thread: [] })
const deskBody = (...states: string[]) => JSON.stringify({ replies: states.map((s, i) => deskCard(s, i + 1)), asks: [], unsorted: [], gates: [], hints: {} })

function world(on: On) {
  const w: World = {
    toasts: [], fills: [], copies: [], submitted: [], commands: [], rendered: [], statuses: [], runs: [], logs: [], boxes: () => '{"boxes": []}', stdins: [], marks: [],
    box: { text: '', cursor: 0 }, files: {}, exists: new Set(),
    pathPy: () => ok(goalJson('USER: pick one')),
    resolve: () => miss,
    inbox: () => '{"messages":[]}',
    store: {}, storeSets: [], storeDeletes: [], dirs: {}, opens: [], listed: [], closes: [],
    taskStore: null, picture: () => '', mcp: '', prLinks: text => text, ledger: '', plugins: {}, hooks: {}, usage: undefined, usageAsks: [], focuses: [],
    deskBody: () => deskBody(), deskFail: null, deskAsks: [], writes: {},
    env: {}, sizes: {}, statFail: null, envFail: false, agents: 0,
    recentBody: () => JSON.stringify({ recent: [] }), projectsBody: () => JSON.stringify({ projects: [] }),
  }
  // A desk that is running and has nothing waiting, unless a test says otherwise.
  w.files[DESK_PORT_FILE] = '5127\n'
  on('http.fetch', ($, e) => {
    w.deskAsks.push({ url: e.url, method: e.init?.method, body: e.init?.body })
    if (w.deskFail) throw new Error(w.deskFail)
    const route = e.url.replace(/^http:\/\/127\.0\.0\.1:\d+/, '')
    const text = route === '/api/recent' ? w.recentBody() : route === '/api/projects' ? w.projectsBody() : w.deskBody()
    return { value: { status: 200, ok: true, headers: {}, text } }
  })
  on('fs.write', ($, e) => {
    const path = String((e as { path?: string }).path ?? '')
    w.writes[path] = String((e as { text?: string }).text ?? '')
    // A file written is a file read back, so a log merges with what an earlier flush left.
    w.files[path] = w.writes[path]
    return { value: undefined }
  })
  on('env.get', ($, e) => {
    if (w.envFail) throw new Error('env unavailable')
    return { value: w.env[e.name] }
  })
  on('fs.stat', ($, e) => {
    const path = String((e as { path?: string }).path ?? '')
    if (w.statFail) throw new Error('stat failed: ' + w.statFail)
    return { value: { kind: 'file' as const, size: w.sizes[path] ?? 0, mtimeMs: NOW, isLink: false } }
  })
  // The engine beneath a seat's spawn and report, and beneath peer mail.
  on('agent.spawn', () => ({ model: 'sonnet', agentId: 'ag-' + ++w.agents }))
  on('agent.report', ($, e) => ({ text: e.text }))
  on('session.receive', ($, e) => ({ text: e.text }))
  on('session.send', () => ({ isDelivered: true as const }))
  on('turn.complete', () => ({ text: '' }))
  const clock = mock.clock(on, { now: NOW })
  on('session.start', ($, e) => ({ cwd: e.cwd }))
  on('command.register', ($, e) => ({ value: { command: (e as { name?: string }).name ?? '' } }))
  on('command.run', ($, e) => {
    w.commands.push('/' + e.command + ' ' + e.args)
    return {}
  })
  on('session.measure', () => ({ changed: [] }))
  on('classic.SessionStart', () => ({}))
  on('session.end', ($, e) => ({ sessionId: e.sessionId }))
  on('classic.Stop', () => {
    // The settings hooks beneath, so a test can see what ran before them.
    w.runs.push(['<settings Stop hooks>'])
    return {}
  })
  on('ui.toast', ($, e) => {
    w.toasts.push(e.text)
    return { value: undefined }
  })
  on('ui.status', ($, e) => {
    w.statuses.push((e as { text?: string }).text)
    return { value: undefined }
  })
  on('ui.log', ($, e) => {
    w.logs.push(String((e as { text?: string }).text ?? ''))
    return { value: undefined }
  })
  on('ui.copy', ($, e) => {
    w.copies.push(e.text)
    return { value: { isCopied: true } }
  })
  on('ui.invalidate', () => ({ value: undefined }))
  on('prompt.read', () => ({ value: { ...w.box } }))
  on('prompt.fill', ($, e) => {
    w.fills.push({ text: e.text, mode: String((e as { mode?: string }).mode ?? 'replace') })
    return { isFilled: true }
  })
  on('prompt.submit', ($, e) => {
    w.submitted.push(e.text)
    return { text: e.text }
  })
  on('session.cwd', () => ({ value: CWD }))
  on('session.id', () => ({ value: 'test-session-0001' }))
  on('fs.exists', ($, e) => ({ value: w.exists.has(String((e as { path?: string }).path ?? '')) }))
  on('fs.list', ($, e) => {
    const dir = String((e as { path?: string }).path ?? '')
    w.listed.push(dir)
    return { value: (w.dirs[dir] ?? []).map(f => ({ ...f, size: 0, mtimeMs: NOW, isLink: false })) }
  })
  on('store.keys', () => ({ value: Object.keys(w.store) }))
  on('store.get', ($, e) => ({ value: w.store[e.key] }))
  on('store.set', ($, e) => {
    w.store[e.key] = e.value
    w.storeSets.push(e.key)
    return { value: undefined }
  })
  on('store.delete', ($, e) => {
    delete w.store[e.key]
    w.storeDeletes.push(e.key)
    return { value: undefined }
  })
  on('ui.open', ($, e) => {
    w.opens.push({ ...(e as unknown as Record<string, unknown>) })
    return { value: { isPlaced: true } }
  })
  on('ui.close', ($, e) => {
    w.closes.push(e.id)
    return { value: undefined }
  })
  on('settings.read', () => ({ value: { enabledPlugins: w.plugins, hooks: w.hooks } }))
  on('session.usage', ($, e) => {
    w.usageAsks.push((e as { breakdown?: unknown }).breakdown)
    if (w.usage === undefined) throw new Error('no usage')
    return { value: w.usage as any }
  })
  on('ui.focus', ($, e) => {
    w.focuses.push(String((e as { key?: string }).key ?? ''))
    return {}
  })
  on('fs.read', ($, e) => ({ value: w.files[String((e as { path?: string }).path ?? '')] ?? '' }))
  on('process.run', ($, e) => {
    w.runs.push([...e.argv])
    const argv = e.argv.join(' ')
    if (argv.includes('path.py')) return w.pathPy()
    if (argv.includes('creation-box-stop.py --show')) {
      w.stdins.push(String(e.init?.stdin ?? ''))
      return ok(w.boxes())
    }
    if (argv.includes('creation-box-stop.py --mark')) {
      w.marks.push({ argv: [...e.argv], logged: w.logs.length })
      return ok('')
    }
    if (argv.includes('resolve.sh')) return w.resolve()
    if (argv.includes('pr_links.py')) return ok(w.prLinks(String(e.init?.stdin ?? '')))
    if (argv.includes('claude-ipc peers')) return ok('{"peers":[]}')
    if (argv.includes('claude-ipc inbox')) return ok(w.inbox())
    if (argv.includes('decision-page.sh band')) {
      // Behaves like the script: one slug per line in the band's dismiss list.
      const [verb, slug] = e.argv.slice(-2)
      const f = DP + '/.band-dismissed.txt'
      const have = (w.files[f] ?? '').split('\n').filter(Boolean)
      w.files[f] = (verb === 'dismiss' ? [...new Set([...have, slug])] : have.filter(s => s !== slug)).join('\n') + '\n'
      return ok((verb === 'dismiss' ? 'dismissed from the bar: ' : 'back on the bar: ') + slug + '\n')
    }
    if (argv.includes('echo $PPID')) return ok('4242\n')
    if (argv.startsWith('id -u')) return ok('501\n')
    if (argv.includes('task.sh store')) return w.taskStore ? ok(w.taskStore + '\n') : miss
    if (argv.includes('session_status.py')) return ok(w.picture(argv.includes('--cached')))
    if (argv.includes('mcp list')) return ok(w.mcp)
    if (argv.startsWith('tail ')) return ok(w.ledger)
    return ok('')
  })
  on('ui.render', ($, e) => {
    const text = (e as { props?: { text?: unknown } }).props?.text
    if (typeof text === 'string') w.rendered.push(text)
    return $.ui.resolve(e).Box({ children: [] })
  })
  return Object.assign(w, { clock })
}

type W = ReturnType<typeof world>

const BAND_PROPS = { hasSurvey: false, isWorking: false, maxRows: 6, bodyColumns: 120, scroll: { offset: 0, bodyRows: 6 }, view: {} }
const mountBand = ($: any, surface: 'terminal' | 'desktop' = 'terminal') => $.ui.mount({ plugin: 'gcc-mods', surface, component: 'AbovePrompt', props: BAND_PROPS })

function withCheckpoint(w: World) {
  w.resolve = () => ok(JSON.stringify({ name: 'probe-aa', checkpoint_path: CKPT, ts: new Date(NOW - 600_000).toISOString(), summary: 'the probe session' }))
  w.exists.add(CKPT)
}

function withPage(w: World) {
  w.files[DP + '/.pending.txt'] = 'pg\n'
  w.files[DP + '/pg/config.json'] = JSON.stringify({ title: 'My page', origin: { project: CWD, session: 'me' }, decisions: [{ id: 'D1' }, { id: 'D2' }] })
}

describe('off by default', () => {
  test('a new session draws nothing, says nothing, and runs nothing', async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    await $.classic.SessionStart({ source: 'clear' })
    const band = await mountBand($)
    expect(await band.find({ key: 'cu-load' })).toBeUndefined()
    expect(w.toasts).toEqual([])
    expect(w.runs).toEqual([])
  })

  test('/hub on turns it on; /hub off silences it again', async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    await $.classic.SessionStart({ source: 'startup' })
    await $.command.run({ command: 'hub', args: 'on' } as any)
    expect(w.toasts.some(t => t.includes('on for this session'))).toBe(true)
    expect(w.runs.some(a => a.join(' ').includes('path.py'))).toBe(true)
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeDefined()
    await $.command.run({ command: 'hub', args: 'off' } as any)
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeUndefined()
  })

  test('the startOn switch turns it on for every session', ON, async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    await $.classic.SessionStart({ source: 'clear' })
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeDefined()
  })
})

describe('the band', () => {
  for (const surface of ['terminal', 'desktop'] as const) {
    test('after a clear it offers the checkpoint, and load runs /catchup on it, on ' + surface, ON, async ($, on) => {
      const w = world(on)
      withCheckpoint(w)
      await $.classic.SessionStart({ source: 'clear' })
      const band = await mountBand($, surface)
      expect(await band.find({ text: /probe-aa/ })).toBeDefined()
      await band.press({ key: 'cu-load' })
      expect(w.commands).toEqual(['/catchup ' + CKPT])
      expect(w.submitted).toEqual([])
    })
  }

  test('a pending decision page for this folder shows with its link, ahead of the checkpoint', ON, async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    withPage(w)
    await $.classic.SessionStart({ source: 'clear' })
    const band = await mountBand($)
    expect(await band.find({ text: /My page/ })).toBeDefined()
    expect(await band.find({ text: /2 calls drafted for you/ })).toBeDefined()
    expect((await band.find({ type: 'Link' }))?.props.href).toBe('http://localhost:5106/dp/pg/')
    expect(await band.findAll({ type: 'Text', text: /localhost/ })).toEqual([])
    expect(await band.find({ key: 'cu-load' })).toBeUndefined()
  })

  test('a page cleared from the ledger without an answer file leaves the band', ON, async ($, on) => {
    const w = world(on)
    withPage(w)
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await $.classic.SessionStart({ source: 'startup' })
    expect(await (await mountBand($)).find({ text: /My page/ })).toBeDefined()
    // Answered by paste and cleared with `pending clear`: no answer file, no log row.
    w.files[DP + '/.pending.txt'] = ''
    await w.clock.advance(61_000)
    expect(await (await mountBand($)).find({ text: /My page/ })).toBeUndefined()
  })

  test("another project's page stays off the band, scoped like the checkpoint", ON, async ($, on) => {
    const w = world(on)
    w.files[DP + '/.pending.txt'] = 'other\n'
    w.files[DP + '/other/config.json'] = JSON.stringify({ title: 'Their page', origin: { project: '~/Code/elsewhere', session: 'them' }, decisions: [{ id: 'D1' }] })
    await $.classic.SessionStart({ source: 'startup' })
    expect(await (await mountBand($)).find({ text: /Their page/ })).toBeUndefined()
  })

  test("two pages for this folder: the first shows, says how many more wait, and links to them all", ON, async ($, on) => {
    const w = world(on)
    withPage(w)
    w.files[DP + '/.pending.txt'] = 'pg\npg2\nother\n'
    w.files[DP + '/pg2/config.json'] = JSON.stringify({ title: 'My second page', origin: { project: CWD, session: 'me' }, decisions: [{ id: 'D1' }] })
    w.files[DP + '/other/config.json'] = JSON.stringify({ title: 'Their page', origin: { project: '~/Code/elsewhere', session: 'them' }, decisions: [{ id: 'D1' }] })
    await $.classic.SessionStart({ source: 'startup' })
    const band = await mountBand($)
    expect(await band.find({ text: /My page/ })).toBeDefined()
    expect(await band.find({ text: /1 more waiting/ })).toBeDefined()
    expect((await band.find({ type: 'Link' }))?.props.href).toBe('http://localhost:5106/?view=decisions')
  })

  test('/hub dismiss takes the shown page off the band for good; /hub restore brings it back', ON, async ($, on) => {
    const w = world(on)
    withPage(w)
    await $.classic.SessionStart({ source: 'startup' })
    expect(await (await mountBand($)).find({ text: /My page/ })).toBeDefined()
    const said = await $.command.run({ command: 'hub', args: 'dismiss' } as any)
    expect(JSON.stringify(said)).toContain('dismissed from the bar: pg')
    expect(w.runs.some(a => a.join(' ').includes('decision-page.sh band dismiss pg'))).toBe(true)
    expect(await (await mountBand($)).find({ text: /My page/ })).toBeUndefined()
    // The ledger still holds it: dismissing is not answering.
    expect(w.files[DP + '/.pending.txt']).toContain('pg')
    await $.command.run({ command: 'hub', args: 'restore pg' } as any)
    expect(await (await mountBand($)).find({ text: /My page/ })).toBeDefined()
  })

  test('/hub dismiss with nothing on the band says so and runs nothing', ON, async ($, on) => {
    const w = world(on)
    await $.classic.SessionStart({ source: 'startup' })
    const said = await $.command.run({ command: 'hub', args: 'dismiss' } as any)
    expect(JSON.stringify(said)).toContain('no decision page is on the bar')
    expect(w.runs.some(a => a.join(' ').includes('decision-page.sh band'))).toBe(false)
  })

  test('owed reads point at /tasks now when nothing else applies', ON, async ($, on) => {
    world(on)
    await $.classic.SessionStart({ source: 'clear' })
    // a2 open and reviewed, plus one gated row whose gate is an object.
    const band = await mountBand($)
    expect(await band.find({ text: /2 reads owed by you/ })).toBeDefined()
    expect(await band.find({ text: /\/tasks now/ })).toBeDefined()
  })

  test('a gate written as an object still counts, in the band and the status line', ON, async ($, on) => {
    const w = world(on)
    w.pathPy = () => ok(goalJson({ text: 'USER: pick the display', do: 'Agent pick: a count' }))
    await $.classic.SessionStart({ source: 'clear' })
    expect(await (await mountBand($)).find({ text: /2 reads owed/ })).toBeDefined()
    expect(w.statuses.at(-1)).toContain('2 gates')
  })

  test('a stop with agent-ready rows open offers continue, and continue submits the queue prompt', ON, async ($, on) => {
    const w = world(on)
    w.pathPy = () => ok(goalJson(null, 2))
    await $.classic.SessionStart({ source: 'startup' })
    await $.classic.Stop({ last_assistant_message: 'paused' } as any)
    const band = await mountBand($)
    expect(await band.find({ text: /stopped with 2 agent-ready rows open/ })).toBeDefined()
    await band.press({ key: 'idle-continue' })
    expect(w.submitted.at(-1)).toContain('queue-run.sh next')
    expect(w.submitted.at(-1)).not.toContain('left.py')
  })

  test('hide band hides it until /hub band', ON, async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    await $.classic.SessionStart({ source: 'clear' })
    await (await mountBand($)).press({ key: 'band-hide' })
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeUndefined()
    await $.command.run({ command: 'hub', args: 'band' } as any)
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeDefined()
  })
})

describe('the resume offer is for the first turns only', () => {
  test('it shows for three finished turns, then leaves the band', ON, async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    await $.classic.SessionStart({ source: 'clear' })
    for (let t = 0; t < 3; t++) {
      expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeDefined()
      await $.classic.Stop({ last_assistant_message: 'turn ' + t } as any)
    }
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeUndefined()
  })

  test("this session's own snapshot is never offered as a resume", ON, async ($, on) => {
    const w = world(on)
    // The world's session id is test-session-0001, so its short id is test-ses.
    const own = CWD + '/_precompact-test-ses.claude.md'
    w.resolve = () => ok(JSON.stringify({ name: 'precompact-test-ses', checkpoint_path: own, ts: new Date(NOW - 60_000).toISOString() }))
    w.exists.add(own)
    await $.classic.SessionStart({ source: 'clear' })
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeUndefined()
  })
})

describe('skip on every band row', () => {
  test('skipping a decision page hides it for this session only and keeps it pending', ON, async ($, on) => {
    const w = world(on)
    withPage(w)
    await $.classic.SessionStart({ source: 'startup' })
    const band = await mountBand($)
    expect(((await band.find({ key: 'skip-decide' })) as any)?.props.label).toBe('⏭ skip')
    await band.press({ key: 'skip-decide' })
    expect(await (await mountBand($)).find({ text: /My page/ })).toBeUndefined()
    expect(w.files[DP + '/.pending.txt']).toContain('pg')
    expect(w.files[DP + '/.band-dismissed.txt'] ?? '').not.toContain('pg')
    await $.classic.SessionStart({ source: 'clear' })
    expect(await (await mountBand($)).find({ text: /My page/ })).toBeDefined()
  })

  test('every button the band draws leads with an emoji', ON, async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    await $.classic.SessionStart({ source: 'clear' })
    const labels = ((await (await mountBand($)).findAll({ type: 'Button' })) as any[]).filter(b => b.key !== 'band-hide').map(b => String(b.props.label))
    expect(labels.length).toBeGreaterThan(2)
    for (const l of labels) expect(l).toMatch(/^\p{Extended_Pictographic}/u)
  })
})

describe('keys and the prompt box', () => {
  test('no Button the band draws carries a hotkey, in any of its states', ON, async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    w.pathPy = () => ok(goalJson(null, 1))
    await $.classic.SessionStart({ source: 'clear' })
    const states: unknown[][] = []
    const band = await mountBand($)
    states.push(await band.findAll({ type: 'Button' }))
    await band.press({ key: 'skip-resume' })
    await $.classic.Stop({ last_assistant_message: 'paused' } as any)
    const idle = await mountBand($)
    expect(await idle.find({ key: 'idle-continue' })).toBeDefined()
    states.push(await idle.findAll({ type: 'Button' }))
    const buttons = states.flat() as { key?: string; props: Record<string, unknown> }[]
    expect(buttons.length).toBeGreaterThan(3)
    expect(buttons.filter(b => b.props.hotkey !== undefined).map(b => b.key)).toEqual([])
  })

  test('the core-dump button inserts at the cursor over a long draft, never replacing or diverting it', ON, async ($, on) => {
    const w = world(on)
    w.pathPy = () => ok(JSON.stringify({ goals: [] }))
    w.box = { text: 'a long prompt the owner is still writing', cursor: 7 }
    await $.classic.SessionStart({ source: 'startup' })
    await $.session.measure({ context: { percent: 72 }, rateLimits: [], cost: {} } as any)
    const band = await mountBand($)
    expect(await band.find({ text: 'context 72% used' })).toBeDefined()
    await band.press({ key: 'dump' })
    expect(w.fills).toEqual([{ text: '/core-dump ', mode: 'insert' }])
    expect(w.copies).toEqual([])
  })
})

describe('wakes', () => {
  test('an answered decision page wakes an idle session once, naming the read command', ON, async ($, on) => {
    const w = world(on)
    withPage(w)
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await $.classic.SessionStart({ source: 'startup' })
    await $.classic.Stop({ last_assistant_message: 'waiting on the page' } as any)
    w.exists.add(DP + '/pg/.answer.json')
    await w.clock.advance(61_000)
    await w.clock.advance(61_000)
    const wakes = w.submitted.filter(t => t.includes('decision-page.sh answer pg'))
    expect(wakes.length).toBe(1)
  })

  test('a page whose answer another agent already read leaves the band without a wake', ON, async ($, on) => {
    const w = world(on)
    withPage(w)
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await $.classic.SessionStart({ source: 'startup' })
    expect(await (await mountBand($)).find({ text: /My page/ })).toBeDefined()
    await $.classic.Stop({ last_assistant_message: 'waiting on the page' } as any)
    // Read with --consume elsewhere: the answer file is gone, the ledger is
    // cleared, and only the answers log remembers it.
    w.files[DP + '/.pending.txt'] = ''
    w.files[DP + '/answers.jsonl'] = JSON.stringify({ slug: 'pg', project: CWD, ts: '2026-10-19T00:00:00Z' }) + '\n'
    await w.clock.advance(61_000)
    await w.clock.advance(61_000)
    expect(await (await mountBand($)).find({ text: /My page/ })).toBeUndefined()
    expect(w.submitted.filter(t => t.includes('decision-page.sh answer pg'))).toEqual([])
  })
})

describe('paths', () => {
  test('a home path in a reply becomes a clickable absolute link with the period outside it', ON, async ($, on) => {
    const w = world(on)
    await $.classic.SessionStart({ source: 'startup' })
    const m = await $.ui.mount({ plugin: 'gcc-mods', surface: 'terminal', component: 'AssistantMessage', props: { text: 'Wrote ~/.claude/notes/x.md.' } as any })
    expect((await m.find({ type: 'Markdown' }))?.props.text).toBe('Wrote [~/.claude/notes/x.md](file:///Users/alcatraz627/.claude/notes/x.md).')
  })

  test('a pull request in a reply becomes a link, asked about once however often the reply is drawn', ON, async ($, on) => {
    const w = world(on)
    w.prLinks = text => text.replace('hub #71', '[hub #71](https://github.com/acme/hub/pull/71)')
    await $.classic.SessionStart({ source: 'startup' })
    const draw = async (text: string) => (await (await $.ui.mount({ plugin: 'gcc-mods', surface: 'terminal', component: 'AssistantMessage', props: { text } as any })).find({ type: 'Markdown' }))?.props.text
    const text = 'Merged hub #71, notes in ~/.claude/notes/x.md'
    expect(await draw(text)).toBe('Merged [hub #71](https://github.com/acme/hub/pull/71), notes in [~/.claude/notes/x.md](file:///Users/alcatraz627/.claude/notes/x.md)')
    await draw(text)
    expect(w.runs.filter(a => a.join(' ').includes('pr_links.py')).length).toBe(1)
    await draw('Nothing to link here.')
    expect(w.runs.filter(a => a.join(' ').includes('pr_links.py')).length).toBe(1)
  })

  test('a markdown or text path opens natively as a file, like any other file', ON, async ($, on) => {
    const w = world(on)
    await $.classic.SessionStart({ source: 'startup' })
    const drawn = async (text: string) => ((await (await $.ui.mount({ plugin: 'gcc-mods', surface: 'terminal', component: 'AssistantMessage', props: { text } as any })).find({ type: 'Markdown' }))?.props.text ?? '') as string
    const out = await drawn('See `~/.claude/notes/plan.txt` and ~/.claude/out/data.json.')
    expect(out).toContain('(file:///Users/alcatraz627/.claude/notes/plan.txt)')
    expect(out).toContain('(file:///Users/alcatraz627/.claude/out/data.json)')
    expect(out).not.toContain('localhost:5106/doc')
    expect(await drawn('Open ~/.claude/docs/GUIDE.markdown.')).toContain('(file:///Users/alcatraz627/.claude/docs/GUIDE.markdown).')
  })
})

describe('mail', () => {
  const MAIL = { options: { startOn: true, mailWake: true } }
  const msg = (state: string | undefined, ts: number, id = 'm1') => ({ id, kind: 'inform', fromAlias: 'other', ts, ...(state ? { deliveryState: state } : {}) })
  const idleSession = async ($: any, w: W) => {
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await $.classic.SessionStart({ source: 'startup' })
    await $.classic.Stop({ last_assistant_message: 'waiting' } as any)
    await w.clock.advance(61_000)
    await w.clock.advance(61_000)
  }
  const mailWakes = (w: World) => w.submitted.filter(t => t.includes('ipc message'))

  test('a surfaced message gives no wake and no mail count', MAIL, async ($, on) => {
    const w = world(on)
    w.inbox = () => JSON.stringify({ messages: [msg('surfaced', NOW + 5_000)] })
    await idleSession($, w)
    expect(mailWakes(w)).toEqual([])
    expect(w.statuses.at(-1) ?? '').not.toContain('✉')
  })

  test('a queued and a delivered message each wake once and are counted', MAIL, async ($, on) => {
    const w = world(on)
    w.inbox = () => JSON.stringify({ messages: [msg('queued', NOW + 5_000, 'q'), msg('delivered', NOW + 6_000, 'd'), msg('surfaced', NOW + 7_000, 's')] })
    await idleSession($, w)
    expect(mailWakes(w).length).toBe(1)
    expect(mailWakes(w)[0]).toContain('2 ipc messages')
    expect(w.statuses.at(-1)).toContain('✉ 2')
  })

  test('with no delivery state, mail older than the mod switching on never wakes or counts', MAIL, async ($, on) => {
    const w = world(on)
    w.inbox = () => JSON.stringify({ messages: [msg(undefined, NOW - 3_600_000)] })
    await idleSession($, w)
    expect(mailWakes(w)).toEqual([])
    expect(w.statuses.at(-1) ?? '').not.toContain('✉')
  })

  test('with no delivery state, mail that arrives after the mod switched on still wakes', MAIL, async ($, on) => {
    const w = world(on)
    w.inbox = () => JSON.stringify({ messages: [msg(undefined, NOW + 30_000)] })
    await idleSession($, w)
    expect(mailWakes(w).length).toBe(1)
    expect(w.statuses.at(-1)).toContain('✉ 1')
  })
})

describe('the dumped row', () => {
  const INDEX = CWD + '/checkpoints/index.jsonl'
  const DUMP = CWD + '/_20261028-polish-cd.claude.md'
  const row = (uuid: string, kind = 'core-dump') => JSON.stringify({ session_uuid: uuid, kind, name: 'polish-cd', checkpoint_path: DUMP, project_root: CWD })
  const dumped = (w: World, uuid = 'test-session-0001', kind?: string) => {
    w.files[INDEX] = row(uuid, kind) + '\n'
    w.exists.add(DUMP)
  }

  test('once this session dumps, the band offers both resume lines as copy buttons', ON, async ($, on) => {
    const w = world(on)
    await $.classic.SessionStart({ source: 'startup' })
    expect(await (await mountBand($)).find({ key: 'dump-catchup' })).toBeUndefined()
    dumped(w)
    await $.classic.Stop({} as any)
    const band = await mountBand($)
    expect(await band.find({ key: 'row-dumped' })).toBeDefined()
    await band.press({ key: 'dump-catchup' })
    await band.press({ key: 'dump-clo' })
    expect(w.copies).toEqual(['/catchup at ' + DUMP, 'clo -n polish-cd "/catchup at ' + DUMP + '"'])
  })

  test("another session's dump, or a session-end snapshot, offers nothing", ON, async ($, on) => {
    const w = world(on)
    await $.classic.SessionStart({ source: 'startup' })
    dumped(w, 'other-session')
    await $.classic.Stop({} as any)
    expect(await (await mountBand($)).find({ key: 'row-dumped' })).toBeUndefined()
    dumped(w, 'test-session-0001', 'session-end')
    await $.classic.Stop({} as any)
    expect(await (await mountBand($)).find({ key: 'row-dumped' })).toBeUndefined()
  })

  test('a /clear drops the row, and skip keeps it away', ON, async ($, on) => {
    const w = world(on)
    await $.classic.SessionStart({ source: 'startup' })
    dumped(w)
    await $.classic.Stop({} as any)
    await (await mountBand($)).press({ key: 'skip-dumped' })
    expect(await (await mountBand($)).find({ key: 'row-dumped' })).toBeUndefined()
    await $.classic.SessionStart({ source: 'clear' })
    expect(await (await mountBand($)).find({ key: 'row-dumped' })).toBeUndefined()
  })
})

describe('record boxes at the end of a turn', () => {
  const BOX = '┌─ 📝 proposal · prop-20261216-074031-22 ──\n│  ➡️ what  Open image links in Finder\n└──\n\nbash ~/.claude/scripts/propose.sh show prop-20261216-074031-22'
  const STOP = { session_id: 'test-session-0001', transcript_path: '/t.jsonl', last_assistant_message: 'Filed it.' }

  test('a box the gate owes is drawn on screen before the Stop hooks run, with the mod off too', async ($, on) => {
    const w = world(on)
    w.boxes = () => JSON.stringify({ boxes: [{ kind: 'proposal', id: 'prop-20261216-074031-22', text: BOX }] })
    await $.classic.SessionStart({ source: 'startup' })
    await $.classic.Stop(STOP as any)
    expect(w.logs).toEqual([BOX])
    const order = w.runs.map(a => (a.join(' ').includes('--show') ? 'show' : a[0])).filter(x => x === 'show' || x === '<settings Stop hooks>')
    expect(order).toEqual(['show', '<settings Stop hooks>'])
    expect(JSON.parse(w.stdins[0]!)).toMatchObject(STOP)
  })

  test('a box is marked shown only after it is on screen, and only the ones drawn', async ($, on) => {
    const w = world(on)
    w.boxes = () => JSON.stringify({ boxes: [
      { kind: 'proposal', id: 'prop-20261216-074031-22', text: BOX },
      { kind: 'atone', id: 'mist-20261216-074031-aa', text: '   ' },
      { kind: 'pin', id: 'pin-20261216074031-bb', text: BOX },
    ] })
    await $.classic.SessionStart({ source: 'startup' })
    await $.classic.Stop(STOP as any)
    expect(w.marks).toHaveLength(1)
    expect(w.marks[0]!.argv.slice(1)).toEqual([expect.stringContaining('creation-box-stop.py'), '--mark', 'test-session-0001', 'prop-20261216-074031-22', 'pin-20261216074031-bb'])
    expect(w.marks[0]!.logged).toBe(2)
  })

  // The turn counter moves after the Stop hooks beneath, so it shows the handler got that far.
  test('odd --show output marks nothing and never keeps the turn from finishing', ON, async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    await $.classic.SessionStart({ source: 'clear' })
    for (const odd of ['{"boxes": 5}', '{"boxes": [null]}', '{"boxes": [{"id": "x"}]}']) {
      w.boxes = () => odd
      await $.classic.Stop(STOP as any)
    }
    expect(w.marks).toEqual([])
    expect(w.runs.filter(a => a[0] === '<settings Stop hooks>')).toHaveLength(3)
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeUndefined()
  })

  test('nothing owed, a failed run, or a seat stopping draws nothing', async ($, on) => {
    const w = world(on)
    await $.classic.SessionStart({ source: 'startup' })
    await $.classic.Stop(STOP as any)
    w.boxes = () => 'not json'
    await $.classic.Stop(STOP as any)
    w.boxes = () => JSON.stringify({ boxes: [{ id: 'x', text: BOX }] })
    await $.classic.Stop({ ...STOP, agent_id: 'ag-1' } as any)
    expect(w.logs).toEqual([])
    expect(w.stdins).toHaveLength(2)
  })
})

describe('/hub on across /clear', () => {
  const END = { sessionId: 'test-session-0001', resume: { kind: 'id', value: 'x' } } as any
  const clearEnd = ($: any) => $.session.end({ reason: 'clear', ...END })

  test('an on session leaves a marker for its process when it is cleared', async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    await $.classic.SessionStart({ source: 'startup' })
    await $.command.run({ command: 'hub', args: 'on' } as any)
    await clearEnd($)
    expect(w.storeSets).toEqual(['carry:4242'])
  })

  test('the session after a clear starts on, uses the marker once, and offers the checkpoint', async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    w.store['carry:4242'] = { at: NOW - 2_000 }
    await $.classic.SessionStart({ source: 'clear' })
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeDefined()
    expect(w.storeDeletes).toEqual(['carry:4242'])
    expect(w.store['carry:4242']).toBeUndefined()
  })

  test('a marker is ignored by a startup, by another process, and when stale', async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    w.store['carry:4242'] = { at: NOW - 2_000 }
    await $.classic.SessionStart({ source: 'startup' })
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeUndefined()
    delete w.store['carry:4242']
    w.store['carry:999'] = { at: NOW - 2_000 }
    await $.classic.SessionStart({ source: 'clear' })
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeUndefined()
    delete w.store['carry:999']
    w.store['carry:4242'] = { at: NOW - 3_600_000 }
    await $.classic.SessionStart({ source: 'clear' })
    expect(await (await mountBand($)).find({ key: 'cu-load' })).toBeUndefined()
  })

  test('a session that was off, or left for any other reason, leaves no marker', async ($, on) => {
    const w = world(on)
    await $.classic.SessionStart({ source: 'startup' })
    await clearEnd($)
    await $.command.run({ command: 'hub', args: 'on' } as any)
    await $.session.end({ reason: 'prompt_input_exit', ...END })
    expect(w.storeSets).toEqual([])
  })

  test('/hub off before the clear is not carried over', async ($, on) => {
    const w = world(on)
    await $.classic.SessionStart({ source: 'startup' })
    await $.command.run({ command: 'hub', args: 'on' } as any)
    await $.command.run({ command: 'hub', args: 'off' } as any)
    await clearEnd($)
    expect(w.storeSets).toEqual([])
  })
})

describe('the band rows', () => {
  test('a row is one line: kind chip, title, detail, link, then actions and a close, on one row', ON, async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    await $.classic.SessionStart({ source: 'clear' })
    const band = await mountBand($)
    const row = await band.find({ key: 'row-resume' })
    expect(row?.props.flexDirection).toBe('row')
    expect(row?.text).toContain('resume')
    expect(row?.text).toContain('probe-aa')
    // The close sits inside the same row, last, never on a line of its own.
    expect(row?.text.endsWith('✕')).toBe(true)
    expect(JSON.stringify(row?.children)).toContain('"key":"band-hide"')
    const buttons = (await band.findAll({ type: 'Button' })) as { key?: string; props: Record<string, unknown> }[]
    expect(buttons.map(b => b.key)).toEqual(['cu-load', 'cu-copy', 'skip-resume', 'band-hide'])
    expect(buttons.filter(b => b.props.variant === 'primary').map(b => b.key)).toEqual(['cu-load'])
    expect((await band.find({ key: 'band-hide' }))?.props.plain).toBe(true)
    // The separate "hide band" line is gone.
    expect(await band.find({ text: 'hide band' })).toBeUndefined()
  })

  test('a link is a Link element that underlines on hover, and a markdown checkpoint links natively as a file', ON, async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    await $.classic.SessionStart({ source: 'clear' })
    const band = await mountBand($)
    const link = await band.find({ type: 'Link' })
    expect(link?.props.href).toBe('file://' + CKPT)
    const label = link?.children[0] as { children: string[]; hover?: { underline?: boolean } }
    expect(label.children).toEqual(['📄 view'])
    expect(label.hover?.underline).toBe(true)
  })

  const shapes: [string, (w: World, $: any) => Promise<void>][] = [
    ['decide', async (w) => withPage(w)],
    ['continue', async (w, $) => {
      w.pathPy = () => ok(goalJson(null, 2))
      await $.classic.Stop({ last_assistant_message: 'paused' } as any)
    }],
    ['context', async (w, $) => {
      w.pathPy = () => ok(JSON.stringify({ goals: [] }))
      await $.session.measure({ context: { percent: 72 }, rateLimits: [], cost: {} } as any)
    }],
    ['owed', async () => {}],
  ]
  for (const [kind, arrange] of shapes) {
    test('the ' + kind + ' offer is the same one-line row with a chip and a close', ON, async ($, on) => {
      const w = world(on)
      await $.classic.SessionStart({ source: 'startup' })
      await arrange(w, $)
      if (kind === 'decide') await $.classic.SessionStart({ source: 'clear' })
      const band = await mountBand($)
      const row = await band.find({ key: 'row-' + kind })
      expect(row?.props.flexDirection).toBe('row')
      expect(row?.text).toContain(kind === 'owed' ? 'owed' : kind)
      expect(await band.find({ key: 'band-hide' })).toBeDefined()
    })
  }

  test('the S2 and S3 presets stay selectable with /hub preset', ON, async ($, on) => {
    const w = world(on)
    withCheckpoint(w)
    await $.classic.SessionStart({ source: 'clear' })
    await $.command.run({ command: 'hub', args: 'preset S3' } as any)
    const boxed = await mountBand($)
    expect((await boxed.find({ key: 'row-resume' }))?.props.borderStyle).toBe('round')
    await $.command.run({ command: 'hub', args: 'preset S2' } as any)
    const barred = await mountBand($)
    expect((await barred.findAll({ type: 'Text', text: '▎' })).length).toBeGreaterThan(0)
    expect((await barred.find({ key: 'row-resume' }))?.props.borderStyle).toBeUndefined()
    await $.command.run({ command: 'hub', args: 'preset S1' } as any)
    expect((await (await mountBand($)).find({ key: 'row-resume' }))?.props.flexDirection).toBe('row')
    for (const preset of ['S1', 'S2', 'S3']) {
      await $.command.run({ command: 'hub', args: 'preset ' + preset } as any)
      const buttons = (await (await mountBand($)).findAll({ type: 'Button' })) as { props: Record<string, unknown> }[]
      expect(buttons.length).toBe(4)
      expect(buttons.filter(b => b.props.hotkey !== undefined)).toEqual([])
    }
  })
})

describe('status line', () => {
  test('it repeats nothing the statusline already shows, and clears when nothing is its own', ON, async ($, on) => {
    const w = world(on)
    w.pathPy = () => ok(JSON.stringify({ goals: [] }))
    w.files[DP + '/.pending.txt'] = 'mine\n'
    w.files[DP + '/mine/config.json'] = JSON.stringify({ title: 'A', origin: { project: CWD, session: 'x' }, decisions: [{}] })
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await $.classic.SessionStart({ source: 'startup' })
    await w.clock.advance(1_500)
    await $.session.measure({ context: { percent: 42 }, rateLimits: [{ kind: 'seven_day', percentUsed: 74 }], cost: {} } as any)
    await $.classic.Stop({ last_assistant_message: 'done' } as any)
    expect(w.statuses.at(-1)).toBeUndefined()
    for (const s of w.statuses.slice(1)) for (const dup of ['ctx', 'wk', 'decision', 'idle', 'seat', 'nothing waiting']) expect(s ?? '').not.toContain(dup)
  })
})

describe('desk replies waiting on the owner', () => {
  const start = async ($: any, w: W) => {
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await $.classic.SessionStart({ source: 'startup' })
    await w.clock.advance(1_500)
  }
  const probeRows = (w: World) => ((w.store['desk-probe'] as { rows?: { at: number; n: number | null; state: string }[] } | undefined)?.rows ?? [])

  test('it counts only answered cards, asks the desk on the port file, and says the count', ON, async ($, on) => {
    const w = world(on)
    w.deskBody = () => deskBody('answered', 'answered', 'closed', 'answered', 'claimed', 'held')
    await start($, w)
    expect(w.deskAsks.map(a => a.url)).toEqual(['http://127.0.0.1:5127/api/waiting'])
    expect(w.statuses.at(-1)).toContain('desk 3')
  })

  test('desk: none waiting is a true zero, so the status line shows nothing for it', ON, async ($, on) => {
    const w = world(on)
    await start($, w)
    // The poll saw an empty desk (the probe row says so), and that state has its words.
    expect(probeRows(w).map(r => [r.n, r.state])).toEqual([[0, 'none']])
    expect(deskWords({ state: 'none', count: 0, at: NOW, good: null }, NOW)).toBe('desk: none waiting')
    await $.classic.Stop({ last_assistant_message: 'done' } as any)
    expect(w.statuses.at(-1) ?? '').not.toContain('desk')
  })

  test('desk: not running (no port file) when the port file is missing or empty', ON, async ($, on) => {
    const w = world(on)
    w.files[DESK_PORT_FILE] = ''
    await start($, w)
    expect(w.deskAsks).toEqual([])
    expect(w.statuses.at(-1)).toContain('desk: not running (no port file)')
  })

  test('desk: not answering (timeout) when the request fails, and it keeps what the last good read said', ON, async ($, on) => {
    const w = world(on)
    w.deskBody = () => deskBody('answered', 'answered')
    await start($, w)
    expect(w.statuses.at(-1)).toContain('desk 2')
    w.deskFail = 'timed out'
    await w.clock.advance(61_000)
    expect(w.statuses.at(-1)).toContain('desk: not answering (timeout) · last 2, ')
    await w.clock.advance(61_000)
    expect(w.statuses.at(-1)).toMatch(/desk: not answering \(timeout\) · last 2, [12]m ago/)
  })

  test('a reply that is not the waiting list reads as not answering, never as a count', ON, async ($, on) => {
    const w = world(on)
    w.deskBody = () => '<html>login</html>'
    await start($, w)
    expect(w.statuses.at(-1)).toContain('desk: not answering (bad reply)')
    expect(w.statuses.at(-1) ?? '').not.toMatch(/desk \d/)
  })

  test('desk: reading shows until the first answer is in', ON, async ($, on) => {
    const w = world(on)
    await $.classic.SessionStart({ source: 'startup' })
    expect(w.statuses.at(-1)).toContain('desk: reading')
  })

  test('it only reads: a plain GET, no wake, no prompt text, nothing focused', ON, async ($, on) => {
    const w = world(on)
    w.deskBody = () => deskBody('answered')
    await start($, w)
    await $.classic.Stop({ last_assistant_message: 'waiting' } as any)
    await w.clock.advance(61_000)
    await w.clock.advance(61_000)
    expect(w.deskAsks.every(a => a.method === undefined && a.body === undefined)).toBe(true)
    expect(w.submitted).toEqual([])
    expect(w.fills).toEqual([])
    expect(w.focuses).toEqual([])
    expect(w.toasts).toEqual([])
    expect(w.runs.filter(a => a.join(' ').includes('frontdesk'))).toEqual([])
  })

  test('the probe keeps one row per change plus one every half hour, with the mod off or on', async ($, on) => {
    const w = world(on)
    w.deskBody = () => deskBody('answered', 'answered')
    await start($, w)
    for (let i = 0; i < 5; i++) await w.clock.advance(61_000)
    expect(probeRows(w).map(r => [r.n, r.state])).toEqual([[2, 'waiting']])
    w.deskBody = () => deskBody('answered')
    await w.clock.advance(61_000)
    expect(probeRows(w).map(r => r.n)).toEqual([2, 1])
    for (let i = 0; i < 32; i++) await w.clock.advance(61_000)
    expect(probeRows(w).length).toBeGreaterThanOrEqual(3)
    expect(JSON.parse(w.writes[HOME_LOGS + '/gcc-desk-probe.json']!).rows.length).toBe(probeRows(w).length)
    // Off by default: the line stays empty while the probe still ran.
    expect(w.statuses).toEqual([])
  })

  test('no poll while a turn runs, and one when it completes', ON, async ($, on) => {
    const w = world(on)
    await start($, w)
    const before = w.deskAsks.length
    await $.prompt.submit({ text: 'go' } as any)
    await w.clock.advance(61_000)
    await w.clock.advance(61_000)
    expect(w.deskAsks.length).toBe(before)
    await $.turn.complete({ answer: 'done' } as any)
    expect(w.deskAsks.length).toBe(before + 1)
  })
})

describe('the side pane', () => {
  const STORE = CWD + '/tasks/session-test'
  const task = (id: number, status: string, blockedBy: string[] = []) => JSON.stringify({ id: String(id), subject: 'task ' + id, status, blocks: [], blockedBy })
  let lastSide: any = null
  const mountSide = async ($: any, cols = 60) => {
    // One instance of a pane at a time: the earlier mount of this test goes first.
    try {
      await lastSide?.unmount()
    } catch {
      // Already gone, e.g. from an earlier test.
    }
    lastSide = await mountSideOnce($, cols)
    return lastSide
  }
  const mountSideOnce = ($: any, cols: number) => $.ui.mount({ plugin: 'gcc-mods', surface: 'terminal', component: 'Pane', requestId: 'gcc-side', props: { title: 'gcc', isFocused: false, bodyColumns: cols, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} } as any })
  const seed = (w: World) => {
    w.taskStore = STORE
    w.dirs[STORE] = [{ name: '1.json', kind: 'file' }, { name: '2.json', kind: 'file' }, { name: '3.json', kind: 'file' }, { name: '4.json', kind: 'file' }, { name: '.lock', kind: 'file' }]
    w.files[STORE + '/1.json'] = task(1, 'completed')
    w.files[STORE + '/2.json'] = task(2, 'in_progress')
    w.files[STORE + '/3.json'] = task(3, 'pending', ['2'])
    w.files[STORE + '/4.json'] = task(4, 'pending')
    w.mcp =
      'Checking MCP server health…\n\n' +
      'render: https://mcp.render.com/mcp?key=abc123query (HTTP) - ✔ Connected\n' +
      'postgres: npx -y server-postgres postgresql://user:secret@localhost/db - ✔ Connected\n' +
      'leaky: node srv.js --token sk-live-AAAABBBBCCCCDDDD1111 API_KEY=hunter2xyz - ✔ Connected\n' +
      'plugin:foo:bar: npx foo - ✗ Failed to connect\n' +
      'linear: https://x (HTTP) - ! Needs authentication\n'
    // The config files carry an env token and a header; only the server names may be read from them.
    w.files['/Users/alcatraz627/.claude.json'] = JSON.stringify({
      mcpServers: { leaky: { command: 'node', env: { API_TOKEN: ['ghp', 'ENVTOKEN1234567890abcd'].join('_') }, headers: { Authorization: 'Bearer hdrtoken999' } } },
      projects: { [CWD]: { mcpServers: { postgres: { command: 'npx' } } } },
    })
    w.files[CWD + '/.mcp.json'] = JSON.stringify({ mcpServers: { render: { type: 'http', url: 'https://mcp.render.com/mcp', headers: { Authorization: 'Bearer renderhdr777' } } } })
    w.plugins = { 'a@mkt': true, 'b@mkt': true, 'c@mkt': false }
    w.files[CWD + '/plugins/installed_plugins.json'] = JSON.stringify({ version: 2, plugins: { 'a@mkt': [{ scope: 'user', installPath: CWD + '/plugins/cache/mkt/a/1.0.0', version: '1.0.0' }] } })
    w.usage = {
      startedAt: NOW,
      rateLimits: [],
      context: {
        window: 1_000_000,
        breakdown: {
          mcpTools: [
            { name: 'mcp__render__x', serverName: 'render', tokens: 1200, isLoaded: true },
            { name: 'mcp__render__y', serverName: 'render', tokens: 300, isLoaded: false },
            { name: 'mcp__plugin_foo_bar__z', serverName: 'plugin:foo:bar', tokens: 500, isLoaded: true },
          ],
          skills: { skillFrontmatter: [{ name: 's', source: 'plugin', pluginName: 'a', tokens: 80 }] },
        },
      },
    }
    w.hooks = {
      SessionStart: [{ hooks: [{ command: '~/.claude/scripts/session-mgmt/sessionstart-inject.sh' }] }],
      UserPromptSubmit: [{ hooks: [{ command: '~/.claude/scripts/hooks/ctx-pressure-nudge.sh --quiet' }] }],
    }
    const fire = (sid: string, plug: string, chars: number, ago = 60_000) => JSON.stringify({ ts: new Date(NOW - ago).toISOString(), plug, session_id: sid, chars, lifecycle: 'turn' })
    w.ledger = [fire('test-session-0001', 'sessionstart-lane', 700, 3_600_000), fire('test-session-0001', 'ctx-pressure', 300, 600_000), fire('test-session-0001', 'ctx-pressure', 300, 300_000), fire('other-session', 'noise', 99999), JSON.stringify({ plug: 'trap', session_id: 'other-session', parent: 'test-session-0001', chars: 5000 })].join('\n')
  }
  const texts = async (pane: any) => ((await pane.findAll({ type: 'Text' })) as { text: string }[]).map(t => t.text).join('\n')
  const start = async ($: any, w: W, tab = '') => {
    await $.classic.SessionStart({ source: 'startup' })
    await $.command.run({ command: 'hub', args: 'side' + (tab ? ' ' + tab : '') } as any)
    await w.clock.advance(100)
  }

  test('/hub side opens the pane without asking for focus', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await $.classic.SessionStart({ source: 'startup' })
    await $.command.run({ command: 'hub', args: 'side' } as any)
    expect(w.opens.length).toBe(1)
    expect(w.opens[0]).toMatchObject({ id: 'gcc-side' })
    expect(w.opens[0]!.focus).toBeUndefined()
    expect(w.opens[0]!.closeOnEscape).toBeUndefined()
    await $.command.run({ command: 'hub', args: 'side off' } as any)
    expect(w.closes).toEqual(['gcc-side'])
  })

  test('the pane is display only in every tab: no Button, Input, Select, and no focus is ever asked for', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await start($, w)
    for (const tab of ['overview', 'tasks', 'files', 'desk', 'inbox', 'mcp', 'plugins', 'mods', 'injections', 'context']) {
      await $.command.run({ command: 'hub', args: 'side ' + tab } as any)
      const pane = await mountSide($, 200)
      expect(await pane.findAll({ type: 'Button' })).toEqual([])
      expect(await pane.findAll({ type: 'Input' })).toEqual([])
      expect(await pane.findAll({ type: 'Select' })).toEqual([])
      expect((await texts(pane)).length).toBeGreaterThan(50)
    }
    // The API has no call that gives the keyboard back to the prompt, so a tab is never a Button:
    // switching tabs raised no ui.focus and opened nothing with focus.
    expect(w.focuses).toEqual([])
    expect(w.opens.every(o => o.focus === undefined)).toBe(true)
  })

  test('tabs switch by /hub side <tab> in place; an unknown tab says which exist and changes nothing', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await start($, w)
    const first = await texts(await mountSide($, 200))
    expect(first).toContain('[overview]')
    expect(first).toContain('/hub side <overview|tasks|decisions|files|desk|inbox|mcp|plugins|mods|injections|context>')
    await $.command.run({ command: 'hub', args: 'side tasks' } as any)
    const tasks = await texts(await mountSide($, 200))
    expect(tasks).toContain('[tasks]')
    expect(tasks).toContain('blocked-by')
    expect(tasks).not.toContain('MCP servers')
    expect(w.opens.length).toBe(1)
    const bad = await $.command.run({ command: 'hub', args: 'side nonsense' } as any)
    expect(JSON.stringify(bad)).toContain('side tabs: overview, tasks, decisions, files, desk, inbox, mcp, plugins, mods, injections, context')
    expect(await texts(await mountSide($, 200))).toContain('[tasks]')
    await $.command.run({ command: 'hub', args: 'side overview' } as any)
    expect(await texts(await mountSide($, 200))).toContain('MCP servers')
  })

  test('decisions tab: every project\'s waiting page, this folder first, a dismissed one marked not hidden', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    withPage(w)
    w.files[DP + '/.pending.txt'] = 'other\npg\n'
    w.files[DP + '/other/config.json'] = JSON.stringify({ title: 'Their page', origin: { project: '~/Code/elsewhere', session: 'them' }, decisions: [{ id: 'D1' }] })
    w.files[DP + '/.band-dismissed.txt'] = 'pg\n'
    await start($, w)
    await $.command.run({ command: 'hub', args: 'side decisions' } as any)
    const t = await texts(await mountSide($, 200))
    expect(t).toContain('[decisions]')
    expect(t).toContain('1 here · 1 elsewhere')
    expect(t.indexOf('My page')).toBeGreaterThan(-1)
    expect(t.indexOf('My page')).toBeLessThan(t.indexOf('Their page'))
    expect(t).toMatch(/here · dismissed/)
    expect(t).toContain('~/Code/elsewhere')
  })

  test('/hub side <tab> from closed opens straight onto that tab', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await start($, w, 'injections')
    expect(w.opens.length).toBe(1)
    expect(await texts(await mountSide($, 200))).toContain('[injections]')
  })

  test('overview: no section is over six lines, one item per line, each ends pointing at its tab', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    w.dirs[STORE] = Array.from({ length: 30 }, (_, i) => ({ name: i + 1 + '.json', kind: 'file' as const }))
    for (let i = 1; i <= 30; i++) w.files[STORE + '/' + i + '.json'] = task(i, 'pending')
    w.plugins = Object.fromEntries(Array.from({ length: 12 }, (_, i) => ['p' + i + '@mkt', true]))
    const fire = (plug: string) => JSON.stringify({ ts: new Date(NOW - 1000).toISOString(), plug, session_id: 'test-session-0001', chars: 100 })
    w.ledger = Array.from({ length: 9 }, (_, i) => fire('hook-' + i)).join('\n')
    await start($, w)
    const pane = await mountSide($)
    for (const name of ['tasks', 'mcp', 'plugins', 'injections']) {
      const sec = (await pane.find({ key: 'ov-' + name })) as { children: unknown[] } | undefined
      expect(sec).toBeDefined()
      const lines = (sec!.children as unknown[]).flat()
      expect(lines.length).toBeLessThanOrEqual(6)
      expect(lines.length).toBeGreaterThan(2)
      expect(JSON.stringify(lines.at(-1))).toContain('/hub side ' + name)
    }
    const t = await texts(pane)
    expect(t).toContain('+27 more open')
    expect(t).toContain('+9 more enabled')
    expect(t).toContain('+6 more hooks')
    expect(t).toContain('✓ 2 more connected')
    expect(t).not.toContain(',')
  })

  test('tasks tab: every task, running first, blocked marked, finished last, with blocked-by', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await start($, w, 'tasks')
    const t = await texts(await mountSide($, 200))
    expect(t).toContain('1 open'.replace('1', '3'))
    expect(t).toContain('1 done')
    expect(t.indexOf('task 2')).toBeLessThan(t.indexOf('task 3'))
    expect(t.indexOf('task 4')).toBeLessThan(t.indexOf('task 1'))
    const row3 = t.split('\n').find(l => l.includes('task 3'))!
    expect(row3).toMatch(/^3\s+blocked\s+2\s+task 3/)
    expect(w.runs.filter(a => a.join(' ').includes('task.sh store')).length).toBe(1)
  })

  test('tasks tab: the session picture, what needs the owner first with its step, one run of numbers', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    w.picture = () => JSON.stringify({
      headline: 'Making the desk faster', done_count: 9, note: 'Read now.',
      needs_you: [{ text: 'Sign in to the store', do: 'run: shop login' }], doing: [{ text: 'Draw the list' }], left: [],
      done: Array.from({ length: 7 }, (_, i) => ({ text: 'finished ' + (i + 1) })),
    })
    await start($, w, 'tasks')
    const t = await texts(await mountSide($, 60))
    for (const s of ['Making the desk faster', 'Needs you 1', '→ run: shop login', 'Now 1', 'Done 9', 'finished 5', 'Read now.']) expect(t).toContain(s)
    expect(t.indexOf('Sign in')).toBeLessThan(t.indexOf('Draw the list'))
    // An empty group is left out, and a long done list shows its newest five.
    expect(t).not.toContain('Left')
    expect(t).not.toContain('finished 6')
    expect(t).not.toContain('blocked-by')
  })

  test('the picture is read only for the Tasks tab, and a failed read keeps the last good one', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    const reads = () => w.runs.filter(a => a.join(' ').includes('session_status.py') && !a.includes('--cached')).length
    const said = (headline: string) => JSON.stringify({ headline, needs_you: [], doing: [], left: [], done: [], done_count: 0, note: '' })
    w.picture = () => said('First read')
    await start($, w)
    expect(reads()).toBe(0)
    await $.command.run({ command: 'hub', args: 'side tasks' } as any)
    await w.clock.advance(100)
    expect(reads()).toBe(1)
    w.picture = () => 'Traceback: no'
    await $.turn.complete({ answer: 'done', durationMs: 1, isAborted: false, turnId: 't1', reason: 'end_turn' } as any)
    await w.clock.advance(100)
    expect(reads()).toBe(2)
    expect(await texts(await mountSide($, 60))).toContain('First read')
  })

  test('until the first read lands the tab shows what is on file and says it is reading; a crash says so', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    w.picture = isCached => (isCached ? JSON.stringify({ headline: '', needs_you: [], doing: [{ text: 'On file' }], left: [], done: [], done_count: 0, note: 'x' }) : 'Traceback')
    await start($, w, 'tasks')
    const t = await texts(await mountSide($, 60))
    expect(t).toContain('On file')
    expect(t).toContain('Not read: the reader failed')
  })

  test('tasks: all thirty on the tab, none truncated with an ellipsis, rows cut at the pane width', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    w.dirs[STORE] = Array.from({ length: 30 }, (_, i) => ({ name: i + 1 + '.json', kind: 'file' as const }))
    for (let i = 1; i <= 30; i++) w.files[STORE + '/' + i + '.json'] = JSON.stringify({ id: String(i), subject: 'task ' + i + ' ' + 'long '.repeat(30), status: 'pending', blockedBy: [] })
    await start($, w, 'tasks')
    const rows = (await texts(await mountSide($, 60))).split('\n')
    expect(rows.some(l => l.startsWith('30 '))).toBe(true)
    expect(rows.filter(l => l.includes('…'))).toEqual([])
    expect(Math.max(...rows.map(l => l.length))).toBeLessThanOrEqual(58)
  })

  test('a Task tool call refreshes the task rows, and the store is resolved once', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    on('tool.call', { tool: 'TaskCreate' }, () => ({ result: { ok: true } }) as any)
    await $.classic.SessionStart({ source: 'startup' })
    await $.command.run({ command: 'hub', args: 'side' } as any)
    w.dirs[STORE] = [...w.dirs[STORE]!, { name: '5.json', kind: 'file' }]
    w.files[STORE + '/5.json'] = task(5, 'pending')
    await $.tool.call({ tool: 'TaskCreate', subject: 'new', description: 'd' } as any)
    expect(await texts(await mountSide($))).toContain('task 5')
    expect(w.runs.filter(a => a.join(' ').includes('task.sh store')).length).toBe(1)
  })

  test('a clear makes the pane look the store up again', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await $.classic.SessionStart({ source: 'startup' })
    await $.command.run({ command: 'hub', args: 'side' } as any)
    await $.classic.SessionStart({ source: 'clear' })
    await w.clock.advance(61_000)
    expect(w.runs.filter(a => a.join(' ').includes('task.sh store')).length).toBe(2)
  })

  test('MCP overview: the ones needing attention first, healthy folded to a count', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await start($, w)
    const t = await texts(await mountSide($))
    expect(t).toContain('MCP servers')
    expect(t).toContain('3 connected')
    expect(t).toContain('✗ foo:bar failed')
    expect(t).toContain('! linear needs sign-in')
    expect(t).toContain('✓ 2 more connected')
  })

  test('MCP tab: name, state, token cost, transport, command or url, config file, one row each', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await start($, w, 'mcp')
    const t = await texts(await mountSide($, 220))
    const rowOf = (name: string) => t.split('\n').find(l => l.startsWith(name + ' '))!
    for (const h of ['name', 'state', 'tok in ctx/all', 'transport', 'command or url', 'config file']) expect(t).toContain(h)
    expect(rowOf('render')).toMatch(/connected\s+1\.2K\/1\.5K\s+http\s+https:\/\/mcp\.render\.com\/mcp\?<hidden>\s+~\/\.claude\/\.mcp\.json/)
    expect(rowOf('postgres')).toContain('stdio')
    expect(rowOf('postgres')).toContain('postgresql://localhost/db')
    expect(rowOf('postgres')).toContain('~/.claude.json (this folder)')
    expect(rowOf('leaky')).toContain('~/.claude.json (user)')
    expect(rowOf('plugin:foo:bar')).toContain('failed')
    expect(rowOf('plugin:foo:bar')).toContain('500/500')
    expect(rowOf('linear')).toContain('0/0')
  })

  test('MCP tab never prints an env value, a header or a key-like argument', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await start($, w, 'mcp')
    const all = await texts(await mountSide($, 220))
    for (const secret of ['secret', 'sk-live', 'AAAABBBB', 'hunter2', 'ENVTOKEN', 'ghp_', 'hdrtoken', 'renderhdr', 'abc123query', 'Bearer']) expect(all).not.toContain(secret)
    expect(all).toContain('<hidden>')
    // The command is still readable around the hidden words.
    expect(await texts(await mountSide($, 220))).toMatch(/node srv\.js --token <hidden> API_KEY=<hidden>/)
  })

  test('MCP token cost reads n/a, and says so, when the engine gives no breakdown', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    w.usage = undefined
    await start($, w, 'mcp')
    const t = await texts(await mountSide($, 220))
    expect(t.split('\n').find(l => l.startsWith('render '))).toContain('n/a')
    expect(t).toContain('tok n/a')
  })

  test('plugins tab: name, state, version, token cost, marketplace and install path', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await start($, w, 'plugins')
    const t = await texts(await mountSide($, 220))
    for (const h of ['name', 'state', 'version', '~tok', 'marketplace', 'install path']) expect(t).toContain(h)
    const a = t.split('\n').find(l => l.startsWith('a '))!
    expect(a).toMatch(/enabled\s+1\.0\.0\s+80\s+mkt\s+~\/\.claude\/plugins\/cache\/mkt\/a\/1\.0\.0/)
    expect(t.split('\n').find(l => l.startsWith('c '))).toMatch(/off\s+n\/a/)
    expect(t).toContain('2 enabled · 1 off')
  })

  test('injections tab: hook, event, script path, count, chars, ~tok and last fired, only this session', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await start($, w, 'injections')
    const t = await texts(await mountSide($, 260))
    for (const h of ['hook', 'event', 'count', 'chars', '~tok', 'last fired', 'script']) expect(t).toContain(h)
    const lane = t.split('\n').find(l => l.startsWith('sessionstart-lane'))!
    expect(lane).toMatch(/SessionStart\s+1\s+700\s+175\s+1h ago\s+~\/\.claude\/scripts\/session-mgmt\/sessionstart-inject\.sh \(guess\)/)
    const ctx = t.split('\n').find(l => l.startsWith('ctx-pressure'))!
    expect(ctx).toMatch(/UserPromptSubmit\s+2\s+600\s+150\s+5m ago\s+~\/\.claude\/scripts\/hooks\/ctx-pressure-nudge\.sh$/)
    expect(t).not.toContain('noise')
    expect(t).not.toContain('trap')
  })

  test('injections overview: this session only, biggest first, in human numbers', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await start($, w)
    const t = await texts(await mountSide($))
    expect(t).toContain('3 fired')
    expect(t).toContain('1.3K chars')
    expect(t.indexOf('sessionstart-lane')).toBeLessThan(t.indexOf('ctx-pressure'))
    expect(t).not.toContain('noise')
    expect(t).not.toContain('trap')
  })

  // The engine's summary breakdown as /context would give it, estimated, with six memory files.
  const ctxFixture = () => ({
    startedAt: NOW,
    rateLimits: [],
    context: {
      window: 1_000_000,
      breakdown: {
        categories: [
          { name: 'System prompt', tokens: 6_200, kind: 'used' },
          { name: 'System tools', tokens: 14_800, kind: 'used' },
          { name: 'MCP tools', tokens: 14_200, kind: 'used' },
          { name: 'MCP tools (deferred)', tokens: 90_000, kind: 'deferred' },
          { name: 'Memory files', tokens: 38_400, kind: 'used' },
          { name: 'Skills', tokens: 11_900, kind: 'used' },
          { name: 'Messages', tokens: 310_000, kind: 'used' },
          { name: 'Free space', tokens: 360_000, kind: 'free' },
          { name: 'Autocompact buffer', tokens: 40_000, kind: 'buffer' },
        ],
        totalTokens: 398_000,
        maxTokens: 800_000,
        rawMaxTokens: 800_000,
        percentage: 50,
        autoCompactThreshold: 760_000,
        isAutoCompactEnabled: true,
        memoryFiles: [
          { path: CWD + '/rules/communication.md', type: 'User', tokens: 1_900 },
          { path: CWD + '/CLAUDE.md', type: 'User', tokens: 9_400 },
          { path: CWD + '/rules/git.md', type: 'User', tokens: 700 },
          { path: CWD + '/rules/testing.md', type: 'User', tokens: 1_200 },
          { path: CWD + '/MEMORY.md', type: 'AutoMem', tokens: 4_100 },
          { path: CWD + '/rules/tiny.md', type: 'User', tokens: 90 },
        ],
        mcpTools: [],
        agents: [],
        apiUsage: null,
      },
    },
  })
  const startContext = async ($: any, w: W) => {
    w.usage = ctxFixture()
    // session.start arms the one-minute tick that refreshes an open pane.
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await $.classic.SessionStart({ source: 'startup' })
    await $.session.measure({ context: { percent: 41, tokens: 412_000, window: 1_000_000 }, rateLimits: [], cost: {} } as any)
    await $.command.run({ command: 'hub', args: 'side context' } as any)
    await w.clock.advance(100)
  }

  test('context tab: the real total and the estimate each labelled, one row per category with tokens, share and bar', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await startContext($, w)
    const t = await texts(await mountSide($, 100))
    expect(t).toContain('[context]')
    expect(t).toContain('real      412K of 1M · 41%  last response, session.measure')
    expect(t).toContain('estimate  ~398K of 800K · 50%  engine breakdown · autocompact at ~760K')
    const rowOf = (name: string) => t.split('\n').find(l => l.startsWith(name + ' '))!
    // Every engine category, with a ~ on its tokens, its share of the compaction window and a block bar.
    expect(rowOf('System prompt')).toMatch(/~6\.2K\s+1%\s+█$/)
    expect(rowOf('Messages')).toMatch(/~310K\s+39%\s+█{12}$/)
    expect(rowOf('Memory files')).toMatch(/~38K\s+5%\s+█{1,2}$/)
    expect(rowOf('Free space')).toMatch(/~360K\s+45%$/)
    expect(rowOf('Autocompact buffer')).toMatch(/~40K\s+5%$/)
    // A deferred row is outside the window: no share, no bar.
    expect(rowOf('MCP tools (deferred)')).toMatch(/^MCP tools \(deferred\)\s+~90K\s+-$/)
    expect(t).toContain('real may differ')
    // One item per line, never wider than the pane.
    expect(Math.max(...t.split('\n').map(l => l.length))).toBeLessThanOrEqual(98)
  })

  test('context tab: the five heaviest memory files, biggest first, and no sixth', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await startContext($, w)
    const t = await texts(await mountSide($, 100))
    expect(t).toContain('top memory files (5 of 6)')
    const files = t.split('\n').filter(l => /\.md$/.test(l) && /~[\d.]+K?\s+(User|AutoMem)/.test(l))
    expect(files.length).toBe(5)
    expect(files[0]).toMatch(/~9\.4K\s+User\s+~\/\.claude\/CLAUDE\.md$/)
    expect(files.map(l => l.match(/\S+\.md$/)![0])).toEqual(['~/.claude/CLAUDE.md', '~/.claude/MEMORY.md', '~/.claude/rules/communication.md', '~/.claude/rules/testing.md', '~/.claude/rules/git.md'])
    expect(t).not.toContain('tiny.md')
  })

  test('context tab says n/a plainly when the engine gives no breakdown, and still shows the real total', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await startContext($, w)
    w.usage = undefined
    await w.clock.advance(61_000)
    const t = await texts(await mountSide($, 100))
    expect(t).toContain('n/a: the engine gave no context breakdown')
    expect(t).toContain('real      412K of 1M · 41%')
    expect(t).not.toContain('System prompt')
    expect(t).not.toContain('top memory files')
    expect(t).not.toContain('estimate  ~')
  })

  test('context: the overview points at the tab in at most six lines, with a real figure and the biggest categories', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await startContext($, w)
    await $.command.run({ command: 'hub', args: 'side overview' } as any)
    const pane = await mountSide($, 100)
    const sec = (await pane.find({ key: 'ov-context' })) as { children: unknown[] } | undefined
    expect(sec).toBeDefined()
    const lines = (sec!.children as unknown[]).flat()
    expect(lines.length).toBeLessThanOrEqual(6)
    expect(JSON.stringify(lines.at(-1))).toContain('/hub side context')
    const t = await texts(pane)
    expect(t).toContain('Messages  ~310K · 39%')
    expect(t).toContain('real      412K of 1M')
  })

  test('the context tab only ever asks the engine for a summary breakdown, never full', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await startContext($, w)
    await $.command.run({ command: 'hub', args: 'side context' } as any)
    await $.command.run({ command: 'hub', args: 'side tasks' } as any)
    await w.clock.advance(61_000)
    expect(w.usageAsks.length).toBeGreaterThan(1)
    expect(w.usageAsks.every(b => b === 'summary')).toBe(true)
  })

  describe('the mods tab', () => {
    const MODS = '/mods'
    const week = isoWeek(NOW)
    const loaded = (w: World) => {
      w.env.CLAUDE_CODE_PLUGIN_DIRS = ['gcc-mods', 'no-attribution', 'owner-rules', 'quiet'].map(n => MODS + '/' + n).join(':')
      for (const n of ['gcc-mods', 'no-attribution', 'owner-rules']) w.files[MODS + '/' + n + '/.claude-plugin/plugin.json'] = JSON.stringify({ name: n })
      // A mod this tab has no wording for, and no log: its words come from its manifest, its fires read n/a.
      w.files[MODS + '/quiet/.claude-plugin/plugin.json'] = JSON.stringify({ name: 'quiet', description: 'Watches the clock. Does little else.' })
      w.files[HOME_LOGS + '/no-attribution.json'] = JSON.stringify({ '2026-W01': { 'blanked-commit': 999 }, [week]: { 'blanked-commit': 30, 'blanked-pr': 12 } })
      w.files[HOME_LOGS + '/owner-rules.json'] = JSON.stringify({ [week]: { 'artifact-rewritten': 113 } })
    }
    const rowOf = (t: string, name: string) => t.split('\n').find(l => l.startsWith(name + ' '))!

    test('one row per loaded mod: state, what it does, this week\'s fires, and its handlers beneath', ON, async ($, on) => {
      const w = world(on)
      loaded(w)
      await start($, w, 'mods')
      const t = await texts(await mountSide($, 200))
      expect(t).toContain('[mods]')
      expect(t).toContain('4 loaded')
      expect(t).toContain('fires ' + week.slice(5))
      expect(rowOf(t, 'no-attribution')).toMatch(/^no-attribution\s+ON\s+blanks commit\/PR link text\s+42$/)
      expect(rowOf(t, 'owner-rules')).toMatch(/^owner-rules\s+ON\s+rewrites Artifact tool advice\s+113$/)
      expect(rowOf(t, 'quiet')).toMatch(/^quiet\s+ON\s+Watches the clock\s+n\/a$/)
      // The mod's own counts are flushed before the read, so its row carries them.
      expect(rowOf(t, 'gcc-mods')).toMatch(/^gcc-mods\s+ON\s+band, side pane, paths, wakes\s+\d+$/)
      // Handlers sit under their own mod, biggest first; last week's rows are not this week's.
      const at = (needle: string) => t.indexOf(needle)
      expect(at('  blanked-commit')).toBeGreaterThan(at('no-attribution  '))
      expect(at('  blanked-commit')).toBeLessThan(at('owner-rules  '))
      expect(at('  blanked-commit')).toBeLessThan(at('  blanked-pr'))
      expect(at('  artifact-rewritten')).toBeGreaterThan(at('owner-rules  '))
      expect(t).not.toContain('999')
      expect(t.split('\n').filter(l => l.includes('command.run.hub') || l.includes('classic.SessionStart')).length).toBe(2)
      expect(t).toContain('no counts kept')
    })

    test('the overview names each mod with its state and fires, and points at the tab', ON, async ($, on) => {
      const w = world(on)
      loaded(w)
      await start($, w, 'overview')
      const pane = await mountSide($, 200)
      const sec = (await pane.find({ key: 'ov-mods' })) as { children: unknown[] } | undefined
      expect(sec).toBeDefined()
      const lines = (sec!.children as unknown[]).flat()
      expect(lines.length).toBeLessThanOrEqual(6)
      expect(JSON.stringify(lines.at(-1))).toContain('/hub side mods')
      const t = await texts(pane)
      expect(t).toContain('no-attribution  ON · 42')
      expect(t).toContain('quiet  ON · n/a')
      expect(t).not.toContain(',')
    })

    test('with no mod list the tab says none loaded, and a failed read says unreadable', ON, async ($, on) => {
      const w = world(on)
      await start($, w, 'mods')
      expect(await texts(await mountSide($, 200))).toContain('none loaded')
      w.env.CLAUDE_CODE_PLUGIN_DIRS = MODS + '/x'
      w.envFail = true
      await $.command.run({ command: 'hub', args: 'side off' } as any)
      await $.command.run({ command: 'hub', args: 'side mods' } as any)
      expect(await texts(await mountSide($, 200))).toContain('unreadable')
    })

    test('a mod with no log reads n/a and only gcc-mods can read OFF', () => {
      const rows = modRows([{ dir: '/m/a', manifest: JSON.stringify({ name: 'a' }), log: null }, { dir: '/m/gcc-mods', manifest: null, log: '{}' }], week, false)
      expect(rows.map(r => [r.name, r.state, r.fires])).toEqual([['a', 'ON', null], ['gcc-mods', 'OFF', null]])
    })
  })

  describe('the files tab', () => {
    const FILES = HOME_LOGS + '/gcc-mods-files.json'
    const SRC = '/Users/alcatraz627/Code/gccfiles'
    const ELSE = '/Users/alcatraz627/Code/elsewhere'
    const stamp = (src = 'text', ago = 3_600_000, sid = 'oldsess1') => ({ at: NOW - ago, n: 1, src, sid })
    // The tools sit beneath the mod; one path says "denied" and is refused.
    const under = (_$: unknown, e: unknown) => (JSON.stringify(e).includes('denied') ? { deny: 'refused' } : { result: { ok: true } }) as any
    const tools = (on: On) => {
      on('tool.call', { tool: 'Write' }, under)
      on('tool.call', { tool: 'Edit' }, under)
      on('tool.call', { tool: 'NotebookEdit' }, under)
    }
    const write = ($: any, path: string, tool = 'Write') => $.tool.call({ tool, ...(tool === 'NotebookEdit' ? { notebook_path: path, new_source: 'x' } : { file_path: path, content: 'x', old_string: 'a', new_string: 'b' }) } as any)
    const reply = ($: any, text: string, requestId?: string) => $.ui.mount({ plugin: 'gcc-mods', surface: 'terminal', component: 'AssistantMessage', requestId, props: { text, isFirstOfReply: true } as any })
    const answer = ($: any, text: string) => $.turn.complete({ answer: text, durationMs: 1, isAborted: false, turnId: 't1', reason: 'end_turn' } as any)
    const fresh = ($: any) => $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    const seedLedger = (w: World, projects: Record<string, Record<string, ReturnType<typeof stamp>>>, pins: unknown = { global: [], projects: {} }) => {
      w.files[FILES] = JSON.stringify({ projects: Object.fromEntries(Object.entries(projects).map(([k, files]) => [k, { files }])), pins })
    }
    const written = (w: World) => JSON.parse(w.writes[FILES]!)
    const pathLines = (t: string) => t.split('\n').filter(l => l.startsWith('/Users/'))
    const run = ($: any, args: string) => $.command.run({ command: 'hub', args } as any)

    test('harvest: what a tool wrote, a reply named and a turn answered, once each and always absolute', ON, async ($, on) => {
      const w = world(on)
      tools(on)
      await fresh($)
      for (const f of ['/b.md', '/c.md']) w.exists.add(SRC + f)
      await start($, w, 'files')
      await write($, SRC + '/a.md')
      await write($, SRC + '/denied.md')
      await write($, SRC + '/nb.ipynb', 'NotebookEdit')
      await reply($, 'Wrote ~/Code/gccfiles/a.md and ' + SRC + '/b.md, not /api/waiting or https://example.com/x/y.md or /tmp or ../up/a.md.')
      await answer($, 'See ~/Code/gccfiles/c.md.')
      await run($, 'files')
      const t = await texts(await mountSide($, 200))
      // Each file once, as an absolute path; a name that is no file, a URL, a denied call and a relative path never appear.
      for (const f of ['/a.md', '/b.md', '/c.md', '/nb.ipynb']) expect(pathLines(t).filter(l => l === SRC + f)).toHaveLength(1)
      expect(pathLines(t)).toHaveLength(4)
      for (const bad of ['~/', 'denied', '/api/waiting', 'example.com', '/tmp', 'up/a.md']) expect(t).not.toContain(bad)
      // On file under the project, a write outranking a mention, with the session that saw it.
      const files = written(w).projects[CWD].files
      expect(Object.keys(files).sort()).toEqual([SRC + '/a.md', SRC + '/b.md', SRC + '/c.md', SRC + '/nb.ipynb'])
      expect(files[SRC + '/a.md']).toMatchObject({ src: 'write', sid: 'test-ses' })
      expect(files[SRC + '/b.md'].src).toBe('text')
    })

    test('a message drawn again adds nothing to a file already on file', ON, async ($, on) => {
      const w = world(on)
      await fresh($)
      w.exists.add(SRC + '/again.md')
      seedLedger(w, { [CWD]: { [SRC + '/again.md']: stamp('write', 3 * 3_600_000) } })
      await start($, w, 'files')
      await reply($, 'Still ' + SRC + '/again.md')
      await run($, 'files')
      expect(written(w).projects[CWD].files[SRC + '/again.md']).toEqual(stamp('write', 3 * 3_600_000))
    })

    test('with the mod off a tool write is not recorded and no ledger is written', async ($, on) => {
      const w = world(on)
      tools(on)
      await fresh($)
      await $.classic.SessionStart({ source: 'startup' })
      await write($, SRC + '/quiet.md')
      await w.clock.advance(61_000)
      expect(w.writes[FILES]).toBeUndefined()
    })

    test('rows belong to the project, not the session: a clear keeps them, another project never shows', ON, async ($, on) => {
      const w = world(on)
      await fresh($)
      seedLedger(w, { [CWD]: { [SRC + '/old.md']: stamp('write') }, [ELSE]: { [SRC + '/theirs.md']: stamp('write') } })
      await start($, w, 'files')
      await $.classic.SessionStart({ source: 'clear' })
      const t = await texts(await mountSide($, 200))
      expect(pathLines(t)).toEqual([SRC + '/old.md'])
      // No frontdesk place holds the folder: the folder's name is the project.
      expect(t).toContain('.claude · 1 file')
    })

    test('a frontdesk place names the project and gathers the folders inside it', ON, async ($, on) => {
      const w = world(on)
      w.projectsBody = () => JSON.stringify({ projects: [{ slug: 'home', path: '/Users/alcatraz627' }, { slug: 'other', path: '/Users/alcatraz627/Code' }] })
      await fresh($)
      seedLedger(w, { [CWD]: { [SRC + '/old.md']: stamp('write') }, [ELSE]: { [SRC + '/theirs.md']: stamp('edit') }, '/var/else': { '/var/else/x.md': stamp() } })
      await start($, w, 'files')
      const t = await texts(await mountSide($, 200))
      expect(t).toContain('home · 2 files')
      expect(pathLines(t).sort()).toEqual([SRC + '/old.md', SRC + '/theirs.md'])
      expect(w.deskAsks.filter(a => a.url.endsWith('/api/projects')).every(a => a.method === undefined)).toBe(true)
    })

    test('pins: project or global, shown as a chip, listed first, written to the ledger, and undone', ON, async ($, on) => {
      const w = world(on)
      await fresh($)
      const P = (n: string) => SRC + '/' + n + '.md'
      seedLedger(w, { [CWD]: { [P('a')]: stamp('write', 1_000), [P('b')]: stamp('edit', 2_000), [P('c')]: stamp('text', 3_000) } }, { global: [P('g')], projects: { [ELSE]: [P('x')] } })
      await start($, w, 'files')
      // Global pins reach every project; another project's pin stays there.
      let t = await texts(await mountSide($, 200))
      expect(pathLines(t)).toEqual([P('g'), P('a'), P('b'), P('c')])
      expect(t).not.toContain(P('x'))
      expect(JSON.stringify(await run($, 'pin 4'))).toContain('pinned ' + P('c'))
      await run($, 'pin ' + P('b') + ' global')
      t = await texts(await mountSide($, 200))
      expect(pathLines(t)).toEqual([P('c'), P('b'), P('g'), P('a')])
      expect(t.split('\n').filter(l => l === ' project ')).toHaveLength(1)
      expect(t.split('\n').filter(l => l === ' global  ')).toHaveLength(2)
      expect(written(w).pins).toEqual({ global: [P('g'), P('b')], projects: { [ELSE]: [P('x')], [CWD]: [P('c')] } })
      // Unpin by row or path, from one scope or both.
      expect(JSON.stringify(await run($, 'unpin 1'))).toContain('unpinned ' + P('c') + ' · project')
      await run($, 'unpin ' + P('b'))
      expect(written(w).pins.global).toEqual([P('g')])
      expect(pathLines(await texts(await mountSide($, 200)))).toEqual([P('g'), P('a'), P('b'), P('c')])
      expect(JSON.stringify(await run($, 'pin 9'))).toContain('no row 9')
      expect(JSON.stringify(await run($, 'pin relative/x.md'))).toContain('a path starts with /')
    })

    test('/hub files <words> keeps the rows holding every word, numbers them as shown, and no words clears it', ON, async ($, on) => {
      const w = world(on)
      await fresh($)
      const P = (n: string) => SRC + '/' + n + '.md'
      seedLedger(w, { [CWD]: { [P('alpha-report')]: stamp('write', 1_000), [P('beta-report')]: stamp('write', 2_000), [P('alpha-notes')]: stamp('write', 3_000) } })
      await start($, w, 'files')
      expect(JSON.stringify(await run($, 'files report'))).toContain('files · 2 of 3 · filter report')
      let t = await texts(await mountSide($, 200))
      expect(pathLines(t)).toEqual([P('alpha-report'), P('beta-report')])
      expect(t).toContain(' report ')
      await run($, 'files ALPHA report')
      expect(pathLines(await texts(await mountSide($, 200)))).toEqual([P('alpha-report')])
      // A row number counts the rows shown.
      await run($, 'files notes')
      await run($, 'pin 1')
      expect(written(w).pins.projects[CWD]).toEqual([P('alpha-notes')])
      await run($, 'files nothing-like-it')
      expect(await texts(await mountSide($, 200))).toContain('no match')
      await run($, 'files')
      expect(pathLines(await texts(await mountSide($, 200)))).toHaveLength(3)
    })

    test('the pane stays display only, and the overview points at the tab in at most six lines', ON, async ($, on) => {
      const w = world(on)
      await fresh($)
      seedLedger(w, { [CWD]: Object.fromEntries(['a', 'b', 'c', 'd', 'e', 'f'].map((n, i) => [SRC + '/' + n + '.md', stamp('write', i * 1_000)])) }, { global: [SRC + '/g.md'], projects: {} })
      await start($, w, 'overview')
      const pane = await mountSide($, 200)
      const sec = (await pane.find({ key: 'ov-files' })) as { children: unknown[] } | undefined
      const lines = (sec!.children as unknown[]).flat()
      expect(lines.length).toBeLessThanOrEqual(6)
      expect(JSON.stringify(lines.at(-1))).toContain('/hub side files')
      const t = await texts(pane)
      expect(t).toContain('+4 more files')
      expect(t).not.toContain(',')
      await run($, 'side files')
      const tab = await mountSide($, 200)
      expect(await tab.findAll({ type: 'Button' })).toEqual([])
      expect(await tab.findAll({ type: 'Input' })).toEqual([])
      expect(w.focuses).toEqual([])
    })

    test('the ledger is plain text a human can read: pure pieces', () => {
      expect(pathsIn('See ~/a/b.md, `/Users/x/y.ts`. And (/opt/z/q.json) /hub /tmp https://e.com/a/b.md ../r/s.md /a/../b/c.md')).toEqual(['/Users/alcatraz627/a/b.md', '/Users/x/y.ts', '/opt/z/q.json'])
      expect(pathOfHref('file:///a/b%20c.md')).toBe('/a/b c.md')
      expect(pathOfHref('https://x.dev/a.md')).toBeNull()
      expect(linkFor('/a/b c#1?.md')).toBe('file:///a/b%20c%231%3F.md')
      expect(pathOfHref(linkFor('/a/b c#1?.md'))).toBe('/a/b c#1?.md')
      const ledger = normalizeLedger({ projects: { '/p': { files: { '/p/a': { at: 5, src: 'edit', n: 2, sid: 's' }, '/p/bad': { src: 'edit' } } }, '/q': 7 }, pins: { global: ['/p/a', 3] } })
      expect(Object.keys(ledger.projects['/p']!.files)).toEqual(['/p/a'])
      expect(fileRows(ledger, '/p').map(r => [r.path, r.pin])).toEqual([['/p/a', 'global']])
      expect(filesView(fileRows(ledger, '/p'), 'P/A')).toHaveLength(1)
      expect(filesView(fileRows(ledger, '/p'), 'p a zzz')).toHaveLength(0)
    })
  })

  describe('a task id in a reply', () => {
    const TASKS = CWD + '/tasks/session-ids'
    const seedIds = (w: World) => {
      w.taskStore = TASKS
      w.files[TASKS + '/63.json'] = JSON.stringify({ id: '63', subject: 'Make ids easy to look up', description: 'Click one.', status: 'pending', blockedBy: ['54'] })
      w.files[TASKS + '/54.json'] = JSON.stringify({ id: '54', subject: 'January check', status: 'pending', blockedBy: [] })
      for (const id of [54, 63]) w.exists.add(TASKS + '/' + id + '.json')
    }

    test('only this session\'s tasks become links; PRs, issues, code blocks and unknown ids do not', async ($, on) => {
      const w = world(on)
      seedIds(w)
      await $.classic.SessionStart({ source: 'startup' })
      const m = await $.ui.mount({ plugin: 'gcc-mods', surface: 'terminal', component: 'AssistantMessage', requestId: 'ids', props: { text: 'Did #63, `#54` and #99. issue #63 stays.\n```\n#54\n```', isFirstOfReply: true } as any })
      const link = (id: number) => '[#' + id + '](file://' + TASKS + '/' + id + '.json)'
      expect((await m.find({ type: 'Markdown' }))?.props.text).toBe('Did ' + link(63) + ', ' + link(54) + ' and #99. issue #63 stays.\n```\n#54\n```')
      await m.press({ key: 'am-md-ids', link: { href: 'file://' + TASKS + '/63.json' } })
      expect(w.runs.filter(a => a[0] === 'open')).toEqual([])
      const pane = await $.ui.mount({ plugin: 'gcc-mods', surface: 'terminal', component: 'Pane', requestId: 'gcc-task', props: { title: '#63', isFocused: false, bodyColumns: 60, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} } as any })
      const shown = JSON.stringify(await pane.findAll({ type: 'Text' }))
      for (const words of ['#63', 'Waiting', 'Make ids easy to look up', 'Waits for #54 January check']) expect(shown).toContain(words)
      expect((await pane.find({ type: 'Markdown' }))?.props.text).toBe('Click one.')
    })

    test('/hub task reads one without switching the mod on', async ($, on) => {
      const w = world(on)
      seedIds(w)
      await $.classic.SessionStart({ source: 'startup' })
      const said = async (args: string) => ((await $.command.run({ command: 'hub', args } as any)) as { text: string }).text
      expect(await said('task #63')).toContain('**Make ids easy to look up**')
      expect(await said('task 7')).toBe('No task #7 in this session')
      expect(await said('off')).toContain('off')
    })
  })

  describe('a plain click on a file link in a reply', () => {
    // Each reply is its own instance, so a test can draw several.
    let seq = 0
    let lastId = ''
    const reply = ($: any, text: string) => $.ui.mount({ plugin: 'gcc-mods', surface: 'terminal', component: 'AssistantMessage', requestId: (lastId = 'am' + ++seq), props: { text, isFirstOfReply: true } as any })
    const FILE = '/Users/alcatraz627/.claude/notes/x.md'
    const HREF = 'file://' + FILE
    const opened = (w: World) => w.runs.filter(a => a[0] === 'open')
    const press = async ($: any, w: World) => {
      const m = await reply($, 'Wrote ~/.claude/notes/x.md and [the site](https://example.com/a).')
      await m.press({ key: 'am-md-' + lastId, link: { href: HREF } })
      return m
    }

    test('claims only the file links, and opens the file itself in Chrome, asking no local server', ON, async ($, on) => {
      const w = world(on)
      await $.classic.SessionStart({ source: 'startup' })
      const m = await press($, w)
      expect((await m.find({ type: 'Markdown' }))?.props.pressableLinks).toEqual([HREF])
      expect(opened(w)).toEqual([['open', '-a', 'Google Chrome', HREF]])
      expect(w.deskAsks.filter(a => a.url.includes('p='))).toEqual([])
    })

    const PIC = '/Users/alcatraz627/.claude/output/frame-1.png'

    test('a click on a picture shows it selected in Finder, never in the browser', ON, async ($, on) => {
      const w = world(on)
      w.exists.add(PIC)
      await $.classic.SessionStart({ source: 'startup' })
      const m = await reply($, 'Frame: ~/.claude/output/frame-1.png and notes in ~/.claude/notes/x.md')
      await m.press({ key: 'am-md-' + lastId, link: { href: 'file://' + PIC } })
      expect(opened(w)).toEqual([['open', '-R', PIC]])
    })

    test('with the mod off every file link is still ours to open', async ($, on) => {
      const w = world(on)
      w.exists.add(PIC)
      await $.classic.SessionStart({ source: 'startup' })
      const m = await reply($, 'Frame: ~/.claude/output/frame-1.png and notes in ~/.claude/notes/x.md')
      const md = await m.find({ type: 'Markdown' })
      expect(md?.props.pressableLinks).toEqual(['file://' + PIC, HREF])
      await m.press({ key: 'am-md-' + lastId, link: { href: 'file://' + PIC } })
      await m.press({ key: 'am-md-' + lastId, link: { href: HREF } })
      expect(opened(w)).toEqual([['open', '-R', PIC], ['open', '-a', 'Google Chrome', HREF]])
    })

    test('a link the reply wrote to a plain path is claimed too', async ($, on) => {
      world(on)
      await $.classic.SessionStart({ source: 'startup' })
      const m = await reply($, 'See [the notes](/Users/alcatraz627/.claude/notes/x.md) and [home](~/.claude/notes/x.md).')
      expect((await m.find({ type: 'Markdown' }))?.props.pressableLinks).toEqual([HREF])
    })

    test('a relative path that exists is ours too, whatever its folder, and a line number stays outside the link', async ($, on) => {
      const w = world(on)
      w.exists.add(CWD + '/.claude/output/page.html')
      w.exists.add(CWD + '/sub/a.ts')
      await $.classic.SessionStart({ source: 'startup' })
      const md = await (await reply($, 'See .claude/output/page.html, `sub/a.ts:12`, sub/a.ts:7 and and/or.')).find({ type: 'Markdown' })
      expect(md?.props.pressableLinks).toEqual(['file://' + CWD + '/.claude/output/page.html', 'file://' + CWD + '/sub/a.ts'])
      expect(md?.props.text).toContain('):12, [')
      expect(md?.props.text).toContain('and/or.')
    })

    test('a click on the path in a tool row opens the file in Chrome, with the mod off too', async ($, on) => {
      const w = world(on)
      await $.classic.SessionStart({ source: 'startup' })
      for (const [tool, name] of [['Write', 'Write'], ['Edit', 'Update'], ['Read', 'Read']]) {
        const id = 'tu' + ++seq
        const m = await $.ui.mount({ plugin: 'gcc-mods', surface: 'terminal', component: 'ToolUse', requestId: id, props: { tool_use_id: id, tool, input: { file_path: FILE }, isRunning: false, isErrored: false, isInterrupted: false } as any })
        expect((await m.find({ type: 'Markdown' }))?.props.text).toContain('**' + name + '**([')
        await m.press({ key: 'tu-md-' + id, link: { href: HREF } })
      }
      expect(opened(w)).toEqual(Array(3).fill(['open', '-a', 'Google Chrome', HREF]))
    })

    test('a click on a file an agent sent opens it in Chrome, or shows a picture in Finder', async ($, on) => {
      const w = world(on)
      await $.classic.SessionStart({ source: 'startup' })
      const sent = (id: string, attachments: unknown[]) => $.ui.mount({ plugin: 'gcc-mods', surface: 'terminal', component: 'ToolResult', requestId: id, props: { tool_use_id: id, tool: 'SendUserFile', output: { attachments }, isErrored: false } as any })
      const page = { path: '/tmp/a (1)/big.html', size: 1258291, isImage: false }
      const m = await sent('sf1', [page])
      expect((await m.find({ type: 'Markdown' }))?.props.text).toBe('› [/tmp/a (1)/big.html](file:///tmp/a%20%281%29/big.html) (1.2 MB)')
      await m.press({ key: 'sf-md-0-sf1', link: { href: 'file:///tmp/a%20%281%29/big.html' } })
      expect(opened(w)).toEqual([['open', '-a', 'Google Chrome', 'file:///tmp/a%20%281%29/big.html']])
      const pic = await sent('sf2', [{ path: PIC, size: 1, isImage: true }])
      await pic.press({ key: 'sf-md-0-sf2', link: { href: 'file://' + PIC } })
      expect(opened(w).at(-1)).toEqual(['open', '-R', PIC])
    })

    test('a reply with no file link is left to the engine', async ($, on) => {
      world(on)
      await $.classic.SessionStart({ source: 'startup' })
      expect(await (await reply($, 'Plain words and https://example.com/a only.')).find({ type: 'Markdown' })).toBeUndefined()
      await $.command.run({ command: 'hub', args: 'on' } as any)
      expect(await (await reply($, 'Plain words and https://example.com/a only.')).find({ type: 'Markdown' })).toBeUndefined()
    })
  })

  describe('the desk and inbox tabs', () => {
    const waiting = JSON.stringify({
      replies: [{ card: { id: 'c1', ref: 12, state: 'answered', project: '/Users/alcatraz627/Code/Claude/frontdesk', text: 'the ask', updated: NOW / 1000 - 300 }, last: { kind: 'reply', body: 'the answer words' }, thread: [] }],
      asks: [{ msgId: 'm1', from: 'sb', kind: 'query', body: 'can I restart pm2?', ts: NOW / 1000 - 3600, answered: false }],
      unsorted: [{ id: 'c2', ref: 13, state: 'held', project: null, text: 'loose card', updated: NOW / 1000 - 7200 }],
      gates: [{ id: 'c3', ref: 14, state: 'draft', project: '/x/y/zed', text: 'needs you', updated: NOW / 1000 - 86_400, needsOwner: { since: 1 } }],
      hints: {},
    })
    const recent = JSON.stringify({ recent: [{ card: { id: 'c9', ref: 7, state: 'delivered', project: '/a/b/slack-automation', text: 'card text' }, kind: 'sent', from: 'user', body: 'sent body words', ts: NOW / 1000 - 120 }] })
    const rowOf = (t: string, start: string) => t.split('\n').find(l => l.startsWith(start))!
    const fresh = ($: any) => $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    const allowed = (w: World) => Object.keys(w.writes).filter(k => !k.endsWith('gcc-desk-probe.json') && !k.endsWith('gcc-mods.json'))

    test('desk tab: a line per waiting card and per recent event, in state words, from what the desk poll already read', ON, async ($, on) => {
      const w = world(on)
      w.deskBody = () => waiting
      w.recentBody = () => recent
      await fresh($)
      await start($, w, 'desk')
      const t = await texts(await mountSide($, 200))
      expect(t).toContain('[desk]')
      expect(t).toContain('4 waiting · 1 recent')
      expect(rowOf(t, 'answered')).toMatch(/^answered\s+#12\s+frontdesk\s+5m\s+the answer words$/)
      expect(rowOf(t, 'asked')).toMatch(/^asked\s+-\s+sb\s+1h\s+can I restart pm2\?$/)
      expect(rowOf(t, 'unsorted')).toMatch(/^unsorted\s+#13\s+-\s+2h\s+loose card$/)
      expect(rowOf(t, 'gate')).toMatch(/^gate\s+#14\s+zed\s+24h\s+needs you$/)
      expect(rowOf(t, 'sent')).toMatch(/^sent\s+#7\s+slack-automation\s+2m\s+sent body words$/)
      // Reuse, no second poller: the poll's own answer, and the recent events asked for once.
      expect(w.deskAsks.filter(a => a.url.endsWith('/api/waiting'))).toHaveLength(1)
      expect(w.deskAsks.filter(a => a.url.endsWith('/api/recent'))).toHaveLength(1)
    })

    test('desk tab says not answering when the desk is down, and reads without writing anything', ON, async ($, on) => {
      const w = world(on)
      w.deskFail = 'timeout'
      await fresh($)
      await start($, w, 'desk')
      await w.clock.advance(61_000)
      expect(await texts(await mountSide($, 200))).toContain('not answering')
      w.deskFail = null
      w.deskBody = () => waiting
      await $.command.run({ command: 'hub', args: 'side overview' } as any)
      await w.clock.advance(61_000)
      expect(await texts(await mountSide($, 200))).toContain('answered  #12  the answer words')
      expect(w.deskAsks.every(a => (a.method ?? 'GET') === 'GET' && a.body === undefined && /\/api\/(waiting|recent|projects)$/.test(a.url))).toBe(true)
      expect(allowed(w)).toEqual([])
      expect(w.submitted).toEqual([])
      expect(w.fills).toEqual([])
    })

    const MAIL = { options: { startOn: true, wake: true } }
    const inboxOf = (w: World) => {
      const m = (id: string, from: string, state: string | undefined, ts: number, body: string, kind = 'inform') => ({ id, kind, fromAlias: from, ts, body, ...(state ? { deliveryState: state } : {}) })
      w.inbox = () => JSON.stringify({ messages: [m('s1', 'old', 'surfaced', NOW / 1000 + 1, 'already seen words'), m('n1', 'peer-a', 'queued', NOW / 1000 + 5, 'ping about the build', 'query'), m('o1', 'test-ses', 'delivered', NOW / 1000 + 9, 'what I sent'), m('n2', 'peer-b', 'delivered', NOW / 1000 + 8, 'x'.repeat(200))] })
    }

    test('inbox tab: one line a message, new first and newest first, then seen, then sent', MAIL, async ($, on) => {
      const w = world(on)
      inboxOf(w)
      await fresh($)
      await start($, w, 'inbox')
      await w.clock.advance(30_000)
      const t = await texts(await mountSide($, 200))
      expect(t).toContain('[inbox]')
      expect(t).toContain('2 new · 1 seen · 1 sent')
      const order = ['peer-b', 'peer-a', 'old', 'test-ses'].map(n => t.indexOf(n + ' '))
      expect(order.every(i => i > 0)).toBe(true)
      expect([...order].sort((a, b) => a - b)).toEqual(order)
      expect(rowOf(t, 'new  ')).toMatch(/^new\s+peer-b\s+inform\s+now\s+x+$/)
      expect(rowOf(t, 'new  ')).not.toContain('x'.repeat(81))
      expect(rowOf(t, 'seen')).toMatch(/^seen\s+old\s+inform\s+\S+\s+already seen words$/)
      expect(rowOf(t, 'sent')).toMatch(/^sent\s+test-ses\s+inform\s+\S+\s+what I sent$/)
    })

    test('inbox tab only peeks: no consume, no write, no wake, no reply', MAIL, async ($, on) => {
      const w = world(on)
      inboxOf(w)
      await fresh($)
      await start($, w, 'inbox')
      await w.clock.advance(61_000)
      const ipc = w.runs.filter(a => a[0] === 'claude-ipc')
      expect(ipc.some(a => a[1] === 'inbox')).toBe(true)
      expect(ipc.every(a => ['inbox', 'peers'].includes(a[1]!) && !a.includes('--consume'))).toBe(true)
      expect(allowed(w)).toEqual([])
      expect(w.submitted).toEqual([])
    })

    test('overview: each of the three has a section of at most six lines that points at its tab', MAIL, async ($, on) => {
      const w = world(on)
      inboxOf(w)
      w.deskBody = () => waiting
      await fresh($)
      await start($, w, 'overview')
      await w.clock.advance(61_000)
      const pane = await mountSide($, 200)
      for (const name of ['files', 'desk', 'inbox']) {
        const sec = (await pane.find({ key: 'ov-' + name })) as { children: unknown[] } | undefined
        const lines = (sec!.children as unknown[]).flat()
        expect(lines.length).toBeLessThanOrEqual(6)
        expect(JSON.stringify(lines.at(-1))).toContain('/hub side ' + name)
      }
      const t = await texts(pane)
      expect(t).toContain('answered  #12  the answer words')
      expect(t).toContain('new  peer-b  ')
      expect(t).not.toContain(',')
    })
  })

  test('the pane is not read while it is closed', ON, async ($, on) => {
    const w = world(on)
    seed(w)
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await $.classic.SessionStart({ source: 'startup' })
    await w.clock.advance(61_000)
    expect(w.runs.filter(a => a.join(' ').includes('task.sh store') || a.includes('tail') || a.join(' ').includes('mcp list'))).toEqual([])
  })
})

describe('the image opener', () => {
  const ROOT = '/private/tmp/claude-501'
  const DIR = ROOT + '/-Users-alcatraz627--claude/test-session-0001/images'
  const seedImages = (w: World) => {
    w.dirs[ROOT] = [{ name: '-Users-alcatraz627--claude', kind: 'dir' }, { name: 'other', kind: 'dir' }]
    w.dirs[ROOT + '/-Users-alcatraz627--claude'] = [{ name: 'test-session-0001', kind: 'dir' }]
    w.dirs[ROOT + '/other'] = [{ name: 'aaaa', kind: 'dir' }]
    w.exists.add(DIR)
    w.exists.add(DIR + '/1.png')
    w.exists.add(DIR + '/3.png')
    w.box = { text: 'look at [Image #1] and [Image #3] please', cursor: 4 }
  }
  const mountView = ($: any, cols = 60) => $.ui.mount({ plugin: 'gcc-mods', surface: 'terminal', component: 'Pane', requestId: 'gcc-image', props: { title: 'images', isFocused: false, bodyColumns: cols, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} } as any })
  const withImages = async ($: any, w: W) => {
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await $.classic.SessionStart({ source: 'startup' })
    await w.clock.advance(1_000)
  }

  test('a draft with [Image #n] gets a band row with an open button per image and a view button', ON, async ($, on) => {
    const w = world(on)
    w.pathPy = () => ok(JSON.stringify({ goals: [] }))
    seedImages(w)
    await withImages($, w)
    const band = await mountBand($)
    const row = await band.find({ key: 'row-images' })
    expect(row?.props.flexDirection).toBe('row')
    expect(row?.text).toContain('2 images')
    const keys = ((await band.findAll({ type: 'Button' })) as { key?: string }[]).map(b => b.key)
    expect(keys).toEqual(['img-open-1', 'img-open-3', 'img-view', 'img-copy', 'skip-images', 'img-hide'])
    const variants = ((await band.findAll({ type: 'Button' })) as { props: Record<string, unknown> }[]).filter(b => b.props.variant === 'primary')
    expect(variants.length).toBe(1)
  })

  test('open runs open on that image file; view opens an unfocused pane with the big image', ON, async ($, on) => {
    const w = world(on)
    w.pathPy = () => ok(JSON.stringify({ goals: [] }))
    seedImages(w)
    await withImages($, w)
    const band = await mountBand($)
    await band.press({ key: 'img-open-3' })
    expect(w.runs.at(-1)).toEqual(['open', DIR + '/3.png'])
    await band.press({ key: 'img-view' })
    expect(w.opens.at(-1)).toMatchObject({ id: 'gcc-image' })
    expect(w.opens.at(-1)!.focus).toBeUndefined()
    const pane = await mountView($, 140)
    const images = (await pane.findAll({ type: 'Image' })) as { props: { source: unknown } }[]
    expect(images.map(i => i.props.source)).toEqual([{ file: DIR + '/1.png', format: 'png' }, { file: DIR + '/3.png', format: 'png' }])
    expect(await pane.findAll({ type: 'Button' })).toEqual([])
    expect(await pane.findAll({ type: 'Input' })).toEqual([])
    // The pane has no copy Button (a pressed Button would keep the keyboard), so the paths are plain text.
    const shown = ((await pane.findAll({ type: 'Text' })) as { text: string }[]).map(t => t.text).join('\n')
    expect(shown).toContain(DIR + '/1.png')
    expect(shown).toContain(DIR + '/3.png')
  })

  test('copy path puts the image file paths on the clipboard with a toast, and has no hotkey', ON, async ($, on) => {
    const w = world(on)
    w.pathPy = () => ok(JSON.stringify({ goals: [] }))
    seedImages(w)
    await withImages($, w)
    const band = await mountBand($)
    const copy = (await band.find({ key: 'img-copy' })) as { props: Record<string, unknown> } | undefined
    expect(copy?.props.label).toBe('📋 copy paths')
    expect(copy?.props.hotkey).toBeUndefined()
    await band.press({ key: 'img-copy' })
    expect(w.copies).toEqual([DIR + '/1.png\n' + DIR + '/3.png'])
    expect(w.toasts.at(-1)).toBe('Copied 2 image paths')
    expect(w.fills).toEqual([])
  })

  test('with one image the button reads copy path and copies that one path', ON, async ($, on) => {
    const w = world(on)
    w.pathPy = () => ok(JSON.stringify({ goals: [] }))
    seedImages(w)
    w.box = { text: 'only [Image #3]', cursor: 0 }
    await withImages($, w)
    const band = await mountBand($)
    expect(((await band.find({ key: 'img-copy' })) as any)?.props.label).toBe('📋 copy path')
    await band.press({ key: 'img-copy' })
    expect(w.copies).toEqual([DIR + '/3.png'])
    expect(w.toasts.at(-1)).toBe('Copied ' + DIR + '/3.png')
  })

  test('the draft is read once a second at most, and only changes redraw', ON, async ($, on) => {
    const w = world(on)
    w.pathPy = () => ok(JSON.stringify({ goals: [] }))
    seedImages(w)
    await withImages($, w)
    const before = [w.runs.length, w.listed.length]
    await w.clock.advance(1_000)
    await w.clock.advance(1_000)
    // Nothing changed: no directory search again and no process run for it.
    expect([w.runs.length, w.listed.length]).toEqual(before)
    w.box = { text: 'no images now', cursor: 0 }
    await w.clock.advance(1_000)
    expect(await (await mountBand($)).find({ key: 'row-images' })).toBeUndefined()
  })

  test('when the image file cannot be found the row says so and offers no open button', ON, async ($, on) => {
    const w = world(on)
    w.pathPy = () => ok(JSON.stringify({ goals: [] }))
    w.box = { text: '[Image #2]', cursor: 0 }
    await withImages($, w)
    const band = await mountBand($)
    expect((await band.find({ key: 'row-images' }))?.text).toContain('not found')
    expect((await band.findAll({ type: 'Button' })).map((b: any) => b.key)).toEqual(['skip-images', 'img-hide'])
  })

  test('no image button carries a hotkey, and the row never touches the draft', ON, async ($, on) => {
    const w = world(on)
    w.pathPy = () => ok(JSON.stringify({ goals: [] }))
    seedImages(w)
    await withImages($, w)
    const band = await mountBand($)
    const buttons = (await band.findAll({ type: 'Button' })) as { props: Record<string, unknown> }[]
    expect(buttons.length).toBe(6)
    expect(buttons.filter(b => b.props.hotkey !== undefined)).toEqual([])
    await band.press({ key: 'img-view' })
    await band.press({ key: 'img-open-1' })
    expect(w.fills).toEqual([])
    await band.press({ key: 'img-hide' })
    expect(await (await mountBand($)).find({ key: 'row-images' })).toBeUndefined()
  })
})

describe('counts, seat output and the wire log (the mod is off in all of these)', () => {
  const COUNTS = HOME_LOGS + '/gcc-mods.json'
  const WIRE = HOME_LOGS + '/gcc-mods-wire.json'
  const boot = async ($: any, w: W) => {
    await $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true })
    await w.clock.advance(61_000)
  }
  const spawn = ($: any, prompt: string) => $.agent.spawn({ prompt, description: 'seat', subagentType: 'general-purpose' } as any)
  const report = ($: any, agentId: string, text = 'findings', status = 'completed') => $.agent.report({ agentId, subagentType: 'general-purpose', provider: { plugin: 'engine', tier: 'core' }, status, text } as any)

  test('every handler counts itself in memory, and the minute timer writes the week-keyed shape the other mods use', async ($, on) => {
    const w = world(on)
    await boot($, w)
    // Counts other tests left are written by now; start the log clean.
    delete w.files[COUNTS]
    delete w.writes[COUNTS]
    for (let i = 0; i < 3; i++) await $.classic.Stop({ last_assistant_message: 'x' } as any)
    for (let i = 0; i < 2; i++) await $.prompt.submit({ text: 'go' } as any)
    await $.session.measure({ context: { percent: 10 }, rateLimits: [], cost: {} } as any)
    // No file is touched per call.
    expect(w.writes[COUNTS]).toBeUndefined()
    await w.clock.advance(61_000)
    expect(JSON.parse(w.writes[COUNTS]!)).toEqual({ [isoWeek(NOW + 61_000)]: { 'classic.Stop': 3, 'prompt.submit': 2, 'session.measure': 1 } })
    // A second flush adds to the file, not over it, and a quiet minute writes nothing.
    await $.classic.Stop({ last_assistant_message: 'x' } as any)
    await w.clock.advance(61_000)
    expect(Object.values(JSON.parse(w.writes[COUNTS]!)).map((row: any) => row['classic.Stop'])).toEqual([4])
    delete w.writes[COUNTS]
    await w.clock.advance(61_000)
    expect(w.writes[COUNTS]).toBeUndefined()
  })

  test('the report of a seat gets a line naming the file it was told to write: its size, or MISSING', async ($, on) => {
    const w = world(on)
    w.exists.add('/out/a.md')
    w.sizes['/out/a.md'] = 8396
    const a = await spawn($, 'Research X. Output path: /out/a.md. Write before returning.')
    const b = await spawn($, 'Research Y and write your findings to /out/b.md when done.')
    const c = await spawn($, 'Say hello.')
    expect(await report($, a.agentId)).toEqual({ text: '[output file: /out/a.md, 8.2 KB]\nfindings' })
    expect(await report($, b.agentId)).toEqual({ text: '[output file MISSING: /out/b.md]\nfindings' })
    // No path in the prompt, an empty report, and a report nobody spawned here all pass untouched.
    expect(await report($, c.agentId)).toEqual({ text: 'findings' })
    expect(await report($, a.agentId, '')).toEqual({ text: '' })
    expect(await report($, 'someone-else')).toEqual({ text: 'findings' })
  })

  test('a check that errors delivers the report as it was, and a report is never consumed', async ($, on) => {
    const w = world(on)
    w.exists.add('/out/a.md')
    const a = await spawn($, 'Write to /out/a.md.')
    w.statFail = 'EACCES'
    expect(await report($, a.agentId)).toEqual({ text: 'findings' })
    w.statFail = null
    const r = await report($, a.agentId, 'failed halfway', 'failed')
    expect(r.consumed).toBeUndefined()
    expect(r.text).toBe('[output file: /out/a.md, 0 B]\nfailed halfway')
  })

  test('the output path is the absolute file closest after "write" or "output", never an input, a URL or a bare name', () => {
    // "your output file" named early, a source path next, the real target later (18 Dec).
    // A dotted folder named first ("Write only inside ~/.claude/scripts/gdoc/") is not the file (18 Dec).
    expect(outputPathIn('Write only inside /u/.claude/scripts/gdoc/ and your report file. Write your report to /u/.claude/r/gdoc-build.md BEFORE returning.')).toBe('/u/.claude/r/gdoc-build.md')
    expect(outputPathIn('Do not change any file except your output file.\n\nSources to sweep:\n1. ~/.claude/proposals.jsonl via the list verb.\n- Write your report to /r/inventory.md BEFORE returning.')).toBe('/r/inventory.md')
    expect(outputPathIn('Read /in/spec.md then write the audit to ~/out/audit.md.')).toBe('/Users/alcatraz627/out/audit.md')
    expect(outputPathIn('Output path (write before returning): /out/x.json')).toBe('/out/x.json')
    expect(outputPathIn('Output notes: https://example.com/page.html and a bare report.md')).toBeNull()
    expect(outputPathIn('Fix the bug in /src/a.ts')).toBeNull()
    // "output" inside a path is not the instruction word (it read a cut-off path, 11 Dec).
    expect(outputPathIn('Follow /Users/me/.claude/output/run/brief.md. Report: fix.md, written before returning.')).toBeNull()
    expect(outputPathIn('Brief: /a/.claude/output/b.md. Write it to /a/.claude/output/report.md')).toBe('/a/.claude/output/report.md')
  })

  test('peer mail in and out is logged by kind, agent, first 80 characters and time, and always passed on', async ($, on) => {
    const w = world(on)
    await boot($, w)
    delete w.files[WIRE]
    delete w.writes[WIRE]
    const long = 'from a PEER agent:\n' + 'word '.repeat(40)
    const got = await $.session.receive({ origin: { kind: 'peer' }, text: long, agentId: 'a1' } as any)
    const sent = await $.session.send({ to: 'peer-x', text: 'ping', origin: { kind: 'model' } } as any)
    // Passed on untouched, never consumed.
    expect(got).toEqual({ text: long })
    expect(sent).toEqual({ isDelivered: true })
    await w.clock.advance(61_000)
    const rows = (Object.values(JSON.parse(w.writes[WIRE]!)) as any[][]).flat()
    expect(rows.length).toBe(2)
    expect(rows[0]).toMatchObject({ dir: 'receive', kind: 'peer', agent: 'a1' })
    expect(rows[0].head).toBe(long.replace(/\s+/g, ' ').trim().slice(0, 80))
    expect(rows[0].head.length).toBe(80)
    expect(new Date(rows[0].at).getTime()).toBeGreaterThanOrEqual(NOW)
    expect(rows[1]).toMatchObject({ dir: 'send', kind: 'model', agent: null, to: 'peer-x', head: 'ping' })
  })
})
