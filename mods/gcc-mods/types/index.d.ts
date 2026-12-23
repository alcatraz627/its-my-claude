// The values gcc-mods keeps in $.state for the session. Every one is a VIEW
// over a gcc file or command; the files (gs, claude-ipc, decision pages, the
// checkpoint index) stay the source of truth and the mod never writes them.

export type AcceptRow = { id: string; kind: string; status: string }
export type TaskRow = { id: string; state: string; gate: string | null; blockedBy: string[] }
export type GoalView = { id: string; outcome: string; accept: AcceptRow[]; tasks: TaskRow[] }
export type GoalsSnap = { goals: GoalView[]; at: number; error: string | null }

export type Catchup = {
  name: string
  path: string
  at: number
  summary: string
  source: string
  state: 'offered' | 'loaded' | 'skipped'
}

// `tokens` and `window` are the last response's real input side and the model's window.
export type Meter = { ctx: number | null; week: number | null; tokens: number | null; window: number | null; at: number }

export type Seat = {
  id: string
  agentId: string | null
  name: string
  startedAt: number
  endedAt: number | null
  durationMs: number | null
  outputPath: string | null
  hasOutput: boolean | null
  isBackground: boolean
  wokeAt: number | null
}

// One ipc message this session received or sent. A sent one is stored as read,
// so it never counts as new. `deliveryState` is the broker's own word for how far
// the message got; null when an older broker does not say.
export type DeliveryState = 'queued' | 'delivered' | 'surfaced'
// `head` is the first words of the body, kept only so the inbox tab can show a line;
// the wake never carries it.
export type Msg = { id: string; from: string; kind: string; at: number; isRead: boolean; deliveryState: DeliveryState | null; head: string }
// `enabledAt` is when the mod switched on in this session: without a delivery
// state, a message older than that is never news.
export type Mail = { messages: Msg[]; at: number; lastWakeAt: number; enabledAt: number; error: string | null }

export type Idle = { since: number | null; openRows: number; continueOfferedAt: number | null }

// A pending decision page, as much as the band and the wake need: whose it is
// and how many calls it carries. The page itself is answered in the browser.
// `waiting` is false once the ledger dropped the page but its answer file is still
// unread: kept only so the wake fires, never shown as waiting on the owner.
export type DecideSet = { slug: string; title: string; project: string; session: string; calls: number; waiting?: boolean }
// `dismissed` mirrors decision-page.sh's band list: pages kept off the band but
// still listed in the side pane.
export type Decide = { pending: DecideSet[]; answered: string[]; dismissed: string[]; at: number }

// The band's look: S1 one line (default), S2 accent bar, S3 rounded box.
export type Preset = 'S1' | 'S2' | 'S3'
export type View = { isBandHidden: boolean; preset: Preset }

// What the display-only side pane shows. Each block keeps its own refresh time
// so a slow source (the MCP health check) is not re-run on every tick. Nothing
// here ever holds an env value, a header or a token: the MCP rows carry only a
// name, a state, a transport and a command or URL already stripped of secrets.
export type SideTab = 'overview' | 'tasks' | 'decisions' | 'files' | 'desk' | 'inbox' | 'mcp' | 'plugins' | 'mods' | 'injections' | 'context'
// One decision page as the side pane lists it: every project's, marked here or not.
export type SidePage = { slug: string; title: string; project: string; calls: number; isHere: boolean; isDismissed: boolean }
export type SideTask = { id: string; subject: string; status: string; blockedBy: string[] }
export type McpRow = { name: string; state: 'ok' | 'auth' | 'failed'; transport: string; target: string; file: string }
export type PluginRow = { id: string; name: string; marketplace: string; enabled: boolean; version: string; path: string }
// One loaded mod: its state, a few words on what it does, and this week's fire
// counts from logs/mods/<name>.json. `fires` is null when the mod keeps no
// week-keyed counts.
export type ModRow = { name: string; state: 'ON' | 'OFF'; does: string; fires: number | null; handlers: { name: string; n: number }[] }
// A folder frontdesk knows as a place (its "project"): the slug names it.
export type Place = { slug: string; path: string }
// How a file got on the files tab: written or edited by a tool call, named in a
// reply, or pinned by hand.
export type FileSrc = 'write' | 'edit' | 'text' | 'pin'
// One file on the files tab: where it was last seen, how often, and its pin.
export type FileRow = { path: string; at: number; n: number; src: FileSrc; pin: 'project' | 'global' | null }
export type PlugFire = { plug: string; fired: number; chars: number; last: number; event: string; script: string }
// Token estimates from $.session.usage({ breakdown }): MCP tool schemas by server,
// and skill listings by plugin. `ok` is false when the engine gave no breakdown.
export type SideCost = { servers: Record<string, { total: number; loaded: number }>; skills: Record<string, number>; at: number; ok: boolean }
// The fields of the engine's summary breakdown the context tab reads. The whole
// breakdown is kept as it came (the contract cannot import the engine's type);
// null when the engine gave none.
export type CtxBreakdown = {
  categories: { name: string; tokens: number; kind: 'used' | 'free' | 'buffer' | 'deferred' }[]
  totalTokens: number
  rawMaxTokens: number
  autoCompactThreshold?: number
  memoryFiles: { path: string; type: string; tokens: number }[]
}
export type SideContext = { breakdown: CtxBreakdown | null; at: number }
export type Side = {
  isOpen: boolean
  tab: SideTab
  tasks: { store: string | null; rows: SideTask[]; at: number; triedAt: number; error: string | null }
  mcp: { rows: McpRow[]; at: number; error: string | null }
  plugins: { rows: PluginRow[]; at: number }
  mods: { rows: ModRow[]; at: number; error: string | null }
  // `root` is the frontdesk place (else the folder) the rows belong to; `rows`
  // is every file of it, pinned first; `filter` is what /hub files was given.
  files: { root: string; name: string; rows: FileRow[]; filter: string; places: Place[]; placesAt: number; at: number; error: string | null }
  fires: { rows: PlugFire[]; at: number; error: string | null }
  cost: SideCost
  context: SideContext
}

// Where the session stands, as scripts/goals/session_status.py read it from the conversation.
export type PictureItem = { text: string; do?: string }
export type Picture = { headline: string; needs_you: PictureItem[]; doing: PictureItem[]; left: PictureItem[]; done: PictureItem[]; done_count: number; note: string }

// Images named in the prompt draft ([Image #n]) and where their files live.
export type Images = {
  nums: number[]
  sid: string
  dir: string | null
  files: Record<string, string>
  // The draft's image set the owner dismissed the row for.
  dismissed: string
}

// What the frontdesk poll last saw (hooks/desk.ts). `count` is answered cards
// the owner has not closed; `good` is the last reading that got an answer.
export type DeskState = 'reading' | 'none' | 'waiting' | 'no-port' | 'timeout' | 'bad-reply'
export type Desk = { state: DeskState; count: number; at: number; good: { count: number; at: number } | null }
// One card line on the desk tab. `state` is a word: answered, asked, unsorted or
// gate for what waits, and the event kind (reply, sent, created...) for recent.
export type DeskCard = { id: string; ref: number | null; state: string; project: string; head: string; at: number }
export type DeskCards = { waiting: DeskCard[]; recent: DeskCard[]; at: number; recentAt: number }

declare module 'claude-code' {
  interface PluginState {
    'gcc-mods': {
      desk: Desk
      deskCards: DeskCards
      view: View
      goals: GoalsSnap | null
      catchup: Catchup | null
      // The checkpoint this session's own /core-dump wrote.
      dump: { name: string; path: string } | null
      meter: Meter
      seats: Seat[]
      mail: Mail
      idle: Idle
      decide: Decide
      side: Side
      picture: Picture | null
      images: Images
      // Main turns finished this session, and band rows skipped for it.
      turns: number
      skipped: string[]
    shownTask: string | null
      // null until /hub on or /hub off decides it this session; the startOn switch fills in.
      enabled: boolean | null
    }
  }
}
