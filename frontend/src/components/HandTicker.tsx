import { seatDisplayName } from '../characters'
import { useNarration } from '../hooks/useNarration'
import type { TableViewState } from '../types'

/** Compact status strip for the watch dashboard. */
export function HandTicker({
  state,
  compact = false,
}: {
  state: TableViewState
  compact?: boolean
}) {
  const caption = useNarration(state)

  if (!state.players.length) {
    return (
      <div
        className={`rounded-xl border border-ink-line/40 bg-ink/25 text-sm text-muted ${
          compact ? 'px-3 py-1.5' : 'px-4 py-3'
        }`}
      >
        Deal a table to start watching.
      </div>
    )
  }

  const recent = state.handLog.slice(-3)
  const latest = recent[recent.length - 1]
  const acting = state.toAct != null

  return (
    <div
      className={`flex flex-wrap items-center gap-x-3 gap-y-1 overflow-hidden rounded-xl border text-sm shadow-[0_8px_24px_rgba(0,0,0,0.2)] backdrop-blur-sm transition duration-300 ${
        acting ? 'border-brass/55 bg-felt/25' : 'border-ink-line/45 bg-ink/40'
      } ${compact ? 'px-3 py-1.5' : 'px-4 py-3'}`}
      aria-live="polite"
    >
      <div>
        <span className="text-[10px] uppercase tracking-[0.14em] text-muted">Hand</span>{' '}
        <span className="font-mono text-cream">{state.handNumber || '—'}</span>
      </div>
      <div key={state.street} className="animate-fade-up">
        <span className="text-[10px] uppercase tracking-[0.14em] text-muted">Street</span>{' '}
        <span className="font-semibold capitalize text-brass-bright">{state.street}</span>
      </div>
      <div key={state.pot} className="animate-pot-bump">
        <span className="text-[10px] uppercase tracking-[0.14em] text-muted">Pot</span>{' '}
        <span className="font-mono text-cream">{state.pot.toLocaleString()}</span>
      </div>
      {state.toAct != null && (
        <div
          className={`animate-fade-up font-semibold text-cream ${compact ? 'hidden sm:block' : ''}`}
        >
          <span className="text-[10px] uppercase tracking-[0.14em] text-muted">To act</span>{' '}
          {seatDisplayName(state.players, state.toAct, state.awaiting?.seat ?? null)}
        </div>
      )}
      {compact && caption ? (
        <div
          key={`narration-${caption.id}`}
          className="animate-fade-up min-w-0 basis-full font-display text-xs italic leading-snug text-brass-bright line-clamp-2 sm:hidden"
        >
          {caption.value.text}
        </div>
      ) : null}
      {compact && latest ? (
        <div
          key={latest.id}
          className={`animate-fade-up min-w-0 basis-full truncate text-xs text-cream/85 sm:ml-auto sm:basis-auto sm:text-right sm:text-sm ${
            caption ? 'hidden sm:block' : ''
          }`}
        >
          {latest.text}
        </div>
      ) : null}
      {!compact && recent.length > 0 && (
        <div className="min-w-0 flex-1 truncate text-muted">
          {recent.map((line, i) => (
            <span key={line.id}>
              {i > 0 ? ' · ' : ''}
              <span className="text-cream/90">{line.text}</span>
            </span>
          ))}
        </div>
      )}
    </div>
  )
}
