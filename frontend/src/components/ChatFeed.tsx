import { useEffect, useRef } from 'react'
import type { ChatLine } from '../types'
import { TalkText } from './SpeechBubble'

export function ChatFeed({ lines }: { lines: ChatLine[] }) {
  const endRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [lines])

  return (
    <div className="flex h-full min-h-44 flex-col">
      <h3 className="mb-3 font-display text-sm tracking-wide text-brass">Table talk</h3>
      <div className="flex-1 space-y-2.5 overflow-y-auto pr-1 text-sm leading-relaxed">
        {lines.length === 0 && (
          <p className="text-muted">Quiet felt. Talk shows up when bots open their mouths.</p>
        )}
        {lines.map((line) => (
          <div key={line.id} className="animate-fade-up border-l-2 border-felt/80 pl-2.5">
            {line.seat < 0 ? (
              <span className="italic text-brass">
                <TalkText text={line.text} cueClass="text-brass" />
              </span>
            ) : (
              <>
                <span className="font-semibold text-brass-bright">{line.name}</span>
                {line.toName ? <span className="text-muted"> → {line.toName}</span> : null}
                <span className="text-cream/85">
                  {' '}
                  — <TalkText text={line.text} />
                </span>
              </>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>
    </div>
  )
}
