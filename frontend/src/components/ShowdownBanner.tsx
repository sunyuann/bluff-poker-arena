import { profileForName, seatDisplayName } from '../characters'
import { formatChips } from '../format'
import type { ShowdownMoment } from '../types'
import { CharacterFace } from './CharacterFace'

/** "Full House, Kings full of Fours" -> ["Full House", "Kings full of Fours"]. */
function splitHandName(description: string): [string, string] {
  const at = description.indexOf(', ')
  return at < 0 ? [description, ''] : [description.slice(0, at), description.slice(at + 2)]
}

/** The title card when a contested pot is decided: who, with what, for how much. */
export function ShowdownBanner({
  moment,
  players,
  humanSeat,
}: {
  moment: ShowdownMoment
  players: string[]
  humanSeat: number | null
}) {
  const [title, detail] = splitHandName(moment.description)
  const split = moment.winners.length > 1
  const lead = moment.winners[0]!
  const profile = profileForName(players[lead] ?? '', lead === humanSeat)
  const names = moment.winners.map((s) => seatDisplayName(players, s, humanSeat)).join(' & ')
  const verb = split ? 'split' : names.toLowerCase() === 'you' ? 'win' : 'wins'

  return (
    <div
      className="animate-showdown-in flex w-max max-w-[min(26rem,50cqw)] items-center gap-2.5 rounded-2xl border border-brass/60 bg-ink/92 px-3 py-1.5 shadow-[0_0_0_1px_rgba(0,0,0,0.4),0_0_42px_rgba(224,195,122,0.28),0_18px_40px_rgba(0,0,0,0.55)] backdrop-blur-md sm:px-4 sm:py-2"
      role="status"
    >
      <div className="hidden shrink-0 sm:block">
        <CharacterFace
          mood="happy"
          accent={profile.accent}
          animal={profile.animal}
          initial={names}
          size={40}
          badge={false}
        />
      </div>
      <div className="min-w-0 text-center sm:text-left">
        <div className="truncate text-[9px] font-semibold uppercase tracking-[0.18em] text-brass sm:text-[10px]">
          {names} {verb} {formatChips(moment.amount)}
        </div>
        <div className="showdown-title font-display text-sm font-extrabold leading-tight tracking-wide sm:text-xl">
          {title}
        </div>
        {detail ? (
          <div className="hidden truncate text-[11px] text-cream/80 sm:block">{detail}</div>
        ) : null}
      </div>
    </div>
  )
}
