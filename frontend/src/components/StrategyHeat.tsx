import { useEffect, useState } from 'react'
import { api } from '../api'
import { GRID, GRID_LABELS } from '../grid'
import type { DecisionInsightView, PreflopBuckets } from '../types'

// fold · call/check · bet/raise
const COLORS: [number, number, number][] = [
  [196, 92, 92],
  [47, 95, 154],
  [224, 195, 122],
]

let bucketsPromise: Promise<PreflopBuckets> | null = null
function usePreflopBuckets(enabled: boolean): PreflopBuckets | null {
  const [data, setData] = useState<PreflopBuckets | null>(null)
  useEffect(() => {
    if (!enabled) return
    bucketsPromise ??= api.preflopBuckets()
    let live = true
    void bucketsPromise
      .then((b) => live && setData(b))
      .catch(() => {
        bucketsPromise = null
      })
    return () => {
      live = false
    }
  }, [enabled])
  return data
}

const EMPTY: [number, number, number] = [30, 41, 62]

/** Dark or light label, whichever reads better on this cell colour. */
function labelColor([r, g, b]: [number, number, number]): string {
  const lin = (v: number) => {
    const c = v / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  }
  const lum = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
  // Pure black / white: the only pair that keeps every mid-tone cell above 4.5:1.
  return (lum + 0.05) / 0.05 >= 1.05 / (lum + 0.05) ? '#000' : '#fff'
}

function mixRgb(row: number[] | undefined): [number, number, number] {
  if (!row || row.reduce((a, b) => a + b, 0) <= 0) return EMPTY
  let r = 0
  let g = 0
  let b = 0
  row.forEach((p, i) => {
    const c = COLORS[i]!
    r += p * c[0]
    g += p * c[1]
    b += p * c[2]
  })
  return [Math.round(r), Math.round(g), Math.round(b)]
}

export function HeatLegend() {
  const items = ['fold', 'check / call', 'bet / raise']
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-[10px] text-muted">
      {items.map((label, i) => {
        const c = COLORS[i]!
        return (
          <span key={label} className="flex items-center gap-1">
            <span
              className="inline-block h-2 w-2 rounded-sm"
              style={{ backgroundColor: `rgb(${c[0]},${c[1]},${c[2]})` }}
            />
            {label}
          </span>
        )
      })}
    </div>
  )
}

/** 13×13 starting-hand grid, each cell coloured by its bucket's action mix. */
export function PreflopHeatGrid({
  heat,
  bucket = null,
  large = false,
}: {
  heat: number[][]
  bucket?: number | null
  large?: boolean
}) {
  const buckets = usePreflopBuckets(true)
  if (!buckets) {
    return <div className="aspect-square w-full animate-pulse rounded-md bg-ink-soft/60" />
  }
  return (
    <div
      className="grid aspect-square w-full gap-px rounded-md bg-ink-line/40 p-px"
      style={{ gridTemplateColumns: `repeat(${GRID}, minmax(0, 1fr))` }}
    >
      {GRID_LABELS.map((label) => {
        const b = buckets.classes[label]
        const row = b == null ? undefined : heat[b]
        const mine = b != null && b === bucket
        const rgb = mixRgb(row)
        return (
          <div
            key={label}
            title={`${label}${
              row
                ? ` · fold ${Math.round(row[0]! * 100)}% · call ${Math.round(row[1]! * 100)}% · raise ${Math.round(row[2]! * 100)}%`
                : ''
            }`}
            className={`flex items-center justify-center ${mine ? 'z-10 ring-1 ring-cream' : ''}`}
            style={{ backgroundColor: `rgb(${rgb.join(',')})`, aspectRatio: '1 / 1' }}
          >
            <span
              className={`font-mono leading-none ${
                large ? 'text-[10px] sm:text-[11px]' : 'text-[8px] sm:text-[9px]'
              }`}
              style={{ color: labelColor(rgb) }}
            >
              {label}
            </span>
          </div>
        )
      })}
    </div>
  )
}

/** Stacked fold / call / raise bars, one per strength bucket, strongest on top. */
export function BucketHeatBars({
  heat,
  bucket = null,
}: {
  heat: number[][]
  bucket?: number | null
}) {
  return (
    <div className="space-y-1">
      <div className="text-[10px] uppercase tracking-wide text-muted">▲ strongest</div>
      <div className="space-y-0.5">
        {heat
          .map((row, b) => ({ row, b }))
          .reverse()
          .map(({ row, b }) => {
            const mine = b === bucket
            const total = row.reduce((x, y) => x + y, 0)
            return (
              <div
                key={b}
                className={`flex h-2.5 items-center gap-1 ${mine ? 'text-cream' : 'text-muted'}`}
              >
                <span className="w-2 text-[9px]">{mine ? '▶' : ''}</span>
                <div
                  className={`flex h-full min-w-0 flex-1 overflow-hidden rounded-sm bg-ink-soft ${
                    mine ? 'ring-1 ring-cream' : ''
                  }`}
                >
                  {total > 0 &&
                    row.map((p, i) => (
                      <div
                        key={i}
                        style={{
                          width: `${(p / total) * 100}%`,
                          backgroundColor: `rgb(${COLORS[i]!.join(',')})`,
                        }}
                      />
                    ))}
                </div>
              </div>
            )
          })}
      </div>
      <div className="text-[10px] uppercase tracking-wide text-muted">▼ weakest</div>
    </div>
  )
}

/**
 * The bot's whole strategy at this exact spot — not just the move it sampled.
 * Preflop paints the 13×13 hand grid; later streets show one bar per hand-
 * strength bucket, with the bucket it actually held ringed.
 */
export function StrategyHeat({ insight }: { insight: DecisionInsightView }) {
  if (!insight.heat.length) return null
  const preflop = insight.heat_kind === 'blueprint-preflop'
  const learned = insight.heat.filter((row) => row.some((p) => p > 0)).length
  if (insight.heat_kind.startsWith('blueprint') && (insight.visits === 0 || learned <= 1)) {
    return (
      <div className="rounded-lg border border-ink-line/50 bg-ink-soft/40 px-3 py-2 text-[11px] leading-relaxed text-muted">
        <span className="font-semibold text-cream">Off the training map.</span> This exact betting
        line never came up in self-play, so the blueprint has no strategy here and Fox plays an
        even mix. On the river it re-solves instead.
      </div>
    )
  }
  return (
    <div className="min-w-0 space-y-1.5">
      <div className="text-[10px] uppercase tracking-[0.12em] text-muted">
        {preflop ? 'Strategy map · every starting hand' : 'Strategy by hand strength'}
      </div>
      {preflop ? (
        <PreflopHeatGrid heat={insight.heat} bucket={insight.heat_bucket} />
      ) : (
        <BucketHeatBars heat={insight.heat} bucket={insight.heat_bucket} />
      )}
      <HeatLegend />
    </div>
  )
}
