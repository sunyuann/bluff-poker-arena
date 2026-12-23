import { useEffect } from 'react'
import { createPortal } from 'react-dom'
import type { CharacterProfile } from '../characters'
import { CharacterFace } from './CharacterFace'

export function DossierModal({
  profile,
  onClose,
}: {
  profile: CharacterProfile
  onClose: () => void
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return createPortal(
    <div
      className="fixed inset-0 z-[80] flex items-end justify-center bg-ink/70 p-3 backdrop-blur-[3px] sm:items-center"
      onClick={onClose}
      role="presentation"
    >
      <article
        className="animate-fade-up w-full max-w-md rounded-2xl border border-brass/35 bg-ink/95 p-4 shadow-[0_24px_60px_rgba(0,0,0,0.55)]"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-labelledby="dossier-title"
      >
        <div className="flex items-start gap-3">
          <CharacterFace
            mood="calm"
            accent={profile.accent}
            animal={profile.animal}
            initial={profile.display}
            size={72}
          />
          <div className="min-w-0 flex-1">
            <div className="flex items-baseline gap-2">
              <h2 id="dossier-title" className="font-display text-xl text-cream">
                {profile.display}
              </h2>
              <span className="text-[11px] uppercase tracking-[0.14em] text-brass">
                {profile.trait}
              </span>
            </div>
            <div className="text-[11px] text-muted">{profile.role}</div>
            <p className="mt-1 text-sm text-brass-bright">{profile.tagline}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="-mr-2 -mt-1 inline-flex min-h-9 items-center rounded-md px-2.5 text-xs text-muted transition hover:text-cream"
          >
            Close
          </button>
        </div>
        <p className="mt-3 text-sm leading-relaxed text-muted">{profile.bio}</p>
        <p className="mt-2 text-[11px] uppercase tracking-[0.1em] text-cream/70">{profile.tells}</p>
        {profile.quotes.length > 0 && (
          <ul className="mt-3 space-y-1.5 border-t border-ink-line/50 pt-3">
            {profile.quotes.map((q) => (
              <li key={q} className="text-sm italic text-cream/85">
                “{q}”
              </li>
            ))}
          </ul>
        )}
        <p className="mt-3 text-[11px] text-muted">Table stays live — this is just the file.</p>
      </article>
    </div>,
    document.body,
  )
}
