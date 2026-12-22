import { profileForName } from '../characters'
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
      <div className="truncate text-[8px] uppercase tracking-wide text-muted">{label}</div>
    </div>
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
          initial={profile.display}
          size={32}
        />
        <div className="min-w-0 flex-1">
          <div className="truncate font-display text-sm text-cream">{profile.display}</div>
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
              <span className={edge >= 0 ? 'text-felt' : 'text-danger'}>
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
