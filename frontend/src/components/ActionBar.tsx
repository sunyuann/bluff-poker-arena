import { useState } from 'react'
import type { AwaitingPayload } from '../types'
import { PlayingCard } from './PlayingCard'
import { Button, fieldClass } from './ui'

export function ActionBar({
  awaiting,
  onAct,
  busy,
  myBet = 0,
  cards = [],
}: {
  awaiting: AwaitingPayload | null
  onAct: (action: string, amount: number, talk?: string) => Promise<void>
  busy: boolean
  /** Chips the human already has in front of them this street. */
  myBet?: number
  /** Your hole cards, repeated here on phones when scrolled away from the table. */
  cards?: string[]
}) {
  const [raiseTo, setRaiseTo] = useState(0)
  const [talk, setTalk] = useState('')
  const [talkOpen, setTalkOpen] = useState(false)

  const min = awaiting?.min_raise_to ?? 0
  const max = awaiting?.max_raise_to ?? 0

  // Each new decision starts from the minimum raise with an empty chat box.
  // (Adjusting state while rendering beats an effect: no flash of stale values.)
  const [seenAwaiting, setSeenAwaiting] = useState(awaiting)
  if (awaiting !== seenAwaiting) {
    setSeenAwaiting(awaiting)
    if (awaiting) {
      setRaiseTo(awaiting.min_raise_to)
      setTalk('')
      setTalkOpen(false)
    }
  }

  if (!awaiting) {
    return (
      <div className="flex items-center rounded-2xl border border-ink-line/50 bg-ink/30 px-4 py-3 text-sm text-muted lg:min-h-[8.25rem] lg:justify-center">
        Waiting for the action to come around…
      </div>
    )
  }

  const legal = new Set(awaiting.legal)
  const canRaise = (legal.has('bet') || legal.has('raise')) && Boolean(awaiting.raise_type)
  const raiseLabel = awaiting.raise_type === 'bet' ? 'Bet' : 'Raise to'
  const clamped = Math.min(Math.max(raiseTo, min), max || raiseTo)
  const facing = myBet + awaiting.to_call
  const sized = (frac: number) =>
    Math.min(max, Math.max(min, Math.round(facing + frac * (awaiting.pot + awaiting.to_call))))
  const presets = [
    { label: 'Min', to: min },
    { label: '½ pot', to: sized(0.5) },
    { label: 'Pot', to: sized(1) },
    { label: 'All-in', to: max },
  ].filter((p, i, all) => all.findIndex((q) => q.to === p.to) === i)

  return (
    <div
      role="group"
      aria-label="Your turn"
      className="animate-fade-up rounded-2xl border border-brass/35 bg-ink-soft/95 px-3.5 py-3 shadow-[0_12px_40px_rgba(0,0,0,0.45)] sm:px-5 sm:py-3.5 lg:min-h-[8.25rem]"
    >
      <div role="status" aria-live="assertive" className="sr-only">
        Your turn. Pot {awaiting.pot.toLocaleString()}
        {awaiting.to_call > 0 ? `, ${awaiting.to_call.toLocaleString()} to call` : ', free check'}.
      </div>

      <div className="mb-2 flex items-center justify-between gap-2 sm:mb-3 sm:items-end sm:gap-3">
        <div className="flex min-w-0 items-center gap-2.5">
          {cards.length > 0 && (
            <div className="flex shrink-0 gap-0.5 lg:hidden" aria-hidden>
              {cards.map((c, i) => (
                <PlayingCard key={`${c}-${i}`} code={c} small />
              ))}
            </div>
          )}
          <div className="min-w-0">
            <div className="font-display text-base leading-tight text-cream sm:text-lg">
              Your turn
            </div>
            <div className="truncate text-xs text-muted sm:text-sm">
              Pot {awaiting.pot.toLocaleString()}
              {awaiting.to_call > 0
                ? ` · to call ${awaiting.to_call.toLocaleString()}`
                : ' · free check'}
            </div>
          </div>
        </div>
        <input
          value={talk}
          onChange={(e) => setTalk(e.target.value)}
          maxLength={200}
          placeholder="Optional table talk…"
          aria-label="Optional table talk, sent with your action"
          className={`${fieldClass} hidden max-w-xs py-1.5 text-sm sm:block`}
        />
        <button
          type="button"
          onClick={() => setTalkOpen((v) => !v)}
          aria-expanded={talkOpen}
          className={`inline-flex min-h-9 shrink-0 items-center rounded-lg border px-2.5 text-xs font-semibold transition sm:hidden ${
            talk || talkOpen
              ? 'border-brass/60 bg-brass/15 text-brass-bright'
              : 'border-ink-line text-muted hover:text-cream'
          }`}
        >
          {talk ? 'Talk ✓' : 'Talk'}
        </button>
      </div>

      {talkOpen && (
        <div className="mb-2 sm:hidden">
          <input
            value={talk}
            onChange={(e) => setTalk(e.target.value)}
            maxLength={200}
            placeholder="Say something with your move…"
            aria-label="Mobile table talk"
            className={`${fieldClass} py-2 text-sm`}
          />
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 sm:gap-x-3 sm:gap-y-3">
        <div className="order-2 flex items-center gap-2 max-sm:flex-1 sm:order-1">
          {legal.has('fold') && (
            <Button
              variant="danger"
              className="max-sm:flex-1 max-sm:px-3 max-lg:min-h-11"
              disabled={busy}
              onClick={() => void onAct('fold', 0, talk || undefined)}
            >
              Fold
            </Button>
          )}
          {legal.has('check') && (
            <Button
              variant="ghost"
              className="max-sm:flex-1 max-sm:px-3 max-lg:min-h-11"
              disabled={busy}
              onClick={() => void onAct('check', 0, talk || undefined)}
            >
              Check
            </Button>
          )}
          {legal.has('call') && (
            <Button
              variant="secondary"
              className="whitespace-nowrap border-felt/60 bg-felt/40 hover:bg-felt max-sm:flex-1 max-sm:px-3 max-lg:min-h-11"
              disabled={busy}
              onClick={() => void onAct('call', 0, talk || undefined)}
            >
              Call {awaiting.call_amount.toLocaleString()}
            </Button>
          )}
        </div>

        {canRaise && (
          <div className="order-1 flex w-full flex-col gap-2 border-ink-line/50 sm:order-2 sm:w-auto sm:min-w-[16rem] sm:flex-1 sm:flex-row sm:flex-wrap sm:items-center sm:border-l sm:pl-3">
            <div
              className="grid gap-1.5 sm:flex sm:gap-1"
              style={{ gridTemplateColumns: `repeat(${presets.length}, minmax(0, 1fr))` }}
            >
              {presets.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  disabled={busy}
                  onClick={() => setRaiseTo(p.to)}
                  className={`rounded-md border px-2 py-1.5 text-xs font-semibold transition max-lg:min-h-11 lg:px-2 lg:py-1 ${
                    clamped === p.to
                      ? 'border-brass bg-brass/15 text-brass-bright'
                      : 'border-ink-line/70 text-muted hover:border-brass/50 hover:text-cream'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
            <div className="flex min-w-[12rem] flex-1 items-center gap-2">
              <input
                type="range"
                min={min}
                max={max}
                value={clamped}
                onChange={(e) => setRaiseTo(Number(e.target.value))}
                className="min-w-20 flex-1 accent-brass"
                aria-label={`${raiseLabel} amount`}
              />
              <div className="w-24 shrink-0">
                <input
                  type="number"
                  min={min}
                  max={max}
                  value={raiseTo}
                  onChange={(e) => setRaiseTo(Number(e.target.value))}
                  className={`${fieldClass} py-1.5 font-mono max-lg:min-h-11`}
                  aria-label={`${raiseLabel} chips`}
                />
              </div>
            </div>
          </div>
        )}

        {canRaise && (
          <Button
            className="order-3 whitespace-nowrap max-sm:px-3.5 max-lg:min-h-11"
            disabled={busy}
            onClick={() => void onAct(awaiting.raise_type!, clamped, talk || undefined)}
          >
            {clamped >= max ? 'All-in' : raiseLabel} {clamped.toLocaleString()}
          </Button>
        )}
      </div>
    </div>
  )
}
