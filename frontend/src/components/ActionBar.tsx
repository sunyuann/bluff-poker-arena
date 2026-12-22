import { useState } from 'react'
import type { AwaitingPayload } from '../types'
import { Button, fieldClass } from './ui'

export function ActionBar({
  awaiting,
  onAct,
  busy,
  myBet = 0,
}: {
  awaiting: AwaitingPayload | null
  onAct: (action: string, amount: number, talk?: string) => Promise<void>
  busy: boolean
  /** Chips the human already has in front of them this street. */
  myBet?: number
}) {
  const [raiseTo, setRaiseTo] = useState(0)
  const [talk, setTalk] = useState('')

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
    }
  }

  if (!awaiting) {
    return (
      <div className="flex items-center rounded-2xl border border-ink-line/50 bg-ink/30 px-4 py-3.5 text-sm text-muted lg:min-h-[8.25rem] lg:justify-center">
        Waiting for the action to come around…
      </div>
    )
  }

  const legal = new Set(awaiting.legal)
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
    <div className="animate-fade-up rounded-2xl border border-brass/35 bg-ink-soft/85 px-4 py-3.5 shadow-[0_12px_40px_rgba(0,0,0,0.25)] sm:px-5 lg:min-h-[8.25rem]">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="font-display text-lg text-cream">Your turn</div>
          <div className="text-sm text-muted">
            Pot {awaiting.pot.toLocaleString()}
            {awaiting.to_call > 0
              ? ` · to call ${awaiting.to_call.toLocaleString()}`
              : ' · free check'}
          </div>
        </div>
        <input
          value={talk}
          onChange={(e) => setTalk(e.target.value)}
          maxLength={200}
          placeholder="Optional table talk…"
          className={`${fieldClass} max-w-xs py-1.5 text-sm`}
        />
      </div>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-3">
        <div className="flex items-center gap-2">
          {legal.has('fold') && (
            <Button
              variant="danger"
              disabled={busy}
              onClick={() => void onAct('fold', 0, talk || undefined)}
            >
              Fold
            </Button>
          )}
          {legal.has('check') && (
            <Button
              variant="ghost"
              disabled={busy}
              onClick={() => void onAct('check', 0, talk || undefined)}
            >
              Check
            </Button>
          )}
          {legal.has('call') && (
            <Button
              variant="secondary"
              className="border-felt/60 bg-felt/40 hover:bg-felt"
              disabled={busy}
              onClick={() => void onAct('call', 0, talk || undefined)}
            >
              Call {awaiting.call_amount.toLocaleString()}
            </Button>
          )}
        </div>
        {(legal.has('bet') || legal.has('raise')) && awaiting.raise_type && (
          <div className="flex min-w-[min(100%,24rem)] flex-1 flex-wrap items-center gap-2 border-ink-line/50 sm:border-l sm:pl-3">
            <div className="flex gap-1">
              {presets.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  disabled={busy}
                  onClick={() => setRaiseTo(p.to)}
                  className={`rounded-md border px-2 py-1 text-[11px] font-semibold transition ${
                    clamped === p.to
                      ? 'border-brass bg-brass/15 text-brass-bright'
                      : 'border-ink-line/70 text-muted hover:border-brass/50 hover:text-cream'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
            <input
              type="range"
              min={min}
              max={max}
              value={clamped}
              onChange={(e) => setRaiseTo(Number(e.target.value))}
              className="min-w-24 flex-1 accent-brass"
              aria-label={`${raiseLabel} amount`}
            />
            <div className="w-24 shrink-0">
              <input
                type="number"
                min={min}
                max={max}
                value={raiseTo}
                onChange={(e) => setRaiseTo(Number(e.target.value))}
                className={`${fieldClass} py-1.5 font-mono`}
                aria-label={`${raiseLabel} chips`}
              />
            </div>
            <Button
              disabled={busy}
              onClick={() => void onAct(awaiting.raise_type!, clamped, talk || undefined)}
            >
              {clamped >= max ? 'All-in' : raiseLabel} {clamped.toLocaleString()}
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}
