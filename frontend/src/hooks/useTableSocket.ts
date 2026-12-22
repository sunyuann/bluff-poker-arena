import { useEffect, useRef, useState } from 'react'
import { api, isNotFound, wsUrl } from '../api'
import { applyEvent, applyLiveOverlay, replayToState } from '../tableReducer'
import { emptyTableState, type Envelope, type TableViewState } from '../types'

export type TableSocketOptions = {
  revealAll?: boolean
  humanSeat?: number | null
  /** Called when the table no longer exists on the server (API reload, etc.). */
  onGone?: () => void
}

function envelopeSeq(envelope: Envelope): number {
  const raw = envelope.meta?.seq
  return typeof raw === 'number' && Number.isFinite(raw) ? raw : 0
}

export function useTableSocket(
  tableId: string | null,
  seed?: { players: string[]; stacks: number[]; blinds?: [number, number] },
  opts: TableSocketOptions = {},
) {
  const seededState = (s: TableViewState | null): TableViewState => ({
    ...emptyTableState(seed?.players ?? [], seed?.stacks ?? []),
    blinds: seed?.blinds ?? s?.blinds ?? emptyTableState([], []).blinds,
  })
  const [state, setState] = useState<TableViewState>(() => seededState(null))
  const [connected, setConnected] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const optsRef = useRef(opts)
  useEffect(() => {
    optsRef.current = opts
  })

  const seedKey = seed
    ? `${seed.players.join(',')}|${seed.stacks.join(',')}|${seed.blinds?.join(',') ?? ''}`
    : ''

  // Switching to a different table (or seed) starts from that seed's empty table,
  // until the snapshot arrives. Done while rendering rather than in an effect so
  // the old table's state is never painted under the new table's name.
  const resetKey = tableId && seed ? `${tableId}|${seedKey}` : null
  const [appliedKey, setAppliedKey] = useState(resetKey)
  if (resetKey !== appliedKey) {
    setAppliedKey(resetKey)
    if (resetKey) setState(seededState)
  }

  useEffect(() => {
    if (!tableId) return

    let cancelled = false
    let ws: WebSocket | null = null
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined
    let attempt = 0
    let ready = false
    let lastSeq = 0
    const pending: Envelope[] = []

    const applyEnvelope = (envelope: Envelope) => {
      const seq = envelopeSeq(envelope)
      if (seq > 0 && seq <= lastSeq) return
      if (seq > lastSeq) lastSeq = seq
      setState((prev) => applyEvent(prev, envelope.event))
    }

    const drainPending = () => {
      const queued = pending.splice(0).sort((a, b) => envelopeSeq(a) - envelopeSeq(b))
      for (const envelope of queued) {
        applyEnvelope(envelope)
      }
    }

    const loadSnapshot = async () => {
      try {
        const snap = await api.snapshot(tableId)
        if (cancelled) return false
        lastSeq = typeof snap.last_seq === 'number' ? snap.last_seq : 0
        let next =
          snap.events.length > 0
            ? replayToState(snap.events)
            : emptyTableState(snap.players, snap.stacks)
        if (!snap.events.length) {
          next = {
            ...next,
            blinds: [snap.blinds[0] ?? 50, snap.blinds[1] ?? 100],
          }
        }
        if (snap.live) {
          next = applyLiveOverlay(next, snap.live, {
            revealAll: optsRef.current.revealAll,
            humanSeat: optsRef.current.humanSeat,
          })
        } else if (!optsRef.current.revealAll && optsRef.current.humanSeat != null) {
          const hs = optsRef.current.humanSeat
          next = {
            ...next,
            holeCards: next.holeCards.map((cards, seat) => (seat === hs ? cards : null)),
          }
        }
        setState(next)
        ready = true
        drainPending()
        return true
      } catch (err) {
        if (cancelled) return false
        if (isNotFound(err)) {
          optsRef.current.onGone?.()
          return false
        }
        setError(err instanceof Error ? err.message : 'Snapshot failed')
        // Still accept live events even if snapshot failed.
        ready = true
        drainPending()
        return true
      }
    }

    const connect = () => {
      if (cancelled) return
      ready = false
      lastSeq = 0
      pending.length = 0
      ws = new WebSocket(wsUrl(tableId))
      ws.onopen = () => {
        if (cancelled) return
        setConnected(true)
        setError(null)
        attempt = 0
        void loadSnapshot()
      }
      ws.onclose = () => {
        if (cancelled) return
        setConnected(false)
        const delay = Math.min(8_000, 400 * 2 ** attempt)
        attempt += 1
        reconnectTimer = setTimeout(connect, delay)
      }
      ws.onerror = () => {
        if (!cancelled) setError('WebSocket error')
      }
      ws.onmessage = (msg) => {
        try {
          const envelope = JSON.parse(msg.data as string) as Envelope
          if (!ready) pending.push(envelope)
          else applyEnvelope(envelope)
        } catch {
          setError('Bad event payload')
        }
      }
    }

    connect()

    return () => {
      cancelled = true
      if (reconnectTimer) clearTimeout(reconnectTimer)
      if (ws) {
        ws.onclose = null
        ws.close()
      }
      setConnected(false)
    }
    // seedKey stands in for the seed object (avoids re-running on identity churn).
  }, [tableId, seedKey])

  return { state, connected, error, setState }
}
