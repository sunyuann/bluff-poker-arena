import { useEffect, useRef, useState } from 'react'
import type { ChatLine, HandLogLine, ReasoningLine, TableViewState } from '../types'
import { profileForName } from '../characters'
import { CharacterFace, MOOD_LABEL } from './CharacterFace'
import { DecisionLab } from './DecisionLab'
import { EquityRace } from './EquityRace'
import { RangePanel } from './RangePanel'

type Tab = 'lab' | 'range' | 'action' | 'talk' | 'think'

export function WatchRail({
  state,
  chat,
  reasoning,
  humanSeat = null,
  showReasoning,
  onToggleReasoning,
  revealAll = true,
}: {
  state: TableViewState
  chat: ChatLine[]
  reasoning: ReasoningLine[]
  humanSeat?: number | null
  showReasoning: boolean
  onToggleReasoning: () => void
  revealAll?: boolean
}) {
  // A seated human never sees bot thinking (it is private per seat), so the
  // Lab and Think tabs would stay empty — show the public views instead.
  const seated = humanSeat != null
  const [tab, setTab] = useState<Tab>(seated ? 'range' : 'lab')
  const scroller = useRef<HTMLDivElement>(null)

  // Follow the Decision Lab until the viewer picks a tab themselves; after that,
  // never yank them away from the tab they chose.
  const userPicked = useRef(false)
  useEffect(() => {
    if (state.insight && !userPicked.current && !seated) setTab('lab')
  }, [state.insight, seated])
  useEffect(() => {
    if (seated && (tab === 'lab' || tab === 'think')) setTab('range')
  }, [seated, tab])

  useEffect(() => {
    if (tab === 'lab') return
    const el = scroller.current
    if (!el) return
    el.scrollTop = el.scrollHeight
  }, [tab, state.handLog, chat, reasoning, showReasoning])

  const tabs: { id: Tab; label: string }[] = (
    [
      { id: 'lab', label: 'Lab' },
      { id: 'range', label: 'Range' },
      { id: 'action', label: 'Action' },
      { id: 'talk', label: 'Talk' },
      { id: 'think', label: 'Think' },
    ] as const
  ).filter((t) => !seated || (t.id !== 'lab' && t.id !== 'think'))

  return (
    <aside className="flex h-full min-h-0 flex-col overflow-hidden rounded-2xl border border-ink-line/45 bg-ink/45 shadow-[0_16px_40px_rgba(0,0,0,0.28)] backdrop-blur-sm [scrollbar-width:thin]">
      <div className="flex shrink-0 border-b border-ink-line/40 p-1">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => {
              userPicked.current = true
              setTab(t.id)
            }}
            className={`flex-1 rounded-lg px-2 py-1.5 text-xs font-semibold transition ${
              tab === t.id ? 'bg-felt/40 text-cream' : 'text-muted hover:text-cream'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {state.players.length > 0 && tab !== 'range' && (
        <div className="flex shrink-0 flex-wrap gap-1 border-b border-ink-line/35 px-2 py-1.5">
          {state.players.map((name, seat) => {
            const profile = profileForName(name)
            const mood = state.moods[seat] ?? 'calm'
            const toAct = state.toAct === seat
            return (
              <div
                key={seat}
                title={`${profile.display} · ${MOOD_LABEL[mood]}`}
                className={`flex min-w-0 items-center gap-1 rounded-full border px-1 py-0.5 ${
                  toAct
                    ? 'border-brass bg-ink/90'
                    : state.toAct != null
                      ? 'border-ink-line/40 bg-ink/40 opacity-55'
                      : 'border-ink-line/50 bg-ink/50'
                }`}
              >
                <CharacterFace
                  mood={toAct && mood !== 'mad' ? 'thinking' : mood}
                  accent={profile.accent}
                  animal={profile.animal}
                  initial={profile.display}
                  size={18}
                />
                <span className="max-w-[3.4rem] truncate text-[9px] text-cream">
                  {profile.display}
                </span>
              </div>
            )
          })}
        </div>
      )}

      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-3 py-3">
        {tab === 'lab' && (
          <div className="min-w-0 space-y-3">
            <DecisionLab state={state} insight={state.insight} />
            <div className="border-t border-ink-line/40 pt-3">
              <EquityRace state={state} revealAll={revealAll} humanSeat={humanSeat} />
            </div>
          </div>
        )}
        {tab === 'range' && (
          <RangePanel state={state} humanSeat={humanSeat} revealAll={revealAll} />
        )}
        {tab === 'action' && <ActionLog lines={state.handLog} />}
        {tab === 'talk' && <TalkLog lines={chat} />}
        {tab === 'think' && (
          <ThinkLog
            lines={reasoning}
            open={showReasoning}
            onToggle={onToggleReasoning}
          />
        )}
      </div>
    </aside>
  )
}

function ActionLog({ lines }: { lines: HandLogLine[] }) {
  if (!lines.length) {
    return <p className="text-sm text-muted">Actions land here as the hand plays.</p>
  }
  return (
    <ol className="space-y-1.5 text-sm">
      {lines.map((line) => (
        <li key={line.id} className="animate-fade-up border-l-2 border-brass/40 pl-2.5 text-cream/90">
          {line.text}
        </li>
      ))}
    </ol>
  )
}

function TalkLog({ lines }: { lines: ChatLine[] }) {
  if (!lines.length) {
    return <p className="text-sm text-muted">Quiet felt — talk shows when bots open up.</p>
  }
  return (
    <div className="space-y-2.5 text-sm leading-relaxed">
      {lines.map((line) => (
        <div key={line.id} className="animate-fade-up border-l-2 border-felt/80 pl-2.5">
          <span className="font-semibold text-brass-bright">{line.name}</span>
          <span className="text-cream/85"> — {line.text}</span>
        </div>
      ))}
    </div>
  )
}

function ThinkLog({
  lines,
  open,
  onToggle,
}: {
  lines: ReasoningLine[]
  open: boolean
  onToggle: () => void
}) {
  return (
    <div className="space-y-2">
      <button
        type="button"
        onClick={onToggle}
        className="rounded-md border border-ink-line/80 px-2.5 py-1 text-xs text-muted transition hover:border-brass/50 hover:text-cream"
      >
        {open ? 'Hide reasoning' : 'Show reasoning'}
      </button>
      {!open ? (
        <p className="text-sm text-muted">Hidden — private thoughts stay off the rail.</p>
      ) : lines.length === 0 ? (
        <p className="text-sm text-muted">No thoughts yet this hand.</p>
      ) : (
        <div className="space-y-2 text-sm">
          {lines.map((line) => (
            <div
              key={line.id}
              className="animate-fade-up rounded-lg border border-ink-line/40 bg-ink-soft/70 px-2.5 py-2"
            >
              <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-brass">
                {line.name}
              </div>
              <div className="mt-0.5 text-cream/90">{line.text}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
