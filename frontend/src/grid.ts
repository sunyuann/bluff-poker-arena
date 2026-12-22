/** 13×13 starting-hand grid helpers (rows/cols run A → 2). */

export const GRID_RANKS = 'AKQJT98765432'
export const GRID = 13

export function gridLabel(row: number, col: number): string {
  if (row === col) return GRID_RANKS[row]! + GRID_RANKS[row]!
  if (row < col) return `${GRID_RANKS[row]}${GRID_RANKS[col]}s`
  return `${GRID_RANKS[col]}${GRID_RANKS[row]}o`
}

/** Number of two-card combos in a grid cell (pairs 6, suited 4, offsuit 12). */
export function classCombos(row: number, col: number): number {
  if (row === col) return 6
  return row < col ? 4 : 12
}

export const GRID_LABELS: string[] = Array.from({ length: GRID * GRID }, (_, i) =>
  gridLabel(Math.floor(i / GRID), i % GRID),
)

/** Grid label for two hole cards like ["As", "Kd"] → "AKo". */
export function classOfCards(cards: string[] | null | undefined): string | null {
  if (!cards || cards.length !== 2) return null
  const [a, b] = cards as [string, string]
  const ra = GRID_RANKS.indexOf(a[0]!.toUpperCase())
  const rb = GRID_RANKS.indexOf(b[0]!.toUpperCase())
  if (ra < 0 || rb < 0) return null
  const hi = Math.min(ra, rb)
  const lo = Math.max(ra, rb)
  if (hi === lo) return GRID_RANKS[hi]! + GRID_RANKS[hi]!
  const suited = a[1]!.toLowerCase() === b[1]!.toLowerCase()
  return `${GRID_RANKS[hi]}${GRID_RANKS[lo]}${suited ? 's' : 'o'}`
}
