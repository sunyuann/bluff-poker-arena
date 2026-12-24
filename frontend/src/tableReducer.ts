import { seatDisplayName } from './characters'
import {
  emptyTableState,
  type AwaitingPayload,
  type DecisionInsightView,
  type GameEvent,
  type HandLogLine,
  type SeatMood,
  type TableViewState,
} from './types'

let lineId = 0
const nextId = () => `line-${++lineId}`

function withMood(state: TableViewState, seat: number, mood: SeatMood): SeatMood[] {
  const moods = [
    ...(state.moods.length ? state.moods : state.players.map(() => 'calm' as SeatMood)),
  ]
  while (moods.length < state.players.length) moods.push('calm')
  moods[seat] = mood
  return moods
}

function pushLog(state: TableViewState, text: string): HandLogLine[] {
  return [...state.handLog, { id: nextId(), text }].slice(-24)
}

function seatName(state: TableViewState, seat: number): string {
  return seatDisplayName(state.players, seat, state.awaiting?.seat ?? null)
}

const MOODS: readonly SeatMood[] = ['calm', 'happy', 'mad', 'smug', 'sad', 'thinking']
function isMood(value: unknown): value is SeatMood {
  return MOODS.includes(value as SeatMood)
}

function isYou(who: string): boolean {
  return who.toLowerCase() === 'you'
}

export function applyEvent(state: TableViewState, event: GameEvent): TableViewState {
  switch (event.kind) {
    case 'hand_started': {
      const names = (event.names as string[]) ?? state.players
      const stacks = (event.stacks as number[]) ?? state.stacks
      const n = names.length
      // Keep tilt faces between hands; cool everyone else down.
      const moods = Array.from({ length: n }, (_, i) =>
        state.moods[i] === 'mad' ? ('mad' as SeatMood) : ('calm' as SeatMood),
      )
      const handNumber = Number(event.hand_number) || 0
      return {
        ...emptyTableState(names, stacks),
        blinds: [
          Number(event.small_blind) || state.blinds[0],
          Number(event.big_blind) || state.blinds[1],
        ],
        button: Number(event.button) || 0,
        handNumber,
        dealtIn: Array.from({ length: n }, (_, i) =>
          ((event.dealt_in as number[]) ?? []).includes(i),
        ),
        moods,
        handLog: [{ id: nextId(), text: `Hand #${handNumber}` }],
        chat: state.chat.slice(-40),
        // End-of-hand gloats can still be on screen as the next hand deals.
        speech: Array.from({ length: n }, (_, i) => state.speech[i] ?? null),
        narration: state.narration,
        reasoning: [],
        insight: null,
        pendingBluffSeat: null,
      }
    }
    case 'blind_posted': {
      const seat = Number(event.seat)
      const amount = Number(event.amount)
      const streetBets = [...state.streetBets]
      const stacks = [...state.stacks]
      streetBets[seat] = (streetBets[seat] ?? 0) + amount
      stacks[seat] = Math.max(0, (stacks[seat] ?? 0) - amount)
      const lastActions = [...state.lastActions]
      const label = `${event.blind} ${amount}`
      lastActions[seat] = label
      const who = seatName(state, seat)
      return {
        ...state,
        streetBets,
        stacks,
        pot: state.pot + amount,
        lastActions,
        handLog: pushLog(
          state,
          `${who} ${isYou(who) ? 'post' : 'posts'} ${event.blind} ${amount.toLocaleString()}`,
        ),
      }
    }
    case 'hole_cards_dealt': {
      const seat = Number(event.seat)
      const holeCards = [...state.holeCards]
      holeCards[seat] = (event.cards as string[]) ?? []
      return { ...state, holeCards }
    }
    case 'street_dealt': {
      const street = String(event.street)
      const board = (event.board as string[]) ?? []
      const boardText = board.length ? board.join(' ') : street
      return {
        ...state,
        street,
        board,
        streetBets: state.streetBets.map(() => 0),
        lastActions: state.lastActions.map(() => null),
        toAct: null,
        awaiting: null,
        handLog: pushLog(state, `${street}: ${boardText}`),
      }
    }
    case 'player_to_act': {
      const seat = Number(event.seat)
      const mood = state.moods[seat] === 'mad' ? 'mad' : 'thinking'
      const speech = [...state.speech]
      speech[seat] = null
      return {
        ...state,
        toAct: seat,
        moods: withMood(state, seat, mood),
        speech,
      }
    }
    case 'player_acted': {
      const seat = Number(event.seat)
      const added = Number(event.added)
      const streetBets = [...state.streetBets]
      const stacks = [...state.stacks]
      const folded = [...state.folded]
      const allIn = [...state.allIn]
      const lastActions = [...state.lastActions]
      streetBets[seat] = Number(event.street_total)
      stacks[seat] = Math.max(0, (stacks[seat] ?? 0) - added)
      if (event.action === 'fold') folded[seat] = true
      if (event.all_in) allIn[seat] = true
      const total = Number(event.street_total)
      const label =
        event.action === 'bet' || event.action === 'raise'
          ? `${event.action} ${total}`
          : String(event.action)
      lastActions[seat] = label
      const who = seatName(state, seat)
      const you = isYou(who)
      const act = String(event.action)
      const verb =
        act === 'fold'
          ? you
            ? 'fold'
            : 'folds'
          : act === 'check'
            ? you
              ? 'check'
              : 'checks'
            : act === 'call'
              ? `${you ? 'call' : 'calls'}${added > 0 ? ` ${added.toLocaleString()}` : ''}`
              : act === 'bet'
                ? `${you ? 'bet' : 'bets'} ${total.toLocaleString()}`
                : act === 'raise'
                  ? `${you ? 'raise' : 'raises'} to ${total.toLocaleString()}`
                  : label
      let mood: SeatMood = state.moods[seat] === 'mad' ? 'mad' : 'calm'
      if (event.action === 'fold') mood = state.moods[seat] === 'mad' ? 'mad' : 'sad'
      else if (event.action === 'bet' || event.action === 'raise') mood = 'smug'
      else if (event.action === 'call') mood = state.moods[seat] === 'mad' ? 'mad' : 'thinking'
      return {
        ...state,
        streetBets,
        stacks,
        folded,
        allIn,
        lastActions,
        moods: withMood(state, seat, mood),
        pot: Number(event.pot) || state.pot,
        street: String(event.street ?? state.street),
        toAct: null,
        awaiting: null,
        handLog: pushLog(state, `${who} ${verb}${event.all_in ? ' (all-in)' : ''}`),
      }
    }
    case 'uncalled_bet_returned': {
      const seat = Number(event.seat)
      const amount = Number(event.amount)
      const stacks = [...state.stacks]
      stacks[seat] = (stacks[seat] ?? 0) + amount
      return { ...state, stacks, pot: Math.max(0, state.pot - amount) }
    }
    case 'showdown_revealed': {
      const seat = Number(event.seat)
      const holeCards = [...state.holeCards]
      holeCards[seat] = (event.cards as string[]) ?? holeCards[seat]
      const bestFive = [...state.bestFive]
      const best = event.best as string[] | undefined
      bestFive[seat] = best?.length ? best : null
      const handNames = [...state.handNames]
      handNames[seat] = typeof event.description === 'string' ? event.description : null
      const who = seatName(state, seat)
      return {
        ...state,
        holeCards,
        bestFive,
        handNames,
        street: 'showdown',
        handLog: pushLog(
          state,
          `${who} ${isYou(who) ? 'show' : 'shows'} ${(event.cards as string[])?.join(' ') ?? 'cards'}`,
        ),
      }
    }
    case 'pot_awarded': {
      const winners = (event.winners as number[]) ?? []
      const shares = (event.shares as number[]) ?? []
      const stacks = [...state.stacks]
      let moods = [...state.moods]
      winners.forEach((seat, i) => {
        stacks[seat] = (stacks[seat] ?? 0) + (shares[i] ?? 0)
        moods = withMood({ ...state, moods }, seat, 'happy')
      })
      // Losers who were in the hand look sad (unless already tilting).
      state.players.forEach((_, seat) => {
        if (winners.includes(seat)) return
        if (!state.dealtIn[seat] || state.folded[seat]) return
        if (moods[seat] === 'mad') return
        moods = withMood({ ...state, moods }, seat, 'sad')
      })
      const winnerNames = winners.map((s) => seatName(state, s)).join(', ')
      const amt = event.amount != null ? Number(event.amount).toLocaleString() : 'pot'
      const winVerb = winners.length === 1 && !isYou(winnerNames) ? 'wins' : 'win'
      // Side pots keep the main pot's moment; uncontested pots have no hand to show.
      const contested = winners.some((s) => state.bestFive[s])
      const showdown =
        Number(event.pot_index) === 0 && contested
          ? {
              winners,
              cards: [...new Set(winners.flatMap((s) => state.bestFive[s] ?? []))],
              description: String(event.description ?? state.handNames[winners[0]] ?? ''),
              amount: Number(event.amount) || 0,
            }
          : state.showdown
      return {
        ...state,
        stacks,
        moods,
        showdown,
        pot: 0,
        handLog: pushLog(state, `${winnerNames} ${winVerb} ${amt}`),
      }
    }
    case 'hand_ended': {
      return {
        ...state,
        stacks: (event.stacks as number[]) ?? state.stacks,
        toAct: null,
        awaiting: null,
        streetBets: state.streetBets.map(() => 0),
      }
    }
    case 'awaiting_action': {
      const awaiting = event as unknown as AwaitingPayload
      const holeCards = [...state.holeCards]
      holeCards[awaiting.seat] = awaiting.hole_cards ?? holeCards[awaiting.seat]
      const mood = state.moods[awaiting.seat] === 'mad' ? 'mad' : 'thinking'
      return {
        ...state,
        awaiting,
        toAct: awaiting.seat,
        board: awaiting.board?.length ? awaiting.board : state.board,
        pot: awaiting.pot ?? state.pot,
        street: awaiting.street ?? state.street,
        holeCards,
        moods: withMood(state, awaiting.seat, mood),
      }
    }
    case 'decision_insight': {
      const seat = Number(event.seat)
      const mixRaw = (event.mix as [string, number][] | undefined) ?? []
      const insight: DecisionInsightView = {
        seat,
        action: String(event.action ?? ''),
        amount: Number(event.amount) || 0,
        pot: Number(event.pot) || state.pot,
        street: String(event.street ?? state.street),
        equity: event.equity == null ? null : Number(event.equity),
        pot_odds: event.pot_odds == null ? null : Number(event.pot_odds),
        call_threshold: event.call_threshold == null ? null : Number(event.call_threshold),
        raise_threshold: event.raise_threshold == null ? null : Number(event.raise_threshold),
        tag: String(event.tag ?? ''),
        mix: mixRaw.map((pair) => [String(pair[0]), Number(pair[1])] as [string, number]),
        confidence: event.confidence == null ? null : Number(event.confidence),
        training_iterations:
          event.training_iterations == null ? null : Number(event.training_iterations),
        heat: ((event.heat as number[][] | undefined) ?? []).map((row) => row.map(Number)),
        heat_bucket: event.heat_bucket == null ? null : Number(event.heat_bucket),
        heat_kind: String(event.heat_kind ?? ''),
        visits: event.visits == null ? null : Number(event.visits),
        solve_iters: event.solve_iters == null ? null : Number(event.solve_iters),
        solve_ms: event.solve_ms == null ? null : Number(event.solve_ms),
        exploit_pct: event.exploit_pct == null ? null : Number(event.exploit_pct),
        read_who: String(event.read_who ?? ''),
        read_fold: event.read_fold == null ? null : Number(event.read_fold),
        read_aggr: event.read_aggr == null ? null : Number(event.read_aggr),
        read_confidence: event.read_confidence == null ? null : Number(event.read_confidence),
        base_mix: ((event.base_mix as [string, number][] | undefined) ?? []).map(
          (pair) => [String(pair[0]), Number(pair[1])] as [string, number],
        ),
      }
      return {
        ...state,
        insight,
        pendingBluffSeat: insight.tag === 'bluff' ? seat : null,
      }
    }
    case 'street_equities': {
      const seats = (event.seats as number[]) ?? []
      const shares = (event.equities as number[]) ?? []
      const n = state.players.length
      const liveEquities: (number | null)[] = Array(n).fill(null)
      seats.forEach((seat, i) => {
        if (seat >= 0 && seat < n) liveEquities[seat] = shares[i] ?? null
      })
      const snap = {
        street: String(event.street ?? state.street),
        seats,
        equities: shares,
        samples: Number(event.samples) || 0,
        exact: Boolean(event.exact),
      }
      // One point per change, so the win-probability chart moves action by action.
      const last = state.equityCurve[state.equityCurve.length - 1]
      const same =
        last &&
        last.street === snap.street &&
        last.seats.join() === seats.join() &&
        last.equities.every((e, i) => Math.abs(e - (shares[i] ?? 0)) < 0.005)
      const curve = same
        ? [...state.equityCurve.slice(0, -1), snap]
        : [...state.equityCurve, snap].slice(-60)
      return { ...state, liveEquities, equityCurve: curve }
    }
    case 'range_update': {
      const seat = Number(event.seat)
      const ranges = [...state.ranges]
      while (ranges.length < state.players.length) ranges.push(null)
      ranges[seat] = {
        seat,
        street: String(event.street ?? state.street),
        mass: ((event.mass as number[] | undefined) ?? []).map(Number),
        combos: Number(event.combos) || 0,
        strength: Number(event.strength) || 0,
        cause: String(event.cause ?? ''),
      }
      return { ...state, ranges }
    }
    case 'bot_reasoning': {
      const seat = Number(event.seat)
      return {
        ...state,
        reasoning: [
          ...state.reasoning.slice(-30),
          {
            id: nextId(),
            seat,
            name: seatName(state, seat),
            text: String(event.text),
            at: Date.now(),
          },
        ],
      }
    }
    case 'table_talk': {
      const seat = Number(event.seat)
      const to = event.to == null ? null : Number(event.to)
      const line = {
        id: nextId(),
        seat,
        name: seatName(state, seat),
        text: String(event.text),
        at: Date.now(),
        to,
        toName: to == null ? null : seatName(state, to),
        mood: isMood(event.mood) ? event.mood : null,
      }
      const speech = [...state.speech]
      speech[seat] = line
      return { ...state, chat: [...state.chat.slice(-40), line], speech }
    }
    case 'narration': {
      const text = String(event.text ?? '')
      const id = nextId()
      const line = {
        id,
        seat: -1,
        name: 'Narrator',
        text,
        at: Date.now(),
        to: null,
        toName: null,
        mood: null,
      }
      return {
        ...state,
        narration: { id, text, cue: String(event.cue ?? '') },
        chat: [...state.chat.slice(-40), line],
      }
    }
    case 'tilt_started': {
      const seat = Number(event.seat)
      return {
        ...state,
        moods: withMood(state, seat, 'mad'),
        chat: [
          ...state.chat.slice(-40),
          {
            id: nextId(),
            seat,
            name: seatName(state, seat),
            text: `goes on tilt (${event.hands_remaining} hands, lost ${event.loss_bb} BB)`,
            at: Date.now(),
            to: null,
            toName: null,
            mood: 'mad',
          },
        ],
        reasoning: [
          ...state.reasoning.slice(-30),
          {
            id: nextId(),
            seat,
            name: seatName(state, seat),
            text: `TILT for ${event.hands_remaining} hands after a ${event.loss_bb} BB loss`,
            at: Date.now(),
          },
        ],
      }
    }
    case 'action_corrected': {
      const seat = Number(event.seat)
      return {
        ...state,
        reasoning: [
          ...state.reasoning.slice(-30),
          {
            id: nextId(),
            seat,
            name: seatName(state, seat),
            text: `corrected: ${event.requested} → ${event.applied} (${event.reason})`,
            at: Date.now(),
          },
        ],
      }
    }
    default:
      return state
  }
}

export function replayToState(events: GameEvent[], upTo?: number): TableViewState {
  let state = emptyTableState()
  const end = upTo == null ? events.length - 1 : upTo
  for (let i = 0; i <= end && i < events.length; i++) {
    state = applyEvent(state, events[i]!)
  }
  return state
}

/** Merge engine live fields onto a replayed state (authoritative mid-hand). */
export function applyLiveOverlay(
  state: TableViewState,
  live: NonNullable<import('./types').TableSnapshot['live']>,
  opts?: { revealAll?: boolean; humanSeat?: number | null },
): TableViewState {
  const holeCards = live.hole_cards.map((cards, seat) => {
    if (opts?.revealAll) return cards
    if (opts?.humanSeat != null && seat === opts.humanSeat) return cards
    // Never keep opponent holes from a prior replay/event when privacy is on.
    return null
  })
  return {
    ...state,
    handNumber: live.hand_number || state.handNumber,
    street: live.street || state.street,
    board: live.board.length ? live.board : state.board,
    pot: live.pot,
    button: live.button,
    toAct: live.to_act,
    stacks: live.stacks,
    streetBets: live.street_bets,
    folded: live.folded,
    allIn: live.all_in,
    dealtIn: live.dealt_in,
    holeCards,
  }
}
