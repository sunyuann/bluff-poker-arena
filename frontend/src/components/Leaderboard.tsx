import { CHARACTERS, profileForName } from '../characters'
import type { LeaderboardEntry } from '../types'
import { CharacterFace } from './CharacterFace'

/** Below this many hands a win rate is mostly noise. */
const MIN_HANDS = 30

interface Row {
  key: string
  name: string
  seats: number
  hands: number
  net: number
  bb100: number
  vpip: number
  pfr: number
  bluff: number
  tilt: number
  fixes: number
}

/**
 * Every table seat is stored under its own name ("Fox-1", "Professor-3", …);
 * roll them up to one row per character, weighting rates by hands played.
 */
function aggregate(entries: LeaderboardEntry[]): Row[] {
  const groups = new Map<string, LeaderboardEntry[]>()
  for (const e of entries) {
    const profile = profileForName(e.name)
    const key = CHARACTERS[profile.id] ? profile.id : e.name
    groups.set(key, [...(groups.get(key) ?? []), e])
  }
  const rows: Row[] = []
  for (const [key, list] of groups) {
    const hands = list.reduce((s, e) => s + e.hands_played, 0)
    const w = (f: (e: LeaderboardEntry) => number) =>
      hands ? list.reduce((s, e) => s + f(e) * e.hands_played, 0) / hands : 0
    rows.push({
      key,
      name: CHARACTERS[key]?.display ?? list[0]!.name,
      seats: list.length,
      hands,
      net: list.reduce((s, e) => s + e.net_chips, 0),
      bb100: w((e) => e.bb_per_100),
      vpip: w((e) => e.vpip),
      pfr: w((e) => e.pfr),
      bluff: w((e) => e.bluff_frequency),
      tilt: list.reduce((s, e) => s + e.tilt_events, 0),
      fixes: list.reduce((s, e) => s + e.corrections + e.errors, 0),
    })
  }
  return rows.sort((a, b) => {
    const sa = a.hands >= MIN_HANDS ? 1 : 0
    const sb = b.hands >= MIN_HANDS ? 1 : 0
    return sb - sa || b.bb100 - a.bb100
  })
}

export function Leaderboard({ rows }: { rows: LeaderboardEntry[] }) {
  if (rows.length === 0) {
    return (
      <p className="text-sm text-muted">No hands recorded yet. Start a table to fill the board.</p>
    )
  }
  const board = aggregate(rows)
  const anyFixes = board.some((r) => r.fixes > 0)

  const sm = 'hidden sm:table-cell'
  const md = 'hidden md:table-cell'
  const num = 'py-2.5 pr-3 text-right font-mono tabular-nums'

  return (
    <div>
      <table className="w-full border-collapse text-left text-sm">
        <thead>
          <tr className="border-b border-ink-line text-[11px] uppercase tracking-[0.15em] text-muted">
            <th className="w-8 py-2 pr-3 font-medium">#</th>
            <th className="py-2 pr-3 font-medium">Player</th>
            <th className="py-2 pr-3 text-right font-medium">BB/100</th>
            <th
              className={`${sm} py-2 pr-3 text-right font-medium`}
              title="Voluntarily put chips in preflop"
            >
              VPIP
            </th>
            <th className={`${sm} py-2 pr-3 text-right font-medium`} title="Preflop raise">
              PFR
            </th>
            <th className={`${md} py-2 pr-3 text-right font-medium`}>Bluff</th>
            <th className={`${md} py-2 pr-3 text-right font-medium`}>Tilt</th>
            <th className={`${sm} py-2 pr-3 text-right font-medium`}>Net chips</th>
            <th className={`py-2 text-right font-medium ${anyFixes ? 'md:pr-3' : ''}`}>Hands</th>
            {anyFixes ? (
              <th
                className={`${md} py-2 text-right font-medium`}
                title="Illegal actions the engine corrected"
              >
                Fixes
              </th>
            ) : null}
          </tr>
        </thead>
        <tbody>
          {board.map((row, i) => {
            const profile = profileForName(row.name)
            const thin = row.hands < MIN_HANDS
            return (
              <tr
                key={row.key}
                className="animate-fade-up border-b border-ink-line/50 transition hover:bg-ink-soft/50"
                style={{ animationDelay: `${i * 40}ms` }}
              >
                <td className="py-2.5 pr-3 font-mono text-muted">{thin ? '—' : i + 1}</td>
                <td className="py-2.5 pr-3">
                  <div className="flex items-center gap-2.5">
                    <CharacterFace
                      mood="calm"
                      accent={profile.accent}
                      animal={profile.animal}
                      initial={profile.display}
                      size={26}
                    />
                    <div className="min-w-0">
                      <div className="font-semibold text-cream">{row.name}</div>
                      <div className="flex flex-wrap items-center gap-1.5 text-[10px] uppercase tracking-[0.12em] text-muted">
                        <span>
                          {profile.trait}
                          {row.seats > 1 ? ` · ${row.seats} seats` : ''}
                        </span>
                        {thin ? (
                          <span className="rounded border border-ink-line px-1.5 py-px text-[9px] tracking-[0.1em] text-muted">
                            small sample
                          </span>
                        ) : null}
                      </div>
                    </div>
                  </div>
                </td>
                <td
                  className={`${num} ${
                    thin ? 'text-muted' : row.bb100 >= 0 ? 'text-brass-bright' : 'text-danger'
                  }`}
                >
                  {row.bb100 >= 0 ? '+' : ''}
                  {row.bb100.toLocaleString(undefined, {
                    minimumFractionDigits: 1,
                    maximumFractionDigits: 1,
                  })}
                </td>
                <td className={`${sm} ${num} text-muted`}>{row.vpip.toFixed(0)}%</td>
                <td className={`${sm} ${num} text-muted`}>{row.pfr.toFixed(0)}%</td>
                <td className={`${md} ${num} text-muted`}>{row.bluff.toFixed(0)}%</td>
                <td className={`${md} ${num} text-muted`}>{row.tilt}</td>
                <td className={`${sm} ${num} text-cream`}>{row.net.toLocaleString()}</td>
                <td
                  className={`py-2.5 text-right font-mono tabular-nums text-muted ${
                    anyFixes ? 'md:pr-3' : ''
                  }`}
                >
                  {row.hands.toLocaleString()}
                </td>
                {anyFixes ? (
                  <td className={`${md} py-2.5 text-right font-mono tabular-nums text-muted`}>
                    {row.fixes}
                  </td>
                ) : null}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
