/**
 * Table sounds, synthesised live with the Web Audio API — no audio files.
 *
 * Browsers only allow audio after a user gesture, so the context is created
 * lazily on the first play (every table starts from a click). Everything is
 * muted/unmuted through one persisted flag.
 */

export type SoundName =
  | 'deal'
  | 'flip'
  | 'chip'
  | 'check'
  | 'fold'
  | 'raise'
  | 'allin'
  | 'win'
  | 'winOther'
  | 'turn'
  | 'bluff'
  | 'toggle'

const STORAGE_KEY = 'bluff.muted'

let ctx: AudioContext | null = null
let out: GainNode | null = null
let noise: AudioBuffer | null = null
let muted = readMuted()
const listeners = new Set<() => void>()
const lastPlayed = new Map<SoundName, number>()

function readMuted(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

export function isMuted(): boolean {
  return muted
}

export function setMuted(value: boolean): void {
  muted = value
  try {
    window.localStorage.setItem(STORAGE_KEY, value ? '1' : '0')
  } catch {
    /* private mode: the flag just won't persist */
  }
  listeners.forEach((fn) => fn())
  if (!value) play('toggle')
}

export function subscribeMuted(fn: () => void): () => void {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

function audio(): AudioContext | null {
  if (muted) return null
  if (!ctx) {
    const Ctor =
      window.AudioContext ??
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!Ctor) return null
    ctx = new Ctor()
    const master = ctx.createGain()
    master.gain.value = 0.55
    const limiter = ctx.createDynamicsCompressor()
    master.connect(limiter)
    limiter.connect(ctx.destination)
    out = master
  }
  if (ctx.state === 'suspended') void ctx.resume()
  return ctx
}

function noiseBuffer(c: AudioContext): AudioBuffer {
  if (!noise) {
    noise = c.createBuffer(1, c.sampleRate, c.sampleRate)
    const data = noise.getChannelData(0)
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1
  }
  return noise
}

interface ToneOpts {
  at?: number
  dur?: number
  type?: OscillatorType
  gain?: number
  slideTo?: number
}

function tone(c: AudioContext, freq: number, o: ToneOpts = {}): void {
  const { at = 0, dur = 0.12, type = 'sine', gain = 0.25, slideTo } = o
  const t = c.currentTime + at
  const osc = c.createOscillator()
  const g = c.createGain()
  osc.type = type
  osc.frequency.setValueAtTime(freq, t)
  if (slideTo) osc.frequency.exponentialRampToValueAtTime(slideTo, t + dur)
  g.gain.setValueAtTime(0.0001, t)
  g.gain.exponentialRampToValueAtTime(gain, t + 0.006)
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur)
  osc.connect(g)
  g.connect(out!)
  osc.start(t)
  osc.stop(t + dur + 0.02)
}

interface NoiseOpts {
  at?: number
  dur?: number
  gain?: number
  filter?: BiquadFilterType
  from?: number
  to?: number
  q?: number
}

function hiss(c: AudioContext, o: NoiseOpts = {}): void {
  const { at = 0, dur = 0.08, gain = 0.3, filter = 'bandpass', from = 2500, to = from, q = 1 } = o
  const t = c.currentTime + at
  const src = c.createBufferSource()
  src.buffer = noiseBuffer(c)
  const f = c.createBiquadFilter()
  f.type = filter
  f.Q.value = q
  f.frequency.setValueAtTime(from, t)
  if (to !== from) f.frequency.exponentialRampToValueAtTime(to, t + dur)
  const g = c.createGain()
  g.gain.setValueAtTime(0.0001, t)
  g.gain.exponentialRampToValueAtTime(gain, t + 0.004)
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur)
  src.connect(f)
  f.connect(g)
  g.connect(out!)
  src.start(t, Math.random() * 0.5)
  src.stop(t + dur + 0.02)
}

/** One ceramic chip click: a bright ringing pair of partials plus a tiny tick. */
function clink(c: AudioContext, at: number, pitch: number, gain = 0.22): void {
  tone(c, pitch, { at, dur: 0.13, gain, type: 'sine' })
  tone(c, pitch * 2.76, { at, dur: 0.07, gain: gain * 0.5, type: 'triangle' })
  hiss(c, { at, dur: 0.018, gain: gain * 0.9, filter: 'highpass', from: 5500 })
}

function chips(c: AudioContext, count: number, gain = 0.2): void {
  let at = 0
  for (let i = 0; i < count; i++) {
    clink(c, at, 1700 + Math.random() * 1500, gain)
    at += 0.03 + Math.random() * 0.045
  }
}

const SOUNDS: Record<SoundName, (c: AudioContext) => void> = {
  deal: (c) => {
    hiss(c, { dur: 0.07, gain: 0.35, from: 4200, to: 1600, q: 0.8 })
    tone(c, 220, { dur: 0.05, gain: 0.08, slideTo: 140 })
  },
  flip: (c) => {
    hiss(c, { dur: 0.1, gain: 0.3, filter: 'highpass', from: 2400 })
    tone(c, 760, { at: 0.02, dur: 0.06, gain: 0.07, type: 'triangle' })
  },
  chip: (c) => chips(c, 2),
  check: (c) => {
    tone(c, 150, { dur: 0.09, gain: 0.5, slideTo: 85 })
    tone(c, 150, { at: 0.11, dur: 0.09, gain: 0.42, slideTo: 85 })
    hiss(c, { dur: 0.03, gain: 0.12, filter: 'lowpass', from: 900 })
    hiss(c, { at: 0.11, dur: 0.03, gain: 0.1, filter: 'lowpass', from: 900 })
  },
  fold: (c) => {
    hiss(c, { dur: 0.22, gain: 0.22, from: 2200, to: 450, q: 0.7 })
  },
  raise: (c) => chips(c, 5, 0.22),
  allin: (c) => {
    chips(c, 11, 0.2)
    tone(c, 110, { at: 0.02, dur: 0.6, gain: 0.3, type: 'triangle', slideTo: 55 })
    hiss(c, { at: 0.02, dur: 0.5, gain: 0.12, filter: 'lowpass', from: 300, to: 900 })
  },
  win: (c) => {
    chips(c, 6, 0.18)
    ;[523.25, 659.25, 783.99, 1046.5].forEach((f, i) => {
      tone(c, f, { at: 0.12 + i * 0.085, dur: 0.32, gain: 0.17, type: 'triangle' })
      tone(c, f * 2, { at: 0.12 + i * 0.085, dur: 0.2, gain: 0.05, type: 'sine' })
    })
  },
  winOther: (c) => {
    chips(c, 3, 0.14)
    tone(c, 659.25, { at: 0.1, dur: 0.25, gain: 0.08, type: 'triangle' })
  },
  turn: (c) => {
    tone(c, 880, { dur: 0.16, gain: 0.2 })
    tone(c, 1318.5, { at: 0.11, dur: 0.24, gain: 0.18 })
  },
  bluff: (c) => {
    tone(c, 123, { dur: 0.5, gain: 0.14, type: 'sawtooth', slideTo: 92 })
    hiss(c, { dur: 0.45, gain: 0.05, filter: 'lowpass', from: 500, to: 250 })
  },
  toggle: (c) => {
    tone(c, 660, { dur: 0.08, gain: 0.16 })
    tone(c, 990, { at: 0.07, dur: 0.12, gain: 0.14 })
  },
}

/** Minimum gap between repeats, so Fast mode never turns into a wall of noise. */
const MIN_GAP_MS: Partial<Record<SoundName, number>> = {
  deal: 45,
  flip: 80,
  chip: 70,
  raise: 120,
  fold: 120,
  check: 120,
}

export function play(name: SoundName): void {
  const c = audio()
  if (!c) return
  const now = performance.now()
  const gap = MIN_GAP_MS[name] ?? 0
  if (now - (lastPlayed.get(name) ?? -Infinity) < gap) return
  lastPlayed.set(name, now)
  SOUNDS[name](c)
}

/**
 * A short animal cry when a character speaks, shaped by mood: higher and
 * brighter when happy, lower when sad, harsher when mad.
 */
export type VoiceKind = 'bull' | 'owl' | 'cat' | 'fox' | 'beaver' | 'eagle' | 'raccoon'

const VOICES: Record<VoiceKind, (c: AudioContext, k: number, mad: boolean) => void> = {
  bull: (c, k, mad) => {
    hiss(c, { dur: 0.32, gain: mad ? 0.42 : 0.3, filter: 'lowpass', from: 520 * k, to: 160 })
    tone(c, 78 * k, { dur: 0.3, gain: 0.12, type: 'sawtooth', slideTo: 52 })
    if (mad) hiss(c, { at: 0.36, dur: 0.22, gain: 0.32, filter: 'lowpass', from: 460, to: 140 })
  },
  owl: (c, k) => {
    tone(c, 430 * k, { dur: 0.2, gain: 0.16, slideTo: 380 * k })
    tone(c, 410 * k, { at: 0.27, dur: 0.3, gain: 0.15, slideTo: 350 * k })
  },
  cat: (c, k, mad) => {
    if (mad) {
      hiss(c, { dur: 0.38, gain: 0.2, filter: 'highpass', from: 3200 })
      return
    }
    tone(c, 560 * k, { dur: 0.13, gain: 0.13, type: 'triangle', slideTo: 900 * k })
    tone(c, 900 * k, { at: 0.12, dur: 0.24, gain: 0.12, type: 'triangle', slideTo: 540 * k })
  },
  fox: (c, k) => {
    tone(c, 920 * k, { dur: 0.07, gain: 0.12, slideTo: 1500 * k })
    tone(c, 980 * k, { at: 0.1, dur: 0.08, gain: 0.1, slideTo: 1600 * k })
  },
  beaver: (c, k) => {
    for (let i = 0; i < 5; i++) {
      hiss(c, { at: i * 0.045, dur: 0.02, gain: 0.2, filter: 'bandpass', from: 2600 * k, q: 4 })
    }
    tone(c, 320 * k, { at: 0.02, dur: 0.12, gain: 0.06, type: 'triangle' })
  },
  eagle: (c, k) => {
    tone(c, 2300 * k, { dur: 0.34, gain: 0.05, type: 'sawtooth', slideTo: 1400 * k })
    hiss(c, { dur: 0.3, gain: 0.08, filter: 'bandpass', from: 3200, to: 2000, q: 3 })
  },
  raccoon: (c, k) => {
    for (let i = 0; i < 6; i++) {
      tone(c, (i % 2 ? 1500 : 1180) * k, { at: i * 0.04, dur: 0.035, gain: 0.07, type: 'triangle' })
    }
  },
}

const MOOD_PITCH: Record<string, number> = { happy: 1.12, smug: 1.04, sad: 0.88, mad: 0.94 }
let lastVoice = -Infinity

export function playVoice(kind: string, mood: string | null): void {
  const voice = VOICES[kind as VoiceKind]
  if (!voice) return
  const c = audio()
  if (!c) return
  const now = performance.now()
  if (now - lastVoice < 220) return
  lastVoice = now
  voice(c, MOOD_PITCH[mood ?? ''] ?? 1, mood === 'mad')
}
