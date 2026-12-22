import { profileForName } from '../characters'
import type { SeatMood, TableViewState } from '../types'
import { MOOD_LABEL } from '../moods'
import { CharacterFace } from './CharacterFace'

export function CharacterRoster({
  state,
  humanSeat = null,
}: {
  state: TableViewState
  humanSeat?: number | null
}) {
  if (!state.players.length) return null

  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {state.players.map((name, seat) => {
        const profile = profileForName(name)
        const mood = (state.moods[seat] ?? 'calm') as SeatMood
        return (
          <div
            key={`${name}-${seat}`}
            className="animate-fade-up flex gap-3 rounded-2xl border border-ink-line/45 bg-ink/35 p-3 transition hover:border-brass/35"
            style={{ animationDelay: `${seat * 50}ms` }}
          >
            <CharacterFace
              mood={mood}
              accent={profile.accent}
              animal={profile.animal}
              initial={profile.display}
              size={48}
            />
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline gap-2">
                <span className="font-display text-base text-cream">{profile.display}</span>
                <span className="text-[10px] uppercase tracking-[0.12em] text-brass">
                  {profile.trait}
                </span>
                {humanSeat === seat && (
                  <span className="text-[10px] uppercase tracking-wider text-brass">you</span>
                )}
              </div>
              <div className="text-[11px] text-muted">{profile.role}</div>
              <p className="mt-1 text-xs leading-relaxed text-brass-bright">{profile.tagline}</p>
              <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-muted/80">{profile.bio}</p>
              <div className="mt-2 flex flex-wrap gap-2 text-[10px] uppercase tracking-wider text-muted">
                <span className="rounded-md border border-ink-line/70 px-1.5 py-0.5 capitalize text-cream/80">
                  {MOOD_LABEL[mood]}
                </span>
                {state.lastActions[seat] && (
                  <span className="rounded-md border border-ink-line/70 px-1.5 py-0.5">
                    {state.lastActions[seat]}
                  </span>
                )}
              </div>
            </div>
          </div>
        )
      })}
    </div>
  )
}
