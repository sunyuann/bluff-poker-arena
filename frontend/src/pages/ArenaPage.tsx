import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { profileForId } from '../characters'
import { CharacterFace } from '../components/CharacterFace'
import { Button, ErrorText, PageHeader, Panel } from '../components/ui'
import type { BenchmarkMatchup, BenchmarkReport, BenchmarkStatus } from '../types'

function Face({ kind, size = 22 }: { kind: string; size?: number }) {
  const p = profileForId(kind)
  return (
    <CharacterFace
      mood="calm"
      accent={p.accent}
      animal={p.animal}
      initial={p.display}
      size={size}
    />
  )
}

function EloChart({ report }: { report: BenchmarkReport }) {
  const rows = Object.entries(report.ratings).sort((a, b) => b[1].elo - a[1].elo)
  const lo = Math.min(...rows.map(([, r]) => r.lo)) - 20
  const hi = Math.max(...rows.map(([, r]) => r.hi)) + 20
  const pos = (v: number) => `${((v - lo) / (hi - lo)) * 100}%`
  const base = pos(1500)
  return (
    <div className="space-y-2">
      {rows.map(([kind, r]) => (
        <div key={kind} className="grid grid-cols-[6.5rem_minmax(0,1fr)_4.5rem] items-center gap-3">
          <div className="flex min-w-0 items-center gap-2">
            <Face kind={kind} />
            <span className="truncate text-sm text-cream">{profileForId(kind).display}</span>
          </div>
          <div className="relative h-5">
            <div className="absolute inset-y-2 left-0 right-0 rounded-full bg-ink-soft" />
            <div className="absolute inset-y-0.5 w-px bg-ink-line" style={{ left: base }} />
            <div
              className="absolute top-1/2 h-1 -translate-y-1/2 rounded-full bg-brass/45"
              style={{
                left: pos(r.lo),
                width: `calc(${pos(r.hi)} - ${pos(r.lo)})`,
              }}
              title={`95% interval ${r.lo.toFixed(0)}–${r.hi.toFixed(0)}`}
            />
            <div
              className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ink bg-brass-bright"
              style={{ left: pos(r.elo) }}
            />
          </div>
          <div className="text-right font-mono text-sm tabular-nums text-cream">
            {r.elo.toFixed(0)}
          </div>
        </div>
      ))}
    </div>
  )
}

function cell(m: BenchmarkMatchup | undefined, flip: boolean) {
  if (!m) return null
  const bb = flip ? -m.bb_per_100 : m.bb_per_100
  const sig = Math.abs(bb) > m.ci95
  return { bb, ci: m.ci95, sig }
}

function Matrix({ report }: { report: BenchmarkReport }) {
  const index = useMemo(() => {
    const map = new Map<string, BenchmarkMatchup>()
    report.matchups.forEach((m) => map.set(`${m.a}|${m.b}`, m))
    return map
  }, [report])
  const order = Object.entries(report.ratings)
    .sort((a, b) => b[1].elo - a[1].elo)
    .map(([k]) => k)
  const maxAbs = Math.max(...report.matchups.map((m) => Math.abs(m.bb_per_100)), 1)

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-1 text-center text-[11px]">
        <thead>
          <tr>
            <th className="w-16 text-left text-[10px] font-normal uppercase tracking-wide text-muted">
              row beats col
            </th>
            {order.map((k) => (
              <th key={k} className="font-normal">
                <div className="flex justify-center">
                  <Face kind={k} size={20} />
                </div>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {order.map((row) => (
            <tr key={row}>
              <th className="text-left font-normal">
                <div className="flex items-center gap-1.5 text-cream">
                  <Face kind={row} size={20} />
                  <span className="truncate text-xs">{profileForId(row).display}</span>
                </div>
              </th>
              {order.map((col) => {
                if (row === col) {
                  return (
                    <td key={col} className="rounded bg-ink-soft/60 py-2 text-muted">
                      —
                    </td>
                  )
                }
                const direct = index.get(`${row}|${col}`)
                const c = cell(direct ?? index.get(`${col}|${row}`), !direct)
                if (!c) return <td key={col} />
                const strength = Math.min(1, Math.abs(c.bb) / maxAbs)
                const tone = c.bb >= 0 ? '47,160,110' : '196,92,92'
                return (
                  <td
                    key={col}
                    className={`rounded py-1.5 font-mono tabular-nums ${
                      c.sig ? 'text-cream' : 'text-muted'
                    }`}
                    style={{
                      backgroundColor: c.sig
                        ? `rgba(${tone},${(0.12 + 0.48 * strength).toFixed(2)})`
                        : 'rgba(36,48,73,0.35)',
                    }}
                    title={`${c.bb >= 0 ? '+' : ''}${c.bb.toFixed(1)} ± ${c.ci.toFixed(1)} bb/100${
                      c.sig ? '' : ' (within margin of error)'
                    }`}
                  >
                    <div>
                      {c.bb >= 0 ? '+' : ''}
                      {Math.round(c.bb)}
                    </div>
                    <div className={`text-[10px] ${c.sig ? 'text-cream' : 'text-muted'}`}>
                      ±{Math.round(c.ci)}
                    </div>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function ArenaPage() {
  const [status, setStatus] = useState<BenchmarkStatus | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [deals, setDeals] = useState(60)

  // Load the latest results on arrival, and while a benchmark is running keep
  // checking on it every 1.5 s until it finishes.
  const polling = status?.status === 'running'
  useEffect(() => {
    let alive = true
    const load = () =>
      api.benchmark().then(
        (next) => {
          if (!alive) return
          setStatus(next)
          setErr(null)
        },
        (e) => alive && setErr(e instanceof Error ? e.message : 'Could not load benchmark'),
      )
    void load()
    const timer = polling ? setInterval(() => void load(), 1500) : undefined
    return () => {
      alive = false
      clearInterval(timer)
    }
  }, [polling])

  const run = async () => {
    setErr(null)
    try {
      setStatus(await api.runBenchmark({ deals }))
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Could not start benchmark')
    }
  }

  const report = status?.report ?? null
  const running = status?.status === 'running'
  const worst = report
    ? Object.entries(report.worst_matchup).sort((a, b) => a[1].bb_per_100 - b[1].bb_per_100)
    : []

  return (
    <div className="space-y-6">
      <PageHeader
        title="Arena"
        subtitle="Every bot plays every other bot heads-up on duplicate deals: each hand is played twice with the seats swapped, so card luck cancels and only skill is left."
        meta={
          <div className="flex items-center gap-2">
            <select
              value={deals}
              onChange={(e) => setDeals(Number(e.target.value))}
              disabled={running}
              className="rounded-lg border border-ink-line bg-ink px-2 py-2 text-sm text-cream"
            >
              {[20, 60, 120, 250].map((n) => (
                <option key={n} value={n}>
                  {n} deals / pairing
                </option>
              ))}
            </select>
            <Button onClick={() => void run()} disabled={running}>
              {running ? `Running ${status?.done ?? 0}/${status?.total ?? 0}…` : 'Run benchmark'}
            </Button>
          </div>
        }
      />

      <ErrorText>{err ?? status?.error}</ErrorText>

      {running && (
        <div className="h-1.5 overflow-hidden rounded-full bg-ink-soft">
          <div
            className="h-full rounded-full bg-brass transition-[width] duration-700"
            style={{
              width: `${((status?.done ?? 0) / Math.max(status?.total ?? 1, 1)) * 100}%`,
            }}
          />
        </div>
      )}

      {!report && !running && (
        <p className="text-sm text-muted">No benchmark yet — run one to rank the cast.</p>
      )}

      {report && (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            <Panel>
              <div className="mb-3 flex items-baseline justify-between">
                <h2 className="font-display text-lg text-cream">Elo rating</h2>
                <span className="text-[11px] text-muted">dot = estimate · bar = 95% interval</span>
              </div>
              <EloChart report={report} />
              <p className="mt-3 text-[11px] leading-relaxed text-muted">
                Bradley–Terry fit on chip flow (big blinds won vs. lost) with a bootstrap over
                deals. +100 Elo ≈ winning 64% of the chips that change hands. {report.deals} deals ×
                2 seatings per pairing · {report.seconds.toFixed(0)}s of play.
              </p>
            </Panel>

            <Panel>
              <div className="mb-3">
                <h2 className="font-display text-lg text-cream">Worst matchup</h2>
                <p className="text-[11px] text-muted">
                  The most each bot loses per 100 hands to the best counter-player in the pool — an
                  empirical lower bound on how exploitable it is.
                </p>
              </div>
              <div className="space-y-2">
                {worst.map(([kind, w]) => (
                  <div key={kind} className="flex items-center gap-2 text-sm">
                    <Face kind={kind} size={22} />
                    <span className="w-16 truncate text-cream">{profileForId(kind).display}</span>
                    <span className="text-muted">vs</span>
                    <Face kind={w.vs} size={22} />
                    <span className="min-w-0 flex-1 truncate text-muted">
                      {profileForId(w.vs).display}
                    </span>
                    <span
                      className={`font-mono tabular-nums ${
                        w.bb_per_100 < 0 ? 'text-danger' : 'text-felt-bright'
                      }`}
                    >
                      {w.bb_per_100 >= 0 ? '+' : ''}
                      {Math.round(w.bb_per_100)}
                      <span className="text-[10px] text-muted"> ±{Math.round(w.ci95)}</span>
                    </span>
                    {w.bb_per_100 >= 0 && (
                      <span className="rounded-full border border-felt/60 px-1.5 text-[10px] uppercase tracking-[0.12em] text-felt-bright">
                        unbeaten
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </Panel>
          </div>

          <Panel>
            <div className="mb-3">
              <h2 className="font-display text-lg text-cream">Head-to-head (bb / 100 hands)</h2>
              <p className="text-[11px] text-muted">
                Read across: the row bot’s win rate against the column bot, ± its 95% interval.
                Faded cells are not statistically significant.
              </p>
            </div>
            <Matrix report={report} />
          </Panel>
        </>
      )}
    </div>
  )
}
