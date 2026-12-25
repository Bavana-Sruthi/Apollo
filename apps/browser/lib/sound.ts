import { useLook } from "./look";

/**
 * A room to listen in. Everything is made here from a few oscillators, so there are no files, and nothing is
 * running unless somebody has turned it on.
 */
let context: AudioContext | null = null;
let room: { gain: GainNode; stop: () => void; key: number } | null = null;

function audio() {
  try {
    context ??= new AudioContext();
    if (context.state === "suspended") context.resume().catch(() => {});
    return context;
  } catch {
    return null; // no sound on this computer, which nothing depends on
  }
}

/** A number for a universe, so that each has a room tone of its own. */
const keyOf = (reality: string | null) => (reality ? [...reality].reduce((sum, letter) => (sum * 31 + letter.charCodeAt(0)) % 9973, 7) : 0);

/** The tone of a place, or of the observatory if it is null. Quiet, low, and slow to change. */
export function ambient(reality: string | null) {
  const { ambient: wanted, volume } = useLook.getState();
  const key = keyOf(reality);
  if (room && (!wanted || room.key !== key)) {
    room.stop();
    room = null;
  }
  if (!wanted) return;
  const at = audio();
  if (!at) return;
  const level = 0.09 * volume;
  if (room) {
    room.gain.gain.setTargetAtTime(level, at.currentTime, 0.5);
    return;
  }
  const gain = at.createGain();
  gain.gain.value = 0;
  gain.gain.setTargetAtTime(level, at.currentTime, 2.5);
  const filter = at.createBiquadFilter();
  filter.type = "lowpass";
  filter.frequency.value = 340;
  filter.connect(gain).connect(at.destination);
  const base = 48 * 2 ** ((key % 7) / 12);
  const voices = [1, 1.5, 2.003, 2.997].map((ratio, n) => {
    const voice = at.createOscillator();
    const own = at.createGain();
    voice.type = n % 2 ? "sine" : "triangle";
    voice.frequency.value = base * ratio;
    own.gain.value = [0.5, 0.26, 0.2, 0.07][n];
    // Each swells at its own pace, so that it never quite repeats.
    const swell = at.createOscillator();
    const depth = at.createGain();
    swell.frequency.value = 0.03 + n * 0.017 + (key % 13) / 900;
    depth.gain.value = own.gain.value * 0.45;
    swell.connect(depth).connect(own.gain);
    voice.connect(own).connect(filter);
    voice.start();
    swell.start();
    return [voice, swell];
  });
  room = {
    gain,
    key,
    stop: () => {
      gain.gain.setTargetAtTime(0, at.currentTime, 0.8);
      setTimeout(() => {
        for (const node of voices.flat()) node.stop();
        gain.disconnect();
      }, 4000);
    },
  };
}

const SOUNDS = {
  /** A switch. */
  touch: [[880, 0, 0.03, 0.05]],
  /** Something was found. */
  found: [[392, 0, 0.9, 0.1], [587.3, 0.14, 1.1, 0.08], [880, 0.32, 1.6, 0.05]],
  /** Something that is not from here. */
  stray: [[311.1, 0, 1.2, 0.07], [466.2, 0.06, 1.3, 0.05], [329.6, 0.4, 1.8, 0.05]],
  /** A page has come through. */
  arrive: [[523.3, 0, 0.35, 0.05], [784, 0.07, 0.5, 0.03]],
  /** It did not work. */
  lost: [[196, 0, 0.7, 0.08], [185, 0.12, 0.9, 0.06]],
} as const;

export function play(what: keyof typeof SOUNDS) {
  const { touches, volume } = useLook.getState();
  const at = touches ? audio() : null;
  if (!at) return;
  for (const [pitch, after, length, level] of SOUNDS[what]) {
    const voice = at.createOscillator();
    const gain = at.createGain();
    const start = at.currentTime + after;
    voice.type = "sine";
    voice.frequency.value = pitch;
    gain.gain.setValueAtTime(0, start);
    gain.gain.linearRampToValueAtTime(level * volume * 2, start + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + length);
    voice.connect(gain).connect(at.destination);
    voice.start(start);
    voice.stop(start + length + 0.05);
  }
}
