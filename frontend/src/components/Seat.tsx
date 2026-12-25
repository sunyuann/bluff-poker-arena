import { useEffect, useRef, useState } from 'react'
import { profileForName, seatDisplayName } from '../characters'
import { formatChips } from '../format'
import { useTransient } from '../hooks/useTransient'
import { MOOD_LABEL } from '../moods'
import type { TableViewState } from '../types'
import { ActionCallout } from './ActionCallout'
import { CharacterFace } from './CharacterFace'
import { ChipStack } from './ChipStack'
import { DossierModal } from './DossierModal'
import { PlayingCard } from './PlayingCard'
import { speechMs } from '../speech'
import { SpeechBubble } from './SpeechBubble'
import { SeatPeek } from './SeatPeek'

export function Seat({
  seat,
  state,
  revealAll,
  humanSeat,
  angleDeg,
  compact = false,
}: {
  seat: number
  state: TableViewState
  revealAll: boolean
  humanSeat: number | null
  angleDeg: number
  compact?: boolean
}) {
  const name = state.players[seat] ?? `Seat ${seat}`
  const isHero = humanSeat === seat
  const profile = profileForName(name, isHero)
  const display = seatDisplayName(state.players, seat, humanSeat)
  const stack = state.stacks[seat] ?? 0
  const folded = state.folded[seat]
  const mood = state.moods[seat] ?? 'calm'
  const lastAction = state.lastActions[seat]
  const showCards =
    Boolean(state.holeCards[seat]?.length) && (revealAll || isHero || state.street === 'showdown')
  const faceDown = Boolean(state.dealtIn[seat]) && !folded && !showCards
  const toAct = state.toAct === seat
  const focusActive = state.toAct != null
  const won = mood === 'happy' && !folded
  const rad = (angleDeg * Math.PI) / 180
  const x = 50 + Math.cos(rad) * 41
  const y = 50 + Math.sin(rad) * 38

  const [dossier, setDossier] = useState(false)
  const plaque = useRef<HTMLDivElement>(null)
  const closeTimer = useRef<number | null>(null)
  const [peek, setPeek] = useState<DOMRect | null>(null)

  const cancelClose = () => {
    if (closeTimer.current != null) window.clearTimeout(closeTimer.current)
    closeTimer.current = null
  }
  const openPeek = () => {
    cancelClose()
    if (!window.matchMedia('(hover: hover)').matches || !plaque.current) return
    setPeek(plaque.current.getBoundingClientRect())
  }
  const closePeek = () => {
    cancelClose()
    closeTimer.current = window.setTimeout(() => setPeek(null), 140)
  }

  // The card is fixed to the viewport, so drop it if the page moves under it.
  useEffect(() => {
    if (!peek) return
    const hide = () => setPeek(null)
    window.addEventListener('scroll', hide, true)
    window.addEventListener('resize', hide)
    return () => {
      window.removeEventListener('scroll', hide, true)
      window.removeEventListener('resize', hide)
    }
  }, [peek])
  useEffect(() => cancelClose, [])
  const isBluffBeat = state.pendingBluffSeat === seat
  const bottomHalf = Math.sin(rad) > 0.12

  // A callout pops over the seat for each new action. When the Decision Lab has
  // tagged the coming move as a bluff, it flashes BLUFF before the action lands.
  const isBlind = lastAction?.startsWith('small') || lastAction?.startsWith('big')
  const calloutValue: { text: string; bluff: boolean } | null = isBluffBeat
    ? { text: 'BLUFF', bluff: true }
    : lastAction && !isBlind
      ? { text: lastAction, bluff: false }
      : null
  const calloutKey = isBluffBeat
    ? `bluff|${state.insight?.action}|${state.insight?.amount}|${state.insight?.street}`
    : `action|${lastAction}|${state.handNumber}|${state.street}`
  const callout = useTransient(calloutKey, calloutValue, 1500)

  // Table talk: a bubble over the speaker, who pulls the matching face.
  const line = state.speech[seat] ?? null
  const lineMs = line ? speechMs(line.text) : 0
  // Keyed by content, not id: replays rebuild state (and ids) on every step.
  const speech = useTransient(
    line ? `${state.handNumber}|${line.text}|${line.to}` : null,
    line,
    lineMs,
  )
  const cos = Math.cos(rad)
  const bubbleAlign = cos > 0.55 ? 'end' : cos < -0.55 ? 'start' : 'center'
  // The seats at the very top and bottom face the showdown banner. Their bubbles
  // would land on it, so on screens that show the banner they step aside (the line
  // is still in the Talk tab).
  const yieldsToBanner = Boolean(state.showdown) && Math.abs(cos) < 0.35
  const faceMood = speech?.value.mood ?? (toAct && mood !== 'mad' ? 'thinking' : mood)

  // Count stack changes so the chip total can "tick" when it moves.
  const [pulse, setPulse] = useState({ stack, count: 0 })
  if (pulse.stack !== stack) setPulse({ stack, count: pulse.count + 1 })
  const stackPulse = pulse.count

  // Dealt one card at a time around the table, starting left of the button,
  // each flying in from the middle. Keys stay put so a showdown reveal flips
  // the same card over instead of swapping it.
  const n = state.players.length || 1
  const dealOrder = (seat - state.button - 1 + n * 2) % n
  const dealFrom = { x: 50 - x, y: 50 - y }
  const shown = showCards ? state.holeCards[seat]! : faceDown ? [undefined, undefined] : []
  const win = state.showdown
  const holeCards = (
    <div
      className={`flex gap-0.5 transition duration-300 ${
        folded ? 'animate-fold-away grayscale' : ''
      }`}
    >
      {shown.map((c, i) => (
        <PlayingCard
          key={`${state.handNumber}-${seat}-${i}`}
          code={c}
          faceDown={!c}
          delayMs={(i * n + dealOrder) * 90}
          dealFrom={dealFrom}
          spotlight={win && c ? (win.cards.includes(c) ? 'win' : 'dim') : null}
          small
        />
      ))}
    </div>
  )

  const streetBet =
    state.streetBets[seat]! > 0 ? (
      <div className="drop-shadow-[0_4px_8px_rgba(0,0,0,0.35)]">
        <ChipStack amount={state.streetBets[seat]!} toss compact={compact} />
      </div>
    ) : null

  return (
    <div
      className={`group absolute z-30 flex -translate-x-1/2 -translate-y-1/2 flex-col items-center gap-0.5 ${
        focusActive ? (toAct ? 'seat-focus' : 'seat-dim') : 'seat-focus'
      }`}
      style={{ left: `${x}%`, top: `${y}%` }}
    >
      {bottomHalf ? streetBet : holeCards}

      <div ref={plaque} className="relative" onMouseEnter={openPeek} onMouseLeave={closePeek}>
        {speech ? (
          <SpeechBubble
            key={`speech-${speech.id}`}
            text={speech.value.text}
            accent={profile.accent}
            below={!bottomHalf}
            align={bubbleAlign}
            ms={lineMs}
            compact={compact}
            className={yieldsToBanner ? 'sm:hidden' : ''}
          />
        ) : null}
        {callout ? (
          <ActionCallout
            key={`callout-${callout.id}`}
            label={callout.value.text}
            bluff={callout.value.bluff}
            side={Math.cos(rad) > 0.35 ? 'left' : 'right'}
          />
        ) : null}
        <div
          className={`animate-plaque-in flex items-center gap-1.5 rounded-2xl border backdrop-blur-md sm:gap-2 ${
            compact
              ? 'min-w-[6.5rem] px-1.5 py-1 sm:min-w-[7.5rem] sm:px-2 sm:py-1.5'
              : 'min-w-[8.2rem] px-2.5 py-1.5'
          } ${
            toAct
              ? 'animate-spotlight border-brass bg-ink/92 shadow-[0_8px_24px_rgba(0,0,0,0.45)]'
              : won
                ? 'animate-win-glow border-brass/70 bg-ink/90 shadow-[0_8px_24px_rgba(196,163,90,0.2)]'
                : mood === 'mad'
                  ? 'border-danger/50 bg-ink/85 shadow-[0_6px_18px_rgba(0,0,0,0.35)]'
                  : 'border-ink-line/70 bg-ink/80 shadow-[0_6px_18px_rgba(0,0,0,0.35)]'
          }`}
        >
          <button
            type="button"
            onClick={() => {
              setPeek(null)
              setDossier(true)
            }}
            className="-m-1 shrink-0 rounded-full p-1 outline-none"
            aria-label={`${display} dossier`}
          >
            <CharacterFace
              mood={faceMood}
              accent={profile.accent}
              animal={profile.animal}
              initial={display}
              size={compact ? 32 : 40}
            />
          </button>
          <div className="min-w-0 flex-1 text-left">
            <div
              className={`flex items-center gap-1 font-semibold tracking-wide ${
                compact ? 'text-[10px]' : 'text-[11px]'
              }`}
            >
              {state.button === seat ? (
                <span
                  key={`d-${state.handNumber}-${seat}`}
                  className="animate-dealer inline-flex h-3.5 w-3.5 items-center justify-center rounded-full bg-cream text-[9px] font-bold text-ink shadow"
                >
                  D
                </span>
              ) : null}
              <span className="truncate text-cream">{display}</span>
              {isHero && display.toLowerCase() !== 'you' ? (
                <span className="text-brass">you</span>
              ) : null}
            </div>
            <div className={`flex items-center gap-1.5 text-[10px] uppercase tracking-[0.1em]`}>
              <span className="text-brass-bright">{profile.trait}</span>
              {state.liveEquities[seat] != null && !folded && (revealAll || humanSeat === seat) ? (
                <span className="font-mono normal-case tracking-normal text-brass-bright">
                  {Math.round(state.liveEquities[seat]! * 100)}%
                </span>
              ) : null}
            </div>
            <div
              key={`stack-${stackPulse}`}
              className={`font-mono text-brass-bright tabular-nums ${
                stackPulse ? 'animate-stack-tick' : ''
              } ${compact ? 'text-[10px] sm:text-xs' : 'text-xs'}`}
            >
              {formatChips(stack)}
            </div>
            <div
              className={`capitalize ${compact ? 'text-[10px]' : 'text-[11px]'} ${
                lastAction ? 'font-semibold text-cream' : 'text-muted'
              }`}
            >
              {lastAction ?? MOOD_LABEL[mood]}
            </div>
          </div>
        </div>
      </div>

      {bottomHalf ? holeCards : streetBet}
      {peek && !dossier ? (
        <SeatPeek
          anchor={peek}
          profile={profile}
          display={display}
          mood={MOOD_LABEL[mood]}
          onDossier={
            profile.id !== 'human' && profile.id !== 'unknown'
              ? () => {
                  setPeek(null)
                  setDossier(true)
                }
              : null
          }
          onEnter={cancelClose}
          onLeave={closePeek}
        />
      ) : null}
      {dossier ? <DossierModal profile={profile} onClose={() => setDossier(false)} /> : null}
    </div>
  )
}
