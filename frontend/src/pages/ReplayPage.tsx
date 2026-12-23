import { useEffect, useState } from 'react'
import { profileForName, seatDisplayName } from '../characters'
import { api } from '../api'
import { CharacterFace } from '../components/CharacterFace'
import { ReplayScrubber } from '../components/ReplayScrubber'
import { ErrorText, Button } from '../components/ui'
import type { HandReplay, HandSummary } from '../types'

export function ReplayPage() {
  const [hands, setHands] = useState<HandSummary[]>([])
  const [replay, setReplay] = useState<HandReplay | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const load = () => {
    void api
      .hands({ limit: 40 })
      .then((rows) => {
        setHands(rows)
        setErr(null)
      })
      .catch((e: Error) => setErr(e.message))
  }

  useEffect(load, [])

  const open = async (id: number) => {
    setErr(null)
    try {
      setReplay(await api.hand(id))
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    }
  }

  if (replay) {
    return (
      <div className="relative flex min-h-0 flex-1 flex-col lg:overflow-hidden">
        {err ? <ErrorText>{err}</ErrorText> : null}
        <ReplayScrubber replay={replay} onBack={() => setReplay(null)} />
      </div>
    )
  }

  return (
    <div className="mx-auto flex min-h-0 w-full max-w-5xl flex-1 flex-col gap-3 overflow-hidden">
      <div className="flex shrink-0 flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl tracking-tight text-cream">Replay cinema</h1>
          <p className="text-sm text-muted">
            Every hand is an append-only event log. Pick one and scrub it beat by beat on the same
            felt, with the Decision Lab and ranges rebuilt as it plays.
          </p>
        </div>
        <Button variant="ghost" className="text-xs max-lg:min-h-9" onClick={load}>
          Refresh
        </Button>
      </div>
      <ErrorText>{err}</ErrorText>
      <div className="min-h-0 flex-1 overflow-y-auto rounded-2xl border border-ink-line/45 bg-ink/40">
        {hands.length === 0 ? (
          err ? null : (
            <p className="p-4 text-sm text-muted">No hands yet. Run a live table first.</p>
          )
        ) : (
          <ul className="divide-y divide-ink-line/65">
            {hands.map((h) => (
              <HandRow key={h.id} hand={h} onOpen={() => void open(h.id)} />
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

function timeAgo(iso: string): string {
  const then = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : `${iso}Z`).getTime()
  const s = Math.max(0, (Date.now() - then) / 1000)
  if (!Number.isFinite(s)) return ''
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86400)} d ago`
}

function HandRow({ hand, onOpen }: { hand: HandSummary; onOpen: () => void }) {
  const profiles = hand.players.map((n) => profileForName(n))
  let winner = 0
  hand.net.forEach((v, i) => {
    if (v > (hand.net[winner] ?? 0)) winner = i
  })
  const won = hand.net[winner] ?? 0
  const bb = hand.big_blind || 1
  const indexed = profiles.map((p, i) => ({ p, i }))
  const shown =
    indexed.length <= 3
      ? indexed
      : [indexed[winner]!, ...indexed.filter(({ i }) => i !== winner)].slice(0, 2)
  const extra = profiles.length - shown.length
  const labels = hand.players.map((_, i) => seatDisplayName(hand.players, i))
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        className="group grid w-full grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-3 px-4 py-3 text-left transition hover:bg-ink-soft/50 sm:gap-4"
      >
        <div className="flex w-[4.25rem] items-center -space-x-2">
          {shown.map(({ p, i }) => {
            const top = i === winner && won > 0
            return (
              <div
                key={i}
                className={`rounded-full bg-ink-soft ring-2 ring-ink ${top ? 'z-10' : 'opacity-55'}`}
              >
                <CharacterFace
                  mood="calm"
                  accent={p.accent}
                  animal={p.animal}
                  initial={labels[i] ?? p.display}
                  size={26}
                  badge={false}
                />
              </div>
            )
          })}
          {extra > 0 ? (
            <div className="flex h-[30px] w-[30px] items-center justify-center rounded-full bg-ink-soft text-[10px] font-semibold text-muted ring-2 ring-ink">
              +{extra}
            </div>
          ) : null}
        </div>
        <div className="min-w-0">
          <div className="flex min-w-0 items-baseline gap-2">
            <span className="shrink-0 whitespace-nowrap font-semibold text-cream">
              Hand #{hand.hand_number}
            </span>
            <span className="min-w-0 truncate text-xs text-muted">
              {labels.join(' vs ')}
            </span>
          </div>
          <div className="truncate text-xs text-muted">
            {won > 0 ? (
              <>
                <span className="text-brass-bright">{labels[winner]}</span> won{' '}
                <span className="font-mono text-cream">{won.toLocaleString()}</span>
                <span className="text-muted"> ({(won / bb).toFixed(won % bb ? 1 : 0)} bb)</span>
              </>
            ) : (
              'split pot'
            )}
          </div>
        </div>
        <div className="flex items-center gap-3 text-right" title={hand.table_id}>
          <div>
            <div className="text-[11px] text-muted">{timeAgo(hand.created_at)}</div>
            <div className="font-mono text-[10px] text-muted">
              {hand.players.length}-handed
            </div>
          </div>
          <span className="hidden rounded-md border border-brass/35 px-2 py-1 text-[11px] font-semibold text-brass-bright transition group-hover:border-brass group-hover:bg-brass/10 sm:inline-block">
            Replay →
          </span>
        </div>
      </button>
    </li>
  )
}
