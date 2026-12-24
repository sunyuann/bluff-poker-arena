import { useCallback, useEffect, useState } from 'react'
import { api, isNotFound } from '../api'
import { HandTicker } from '../components/HandTicker'
import { PokerTable } from '../components/PokerTable'
import { WatchRail } from '../components/WatchRail'
import { BotPicker, Button, ErrorText, StreamStatus } from '../components/ui'
import { useTableSocket } from '../hooks/useTableSocket'
import type { BotInfo, TableStatus } from '../types'

const DEFAULT_BOTS = ['vince', 'margaret', 'kai']

type Pace = 'movie' | 'slow' | 'normal' | 'fast'

// Movie: every move gets air and the cast talks to each other between beats.
const PACE: Record<
  Pace,
  { pause_s: number; action_delay_s: number; chatter: number; label: string; hint: string }
> = {
  movie: {
    pause_s: 7.0,
    action_delay_s: 2.8,
    chatter: 1,
    label: 'Movie',
    hint: 'Slowest. The animals talk, needle each other and react',
  },
  slow: {
    pause_s: 5.0,
    action_delay_s: 2.0,
    chatter: 0.55,
    label: 'Slow',
    hint: 'Calm pace, some table talk',
  },
  normal: {
    pause_s: 3.5,
    action_delay_s: 1.35,
    chatter: 0.3,
    label: 'Normal',
    hint: 'Steady pace, occasional talk',
  },
  fast: {
    pause_s: 1.5,
    action_delay_s: 0.55,
    chatter: 0.1,
    label: 'Fast',
    hint: 'Quick hands, rare talk',
  },
}

export function LiveTable() {
  const [bots, setBots] = useState<BotInfo[]>([])
  const [selected, setSelected] = useState<string[]>(DEFAULT_BOTS)
  const [table, setTable] = useState<TableStatus | null>(null)
  const [showReasoning, setShowReasoning] = useState(false)
  const [setupOpen, setSetupOpen] = useState(true)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [pace, setPace] = useState<Pace>('movie')
  const [pendingStart, setPendingStart] = useState(false)

  const clearDeadTable = useCallback(() => {
    setTable(null)
    setPendingStart(false)
    setSetupOpen(true)
    setErr('That table is gone (API restarted). Deal again.')
  }, [])

  const seed = table
    ? { players: table.players, stacks: table.stacks, blinds: table.blinds as [number, number] }
    : undefined
  const { state, connected } = useTableSocket(table?.table_id ?? null, seed, {
    revealAll: true,
    onGone: clearDeadTable,
  })

  useEffect(() => {
    void api
      .bots()
      .then(setBots)
      .catch((e: Error) => setErr(e.message))
  }, [])

  useEffect(() => {
    if (!table || table.running || !connected || !pendingStart) return
    let cancelled = false
    ;(async () => {
      try {
        const started = await api.start(table.table_id, PACE[pace])
        if (!cancelled) {
          setTable(started)
          setPendingStart(false)
          setSetupOpen(false)
        }
      } catch (e) {
        if (!cancelled) {
          if (isNotFound(e)) clearDeadTable()
          else {
            setErr(e instanceof Error ? e.message : String(e))
            setPendingStart(false)
          }
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [table, connected, pendingStart, pace, clearDeadTable])

  const toggleBot = (id: string) => {
    setSelected((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id)
      if (prev.length >= 6) return prev
      return [...prev, id]
    })
  }

  const launch = async () => {
    if (selected.length < 2) {
      setErr('Pick at least two bots')
      return
    }
    setBusy(true)
    setErr(null)
    try {
      if (table?.running) await api.stop(table.table_id)
      const created = await api.createTable({
        bots: selected,
        seed: Date.now() % 10_000,
        starting_stack: 10_000,
      })
      setTable(created)
      setPendingStart(true)
    } catch (e) {
      if (isNotFound(e)) clearDeadTable()
      else {
        setErr(e instanceof Error ? e.message : String(e))
        setPendingStart(false)
      }
    } finally {
      setBusy(false)
    }
  }

  const stop = async () => {
    if (!table) return
    setBusy(true)
    setPendingStart(false)
    try {
      setTable(await api.stop(table.table_id))
      setSetupOpen(true)
    } catch (e) {
      if (isNotFound(e)) clearDeadTable()
      else setErr(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const changePace = async (key: Pace) => {
    setPace(key)
    if (!table?.running) return
    try {
      await api.pace(table.table_id, PACE[key])
    } catch (e) {
      if (isNotFound(e)) clearDeadTable()
      else setErr(e instanceof Error ? e.message : String(e))
    }
  }

  const control = useCallback(
    async (kind: 'pause' | 'resume' | 'step') => {
      if (!table?.running) return
      try {
        const next =
          kind === 'pause'
            ? await api.pause(table.table_id)
            : kind === 'resume'
              ? await api.resume(table.table_id)
              : await api.step(table.table_id)
        setTable(next)
      } catch (e) {
        if (isNotFound(e)) clearDeadTable()
        else setErr(e instanceof Error ? e.message : String(e))
      }
    },
    [table, clearDeadTable],
  )

  useEffect(() => {
    if (!table?.running || setupOpen) return
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA') return
      if (e.key === ' ' || e.key === 'ArrowRight' || e.key === 'n' || e.key === 'N') {
        e.preventDefault()
        void control('step')
      } else if (e.key === 'p' || e.key === 'P') {
        e.preventDefault()
        void control(table.paused ? 'resume' : 'pause')
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [table?.running, table?.paused, setupOpen, control])

  const running = Boolean(table?.running) || pendingStart
  const paused = Boolean(table?.paused)

  return (
    <div className="relative flex min-h-0 flex-1 flex-col gap-2 lg:overflow-hidden">
      <div className="flex shrink-0 flex-wrap items-center gap-2">
        <h1 className="font-display text-lg text-cream sm:text-xl">Live</h1>
        <StreamStatus
          connected={connected}
          detail={
            table
              ? `hand ${state.handNumber || '—'} · ${paused ? 'Paused' : PACE[pace].label}`
              : undefined
          }
        />
        <div className="flex w-full flex-wrap items-center gap-1.5 sm:ml-auto sm:w-auto">
          <div className="flex flex-1 items-center gap-0.5 rounded-lg border border-ink-line/60 p-0.5 sm:flex-none">
            {(Object.keys(PACE) as Pace[]).map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => void changePace(key)}
                title={PACE[key].hint}
                className={`flex-1 rounded-md px-2.5 py-1.5 text-xs font-semibold transition max-lg:min-h-9 ${
                  pace === key && !paused ? 'bg-felt/40 text-cream' : 'text-muted hover:text-cream'
                }`}
              >
                {PACE[key].label}
              </button>
            ))}
          </div>
          {running ? (
            <>
              <div className="flex items-center gap-0.5 rounded-lg border border-ink-line/60 p-0.5">
                <button
                  type="button"
                  disabled={busy || !table?.running}
                  onClick={() => void control(paused ? 'resume' : 'pause')}
                  className={`rounded-md px-2.5 py-1.5 text-xs font-semibold transition max-lg:min-h-9 ${
                    paused ? 'bg-brass/25 text-cream' : 'text-muted hover:text-cream'
                  }`}
                  title="P"
                >
                  {paused ? 'Resume' : 'Pause'}
                </button>
                <button
                  type="button"
                  disabled={busy || !table?.running}
                  onClick={() => void control('step')}
                  className="rounded-md px-2.5 py-1.5 text-xs font-semibold text-muted transition hover:text-cream max-lg:min-h-9"
                  title="Space / → / N"
                >
                  Next
                </button>
              </div>
              <Button
                variant="ghost"
                className="px-2.5 py-1.5 text-xs max-lg:min-h-9 max-sm:flex-1"
                disabled={busy}
                onClick={() => void stop()}
              >
                Stop
              </Button>
              <Button
                variant="ghost"
                className="px-2.5 py-1.5 text-xs max-lg:min-h-9 max-sm:flex-1"
                onClick={() => setSetupOpen((v) => !v)}
              >
                {setupOpen ? 'Hide setup' : 'Setup'}
              </Button>
            </>
          ) : (
            <Button
              className="px-2.5 py-1.5 text-xs max-lg:min-h-9"
              disabled={busy || pendingStart || selected.length < 2}
              title={selected.length < 2 ? 'Pick at least two animals in Setup' : undefined}
              onClick={() => {
                setSetupOpen(true)
                void launch()
              }}
            >
              {pendingStart ? 'Connecting…' : 'Deal them in'}
            </Button>
          )}
        </div>
      </div>

      {err ? <ErrorText>{err}</ErrorText> : null}

      <div className="grid min-h-0 flex-1 gap-2 lg:overflow-hidden lg:grid-cols-[minmax(0,1fr)_21rem] lg:grid-rows-1 xl:grid-cols-[minmax(0,1fr)_23rem]">
        <section className="flex min-h-0 min-w-0 flex-col gap-2 lg:overflow-hidden">
          <HandTicker state={state} compact />
          <div className="h-[min(112vw,29rem)] shrink-0 overflow-hidden lg:h-auto lg:min-h-0 lg:flex-1">
            <PokerTable state={state} revealAll fill humanSeat={table?.human_seat ?? null} />
          </div>
        </section>

        <div className="h-[34rem] lg:h-full lg:min-h-0">
          <WatchRail
            state={state}
            chat={state.chat}
            reasoning={state.reasoning}
            humanSeat={table?.human_seat ?? null}
            showReasoning={showReasoning}
            onToggleReasoning={() => setShowReasoning((v) => !v)}
          />
        </div>
      </div>

      {setupOpen && (
        <div className="absolute inset-0 z-40 flex items-end justify-center bg-ink/55 max-sm:fixed max-sm:z-[70] p-3 backdrop-blur-[2px] sm:items-center">
          <div className="max-h-[min(70vh,36rem)] w-full max-w-md overflow-y-auto rounded-2xl border border-ink-line/50 bg-ink/95 p-4 shadow-2xl">
            <div className="mb-3 flex items-center justify-between gap-2">
              <p className="text-[11px] uppercase tracking-[0.16em] text-muted">
                Pick your animals
              </p>
              {running || table ? (
                <button
                  type="button"
                  className="-mr-2 inline-flex min-h-9 items-center rounded-md px-2 text-xs text-muted hover:text-cream"
                  onClick={() => setSetupOpen(false)}
                >
                  Close
                </button>
              ) : null}
            </div>
            <BotPicker bots={bots} selected={selected} onToggle={toggleBot} />
            <div className="sticky bottom-0 -mx-4 -mb-4 mt-3 border-t border-ink-line/40 bg-ink px-4 py-3">
              <Button
                className="w-full"
                disabled={busy || pendingStart || selected.length < 2}
                onClick={() => void launch()}
              >
                {table?.running ? 'Restart table' : pendingStart ? 'Connecting…' : 'Deal them in'}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
