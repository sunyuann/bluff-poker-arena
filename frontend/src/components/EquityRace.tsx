import { profileForName, seatDisplayName } from '../characters'
import type { TableViewState } from '../types'
import { EquityChart } from './EquityChart'

export function EquityRace({
  state,
  revealAll = true,
  humanSeat = null,
}: {
  state: TableViewState
  revealAll?: boolean
  humanSeat?: number | null
}) {
  const hideOthers = !revealAll && humanSeat != null
  const rows = state.players
    .map((name, seat) => ({
      seat,
      name,
      display: seatDisplayName(state.players, seat, humanSeat),
      eq: state.liveEquities[seat],
      profile: profileForName(name, humanSeat === seat),
    }))
    .filter((r) => r.eq != null && (!hideOthers || r.seat === humanSeat))
    .sort((a, b) => (b.eq ?? 0) - (a.eq ?? 0))

  if (!rows.length) {
    return (
      <p className="text-[11px] leading-relaxed text-muted">
        Win probabilities against the other live hands show here after the deal.
      </p>
    )
  }

  const last = state.equityCurve[state.equityCurve.length - 1]
  const note = last ? (last.exact ? 'exact' : 'sim') : ''

  return (
    <div className="min-w-0 space-y-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <div className="text-[10px] uppercase tracking-[0.14em] text-muted">Win probability</div>
        {note ? (
          <div className="font-mono text-[10px] text-brass">
            {note}
            {last?.street ? ` · ${last.street}` : ''}
          </div>
        ) : null}
      </div>
      <EquityChart
        curve={state.equityCurve}
        players={state.players}
        humanSeat={humanSeat}
        onlySeat={hideOthers ? humanSeat : null}
      />
      {rows.map((r) => (
        <div
          key={r.seat}
          className="grid min-w-0 grid-cols-[4.5rem_1fr_2.25rem] items-center gap-1.5"
        >
          <span className="flex min-w-0 items-center gap-1.5 text-[11px] text-cream">
            <span
              className="h-1.5 w-1.5 shrink-0 rounded-full"
              style={{ background: r.profile.accent }}
            />
            <span className="truncate">{r.display}</span>
          </span>
          <div className="h-1.5 min-w-0 overflow-hidden rounded-full bg-ink-soft">
            <div
              className="h-full rounded-full transition-[width] duration-500"
              style={{
                width: `${Math.max(0, Math.min(1, r.eq ?? 0)) * 100}%`,
                background: r.profile.accent,
              }}
            />
          </div>
          <span className="text-right font-mono text-[11px] tabular-nums text-brass-bright">
            {Math.round((r.eq ?? 0) * 100)}%
          </span>
        </div>
      ))}
    </div>
  )
}
