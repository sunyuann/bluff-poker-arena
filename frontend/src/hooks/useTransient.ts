import { useEffect, useState } from 'react'

const UNSET = Symbol('unset')

type Slot<T> = { key: unknown; value: T | null; live: boolean; id: number }

/**
 * A value that shows up for `ms` each time `key` changes, then disappears.
 *
 * Use it for toasts and callouts that react to something happening (a new
 * action, a new street). `value` is what to show for the *current* key; `null`
 * means "nothing to show for this key". The returned `id` changes on every new
 * showing, so it works as a React `key` to restart an entrance animation.
 *
 * The first render counts as a change, so something already true on mount still
 * appears once.
 */
export function useTransient<T>(
  key: unknown,
  value: T | null,
  ms: number,
): { value: T; id: number } | null {
  const [slot, setSlot] = useState<Slot<T>>({ key: UNSET, value: null, live: false, id: 0 })

  // Adjust state while rendering (React's recommended way to react to a changed
  // input) instead of in an effect, so there is no extra render with stale data.
  if (!Object.is(slot.key, key)) {
    setSlot({ key, value, live: value != null, id: slot.id + 1 })
  }

  useEffect(() => {
    if (!slot.live) return
    const timer = window.setTimeout(() => setSlot((s) => ({ ...s, live: false })), ms)
    return () => window.clearTimeout(timer)
  }, [slot.live, slot.id, ms])

  return slot.live && slot.value != null ? { value: slot.value, id: slot.id } : null
}
