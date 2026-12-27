import type { Chart, Note } from "./api";

export type Point = { t: number; midi: number };
export type Verdict = "on" | "low" | "high";

const TOLERANCE = 0.5; // semitones
const TIMING = 0.1; // seconds a singer may be early or late
const QUIETEST_VOICE = -55; // dB
const MARGIN = 6; // dB a voice must be above leaked music

/** The same note, moved by whole octaves to be as close as possible to the target. */
export const toOctaveOf = (midi: number, target: number) => midi - 12 * Math.round((midi - target) / 12);

/** The notes a singer could be aiming for now; none where the melody is uncertain. */
export function targetsAt(chart: Chart, t: number): Note[] {
  if (chart.uncertain.some((u) => t >= u.start_time && t <= u.end_time)) return [];
  return chart.notes.filter((n) => t >= n.start_time - TIMING && t <= n.end_time + TIMING);
}

export function judge(midi: number, targets: Note[]): Verdict | null {
  if (!targets.length) return null;
  const off = targets
    .map((n) => toOctaveOf(midi, n.midi_note) - n.midi_note)
    .reduce((best, o) => (Math.abs(o) < Math.abs(best) ? o : best));
  // A hair of slack so rounding cannot fail someone exactly on the limit.
  if (Math.abs(off) <= TOLERANCE + 1e-6) return "on";
  return off < 0 ? "low" : "high";
}

/** How loud leaked music is in the mic compared with the music itself, in dB. */
export function leakOffset(samples: { mic: number; music: number }[]): number {
  const offsets = samples.map((s) => s.mic - s.music).sort((a, b) => a - b);
  return offsets[Math.floor(offsets.length * 0.95)];
}

/** The mic level above which a sound must be the singer. */
export const gateDb = (musicDb: number, offset: number) => Math.max(QUIETEST_VOICE, musicDb + offset + MARGIN);

/** Adds to the sung line; singing a part again replaces what was there. */
export function addPoint(points: Point[], point: Point): void {
  while (points.length && points[points.length - 1].t >= point.t) points.pop();
  points.push(point);
}
