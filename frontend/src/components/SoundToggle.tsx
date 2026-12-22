import { useSyncExternalStore } from 'react'
import { isMuted, setMuted, subscribeMuted } from '../sound'

/** Header speaker button: remembers the choice between visits. */
export function SoundToggle() {
  const muted = useSyncExternalStore(subscribeMuted, isMuted, () => false)
  return (
    <button
      type="button"
      onClick={() => setMuted(!muted)}
      aria-pressed={!muted}
      aria-label={muted ? 'Turn table sounds on' : 'Turn table sounds off'}
      title={muted ? 'Sounds off' : 'Sounds on'}
      className={`ml-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-md border transition sm:h-8 sm:w-8 ${
        muted
          ? 'border-ink-line/60 text-muted hover:text-cream'
          : 'border-brass/40 text-brass-bright hover:bg-ink-soft/80'
      }`}
    >
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <path d="M4 10v4h3.5L12 18V6l-4.5 4H4z" fill="currentColor" fillOpacity="0.2" />
        {muted ? (
          <path d="M16 9.5l5 5M21 9.5l-5 5" />
        ) : (
          <>
            <path d="M15.5 9.2a4 4 0 0 1 0 5.6" />
            <path d="M18 7a7.5 7.5 0 0 1 0 10" />
          </>
        )}
      </svg>
    </button>
  )
}
