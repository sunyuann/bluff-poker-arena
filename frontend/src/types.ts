export type ActionType = 'fold' | 'check' | 'call' | 'bet' | 'raise'

export interface LeaderboardEntry {
  name: string
  hands_played: number
  hands_won: number
  net_chips: number
  bb_per_100: number
  corrections: number
  errors: number
  vpip: number
  pfr: number
  bluff_frequency: number
  tilt_events: number
}

export interface TrainingPoint {
  iteration: number
  exploitability: number | null
  mean_positive_regret: number
  infosets: number
}

export interface TrainingMetrics {
  game: string
  metric: string
  points: TrainingPoint[]
}

export interface HandSummary {
  id: number
  table_id: string
  hand_number: number
  seed: string | null
  button: number
  small_blind: number
  big_blind: number
  players: string[]
  stacks_start: number[]
  stacks_end: number[]
  net: number[]
  created_at: string
}

export interface HandReplay {
  hand: HandSummary
  events: GameEvent[]
}

export interface TableStatus {
  table_id: string
  running: boolean
  paused: boolean
  hands_played: number
  players: string[]
  stacks: number[]
  blinds: number[]
  human_seat: number | null
}

export interface BotInfo {
  id: string
  name: string
  blurb: string
}

export interface GameEvent {
  kind: string
  [key: string]: unknown
}

export interface Envelope {
  event: GameEvent
  meta: { table_id?: string; [key: string]: unknown }
}

export interface SeatView {
  seat: number
  name: string
  stack: number
  streetBet: number
  folded: boolean
  allIn: boolean
  dealtIn: boolean
  holeCards: string[]
  isButton: boolean
  isToAct: boolean
  lastAction?: string
}

export type SeatMood = 'calm' | 'happy' | 'mad' | 'smug' | 'sad' | 'thinking'

export interface HandLogLine {
  id: string
  text: string
}

export interface TableViewState {
  players: string[]
  stacks: number[]
  streetBets: number[]
  folded: boolean[]
  allIn: boolean[]
  dealtIn: boolean[]
  holeCards: (string[] | null)[]
  board: string[]
  pot: number
  street: string
  button: number
  toAct: number | null
  handNumber: number
  blinds: [number, number]
  lastActions: (string | null)[]
  handLog: HandLogLine[]
  moods: SeatMood[]
  awaiting: AwaitingPayload | null
  chat: ChatLine[]
  /** What each seat is saying right now (speech bubble), or null. */
  speech: (ChatLine | null)[]
  /** Latest narrator caption (board reads, all-ins, showdowns, feuds). */
  narration: { id: string; text: string; cue: string } | null
  reasoning: ReasoningLine[]
  insight: DecisionInsightView | null
  /** Seat whose latest Decision Lab tag was `bluff` (cleared on next insight / hand). */
  pendingBluffSeat: number | null
  /** Current known-hand runout equity per seat (null if folded / unknown). */
  liveEquities: (number | null)[]
  equityCurve: EquitySnapshot[]
  /** Public-information posterior range per seat (null until it acts). */
  ranges: (RangeView | null)[]
  /** At showdown: the five cards making each revealed hand, and its name. */
  bestFive: (string[] | null)[]
  handNames: (string | null)[]
  /** The main pot's winning moment, once a contested showdown is decided. */
  showdown: ShowdownMoment | null
}

export interface ShowdownMoment {
  winners: number[]
  /** Union of the winners' best five cards: what lights up on the felt. */
  cards: string[]
  description: string
  amount: number
}

export interface RangeView {
  seat: number
  street: string
  /** Probability mass of each of the 169 hand classes (13×13, row-major). */
  mass: number[]
  /** Effective number of combos left, out of 1,326. */
  combos: number
  /** Mean hand-strength percentile of the range (0.5 = uniform). */
  strength: number
  cause: string
}

export interface EquitySnapshot {
  street: string
  seats: number[]
  equities: number[]
  samples: number
  exact: boolean
}

export interface TableSnapshot {
  table_id: string
  running: boolean
  paused: boolean
  hands_played: number
  players: string[]
  stacks: number[]
  blinds: number[]
  human_seat: number | null
  action_delay_s: number
  chatter?: number
  pause_s: number
  last_seq: number
  events: GameEvent[]
  live: {
    hand_number: number
    street: string
    board: string[]
    pot: number
    button: number
    to_act: number | null
    stacks: number[]
    street_bets: number[]
    folded: boolean[]
    all_in: boolean[]
    dealt_in: boolean[]
    hole_cards: (string[] | null)[]
  } | null
}

export interface AwaitingPayload {
  seat: number
  hole_cards: string[]
  board: string[]
  street: string
  pot: number
  to_call: number
  can_check: boolean
  call_amount: number
  raise_type: string | null
  min_raise_to: number
  max_raise_to: number
  legal: string[]
}

export interface ChatLine {
  id: string
  /** -1 for the narrator. */
  seat: number
  name: string
  text: string
  at: number
  /** Seat being addressed, and its display name. */
  to: number | null
  toName: string | null
  /** Face the speaker pulls while the line is up. */
  mood: SeatMood | null
}

export interface ReasoningLine {
  id: string
  seat: number
  name: string
  text: string
  at: number
}

export interface DecisionInsightView {
  seat: number
  action: string
  amount: number
  pot: number
  street: string
  equity: number | null
  pot_odds: number | null
  call_threshold: number | null
  raise_threshold: number | null
  tag: string
  mix: [string, number][]
  confidence: number | null
  training_iterations: number | null
  /** Strategy per hand bucket at this spot: [fold, passive, aggressive]. */
  heat: number[][]
  heat_bucket: number | null
  heat_kind: string
  visits: number | null
  solve_iters: number | null
  solve_ms: number | null
  exploit_pct: number | null
  /** Learned read on the opponent(s); empty/null until Fox has seen some play. */
  read_who: string
  read_fold: number | null
  read_aggr: number | null
  read_confidence: number | null
  /** The blueprint's mix before the read bent it. */
  base_mix: [string, number][]
}

export interface PreflopBuckets {
  buckets: number
  classes: Record<string, number>
}

export interface CfrShowcase {
  infosets: number
  iterations: number
  preflop_buckets: number
  spots: { key: string; title: string; heat: number[][] }[]
  river: {
    board: string
    pot: number
    stack: number
    buckets: number
    iterations: number
    elapsed_ms: number
    exploit_pct: number
    trace: { iteration: number; exploit_pct: number }[]
    actions: string[]
    strategy: number[][]
  }
}

export interface BenchmarkMatchup {
  a: string
  b: string
  deals: number
  bb_per_100: number
  ci95: number
  wins: number
  ties: number
  losses: number
  seconds: number
}

export interface BenchmarkReport {
  kinds: string[]
  deals: number
  seed: number
  stack: number
  big_blind: number
  created_at: number
  seconds: number
  matchups: BenchmarkMatchup[]
  ratings: Record<string, { elo: number; lo: number; hi: number }>
  worst_matchup: Record<string, { bb_per_100: number; ci95: number; vs: string }>
}

export interface BenchmarkStatus {
  status: 'idle' | 'running' | 'done' | 'error'
  done: number
  total: number
  deals: number
  error: string | null
  report: BenchmarkReport | null
}

export function emptyTableState(players: string[] = [], stacks: number[] = []): TableViewState {
  const n = players.length
  return {
    players,
    stacks: stacks.length ? stacks : Array(n).fill(0),
    streetBets: Array(n).fill(0),
    folded: Array(n).fill(false),
    allIn: Array(n).fill(false),
    dealtIn: Array(n).fill(false),
    holeCards: Array(n).fill(null),
    board: [],
    pot: 0,
    street: 'preflop',
    button: 0,
    toAct: null,
    handNumber: 0,
    blinds: [50, 100],
    lastActions: Array(n).fill(null),
    handLog: [],
    moods: Array(n).fill('calm'),
    awaiting: null,
    chat: [],
    speech: Array(n).fill(null),
    narration: null,
    reasoning: [],
    insight: null,
    pendingBluffSeat: null,
    liveEquities: Array(n).fill(null),
    equityCurve: [],
    ranges: Array(n).fill(null),
    bestFive: Array(n).fill(null),
    handNames: Array(n).fill(null),
    showdown: null,
  }
}
