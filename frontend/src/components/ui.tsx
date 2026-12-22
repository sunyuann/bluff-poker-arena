import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { profileForId } from '../characters'
import type { BotInfo } from '../types'
import { CharacterFace } from './CharacterFace'

export function PageHeader({
  title,
  subtitle,
  meta,
}: {
  title: string
  subtitle?: string
  meta?: ReactNode
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-2xl space-y-1.5">
        <h1 className="font-display text-3xl tracking-tight text-cream sm:text-4xl">{title}</h1>
        {subtitle ? (
          <p className="text-sm leading-relaxed text-muted sm:text-[15px]">{subtitle}</p>
        ) : null}
      </div>
      {meta ? <div className="shrink-0">{meta}</div> : null}
    </div>
  )
}

export function Panel({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-2xl border border-ink-line/50 bg-ink/35 p-4 sm:p-5 ${className}`}>
      {children}
    </div>
  )
}

export function StreamStatus({ connected, detail }: { connected: boolean; detail?: string }) {
  return (
    <div className="flex items-center gap-2 text-xs text-muted">
      <span
        className={`h-2 w-2 rounded-full ${connected ? 'bg-felt shadow-[0_0_8px_rgba(31,122,92,0.8)]' : 'bg-danger/80'}`}
        aria-hidden
      />
      <span>{connected ? 'Live' : 'Idle'}</span>
      {detail ? <span className="font-mono text-muted">· {detail}</span> : null}
    </div>
  )
}

type BtnVariant = 'primary' | 'secondary' | 'ghost' | 'danger'

const btnStyles: Record<BtnVariant, string> = {
  primary:
    'bg-brass text-ink hover:bg-brass-bright border border-transparent shadow-[0_1px_0_rgba(255,255,255,0.12)_inset]',
  secondary:
    'border border-brass/45 bg-transparent text-cream hover:border-brass hover:bg-ink-soft',
  ghost: 'border border-ink-line text-muted hover:border-brass/40 hover:text-cream',
  danger: 'border border-danger/45 bg-danger/10 text-cream hover:bg-danger/25',
}

export function Button({
  variant = 'primary',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: BtnVariant }) {
  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center rounded-lg px-4 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-45 ${btnStyles[variant]} ${className}`}
    />
  )
}

export function BotPicker({
  bots,
  selected,
  onToggle,
}: {
  bots: BotInfo[]
  selected: string[]
  onToggle: (id: string) => void
}) {
  if (bots.length === 0) {
    return <p className="text-sm text-muted">Loading cast…</p>
  }
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {bots.map((b) => {
        const on = selected.includes(b.id)
        const profile = profileForId(b.id)
        return (
          <button
            key={b.id}
            type="button"
            onClick={() => onToggle(b.id)}
            className={`flex gap-2.5 rounded-xl border px-3 py-2.5 text-left transition ${
              on
                ? 'border-brass/70 bg-felt/25 text-cream'
                : 'border-ink-line/80 text-muted hover:border-brass/40 hover:text-cream'
            }`}
          >
            <CharacterFace
              mood="calm"
              accent={profile.accent}
              animal={profile.animal}
              initial={profile.display}
              size={36}
            />
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline gap-2">
                <span className="text-sm font-semibold text-cream">{profile.display}</span>
                <span className="text-[10px] uppercase tracking-[0.12em] text-brass">
                  {profile.trait}
                </span>
              </div>
              <div className="mt-0.5 text-xs leading-snug text-muted">
                {b.blurb || profile.tagline}
              </div>
            </div>
          </button>
        )
      })}
    </div>
  )
}

export function ErrorText({ children }: { children: ReactNode }) {
  if (!children) return null
  return (
    <p
      role="alert"
      className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-cream/95"
    >
      {children}
    </p>
  )
}

export const fieldClass =
  'w-full rounded-lg border border-ink-line bg-ink px-3 py-2 text-sm text-cream outline-none transition placeholder:text-muted/80 focus:border-brass'
