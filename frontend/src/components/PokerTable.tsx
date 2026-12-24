import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { profileForName } from '../characters'
import { formatChips } from '../format'
import { narrationMs, useNarration } from '../hooks/useNarration'
import { useTableSounds } from '../hooks/useTableSounds'
import { useTransient } from '../hooks/useTransient'
import type { TableViewState } from '../types'
import { ChipDisk, ChipStack } from './ChipStack'
import { PlayingCard } from './PlayingCard'
import { Seat } from './Seat'
import { ShowdownBanner } from './ShowdownBanner'

type Spark = { id: number; x: number; y: number; dx: number; dy: number }

/** Seat angles so index 0 sits at the bottom (hero-friendly). */
function seatAngle(index: number, count: number): number {
  if (count <= 1) return 90
  const start = 90
  const step = 360 / count
  return start + index * step
}

function seatPos(index: number, count: number): { x: number; y: number } {
  const rad = (seatAngle(index, count) * Math.PI) / 180
  return { x: 50 + Math.cos(rad) * 41, y: 50 + Math.sin(rad) * 38 }
}

type ChipFly = {
  id: number
  x: number
  y: number
  dx: number
  dy: number
  amount: number
  delay: number
}

export function PokerTable({
  state,
  revealAll,
  humanSeat = null,
  fill = false,
}: {
  state: TableViewState
  revealAll: boolean
  humanSeat?: number | null
  fill?: boolean
}) {
  useTableSounds(state, humanSeat)
  const n = state.players.length
  const empty = n === 0
  const [potBump, setPotBump] = useState(0)
  const [flies, setFlies] = useState<ChipFly[]>([])
  const [sparks, setSparks] = useState<Spark[]>([])
  const prevPot = useRef(state.pot)
  const prevBets = useRef<number[]>([])
  const prevStacks = useRef<number[]>([])
  const flyId = useRef(0)

  // "FLOP" / "TURN" / "RIVER" banner for each new street.
  const showStreet = state.street && state.street !== 'preflop' && state.street !== 'showdown'
  const streetFlash =
    useTransient(`${state.street}|${state.handNumber}`, showStreet ? state.street : null, 1250)
      ?.value ?? null

  // A one-line toast for each new entry in the hand log.
  const lastLog = state.handLog[state.handLog.length - 1]
  const beat =
    useTransient(
      lastLog?.id,
      lastLog && !lastLog.text.startsWith('Hand #') ? lastLog.text : null,
      1650,
    )?.value ?? null

  // Narrator subtitle, film-style, on the lower felt. Phones have no room on the
  // felt, so there HandTicker shows it instead.
  const caption = useNarration(state)

  const spawnFly = (
    from: { x: number; y: number },
    to: { x: number; y: number },
    amount: number,
    delay = 0,
  ) => {
    const id = ++flyId.current
    const dx = (to.x - from.x) * 4.4
    const dy = (to.y - from.y) * 4.4
    setFlies((list) => [...list, { id, x: from.x, y: from.y, dx, dy, amount, delay }])
    window.setTimeout(() => setFlies((list) => list.filter((f) => f.id !== id)), 780 + delay)
  }

  useEffect(() => {
    if (state.pot > prevPot.current) setPotBump((k) => k + 1)
    prevPot.current = state.pot
  }, [state.pot])

  // Bets: seat → pot (multi-disk). Street clear: remaining bets → pot.
  useEffect(() => {
    const prev = prevBets.current
    const next = state.streetBets
    if (prev.length === next.length && n > 0) {
      const pot = { x: 50, y: 42 }
      next.forEach((bet, seat) => {
        const before = prev[seat] ?? 0
        if (bet > before) {
          const from = seatPos(seat, n)
          const disks = Math.min(3, Math.max(1, Math.ceil((bet - before) / 150)))
          for (let i = 0; i < disks; i++) {
            spawnFly(from, pot, bet, i * 55)
          }
        } else if (bet === 0 && before > 0) {
          // Street advanced — rake chips into the pot.
          const from = seatPos(seat, n)
          spawnFly(from, pot, before, seat * 30)
        }
      })
    }
    prevBets.current = [...next]
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.streetBets, n])

  // Pot awarded: center → winners.
  useEffect(() => {
    const prev = prevStacks.current
    const next = state.stacks
    if (prev.length === next.length && n > 0 && state.pot === 0) {
      next.forEach((stack, seat) => {
        const before = prev[seat] ?? stack
        if (stack > before) {
          const to = seatPos(seat, n)
          const disks = Math.min(4, Math.max(2, Math.ceil((stack - before) / 200)))
          for (let i = 0; i < disks; i++) {
            spawnFly({ x: 50, y: 42 }, to, stack - before, i * 70)
          }
          const burst: Spark[] = Array.from({ length: 10 }, (_, i) => ({
            id: flyId.current * 100 + i,
            x: to.x,
            y: to.y,
            dx: Math.cos((i / 10) * Math.PI * 2) * (18 + (i % 3) * 8),
            dy: Math.sin((i / 10) * Math.PI * 2) * (14 + (i % 3) * 6),
          }))
          setSparks((s) => [...s, ...burst])
          window.setTimeout(
            () => setSparks((s) => s.filter((sp) => !burst.some((b) => b.id === sp.id))),
            900,
          )
        }
      })
    }
    prevStacks.current = [...next]
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.stacks, state.pot, n])

  const toActPos = state.toAct != null && n > 0 ? seatPos(state.toAct, n) : null
  // Only the cards new this street animate; stagger them from the first new one.
  const firstNew = state.board.length <= 3 ? 0 : state.board.length - 1

  const table = (
    <>
      <div className="rail absolute inset-[5.5%] rounded-[999px] border border-black/50 p-[clamp(7px,1.35vmin,13px)] shadow-[0_32px_100px_rgba(0,0,0,0.6)]">
        <div className="felt-texture relative h-full w-full overflow-hidden rounded-[999px] border border-brass/20">
          <div className="pointer-events-none absolute inset-0 ambient-sweep opacity-60" />
          <div className="pointer-events-none absolute inset-[3.5%] rounded-[999px] border border-white/[0.08]" />
          <div className="pointer-events-none absolute inset-[15%] rounded-[999px] border border-dashed border-white/[0.045]" />
          <div className="pointer-events-none absolute inset-x-[22%] top-[12%] h-px bg-gradient-to-r from-transparent via-brass/25 to-transparent" />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute left-1/2 top-[31%] -translate-x-1/2 -translate-y-1/2 select-none text-center"
          >
            <div className="font-display text-[clamp(13px,3.6cqw,32px)] font-extrabold leading-none tracking-[0.34em] text-black/[0.17] [text-shadow:0_1px_0_rgba(255,255,255,0.05)]">
              BLUFF
            </div>
            <div className="mt-1 text-[clamp(6px,0.95cqw,9px)] font-semibold uppercase tracking-[0.42em] text-black/[0.16]">
              Animal Hold&apos;em
            </div>
          </div>

          {toActPos && (
            <div
              className="animate-focus-veil pointer-events-none absolute inset-0 z-10 transition-[background] duration-500"
              style={{
                background: `radial-gradient(circle at ${toActPos.x}% ${toActPos.y}%, rgba(224,195,122,0.08) 0%, transparent 26%, rgba(6,10,18,0.62) 72%)`,
              }}
            />
          )}

          {streetFlash && (
            <div className="pointer-events-none absolute inset-x-0 top-[25%] z-30 flex justify-center sm:top-[23%]">
              <div className="animate-street-banner font-display text-xl font-extrabold uppercase tracking-[0.22em] text-cream drop-shadow-[0_4px_22px_rgba(0,0,0,0.8)] sm:text-3xl">
                {streetFlash}
              </div>
            </div>
          )}

          {beat && !streetFlash && !fill && !state.showdown && (
            <div className="pointer-events-none absolute left-1/2 top-[27%] z-30 w-[min(70%,24rem)] -translate-x-1/2">
              <div
                key={beat}
                className="animate-beat-toast truncate rounded-full border border-brass/40 bg-ink/88 px-3.5 py-1.5 text-center text-[11px] font-semibold text-cream shadow-[0_10px_30px_rgba(0,0,0,0.45)] backdrop-blur-md sm:text-xs"
              >
                {beat}
              </div>
            </div>
          )}

          {caption && !state.showdown && (
            <div className="pointer-events-none absolute left-1/2 top-[69%] z-20 hidden w-[min(68%,27rem)] -translate-x-1/2 text-center sm:block">
              <p
                key={`caption-${caption.id}`}
                aria-live="polite"
                className="animate-caption inline-block rounded-lg bg-ink/80 px-2.5 py-1 font-display text-[11px] italic leading-snug text-cream shadow-[0_8px_24px_rgba(0,0,0,0.45)] backdrop-blur-sm sm:px-3 sm:text-[13px]"
                style={
                  { '--caption-life': `${narrationMs(caption.value.text)}ms` } as CSSProperties
                }
              >
                {caption.value.text}
              </p>
            </div>
          )}

          <div className="absolute left-1/2 top-[50%] z-10 flex -translate-x-1/2 -translate-y-1/2 flex-col items-center gap-1 sm:gap-1.5">
            <div className="flex min-h-[2.6rem] items-center gap-0.5 sm:min-h-[3.4rem] sm:gap-1">
              {state.board.map((c, i) => (
                <PlayingCard
                  key={`${state.handNumber}-${c}`}
                  code={c}
                  delayMs={Math.max(0, i - firstNew) * 140}
                  board
                  spotlight={
                    state.showdown ? (state.showdown.cards.includes(c) ? 'win' : 'dim') : null
                  }
                />
              ))}
              {state.board.length === 0 && (
                <div className="rounded-full border border-white/12 bg-ink/65 px-3 py-0.5 font-display text-[10px] tracking-[0.2em] text-muted uppercase backdrop-blur-sm sm:text-xs">
                  {empty ? 'empty table' : state.handNumber ? state.street : 'waiting'}
                </div>
              )}
            </div>
            {state.pot > 0 && (
              <div
                key={`pot-${potBump}-${state.pot}`}
                className={`flex flex-col items-center gap-1 sm:gap-1.5 ${potBump ? 'animate-pot-bump' : ''}`}
              >
                <div className="drop-shadow-[0_6px_12px_rgba(0,0,0,0.4)]">
                  <ChipStack amount={state.pot} toss />
                </div>
                <div className="rounded-full border border-brass/20 bg-ink/70 px-3 py-0.5 text-[11px] text-cream/90 backdrop-blur-sm sm:px-3.5 sm:py-1 sm:text-xs">
                  Pot{' '}
                  <span className="font-mono text-brass-bright tabular-nums">
                    {formatChips(state.pot)}
                  </span>
                </div>
              </div>
            )}
            {revealAll && state.liveEquities.some((e) => e != null) && (
              <div className="flex h-1.5 w-[min(52%,11rem)] overflow-hidden rounded-full border border-white/10 bg-ink/50">
                {state.players.map((name, seat) => {
                  const eq = state.liveEquities[seat]
                  if (eq == null || eq <= 0) return null
                  return (
                    <div
                      key={seat}
                      className="h-full transition-[width] duration-500"
                      style={{
                        width: `${eq * 100}%`,
                        background: profileForName(name).accent,
                      }}
                      title={`${profileForName(name).display} ${Math.round(eq * 100)}%`}
                    />
                  )
                })}
              </div>
            )}
            {state.showdown && (
              <div className="pointer-events-none absolute left-1/2 top-full z-[35] mt-3 hidden -translate-x-1/2 sm:block">
                <ShowdownBanner
                  key={`showdown-${state.handNumber}`}
                  moment={state.showdown}
                  players={state.players}
                  humanSeat={humanSeat}
                />
              </div>
            )}
          </div>

          {sparks.map((sp) => (
            <div
              key={sp.id}
              className="animate-spark pointer-events-none absolute z-[26] h-1.5 w-1.5 rounded-full bg-brass-bright"
              style={
                {
                  left: `${sp.x}%`,
                  top: `${sp.y}%`,
                  '--sx': `${sp.dx}px`,
                  '--sy': `${sp.dy}px`,
                } as CSSProperties
              }
            />
          ))}

          {flies.map((fly) => (
            <div
              key={fly.id}
              className="animate-chip-fly pointer-events-none absolute z-[25] -translate-x-1/2 -translate-y-1/2"
              style={
                {
                  left: `${fly.x}%`,
                  top: `${fly.y}%`,
                  animationDelay: `${fly.delay}ms`,
                  '--fly-dx': `${fly.dx}px`,
                  '--fly-dy': `${fly.dy}px`,
                } as CSSProperties
              }
            >
              <ChipDisk amount={fly.amount} />
            </div>
          ))}
        </div>
      </div>

      {Array.from({ length: n }, (_, seat) => (
        <Seat
          key={seat}
          seat={seat}
          state={state}
          revealAll={revealAll}
          humanSeat={humanSeat}
          angleDeg={seatAngle(seat, n)}
          compact={fill}
        />
      ))}
    </>
  )

  if (fill) {
    return (
      <div className="table-stage-frame flex h-full w-full items-center justify-center rounded-2xl border border-ink-line/35 p-1 sm:p-2 [container-type:size]">
        <div className="table-fit relative">
          <div className="table-fit-inner table-space">{table}</div>
        </div>
      </div>
    )
  }

  return (
    <div className="table-stage-frame relative mx-auto aspect-[16/11] w-full max-w-4xl rounded-2xl border border-ink-line/35 p-2">
      <div className="table-space relative h-full w-full">{table}</div>
    </div>
  )
}
