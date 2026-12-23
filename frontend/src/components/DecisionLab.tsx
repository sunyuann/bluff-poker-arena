import { profileForName, seatDisplayName } from '../characters'
import type { DecisionInsightView, TableViewState } from '../types'
import { CharacterFace } from './CharacterFace'
import { StrategyHeat } from './StrategyHeat'

function pct(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return '—'
  return `${Math.round(n * 100)}%`
}

function Gauge({
  label,
  value,
  mark,
  tone = 'brass',
}: {
  label: string
  value: number | null
  mark?: number | null
  tone?: 'brass' | 'felt' | 'danger'
}) {
  const v = value == null ? 0 : Math.max(0, Math.min(1, value))
  const fill =
    tone === 'felt' ? 'bg-felt' : tone === 'danger' ? 'bg-danger' : 'bg-brass'
  return (
    <div className="min-w-0 space-y-1">
      <div className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-2 text-[10px] uppercase tracking-[0.12em] text-muted">
        <span className="truncate">{label}</span>
        <span className="font-mono text-cream normal-case tracking-normal tabular-nums">
          {pct(value)}
        </span>
      </div>
      <div className="relative h-1.5 overflow-hidden rounded-full bg-ink-soft">
        <div
          className={`h-full rounded-full transition-[width] duration-500 ease-out ${fill}`}
          style={{ width: `${v * 100}%` }}
        />
        {mark != null && (
          <div
            className="absolute top-0 h-full w-0.5 bg-cream/80"
            style={{ left: `${Math.max(0, Math.min(1, mark)) * 100}%` }}
            title={`threshold ${pct(mark)}`}
          />
        )}
      </div>
    </div>
  )
}

function SolveStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <div className="truncate font-mono text-xs text-cream tabular-nums">{value}</div>
      <div className="truncate text-[10px] uppercase tracking-wide text-muted">{label}</div>
    </div>
  )
}

/** One plain-English line about what a read means for Fox's play. */
function readTakeaway(fold: number, aggr: number): string {
  if (fold >= 0.6) return 'Folds a lot, so Fox bluffs more'
  if (fold <= 0.25) return 'Rarely folds, so Fox bluffs less and bets for value'
  if (aggr >= 0.6) return 'Bets constantly, so Fox folds less to them'
  if (aggr <= 0.2) return 'Rarely bets, so Fox respects it when they do'
  return 'Plays about like a typical player'
}

function OpponentRead({ insight }: { insight: DecisionInsightView }) {
  if (insight.read_fold == null || insight.read_aggr == null) return null
  const trust = insight.read_confidence ?? 0
  const who = profileForName(insight.read_who)
  const known = insight.read_who === 'the table' ? 'the table' : who.display
  return (
    <div className="space-y-1.5 rounded-lg border border-felt/40 bg-felt/10 px-2.5 py-2">
      <div className="flex items-baseline justify-between gap-2">
        <div className="truncate text-[10px] font-bold uppercase tracking-[0.14em] text-felt-bright">
          Fox's read on {known}
        </div>
        <div
          className="shrink-0 font-mono text-[10px] text-muted"
          title="How much play Fox has seen. Low means it is still guessing."
        >
          {trust >= 1 ? 'sure' : `learning ${Math.round(trust * 100)}%`}
        </div>
      </div>
      <Gauge label="Folds to a bet" value={insight.read_fold} tone="felt" />
      <Gauge label="Bets / raises" value={insight.read_aggr} tone="brass" />
      <p className="text-[10px] leading-snug text-muted">
        {trust < 0.3
          ? 'Not enough hands yet, so Fox is still mostly playing its standard strategy.'
          : readTakeaway(insight.read_fold, insight.read_aggr)}
      </p>
    </div>
  )
}

/** How far the read moved one action's weight, in whole percentage points. */
function shiftFor(insight: DecisionInsightView, label: string, p: number): number | null {
  if (insight.base_mix.length === 0) return null
  const base = insight.base_mix.find(([l]) => l === label)?.[1] ?? 0
  const delta = Math.round((p - base) * 100)
  return delta === 0 ? null : delta
}

function ShiftTag({
  insight,
  label,
  p,
}: {
  insight: DecisionInsightView
  label: string
  p: number
}) {
  const shift = shiftFor(insight, label, p)
  if (shift == null) return null
  return (
    <span
      className={`block text-[10px] ${shift > 0 ? 'text-felt-bright' : 'text-danger'}`}
      title="Change from Fox's standard strategy because of its read"
    >
      {shift > 0 ? '+' : ''}
      {shift}
    </span>
  )
}

const TAG_LABEL: Record<string, string> = {
  resolve: 'River re-solve',
  value: 'Value',
  bluff: 'Bluff',
  call: 'Call',
  fold: 'Fold',
  check: 'Check',
  cfr: 'CFR mix',
  fallback: 'Fallback',
  ranges: 'Range equity',
}

const MIX_LABEL: Record<string, string> = {
  fold: 'fold',
  check_call: 'call',
  check: 'check',
  call: 'call',
  half_pot: '½ pot',
  pot: 'pot',
  all_in: 'all-in',
  raise: 'raise',
  bet: 'bet',
}

export function DecisionLab({
  state,
  insight,
}: {
  state: TableViewState
  insight: DecisionInsightView | null
}) {
  if (!insight) {
    return (
      <div className="text-[11px] leading-relaxed text-muted">
        Waiting on a think — equity, pot odds, and mix land here.
      </div>
    )
  }

  const name = state.players[insight.seat] ?? `Seat ${insight.seat}`
  const profile = profileForName(name)
  const display = seatDisplayName(state.players, insight.seat)
  const actionLabel =
    insight.action === 'bet' || insight.action === 'raise'
      ? `${insight.action} ${insight.amount}`
      : insight.action
  const edge =
    insight.equity != null && insight.pot_odds != null
      ? insight.equity - insight.pot_odds
      : null
  const mixConfidence =
    insight.confidence ??
    (insight.mix.length ? Math.max(...insight.mix.map(([, p]) => p)) : null)

  return (
    <div
      key={`${insight.seat}-${insight.action}-${insight.tag}-${insight.pot}`}
      className="min-w-0 space-y-2.5 overflow-hidden"
    >
      <div className="flex min-w-0 items-center gap-2">
        <CharacterFace
          mood="thinking"
          accent={profile.accent}
          animal={profile.animal}
          initial={display}
          size={32}
        />
        <div className="min-w-0 flex-1">
          <div className="truncate font-display text-sm text-cream">{display}</div>
          <div className="truncate text-[10px] uppercase tracking-[0.12em] text-muted">
            {TAG_LABEL[insight.tag] ?? insight.tag} · {insight.street}
          </div>
        </div>
        <div className="shrink-0 rounded-full border border-brass/40 bg-brass/15 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-brass-bright">
          {actionLabel}
        </div>
      </div>

      {insight.equity != null && (
        <div className="space-y-2">
          <Gauge
            label="Equity"
            value={insight.equity}
            mark={insight.call_threshold}
            tone={edge != null && edge >= 0 ? 'felt' : 'danger'}
          />
          <Gauge label="Pot odds" value={insight.pot_odds} tone="brass" />
          {edge != null && (
            <div className="text-[11px] text-muted">
              Edge{' '}
              <span className={edge >= 0 ? 'text-felt-bright' : 'text-danger'}>
                {edge >= 0 ? '+' : ''}
                {Math.round(edge * 100)}pp
              </span>
              {insight.raise_threshold != null && (
                <>
                  {' '}
                  · raise bar {pct(insight.raise_threshold)}
                </>
              )}
            </div>
          )}
        </div>
      )}

      {(insight.tag === 'cfr' || insight.tag === 'resolve' || mixConfidence != null) &&
        insight.equity == null && (
        <Gauge label="Mix confidence" value={mixConfidence} tone="felt" />
      )}

      {insight.mix.length > 0 && (
        <div className="min-w-0 space-y-1">
          {insight.mix
            .slice()
            .sort((a, b) => b[1] - a[1])
            .map(([label, p]) => (
              <div
                key={label}
                className="grid min-w-0 grid-cols-[3.4rem_1fr_2.25rem] items-center gap-1.5 text-[11px]"
              >
                <span className="truncate font-mono text-cream/90">
                  {MIX_LABEL[label] ?? label}
                </span>
                <div className="h-1.5 min-w-0 overflow-hidden rounded-full bg-ink-soft">
                  <div
                    className="h-full rounded-full bg-brass transition-[width] duration-500"
                    style={{ width: `${Math.max(0, Math.min(1, p)) * 100}%` }}
                  />
                </div>
                <span className="text-right font-mono tabular-nums text-muted">
                  {Math.round(p * 100)}%
                  <ShiftTag insight={insight} label={label} p={p} />
                </span>
              </div>
            ))}
        </div>
      )}

      {insight.tag === 'resolve' && insight.solve_iters != null && (
        <div className="space-y-1 rounded-lg border border-brass/35 bg-brass/10 px-2.5 py-2">
          <div className="text-[10px] font-bold uppercase tracking-[0.14em] text-brass-bright">
            Live river re-solve
          </div>
          <div className="grid grid-cols-3 gap-1 text-center">
            <SolveStat label="CFR+ iters" value={insight.solve_iters.toLocaleString()} />
            <SolveStat
              label="Solve time"
              value={insight.solve_ms != null ? `${Math.round(insight.solve_ms)}ms` : '—'}
            />
            <SolveStat
              label="Exploitable"
              value={insight.exploit_pct != null ? `${insight.exploit_pct.toFixed(2)}%` : '—'}
            />
          </div>
          <p className="text-[10px] leading-snug text-muted">
            Fox froze the board, pot and both inferred ranges, then solved the rest of the hand
            from scratch instead of reading its trained blueprint. “Exploitable” is a perfect
            opponent’s edge as a share of the pot.
          </p>
        </div>
      )}

      <OpponentRead insight={insight} />

      <StrategyHeat insight={insight} />

      <div className="font-mono text-[10px] text-muted">
        pot {insight.pot.toLocaleString()}
        {insight.training_iterations != null
          ? ` · ${insight.training_iterations.toLocaleString()} iters`
          : ''}
        {insight.visits ? ` · spot seen ${Math.round(insight.visits).toLocaleString()}×` : ''}
      </div>
    </div>
  )
}
