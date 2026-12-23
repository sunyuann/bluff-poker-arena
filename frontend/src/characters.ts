/** Animal cast — memorable mascots keyed by bot type id. */

export type AnimalKind =
  | 'bull'
  | 'owl'
  | 'cat'
  | 'fox'
  | 'beaver'
  | 'eagle'
  | 'raccoon'
  | 'dog'
  | 'unknown'

export interface CharacterProfile {
  id: string
  /** Short table name (shown on seats). */
  display: string
  animal: AnimalKind
  /** One-word playstyle hook people remember. */
  trait: string
  role: string
  tagline: string
  bio: string
  tells: string
  accent: string
  /** Memorable table-talk samples for the dossier. */
  quotes: string[]
}

export const CHARACTERS: Record<string, CharacterProfile> = {
  vince: {
    id: 'vince',
    display: 'Bull',
    animal: 'bull',
    trait: 'Charges',
    role: 'Table bully',
    tagline: 'Lowers the horns. Takes the pot.',
    bio: 'Loose-aggressive steamroller. Loves steals, hates being called, and remembers who took his chips.',
    tells: 'Raises light · Loud when steamed · Holds grudges',
    accent: '#c45c5c',
    quotes: ['Pressure. Always pressure.', "Told you. Don't mess with me.", 'This table owes me.'],
  },
  margaret: {
    id: 'margaret',
    display: 'Owl',
    animal: 'owl',
    trait: 'Waits',
    role: 'Ice nit',
    tagline: 'Sees everything. Plays almost nothing.',
    bio: 'Patient and judgemental. Waits for nuts, rarely bluffs, and sighs when you limp.',
    tells: 'Tight · Slow-plays monsters · Dry one-liners',
    accent: '#6b8cae',
    quotes: [
      'Discretion is the better part of valour.',
      'As expected.',
      'Statistically improbable. Annoying.',
    ],
  },
  kai: {
    id: 'kai',
    display: 'Cat',
    animal: 'cat',
    trait: 'Tilts',
    role: 'Tilt merchant',
    tagline: 'Purrs… then claws the felt.',
    bio: 'Friendly until the stack dips. Then every hand is a hero call and the chat gets spicy.',
    tells: 'Tilts fast · Chatty · Bluffs more when steaming',
    accent: '#c4a35a',
    quotes: ['Full send.', "I'm tilted fr. Full degen mode.", "We're so back."],
  },
  professor: {
    id: 'professor',
    display: 'Fox',
    animal: 'fox',
    trait: 'Mixes',
    role: 'CFR brain',
    tagline: 'Solved the homework. Still folding Jacks.',
    bio: 'Trained with external-sampling MCCFR on abstract Hold’em, re-solves every heads-up river live with CFR+, and tracks each opponent’s habits to exploit them.',
    tells: 'Learns opponents · Mixed strategies · Live river solves',
    accent: '#c4783a',
    quotes: ['…', 'Frequencies checked.', 'As the average strategy suggests.'],
  },
  montecarlo: {
    id: 'montecarlo',
    display: 'Beaver',
    animal: 'beaver',
    trait: 'Grinds',
    role: 'Equity grinder',
    tagline: 'If the sims say yes, so do I.',
    bio: 'Samples showdowns in its head, then bets by pot odds. Not emotional — just probabilistic.',
    tells: 'Math-first · Calls correctly · Boring in a good way',
    accent: '#2f5f9a',
    quotes: ['Equity clears the price.', 'Pot odds say call.', 'Sim says fold.'],
  },
  rule: {
    id: 'rule',
    display: 'Eagle',
    animal: 'eagle',
    trait: 'Textbook',
    role: 'Tight-aggressive',
    tagline: 'Charts never go on tilt.',
    bio: 'Tight-aggressive heuristics. Raises value hands, folds garbage, invents zero drama.',
    tells: 'Predictable · Solid · Zero table talk',
    accent: '#9aa6bd',
    quotes: ['By the book.', 'Raise for value.', 'Fold. Next.'],
  },
  random: {
    id: 'random',
    display: 'Raccoon',
    animal: 'raccoon',
    trait: 'Chaos',
    role: 'Chaos agent',
    tagline: 'Any legal action is a lifestyle.',
    bio: 'Picks uniformly among legal moves. Sometimes genius. Usually not.',
    tells: 'Unreadable · Unhinged · Entertaining',
    accent: '#8a7a6a',
    quotes: ['Why not.', 'Surprise.', 'Legal is enough.'],
  },
}

/** Alias lookups so seat names like "Bull-0" still resolve. */
const ALIASES: Record<string, string> = {
  bull: 'vince',
  owl: 'margaret',
  cat: 'kai',
  fox: 'professor',
  beaver: 'montecarlo',
  eagle: 'rule',
  raccoon: 'random',
  monte: 'montecarlo',
  professor: 'professor',
}

const FALLBACK: CharacterProfile = {
  id: 'unknown',
  display: 'Critter',
  animal: 'unknown',
  trait: 'Mystery',
  role: 'Mystery seat',
  tagline: 'Here for the chips.',
  bio: 'No dossier on this one yet — watch how they bet.',
  tells: 'Unknown',
  accent: '#9aa6bd',
  quotes: [],
}

function humanProfile(name: string): CharacterProfile {
  return {
    id: 'human',
    display: name.replace(/^dog-?/i, '').trim() || 'You',
    animal: 'dog',
    trait: 'Human',
    role: 'The human',
    tagline: 'Trying not to get owned by wildlife.',
    bio: 'That’s you. Illegal clicks get corrected — same rules as the bots.',
    tells: 'Whatever you click',
    accent: '#c4a35a',
    quotes: ['Click fold.', 'Hero call incoming.', 'Don’t tilt.'],
  }
}

function matchesToken(lower: string, token: string): boolean {
  if (lower === token) return true
  if (!lower.startsWith(token)) return false
  const next = lower[token.length]
  return next === '-' || next === '_' || next === ' ' || (next >= '0' && next <= '9')
}

export function profileForName(name: string, isHuman = false): CharacterProfile {
  const trimmed = name.trim()
  if (isHuman) return humanProfile(trimmed || 'You')
  const lower = trimmed.toLowerCase()
  if (!lower) return FALLBACK
  for (const key of Object.keys(CHARACTERS)) {
    if (matchesToken(lower, key)) return CHARACTERS[key]!
  }
  for (const [alias, id] of Object.entries(ALIASES)) {
    if (matchesToken(lower, alias)) return CHARACTERS[id]!
  }
  if (matchesToken(lower, 'seat')) return { ...FALLBACK, display: trimmed }
  return humanProfile(trimmed)
}

/** Clean table name for a seat ("Bull", "You"), numbering only if two seats share a mascot. */
export function seatDisplayName(
  players: string[],
  seat: number,
  humanSeat: number | null = null,
): string {
  const raw = players[seat]
  if (!raw) return `Seat ${seat + 1}`
  const base = profileForName(raw, humanSeat === seat).display
  let total = 0
  let ord = 0
  players.forEach((p, i) => {
    if (profileForName(p, humanSeat === i).display === base) {
      total += 1
      if (i <= seat) ord = total
    }
  })
  return total > 1 ? `${base} ${ord}` : base
}

export function profileForId(id: string): CharacterProfile {
  return CHARACTERS[id] ?? FALLBACK
}

export const CAST_ORDER = [
  'vince',
  'margaret',
  'kai',
  'professor',
  'montecarlo',
  'rule',
  'random',
] as const
