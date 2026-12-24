import { speechMs } from '../speech'
import type { TableViewState } from '../types'
import { useTransient } from './useTransient'

/** Narrator caption lifetime: a little longer than a spoken line of the same length. */
export function narrationMs(text: string): number {
  return speechMs(text) + 600
}

/**
 * The narrator line to show right now, or null once it has had its moment.
 * Keyed by content because replays rebuild every event on each step.
 */
export function useNarration(
  state: TableViewState,
): { value: NonNullable<TableViewState['narration']>; id: number } | null {
  const n = state.narration
  return useTransient(n ? `${state.handNumber}|${n.text}` : null, n, n ? narrationMs(n.text) : 0)
}
