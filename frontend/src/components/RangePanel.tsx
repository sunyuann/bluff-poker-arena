import { useMemo, useState } from 'react'
import { profileForName, seatDisplayName } from '../characters'
import { GRID, GRID_LABELS, classCombos, classOfCards } from '../grid'
import type { RangeView, TableViewState } from '../types'
import { CharacterFace } from './CharacterFace'
import { RangeGrid } from './RangeGrid'

const TOTAL_COMBOS = 1326

function uniformMass(): number[] {
  return GRID_LABELS.map((_, i) => classCombos(Math.floor(i / GRID), i % GRID) / TOTAL_COMBOS)
}

function ordinal(n: number): string {
  const tens = n % 100
  if (tens >= 11 && tens <= 13) return `${n}th`
  return `${n}${['th', 'st', 'nd', 'rd'][n % 10] ?? 'th'}`
}

const CAUSE_LABEL: Record<string, string> = {
  board: 'after the board card',
  raise: 'after a raise',
  bet: 'after a bet',
  call: 'after a call',
  check: 'after a check',
}

/**
 * Live Bayesian range for one seat: every public action reweights the 1,326
 * possible hands. Built from public information only.
 */
export function RangePanel({
  state,
  humanSeat = null,
  revealAll = true,
}: {
  state: TableViewState
  humanSeat?: number | null
  revealAll?: boolean
}) {
  const live = useMemo(
    () =>
      state.players
        .map((_, seat) => seat)
        .filter((seat) => state.dealtIn[seat] && !state.folded[seat]),
    [state.players, state.dealtIn, state.folded],
  )
  // Follow whoever just updated, but let the viewer pin a seat.
  const [pinned, setPinned] = useState<{ seat: number; hand: number } | null>(null)
  // Seated players care about their opponents' ranges, not their own.
  const candidates = useMemo(
    () => (humanSeat == null ? live : live.filter((s) => s !== humanSeat)),
    [live, humanSeat],
  )
  const latest = useMemo(() => {
    let best: RangeView | null = null
    state.ranges.forEach((r) => {
      if (r && candidates.includes(r.seat)) best = r
    })
    return best as RangeView | null
  }, [state.ranges, candidates])

  // A pin only lasts for the hand it was made in.
  const pinnedSeat = pinned && pinned.hand === state.handNumber ? pinned.seat : null

  const seat =
    pinnedSeat != null && live.includes(pinnedSeat)
      ? pinnedSeat
      : (latest?.seat ?? candidates[0] ?? live[0] ?? null)
  if (seat == null) {
    return (
      <p className="text-sm text-muted">
        Ranges appear once a hand is dealt — every action narrows what a player can hold.
      </p>
    )
  }
  const range = state.ranges[seat] ?? null
  const mass = range?.mass.length ? range.mass : uniformMass()
  const display = seatDisplayName(state.players, seat, humanSeat)
  const cards = state.holeCards[seat]
  const canSee = revealAll || humanSeat === seat
  const mine = canSee ? classOfCards(cards) : null
  const combos = range?.combos ?? TOTAL_COMBOS

  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-wrap gap-1">
        {live.map((s) => {
          const p = profileForName(state.players[s] ?? '', humanSeat === s)
          const label = seatDisplayName(state.players, s, humanSeat)
          const on = s === seat
          return (
            <button
              key={s}
              type="button"
              onClick={() => setPinned({ seat: s, hand: state.handNumber })}
              className={`flex items-center gap-1 rounded-full border px-1.5 py-0.5 text-[10px] transition ${
                on
                  ? 'border-brass bg-felt/35 text-cream'
                  : 'border-ink-line/60 text-muted hover:text-cream'
              }`}
            >
              <CharacterFace
                mood="calm"
                accent={p.accent}
                animal={p.animal}
                initial={label}
                size={16}
              />
              {label}
            </button>
          )
        })}
      </div>

      <div className="min-w-0 space-y-1">
        <div className="flex items-baseline justify-between gap-2">
          <span className="truncate font-display text-sm text-cream">
            {seat === humanSeat ? 'How the table reads you' : `${display}’s range`}
          </span>
          <span className="shrink-0 font-mono text-[10px] text-muted">
            {range ? (CAUSE_LABEL[range.cause] ?? `after ${range.cause}`) : 'not acted yet'}
          </span>
        </div>
        <RangeGrid mass={mass} highlight={mine} />
      </div>

      <div className="space-y-1.5">
        <div className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-2 text-[10px] uppercase tracking-[0.12em] text-muted">
          <span>Hands still possible</span>
          <span className="font-mono normal-case tracking-normal text-cream tabular-nums">
            {Math.round(combos).toLocaleString()} / {TOTAL_COMBOS.toLocaleString()}
          </span>
        </div>
        <div className="h-1.5 overflow-hidden rounded-full bg-ink-soft">
          <div
            className="h-full rounded-full bg-brass transition-[width] duration-500"
            style={{ width: `${Math.max(2, (combos / TOTAL_COMBOS) * 100)}%` }}
          />
        </div>
        {range && (
          <div className="text-[11px] text-muted">
            Average strength{' '}
            <span className="font-mono text-cream">{ordinal(Math.round(range.strength * 100))}</span>{' '}
            percentile
            {mine ? (
              <>
                {' '}
                · actual hand <span className="font-mono text-cream">{mine}</span> (ringed)
              </>
            ) : null}
          </div>
        )}
        <p className="text-[11px] leading-snug text-muted">
          Bayes’ rule on public actions only: each bet, call or fold reweights all 1,326 hands by
          how likely that action is for each. Brighter = more likely.
        </p>
      </div>
    </div>
  )
}
