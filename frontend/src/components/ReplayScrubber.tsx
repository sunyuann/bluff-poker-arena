import { useEffect, useMemo, useRef, useState } from 'react'
import { seatDisplayName } from '../characters'
import type { GameEvent, HandReplay } from '../types'
import { speechMs } from '../speech'
import { replayToState } from '../tableReducer'
import { HandTicker } from './HandTicker'
import { PokerTable } from './PokerTable'
import { Button } from './ui'
import { WatchRail } from './WatchRail'

function eventLabel(e: GameEvent, players: string[]): string {
  const who = (seat: unknown) => seatDisplayName(players, Number(seat))
  switch (e.kind) {
    case 'hand_started':
      return `Hand #${e.hand_number}`
    case 'street_dealt':
      return `${e.street}: ${(e.cards as string[])?.join(' ') ?? ''}`
    case 'player_acted':
      return `${who(e.seat)} ${e.action}${
        e.action === 'bet' || e.action === 'raise' ? ` ${e.street_total}` : ''
      }`
    case 'player_to_act':
      return `To act · ${who(e.seat)}`
    case 'decision_insight':
      return `Lab · ${who(e.seat)}${e.tag === 'bluff' ? ' · BLUFF' : e.tag ? ` · ${e.tag}` : ''}`
    case 'street_equities':
      return `Equity · ${e.street}${e.exact ? ' · exact' : ''}`
    case 'bot_reasoning':
      return `Think · ${who(e.seat)}`
    case 'table_talk':
      return `Talk · ${who(e.seat)}`
    case 'pot_awarded':
      return `Pot ${e.amount}`
    case 'hand_ended':
      return 'Hand over'
    case 'tilt_started':
      return `Tilt · ${who(e.seat)}`
    default:
      return String(e.kind)
  }
}

export function ReplayScrubber({ replay, onBack }: { replay: HandReplay; onBack: () => void }) {
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [showReasoning, setShowReasoning] = useState(true)
  const events = replay.events
  const state = useMemo(() => replayToState(events, index), [events, index])
  const timer = useRef<number | null>(null)

  // Autoplay: one event per beat, lingering on table talk so it can be read.
  useEffect(() => {
    if (!playing) return
    const atEnd = index >= events.length - 1
    const current = events[index]
    const wait = atEnd
      ? 0
      : current?.kind === 'table_talk'
        ? speechMs(String(current.text ?? '')) * 0.6
        : 650
    timer.current = window.setTimeout(() => {
      if (atEnd) setPlaying(false)
      else setIndex((i) => Math.min(events.length - 1, i + 1))
    }, wait)
    return () => {
      if (timer.current != null) window.clearTimeout(timer.current)
    }
  }, [playing, index, events])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === ' ' || e.key === 'k') {
        e.preventDefault()
        setPlaying((p) => !p)
      } else if (e.key === 'ArrowRight' || e.key === 'n') {
        setPlaying(false)
        setIndex((i) => Math.min(events.length - 1, i + 1))
      } else if (e.key === 'ArrowLeft' || e.key === 'p') {
        setPlaying(false)
        setIndex((i) => Math.max(0, i - 1))
      } else if (e.key === 'Home') {
        setPlaying(false)
        setIndex(0)
      } else if (e.key === 'End') {
        setPlaying(false)
        setIndex(Math.max(0, events.length - 1))
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [events.length])

  const current = events[index]
  const label = current ? eventLabel(current, replay.hand.players) : '—'
  const cast = replay.hand.players
    .map((_, i) => seatDisplayName(replay.hand.players, i))
    .join(' · ')

  return (
    <div className="relative flex min-h-0 flex-1 flex-col gap-2 lg:overflow-hidden">
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <button
            type="button"
            onClick={onBack}
            className="inline-flex min-h-8 items-center text-[11px] uppercase tracking-[0.14em] text-muted transition hover:text-cream"
          >
            ← All hands
          </button>
          <div className="flex flex-wrap items-baseline gap-2">
            <h2 className="font-display text-lg text-cream sm:text-xl">
              Hand #{replay.hand.hand_number}
            </h2>
            <span className="truncate text-[11px] text-muted" title={replay.hand.table_id}>
              {cast}
            </span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button
            variant="ghost"
            className="px-2.5 py-1.5 text-xs max-lg:min-h-9"
            onClick={() => {
              setPlaying(false)
              setIndex(0)
            }}
          >
            Restart
          </Button>
          <Button
            variant="ghost"
            className="px-2.5 py-1.5 text-xs max-lg:min-h-9"
            onClick={() => setIndex((i) => Math.max(0, i - 1))}
          >
            Prev
          </Button>
          <Button
            className="px-3 py-1.5 text-xs max-lg:min-h-9"
            onClick={() => setPlaying((p) => !p)}
          >
            {playing ? 'Pause' : 'Play'}
          </Button>
          <Button
            variant="ghost"
            className="px-2.5 py-1.5 text-xs max-lg:min-h-9"
            onClick={() => setIndex((i) => Math.min(events.length - 1, i + 1))}
          >
            Next
          </Button>
        </div>
      </div>

      <div className="shrink-0 space-y-1">
        <input
          type="range"
          min={0}
          max={Math.max(0, events.length - 1)}
          value={index}
          onChange={(e) => {
            setPlaying(false)
            setIndex(Number(e.target.value))
          }}
          className="w-full accent-brass"
          aria-label="Replay scrubber"
        />
        <div className="flex flex-wrap justify-between gap-2 text-[11px] text-muted">
          <span>
            Event {index + 1} / {events.length}: <span className="text-cream">{label}</span>
          </span>
          <span className="hidden sm:inline">Space play · ← → step</span>
        </div>
      </div>

      <div className="grid min-h-0 flex-1 gap-2 lg:overflow-hidden lg:grid-cols-[minmax(0,1fr)_21rem] lg:grid-rows-1 xl:grid-cols-[minmax(0,1fr)_23rem]">
        <section className="flex min-h-0 min-w-0 flex-col gap-2 lg:overflow-hidden">
          <HandTicker state={state} compact />
          <div className="h-[min(112vw,29rem)] shrink-0 overflow-hidden lg:h-auto lg:min-h-0 lg:flex-1">
            <PokerTable state={state} revealAll fill />
          </div>
        </section>
        <div className="h-[34rem] lg:h-full lg:min-h-0">
          <WatchRail
            state={state}
            chat={state.chat}
            reasoning={state.reasoning}
            showReasoning={showReasoning}
            onToggleReasoning={() => setShowReasoning((v) => !v)}
          />
        </div>
      </div>
    </div>
  )
}
