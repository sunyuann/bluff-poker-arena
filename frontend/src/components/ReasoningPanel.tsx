import { useEffect, useRef } from 'react'
import type { ReasoningLine } from '../types'

export function ReasoningPanel({
  lines,
  open,
  onToggle,
}: {
  lines: ReasoningLine[]
  open: boolean
  onToggle: () => void
}) {
  const endRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (open) endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [lines, open])

  return (
    <div className="flex h-full min-h-44 flex-col">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 className="font-display text-sm tracking-wide text-brass">Bot reasoning</h3>
        <button
          type="button"
          onClick={onToggle}
          className="rounded-md border border-ink-line/80 px-2.5 py-1 text-xs text-muted transition hover:border-brass/50 hover:text-cream"
        >
          {open ? 'Hide' : 'Show'}
        </button>
      </div>
      {!open ? (
        <p className="text-sm text-muted">Hidden — private thoughts stay off the rail.</p>
      ) : (
        <div className="flex-1 space-y-2 overflow-y-auto pr-1 text-sm leading-relaxed">
          {lines.length === 0 && <p className="text-muted">No thoughts yet this hand.</p>}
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
          <div ref={endRef} />
        </div>
      )}
    </div>
  )
}
