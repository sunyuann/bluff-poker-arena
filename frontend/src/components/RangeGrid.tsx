import { GRID, GRID_LABELS, classCombos } from '../grid'

/** Pure black or white, whichever gives higher WCAG contrast on this cell fill. */
function cellLabelColor(alpha: number): string {
  const r = 20 * (1 - alpha) + 224 * alpha
  const g = 28 * (1 - alpha) + 195 * alpha
  const b = 46 * (1 - alpha) + 122 * alpha
  const lin = (v: number) => {
    const c = v / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  }
  const lum = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
  return (lum + 0.05) / 0.05 >= 1.05 / (lum + 0.05) ? '#000' : '#fff'
}

/**
 * 13×13 starting-hand grid. Pairs run down the diagonal, suited hands sit above
 * it and offsuit below. Brightness shows how much of a player's inferred range
 * each class holds (per combo, so pairs and offsuit hands compare fairly).
 */
export function RangeGrid({
  mass,
  highlight = null,
}: {
  mass: number[]
  highlight?: string | null
}) {
  const density = mass.map((m, i) => {
    const row = Math.floor(i / GRID)
    const col = i % GRID
    return m / classCombos(row, col)
  })
  const max = Math.max(...density, 1e-9)

  return (
    <div
      className="grid aspect-square w-full select-none gap-px rounded-md bg-ink-line/40 p-px"
      style={{ gridTemplateColumns: `repeat(${GRID}, minmax(0, 1fr))` }}
      role="img"
      aria-label="Inferred hand range"
    >
      {density.map((d, i) => {
        const label = GRID_LABELS[i]!
        const rel = d / max
        const on = rel > 0.004
        const alpha = on ? 0.1 + 0.9 * Math.pow(rel, 0.55) : 0
        const isHit = highlight === label
        return (
          <div
            key={label}
            title={`${label} · ${(mass[i]! * 100).toFixed(1)}% of range`}
            className={`relative flex items-center justify-center overflow-hidden bg-ink-soft ${
              isHit ? 'z-10 ring-2 ring-cream' : ''
            }`}
            style={{ aspectRatio: '1 / 1' }}
          >
            <div
              className="absolute inset-0 transition-[opacity] duration-500"
              style={{ backgroundColor: `rgba(224,195,122,${alpha.toFixed(3)})` }}
            />
            <span
              className={`relative font-mono text-[8px] leading-none sm:text-[9px] ${
                isHit ? 'font-bold' : ''
              }`}
              style={{ color: cellLabelColor(alpha) }}
            >
              {label}
            </span>
          </div>
        )
      })}
    </div>
  )
}
