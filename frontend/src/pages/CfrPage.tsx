import { useEffect, useState } from 'react'
import { api } from '../api'
import { PlayingCard } from '../components/PlayingCard'
import { ConvergenceChart } from '../components/ExploitabilityChart'
import { HeatLegend, PreflopHeatGrid } from '../components/StrategyHeat'
import { ErrorText, PageHeader, Panel } from '../components/ui'
import type { CfrShowcase, TrainingMetrics } from '../types'

const ACTION_STYLE: Record<string, { label: string; color: string }> = {
  check: { label: 'check', color: 'rgb(47,95,154)' },
  half_pot: { label: '½ pot', color: 'rgb(214,182,104)' },
  pot: { label: 'pot', color: 'rgb(232,150,72)' },
  all_in: { label: 'all-in', color: 'rgb(196,92,92)' },
}

const SPOT_COPY: Record<string, string> = {
  sb_open:
    'First to act from the small blind. Strong hands raise, the bottom of the range folds, and the middle mixes — that blend is what makes Fox hard to read.',
  bb_vs_pot:
    'Facing a pot-sized raise from the big blind. Fox defends far wider than it opens, because it already has chips in and gets a price to call.',
}

export function CfrPage() {
  const [show, setShow] = useState<CfrShowcase | null>(null)
  const [kuhn, setKuhn] = useState<TrainingMetrics | null>(null)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    void api
      .cfrShowcase()
      .then(setShow)
      .catch((e: Error) => setErr(e.message))
    void api
      .cfrMetrics()
      .then(setKuhn)
      .catch(() => setKuhn(null))
  }, [])

  const river = show?.river
  const kuhnFirst = kuhn?.points[0]?.exploitability
  const kuhnLast = kuhn?.points[kuhn.points.length - 1]?.exploitability

  return (
    <div className="space-y-6">
      <PageHeader
        title="Inside Fox"
        subtitle="Fox plays from a game-theory blueprint it trained against itself with Monte Carlo CFR, then re-solves every heads-up river from scratch at the table. Everything on this page is computed live from the strategy it actually plays."
      />

      <ErrorText>{err}</ErrorText>

      {!show && !err && (
        <div role="status" className="space-y-3">
          <p className="text-sm text-muted">
            Loading Fox’s strategy and solving a river live. The first visit can take a few seconds.
          </p>
          <div className="grid gap-4 lg:grid-cols-2">
            {[0, 1].map((i) => (
              <div
                key={i}
                className="h-80 animate-pulse rounded-2xl border border-ink-line/60 bg-ink-soft"
              />
            ))}
          </div>
        </div>
      )}

      {show && river && (
        <>
          <div className="grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-4">
            <Stat label="Self-play iterations" value={show.iterations.toLocaleString()} />
            <Stat label="Decision points learned" value={show.infosets.toLocaleString()} />
            <Stat
              label="River solve"
              value={`${river.iterations} iters · ${Math.round(river.elapsed_ms)}ms`}
            />
            <Stat label="Final exploitability" value={`${river.exploit_pct.toFixed(2)}% pot`} />
          </div>

          <section className="grid gap-4 lg:grid-cols-2">
            {show.spots.map((spot) => (
              <Panel key={spot.key}>
                <h2 className="font-display text-lg text-cream">{spot.title}</h2>
                <p className="mb-3 mt-1 text-xs leading-relaxed text-muted">
                  {SPOT_COPY[spot.key]}
                </p>
                <PreflopHeatGrid heat={spot.heat} large />
                <div className="mt-2 flex items-center justify-between gap-3">
                  <HeatLegend />
                  <span className="text-[10px] text-muted">hover a hand for exact odds</span>
                </div>
              </Panel>
            ))}
          </section>

          <section className="grid gap-4 lg:grid-cols-5">
            <Panel className="lg:col-span-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="font-display text-lg text-cream">Solving a river live</h2>
                  <p className="mt-1 max-w-md text-xs leading-relaxed text-muted">
                    Both players hold every possible hand. Each CFR+ iteration makes the strategy
                    harder to exploit — measured exactly by a best-response pass. Log–log axes,
                    so the straight line is a power-law decay.
                  </p>
                </div>
                <div className="flex gap-1">
                  {river.board.split(' ').map((c, i) => (
                    <PlayingCard key={c} code={c} board delayMs={i * 60} />
                  ))}
                </div>
              </div>
              <div className="mt-3">
                <ConvergenceChart
                  points={river.trace.map((p) => ({ x: p.iteration, y: p.exploit_pct }))}
                  xLabel="CFR+ iterations"
                  yLabel="Exploitability (% of pot)"
                  ySuffix="%"
                  log
                />
              </div>
            </Panel>

            <Panel className="lg:col-span-2">
              <h2 className="font-display text-lg text-cream">The answer it found</h2>
              <p className="mb-3 mt-1 text-xs leading-relaxed text-muted">
                First to act with {river.pot.toLocaleString()} in the pot and{' '}
                {river.stack.toLocaleString()} behind. Strongest hands at the top. Notice the
                weakest hands bet too: those are the bluffs that keep the value bets honest.
              </p>
              <RiverStrategy actions={river.actions} strategy={river.strategy} />
            </Panel>
          </section>
        </>
      )}

      {kuhn && (
        <Panel className="grid items-center gap-4 lg:grid-cols-5">
          <div className="lg:col-span-2">
            <h2 className="font-display text-lg text-cream">Sanity check: Kuhn poker</h2>
            <p className="mt-1 text-xs leading-relaxed text-muted">
              The same CFR code on a three-card toy game whose exact solution is known. Its
              exploitability falls toward zero, which is how we know the trainer is correct
              before trusting it on Hold’em.
            </p>
            {kuhnFirst != null && kuhnLast != null && (
              <p className="mt-3 font-mono text-xs text-muted">
                {kuhnFirst.toFixed(4)} → <span className="text-brass">{kuhnLast.toFixed(4)}</span>
              </p>
            )}
          </div>
          <div className="lg:col-span-3">
            <ConvergenceChart
              points={kuhn.points
                .filter((p) => p.exploitability != null)
                .map((p) => ({ x: p.iteration, y: p.exploitability as number }))}
              xLabel="CFR iterations"
              yLabel="Exploitability"
              height={220}
            />
          </div>
        </Panel>
      )}
    </div>
  )
}

function RiverStrategy({ actions, strategy }: { actions: string[]; strategy: number[][] }) {
  return (
    <div className="space-y-1.5">
      <div className="text-[10px] uppercase tracking-wide text-muted">▲ strongest</div>
      <div className="space-y-[3px]">
        {strategy
          .map((row, b) => ({ row, b }))
          .reverse()
          .map(({ row, b }) => (
            <div key={b} className="flex h-3 overflow-hidden rounded-sm bg-ink-soft">
              {row.map((p, i) => (
                <div
                  key={i}
                  title={`${ACTION_STYLE[actions[i]!]?.label ?? actions[i]} ${Math.round(p * 100)}%`}
                  style={{
                    width: `${p * 100}%`,
                    backgroundColor: ACTION_STYLE[actions[i]!]?.color ?? '#888',
                  }}
                />
              ))}
            </div>
          ))}
      </div>
      <div className="text-[10px] uppercase tracking-wide text-muted">▼ weakest</div>
      <div className="flex flex-wrap gap-x-3 gap-y-0.5 pt-1 text-[10px] text-muted">
        {actions.map((a) => (
          <span key={a} className="flex items-center gap-1">
            <span
              className="inline-block h-2 w-2 rounded-sm"
              style={{ backgroundColor: ACTION_STYLE[a]?.color ?? '#888' }}
            />
            {ACTION_STYLE[a]?.label ?? a}
          </span>
        ))}
      </div>
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-t border-ink-line/60 pt-3">
      <div className="text-[11px] uppercase tracking-[0.16em] text-muted">{label}</div>
      <div className="mt-1 font-display text-xl tracking-tight text-cream">{value}</div>
    </div>
  )
}
