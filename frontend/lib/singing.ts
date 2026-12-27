import type { Chart, Note } from "./api";

/** One moment of singing: midi is null if no voice was heard, points null if there was no note to sing. */
export type Moment = { t: number; midi: number | null; points: number | null };
export type Verdict = "on" | "low" | "high";

const TOLERANCE = 0.5; // semitones
const NO_POINTS = 1.5; // semitones
const PER_SECOND = 20; // moments kept
const ENOUGH = 5; // seconds heard before there is a score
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

/** Semitones from the closest target: negative is too low. */
const distance = (midi: number, targets: Note[]) =>
  targets
    .map((n) => toOctaveOf(midi, n.midi_note) - n.midi_note)
    .reduce((best, o) => (Math.abs(o) < Math.abs(best) ? o : best));

export function judge(midi: number, targets: Note[]): Verdict | null {
  if (!targets.length) return null;
  const off = distance(midi, targets);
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

/** 1 for on pitch, falling evenly to 0 further off; null if there is nothing to sing. */
export function pointsFor(midi: number, targets: Note[]): number | null {
  if (!targets.length) return null;
  const off = Math.abs(distance(midi, targets));
  return Math.min(1, Math.max(0, (NO_POINTS - off) / (NO_POINTS - TOLERANCE)));
}

/** Where a time is kept in the sung line, so that singing a part again replaces it. */
export const slotAt = (t: number) => Math.max(0, Math.round(t * PER_SECOND));

export function record(line: Moment[], moment: Moment): void {
  line[slotAt(moment.t)] = moment;
}

/** The score out of 100, or null until enough was heard, and the share of the notes that was heard. */
export function scoreOf(line: Moment[]): { score: number | null; heard: number } {
  let [notes, heard, points] = [0, 0, 0];
  line.forEach((m) => {
    if (m.points === null) return;
    notes++;
    if (m.midi === null) return;
    heard++;
    points += m.points;
  });
  return { score: heard < ENOUGH * PER_SECOND ? null : Math.round((100 * points) / heard), heard: notes && heard / notes };
}
