import { useEffect, useRef, useState } from 'react'
import { profileForName } from '../characters'
import type { TableViewState } from '../types'
import { ActionCallout } from './ActionCallout'
import { CharacterFace, MOOD_LABEL } from './CharacterFace'
import { ChipStack, formatChips } from './ChipStack'
import { DossierModal } from './DossierModal'
import { PlayingCard } from './PlayingCard'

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
  const profile = profileForName(name)
  const stack = state.stacks[seat] ?? 0
  const folded = state.folded[seat]
  const isHero = humanSeat === seat
  const mood = state.moods[seat] ?? 'calm'
  const lastAction = state.lastActions[seat]
  const showCards =
    Boolean(state.holeCards[seat]?.length) &&
    (revealAll || isHero || state.street === 'showdown')
  const faceDown = Boolean(state.dealtIn[seat]) && !folded && !showCards
  const toAct = state.toAct === seat
  const focusActive = state.toAct != null
  const won = mood === 'happy' && !folded
  const rad = (angleDeg * Math.PI) / 180
  const x = 50 + Math.cos(rad) * 41
  const y = 50 + Math.sin(rad) * 38
  const hoverSide = Math.cos(rad) >= 0 ? 'right' : 'left'

  const [callout, setCallout] = useState<{ text: string; id: number; bluff?: boolean } | null>(
    null,
  )
  const [stackPulse, setStackPulse] = useState(0)
  const [dossier, setDossier] = useState(false)
  const prevStack = useRef(stack)
  const isBluffBeat = state.pendingBluffSeat === seat
  const bottomHalf = Math.sin(rad) > 0.12

  // Decision Lab tagged a bluff — flash it on the seat before the action lands.
  useEffect(() => {
    if (!isBluffBeat) return
    setCallout({ text: 'BLUFF', id: Date.now(), bluff: true })
    const t = window.setTimeout(() => setCallout(null), 1600)
    return () => window.clearTimeout(t)
  }, [isBluffBeat, state.insight?.action, state.insight?.amount, state.insight?.street])

  useEffect(() => {
    if (!lastAction) return
    if (lastAction.startsWith('small') || lastAction.startsWith('big')) return
    if (isBluffBeat) {
      setCallout({ text: 'BLUFF', id: Date.now(), bluff: true })
    } else {
      setCallout({ text: lastAction, id: Date.now(), bluff: false })
    }
    const t = window.setTimeout(() => setCallout(null), 1400)
    return () => window.clearTimeout(t)
  }, [lastAction, state.handNumber, state.street, isBluffBeat])

  useEffect(() => {
    if (stack !== prevStack.current) {
      setStackPulse((n) => n + 1)
      prevStack.current = stack
    }
  }, [stack])

  const holeCards = (
    <div
      className={`flex gap-0.5 transition duration-300 ${
        folded ? 'animate-fold-away grayscale' : ''
      }`}
    >
      {showCards &&
        state.holeCards[seat]!.map((c, i) => (
          <PlayingCard
            key={`${state.handNumber}-${c}-${i}`}
            code={c}
            delayMs={i * 70}
            small
          />
        ))}
      {faceDown && (
        <>
          <PlayingCard
            key={`fd-${state.handNumber}-${seat}-0`}
            faceDown
            delayMs={seat * 40}
            small
          />
          <PlayingCard
            key={`fd-${state.handNumber}-${seat}-1`}
            faceDown
            delayMs={seat * 40 + 55}
            small
          />
        </>
      )}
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

      <div className="relative">
        {callout ? (
          <ActionCallout
            key={callout.id}
            label={callout.text}
            bluff={callout.bluff}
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
            onClick={() => setDossier(true)}
            className="shrink-0 rounded-full outline-none"
            title={`${profile.display} dossier`}
          >
            <CharacterFace
              mood={toAct && mood !== 'mad' ? 'thinking' : mood}
              accent={profile.accent}
              animal={profile.animal}
              initial={profile.display}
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
                  className="animate-dealer inline-flex h-3.5 w-3.5 items-center justify-center rounded-full bg-cream text-[8px] font-bold text-ink shadow"
                >
                  D
                </span>
              ) : null}
              <span className="truncate text-cream">{profile.display}</span>
              {isHero ? <span className="text-brass">you</span> : null}
            </div>
            <div
              className={`flex items-center gap-1.5 ${compact ? 'text-[8px]' : 'text-[9px]'} uppercase tracking-[0.1em]`}
            >
              <span className="text-brass/90">{profile.trait}</span>
              {state.liveEquities[seat] != null &&
              !folded &&
              (revealAll || humanSeat === seat) ? (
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
              className={`capitalize ${compact ? 'text-[9px]' : 'text-[10px]'} ${
                lastAction ? 'font-semibold text-cream' : 'text-muted'
              }`}
            >
              {lastAction ?? MOOD_LABEL[mood]}
            </div>
          </div>
        </div>

        <div
          className={`pointer-events-none absolute z-30 w-56 rounded-xl border border-brass/30 bg-ink/95 p-3 opacity-0 shadow-[0_16px_40px_rgba(0,0,0,0.55)] backdrop-blur-md transition duration-200 group-hover:pointer-events-auto group-hover:opacity-100 ${
            bottomHalf ? 'top-full mt-2' : 'bottom-full mb-2'
          } ${hoverSide === 'left' ? 'right-0' : 'left-0'}`}
        >
          <div className="flex items-baseline gap-2">
            <div className="font-display text-sm text-cream">{profile.display}</div>
            <span className="text-[10px] uppercase tracking-[0.12em] text-brass">{profile.trait}</span>
          </div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">
            {profile.role}
          </div>
          <p className="mt-1 text-xs leading-relaxed text-brass-bright">{profile.tagline}</p>
          <p className="mt-1.5 text-xs leading-relaxed text-muted">{profile.bio}</p>
          {profile.quotes[0] ? (
            <p className="mt-2 text-xs italic text-cream/80">“{profile.quotes[0]}”</p>
          ) : null}
          <p className="mt-2 border-t border-ink-line/60 pt-2 text-[10px] leading-snug text-muted">
            {profile.tells}
          </p>
          <p className="mt-1 text-[10px] capitalize text-cream/70">
            Mood now: {MOOD_LABEL[mood]}
          </p>
          {profile.id !== 'human' && profile.id !== 'unknown' ? (
            <button
              type="button"
              onClick={() => setDossier(true)}
              className="mt-2 text-[10px] uppercase tracking-[0.12em] text-brass transition hover:text-brass-bright"
            >
              Full dossier
            </button>
          ) : null}
        </div>
      </div>

      {bottomHalf ? holeCards : streetBet}
      {dossier ? <DossierModal profile={profile} onClose={() => setDossier(false)} /> : null}
    </div>
  )
}
