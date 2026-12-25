import type { CSSProperties } from 'react'

/** Table talk with stage directions: "*snorts* Pay up" renders the *snorts* in italics. */
export function TalkText({ text, cueClass = 'text-muted' }: { text: string; cueClass?: string }) {
  const parts = text.split(/(\*[^*]+\*)/g).filter(Boolean)
  return (
    <>
      {parts.map((part, i) =>
        part.startsWith('*') && part.endsWith('*') && part.length > 2 ? (
          <em key={i} className={`font-normal italic ${cueClass}`}>
            {part.slice(1, -1)}
          </em>
        ) : (
          <span key={i}>{part}</span>
        ),
      )}
    </>
  )
}

/**
 * Comic-style speech bubble that points at its speaker. `below` opens it under
 * the seat (top-of-table seats) so it always grows toward the felt.
 */
export function SpeechBubble({
  text,
  accent,
  below,
  align,
  ms,
  compact = false,
  className = '',
}: {
  text: string
  accent: string
  below: boolean
  align: 'start' | 'center' | 'end'
  ms: number
  compact?: boolean
  className?: string
}) {
  const horizontal =
    align === 'start' ? 'left-0' : align === 'end' ? 'right-0' : 'left-1/2 -translate-x-1/2'
  const tail = align === 'start' ? 'left-6' : align === 'end' ? 'right-6' : 'left-1/2 -ml-[5px]'
  return (
    <div
      role="status"
      aria-live="polite"
      className={`pointer-events-none absolute z-50 ${horizontal} ${
        below ? 'top-full mt-2.5' : 'bottom-full mb-2.5'
      } ${className}`}
    >
      <div
        className={`animate-speech relative w-max rounded-2xl border-2 bg-cream font-semibold leading-snug text-ink shadow-[0_10px_28px_rgba(0,0,0,0.5)] ${
          compact
            ? 'max-w-[10rem] px-2.5 py-1 text-[11px] sm:max-w-[12.5rem] sm:px-3 sm:py-1.5 sm:text-xs'
            : 'max-w-[14rem] px-3.5 py-2 text-[13px]'
        } ${below ? 'origin-top' : 'origin-bottom'}`}
        style={{ borderColor: accent, '--speech-life': `${ms}ms` } as CSSProperties}
      >
        <TalkText text={text} cueClass="text-ink/70" />
        <span
          aria-hidden
          className={`absolute h-2.5 w-2.5 rotate-45 bg-cream ${tail} ${
            below ? '-top-[7px] border-l-2 border-t-2' : '-bottom-[7px] border-b-2 border-r-2'
          }`}
          style={{ borderColor: accent }}
        />
      </div>
    </div>
  )
}
