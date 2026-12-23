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
    kicker: 'Game theory + reads',
    title: 'Solves rivers & adapts',
    body: 'Fox plays a trained CFR blueprint, re-solves every heads-up river in milliseconds, and shifts its mix as it clocks your habits.',
    to: '/cfr',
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
    body: 'Equity, pot odds, opponent reads, and the full strategy mix behind every decision, right beside the table talk.',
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
      <section className="relative flex flex-col items-center justify-center overflow-hidden py-10 sm:min-h-[min(34rem,calc(100vh-8rem))] sm:py-0">
        <div
          aria-hidden
          className="animate-felt pointer-events-none absolute left-1/2 top-[44%] h-[min(72vw,28rem)] w-[min(112vw,46rem)] -translate-x-1/2 -translate-y-1/2 rounded-[999px] felt-texture opacity-60 blur-[0.5px]"
          style={{
            maskImage: 'radial-gradient(ellipse at center, black 35%, transparent 72%)',
            WebkitMaskImage: 'radial-gradient(ellipse at center, black 35%, transparent 72%)',
          }}
        />
        <div
          aria-hidden
          className="pointer-events-none absolute left-1/2 top-[44%] h-[min(54vw,19rem)] w-[min(86vw,34rem)] -translate-x-1/2 -translate-y-1/2 rounded-[999px] border border-brass/15"
        />

        <div className="animate-fade-up relative z-10 mx-auto flex max-w-2xl flex-col items-center space-y-5 text-center sm:space-y-6">
          <h1 className="font-display text-6xl font-extrabold tracking-tight text-cream sm:text-7xl md:text-8xl">
            Bluff
          </h1>
          <p className="max-w-lg text-lg leading-snug text-cream/90 sm:text-xl">
            An animal cast on a live felt — Bull charges, Owl waits, Fox mixes.
          </p>
          <p className="max-w-md text-sm leading-relaxed text-cream/80 sm:text-[15px]">
            Each mascot plays a style you can remember. Watch them reason, trash-talk, or sit down
            yourself.
          </p>
          <div className="grid w-full max-w-md grid-cols-2 gap-3 pt-1 sm:flex sm:w-auto sm:max-w-none sm:flex-wrap sm:justify-center">
            <Link
              to="/live"
              className="rounded-lg bg-brass px-5 py-2.5 text-center text-sm font-semibold text-ink shadow-[0_1px_0_rgba(255,255,255,0.12)_inset] transition hover:bg-brass-bright max-sm:col-span-2 max-sm:py-3"
            >
              Watch a live table
            </Link>
            <Link
              to="/cast"
              className="rounded-lg border border-brass/45 px-5 py-2.5 text-center text-sm font-semibold text-cream transition hover:border-brass hover:bg-ink-soft max-sm:py-3"
            >
              Meet the cast
            </Link>
            <Link
              to="/sit"
              className="rounded-lg border border-brass/45 px-5 py-2.5 text-center text-sm font-semibold text-cream transition hover:border-brass hover:bg-ink-soft max-sm:py-3"
            >
              Sit & play
            </Link>
          </div>

          <ul className="flex flex-wrap justify-center gap-2 pt-2">
            {CAST.map((c, i) => (
              <li
                key={c.id}
                className="animate-fade-up"
                style={{ animationDelay: `${80 + i * 40}ms` }}
              >
                <Link
                  to={`/cast#${c.id}`}
                  className="flex items-center gap-2 rounded-full border border-ink-line/60 bg-ink/55 px-2.5 py-1 transition hover:border-brass/50 hover:bg-ink-soft"
                >
                  <CharacterFace
                    mood="calm"
                    accent={c.accent}
                    animal={c.animal}
                    initial={c.display}
                    size={24}
                  />
                  <span className="text-[11px] uppercase tracking-[0.12em] text-brass-bright">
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
            <h2 className="mt-1 font-display text-lg text-brass-bright transition group-hover:text-cream">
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
