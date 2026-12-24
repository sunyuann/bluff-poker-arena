import { useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { CharacterProfile } from '../characters'

const GAP = 10
const MARGIN = 8
const WIDTH = 240

type Place = { left: number; top: number; maxHeight: number; arrowLeft: number; below: boolean }

/**
 * Hover dossier for a seat. Rendered into document.body with fixed positioning
 * so no table frame can clip it; it opens on whichever side of the seat has
 * room and stays inside the viewport.
 */
export function SeatPeek({
  anchor,
  profile,
  display,
  mood,
  onDossier,
  onEnter,
  onLeave,
}: {
  anchor: DOMRect
  profile: CharacterProfile
  display: string
  mood: string
  onDossier: (() => void) | null
  onEnter: () => void
  onLeave: () => void
}) {
  const card = useRef<HTMLDivElement>(null)
  const [place, setPlace] = useState<Place | null>(null)

  useLayoutEffect(() => {
    const el = card.current
    if (!el) return
    const vw = window.innerWidth
    const vh = window.innerHeight
    const h = el.offsetHeight
    const above = anchor.top - GAP - MARGIN
    const below = vh - anchor.bottom - GAP - MARGIN
    const goBelow = below >= h || below >= above
    const room = goBelow ? below : above
    const height = Math.min(h, room)
    const width = Math.min(WIDTH, vw - MARGIN * 2)
    const centre = anchor.left + anchor.width / 2
    const left = Math.min(Math.max(centre - width / 2, MARGIN), vw - width - MARGIN)
    setPlace({
      left,
      top: goBelow ? anchor.bottom + GAP : anchor.top - GAP - height,
      maxHeight: room,
      arrowLeft: Math.min(Math.max(centre - left, 16), width - 16),
      below: goBelow,
    })
  }, [anchor])

  return createPortal(
    <div
      ref={card}
      role="tooltip"
      onMouseEnter={onEnter}
      onMouseLeave={onLeave}
      className={`fixed z-[90] rounded-xl border border-brass/35 bg-ink/97 shadow-[0_18px_44px_rgba(0,0,0,0.6)] backdrop-blur-md transition-[opacity,transform] duration-150 ease-out ${
        place ? 'translate-y-0 opacity-100' : 'translate-y-1 opacity-0'
      }`}
      style={{
        width: Math.min(WIDTH, window.innerWidth - MARGIN * 2),
        left: place?.left ?? -9999,
        top: place?.top ?? 0,
      }}
    >
      {place ? (
        <span
          aria-hidden
          className={`absolute h-2.5 w-2.5 rotate-45 border-brass/35 bg-ink ${
            place.below ? '-top-[6px] border-l border-t' : '-bottom-[6px] border-b border-r'
          }`}
          style={{ left: place.arrowLeft - 5 }}
        />
      ) : null}
      <div
        className="overflow-y-auto rounded-xl p-3 [scrollbar-width:thin]"
        style={{ maxHeight: place ? place.maxHeight - 2 : undefined }}
      >
        <div className="flex items-baseline gap-2">
          <div className="font-display text-sm text-cream">{display}</div>
          <span className="text-[10px] uppercase tracking-[0.12em] text-brass-bright">
            {profile.trait}
          </span>
        </div>
        <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">
          {profile.role}
        </div>
        <p className="mt-1 text-xs leading-relaxed text-brass-bright">{profile.tagline}</p>
        <p className="mt-1.5 text-xs leading-relaxed text-muted">{profile.bio}</p>
        {profile.quotes[0] ? (
          <p className="mt-2 text-xs italic text-cream/85">“{profile.quotes[0]}”</p>
        ) : null}
        <p className="mt-2 border-t border-ink-line/60 pt-2 text-[10px] leading-snug text-muted">
          {profile.tells}
        </p>
        <p className="mt-1 text-[10px] capitalize text-cream/80">Mood now: {mood}</p>
        {onDossier ? (
          <button
            type="button"
            onClick={onDossier}
            className="-mb-1 mt-1 inline-flex min-h-9 items-center text-[11px] font-semibold uppercase tracking-[0.12em] text-brass-bright transition hover:text-cream"
          >
            Full dossier →
          </button>
        ) : null}
      </div>
    </div>,
    document.body,
  )
}
