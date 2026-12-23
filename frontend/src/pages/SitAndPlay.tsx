import { useCallback, useEffect, useState } from 'react'
import { api, isNotFound } from '../api'
import { ActionBar } from '../components/ActionBar'
import { HandTicker } from '../components/HandTicker'
import { PokerTable } from '../components/PokerTable'
import { WatchRail } from '../components/WatchRail'
import {
  BotPicker,
  Button,
  ErrorText,
  StreamStatus,
  fieldClass,
} from '../components/ui'
import { useTableSocket } from '../hooks/useTableSocket'
import type { BotInfo, TableStatus } from '../types'

export function SitAndPlay() {
  const [bots, setBots] = useState<BotInfo[]>([])
  const [selected, setSelected] = useState<string[]>(['vince', 'margaret', 'kai'])
  const [name, setName] = useState('You')
  const [table, setTable] = useState<TableStatus | null>(null)
  const [showReasoning, setShowReasoning] = useState(true)
  const [busy, setBusy] = useState(false)
  const [actBusy, setActBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [ready, setReady] = useState(false)
  const [setupOpen, setSetupOpen] = useState(true)

  const clearDeadTable = useCallback(() => {
    setTable(null)
    setReady(false)
    setSetupOpen(true)
    setErr('That table is gone (API restarted). Take a seat again.')
  }, [])

  const seed = table
    ? { players: table.players, stacks: table.stacks, blinds: table.blinds as [number, number] }
    : undefined
  const { state, connected } = useTableSocket(table?.table_id ?? null, seed, {
    revealAll: false,
    humanSeat: table?.human_seat ?? 0,
    onGone: clearDeadTable,
  })

  useEffect(() => {
    void api.bots().then(setBots).catch((e: Error) => setErr(e.message))
  }, [])

  useEffect(() => {
    if (!table || table.running || !connected || ready) return
    let cancelled = false
    ;(async () => {
      try {
        const started = await api.start(table.table_id, {
          pause_s: 1.2,
          action_delay_s: 0.85,
        })
        if (!cancelled) {
          setTable(started)
          setReady(true)
          setSetupOpen(false)
        }
      } catch (e) {
        if (!cancelled) {
          if (isNotFound(e)) clearDeadTable()
          else setErr(e instanceof Error ? e.message : String(e))
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [table, connected, ready, clearDeadTable])

  const toggleBot = (id: string) => {
    setSelected((prev) => {
      if (prev.includes(id)) return prev.length > 1 ? prev.filter((x) => x !== id) : prev
      if (prev.length >= 5) return prev
      return [...prev, id]
    })
  }

  const sit = async () => {
    setBusy(true)
    setErr(null)
    setReady(false)
    try {
      if (table?.running) await api.stop(table.table_id)
      setTable(
        await api.sit({
          bots: selected,
          human_name: name.trim() || 'You',
          seed: Date.now() % 10_000,
          starting_stack: 10_000,
        }),
      )
    } catch (e) {
      if (isNotFound(e)) clearDeadTable()
      else setErr(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const leave = async () => {
    if (!table) return
    setBusy(true)
    try {
      await api.stop(table.table_id)
      setTable(null)
      setReady(false)
      setSetupOpen(true)
    } catch (e) {
      if (isNotFound(e)) clearDeadTable()
      else setErr(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const onAct = useCallback(
    async (action: string, amount: number, talk?: string) => {
      if (!table) return
      setActBusy(true)
      try {
        await api.action(table.table_id, action, amount, talk)
      } catch (e) {
        if (isNotFound(e)) clearDeadTable()
        else setErr(e instanceof Error ? e.message : String(e))
      } finally {
        setActBusy(false)
      }
    },
    [table, clearDeadTable],
  )

  return (
    <div className="relative flex min-h-0 flex-1 flex-col gap-2 lg:overflow-hidden">
      <div className="flex shrink-0 flex-wrap items-center gap-2">
        <h1 className="font-display text-lg text-cream sm:text-xl">Sit & play</h1>
        <StreamStatus
          connected={connected}
          detail={
            table
              ? table.running
                ? `hand ${state.handNumber || '—'}${state.awaiting ? ' · your turn' : ''}`
                : 'connecting'
              : undefined
          }
        />
        <div className="ml-auto flex flex-wrap items-center gap-1.5">
          {table ? (
            <>
              <Button
                variant="ghost"
                className="px-2.5 py-1.5 text-xs max-lg:min-h-9"
                disabled={busy}
                onClick={() => void leave()}
              >
                Leave
              </Button>
              <Button
                variant="ghost"
                className="px-2.5 py-1.5 text-xs max-lg:min-h-9"
                onClick={() => setSetupOpen((v) => !v)}
              >
                {setupOpen ? 'Hide setup' : 'Setup'}
              </Button>
            </>
          ) : (
            <Button
              className="px-2.5 py-1.5 text-xs max-lg:min-h-9"
              onClick={() => setSetupOpen(true)}
            >
              Take a seat
            </Button>
          )}
        </div>
      </div>

      {err ? <ErrorText>{err}</ErrorText> : null}

      <div className="grid min-h-0 flex-1 gap-2 lg:overflow-hidden lg:grid-cols-[minmax(0,1fr)_21rem] lg:grid-rows-1 xl:grid-cols-[minmax(0,1fr)_23rem]">
        <section className="flex min-h-0 min-w-0 flex-col gap-2 lg:overflow-hidden">
          <HandTicker state={state} compact />
          <div className="h-[20.5rem] shrink-0 overflow-hidden sm:h-[27rem] lg:h-auto lg:min-h-0 lg:flex-1">
            <PokerTable
              state={state}
              revealAll={false}
              fill
              humanSeat={table?.human_seat ?? null}
            />
          </div>
          {table?.human_seat != null && (
            <div
              className={`shrink-0 ${
                state.awaiting ? 'sticky bottom-2 z-40 lg:static' : ''
              }`}
            >
              <ActionBar
                awaiting={state.awaiting}
                onAct={onAct}
                busy={actBusy}
                myBet={state.streetBets[table.human_seat] ?? 0}
                cards={state.holeCards[table.human_seat] ?? []}
              />
            </div>
          )}
        </section>

        <div className="h-[34rem] lg:h-full lg:min-h-0">
          <WatchRail
            state={state}
            chat={state.chat}
            reasoning={state.reasoning}
            humanSeat={table?.human_seat ?? null}
            showReasoning={showReasoning}
            onToggleReasoning={() => setShowReasoning((v) => !v)}
            revealAll={false}
          />
        </div>
      </div>

      {setupOpen && (
        <div className="absolute inset-0 z-40 flex items-end justify-center bg-ink/55 max-sm:fixed max-sm:z-[70] p-3 backdrop-blur-[2px] sm:items-center">
          <div className="max-h-[min(70vh,36rem)] w-full max-w-md overflow-y-auto rounded-2xl border border-ink-line/50 bg-ink/95 p-4 shadow-2xl">
            <div className="mb-3 flex items-center justify-between gap-2">
              <p className="text-[11px] uppercase tracking-[0.16em] text-muted">Sit down</p>
              {table ? (
                <button
                  type="button"
                  className="-mr-2 inline-flex min-h-9 items-center rounded-md px-2 text-xs text-muted hover:text-cream"
                  onClick={() => setSetupOpen(false)}
                >
                  Close
                </button>
              ) : null}
            </div>
            <label className="mb-3 block space-y-1.5 text-sm">
              <span className="text-[11px] uppercase tracking-[0.16em] text-muted">Your name</span>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                className={fieldClass}
              />
            </label>
            <p className="mb-2 text-[11px] uppercase tracking-[0.16em] text-muted">Opponents</p>
            <BotPicker bots={bots} selected={selected} onToggle={toggleBot} />
            <div className="sticky bottom-0 -mx-4 -mb-4 mt-3 border-t border-ink-line/40 bg-ink px-4 py-3">
              <Button
                className="w-full"
                disabled={busy || selected.length < 1}
                onClick={() => void sit()}
              >
                {table?.running ? 'Reseat' : 'Take a seat'}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
