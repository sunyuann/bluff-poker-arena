import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { CAST_ORDER, CHARACTERS } from '../characters'
import type { BenchmarkReport } from '../types'
import { CharacterFace } from '../components/CharacterFace'
import { PageHeader } from '../components/ui'

export function CastPage() {
  const [report, setReport] = useState<BenchmarkReport | null>(null)
  useEffect(() => {
    api
      .benchmark()
      .then((s) => setReport(s.report))
      .catch(() => setReport(null))
  }, [])
  const ranked = report
    ? Object.entries(report.ratings)
        .sort((a, b) => b[1].elo - a[1].elo)
        .map(([kind]) => kind)
    : []

  return (
    <div className="space-y-8">
      <PageHeader
        title="The cast"
        subtitle="Seven animals. One-word traits. Hover a seat on the felt for the live dossier — or read them all here."
        meta={
          <Link
            to="/live"
            className="rounded-lg bg-brass px-4 py-2 text-sm font-semibold text-ink transition hover:bg-brass-bright"
          >
            Watch them play
          </Link>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {CAST_ORDER.map((id, i) => {
          const c = CHARACTERS[id]!
          const rating = report?.ratings[id]
          const rank = ranked.indexOf(id)
          return (
            <article
              id={id}
              key={id}
              className="animate-fade-up scroll-mt-24 rounded-2xl border border-ink-line/45 bg-ink/40 p-4 shadow-[0_12px_32px_rgba(0,0,0,0.25)]"
              style={{ animationDelay: `${i * 45}ms` }}
            >
              <div className="flex gap-3">
                <CharacterFace
                  mood="calm"
                  accent={c.accent}
                  animal={c.animal}
                  initial={c.display}
                  size={68}
                />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-baseline gap-2">
                    <h2 className="font-display text-xl text-cream">{c.display}</h2>
                    <span className="text-[11px] uppercase tracking-[0.14em] text-brass">
                      {c.trait}
                    </span>
                  </div>
                  <div className="text-[11px] text-muted">{c.role}</div>
                  <p className="mt-1 text-sm text-brass-bright">{c.tagline}</p>
                </div>
                {rating && (
                  <Link
                    to="/arena"
                    title={`Arena Elo ${Math.round(rating.elo)} (95% ${Math.round(rating.lo)}–${Math.round(rating.hi)})`}
                    className="shrink-0 self-start rounded-lg border border-ink-line/50 bg-ink/60 px-2 py-1 text-right transition hover:border-brass/60"
                  >
                    <div className="font-mono text-sm tabular-nums text-cream">
                      {Math.round(rating.elo)}
                    </div>
                    <div className="text-[10px] uppercase tracking-[0.14em] text-muted">
                      Elo · #{rank + 1}
                    </div>
                  </Link>
                )}
              </div>
              <p className="mt-3 text-sm leading-relaxed text-muted">{c.bio}</p>
              <p className="mt-2 text-[11px] uppercase tracking-[0.1em] text-cream/70">{c.tells}</p>
              {c.quotes.length > 0 && (
                <ul className="mt-3 space-y-1.5 border-t border-ink-line/50 pt-3">
                  {c.quotes.map((q) => (
                    <li key={q} className="text-sm italic text-cream/85">
                      “{q}”
                    </li>
                  ))}
                </ul>
              )}
              {id === 'professor' && (
                <Link
                  to="/cfr"
                  className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-brass-bright transition hover:text-cream"
                >
                  Inside Fox’s brain →
                </Link>
              )}
            </article>
          )
        })}
      </div>
    </div>
  )
}
