import { Link } from 'react-router-dom'
import { CAST_ORDER, CHARACTERS } from '../characters'
import { CharacterFace } from '../components/CharacterFace'

const CAST = CAST_ORDER.map((id) => CHARACTERS[id]!)

const FEATURES = [
  {
    kicker: 'Bayesian inference',
    title: 'Reads every range',
    body: 'Each bet, call or fold reweights all 1,326 starting hands. Watch the 13×13 grid narrow in real time.',
    to: '/live',
  },
  {
    kicker: 'Game theory',
    title: 'Solves the river live',
    body: 'Fox freezes the board and both ranges, runs 300 CFR+ iterations in milliseconds, and reports how exploitable the answer is.',
    to: '/live',
  },
  {
    kicker: 'Statistics',
    title: 'Proves who is best',
    body: 'Duplicate deals cancel card luck. Elo with bootstrap confidence intervals and a bb/100 head-to-head matrix.',
    to: '/arena',
  },
  {
    kicker: 'Characters',
    title: 'Animal cast',
    body: 'Bull charges, Owl waits, Cat tilts — each seat is a style you can clock.',
    to: '/cast',
  },
  {
    kicker: 'Transparency',
    title: 'Open books',
    body: 'Equity, pot odds and the full strategy mix behind every decision, beside the table talk.',
    to: '/live',
  },
  {
    kicker: 'Event sourcing',
    title: 'Clean history',
    body: 'Every hand is an append-only event log. Replay any of them, beat by beat.',
    to: '/replay',
  },
]

export function Lobby() {
  return (
    <div className="space-y-14 pb-8 sm:space-y-24">
      <section className="relative flex flex-col justify-center overflow-hidden py-12 sm:min-h-[min(34rem,calc(100vh-8rem))] sm:py-0">
        <div
          aria-hidden
          className="animate-felt pointer-events-none absolute left-1/2 top-[38%] h-[min(70vw,28rem)] w-[min(110vw,42rem)] -translate-x-1/2 -translate-y-1/2 rounded-[999px] felt-texture opacity-60 blur-[0.5px]"
          style={{
            maskImage: 'radial-gradient(ellipse at center, black 35%, transparent 72%)',
            WebkitMaskImage: 'radial-gradient(ellipse at center, black 35%, transparent 72%)',
          }}
        />
        <div
          aria-hidden
          className="pointer-events-none absolute left-1/2 top-[38%] h-[min(52vw,18rem)] w-[min(85vw,30rem)] -translate-x-1/2 -translate-y-1/2 rounded-[999px] border border-brass/15"
        />

        <div className="animate-fade-up relative z-10 max-w-xl space-y-6">
          <p className="font-display text-6xl font-extrabold tracking-tight text-cream sm:text-7xl md:text-8xl">
            Bluff
          </p>
          <h1 className="max-w-lg text-lg leading-snug text-cream/90 sm:text-xl">
            An animal cast on a live felt — Bull charges, Owl waits, Fox mixes.
          </h1>
          <p className="max-w-md text-sm leading-relaxed text-cream/80 sm:text-[15px]">
            Each mascot plays a style you can remember. Watch them reason, trash-talk, or sit down
            yourself.
          </p>
          <div className="grid grid-cols-2 gap-3 pt-1 sm:flex sm:flex-wrap">
            <Link
              to="/live"
              className="rounded-lg bg-brass px-5 py-2.5 text-center text-sm max-sm:col-span-2 max-sm:py-3 font-semibold text-ink shadow-[0_1px_0_rgba(255,255,255,0.12)_inset] transition hover:bg-brass-bright"
            >
              Watch a live table
            </Link>
            <Link
              to="/cast"
              className="rounded-lg border border-brass/45 px-5 py-2.5 text-center text-sm max-sm:py-3 font-semibold text-cream transition hover:border-brass hover:bg-ink-soft"
            >
              Meet the cast
            </Link>
            <Link
              to="/sit"
              className="rounded-lg border border-brass/45 px-5 py-2.5 text-center text-sm max-sm:py-3 font-semibold text-cream transition hover:border-brass hover:bg-ink-soft"
            >
              Sit and play
            </Link>
          </div>

          <ul className="flex flex-wrap gap-x-4 gap-y-3 pt-2">
            {CAST.map((c, i) => (
              <li key={c.id} className="animate-fade-up" style={{ animationDelay: `${80 + i * 40}ms` }}>
                <Link
                  to={`/cast#${c.id}`}
                  className="flex items-center gap-2 transition hover:opacity-90"
                >
                  <CharacterFace
                    mood="calm"
                    accent={c.accent}
                    animal={c.animal}
                    initial={c.display}
                    size={28}
                  />
                  <span className="text-[11px] uppercase tracking-[0.12em] text-brass">
                    {c.display}
                    <span className="text-muted"> · {c.trait}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="animate-fade-up grid gap-x-10 gap-y-10 border-t border-ink-line/50 pt-12 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map((item) => (
          <Link key={item.title} to={item.to} className="group block">
            <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-muted">
              {item.kicker}
            </p>
            <h2 className="mt-1 font-display text-lg text-brass transition group-hover:text-brass-bright">
              {item.title}
              <span className="ml-1.5 inline-block opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100">
                →
              </span>
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-muted">{item.body}</p>
          </Link>
        ))}
      </section>
    </div>
  )
}
