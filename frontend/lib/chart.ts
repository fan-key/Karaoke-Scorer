import type { Note } from "./api";

export type View = {
  startTime: number;
  seconds: number;
  width: number;
  height: number;
  minMidi: number;
  maxMidi: number;
};

export const timeToX = (t: number, v: View) => ((t - v.startTime) / v.seconds) * v.width;
export const xToTime = (x: number, v: View) => v.startTime + (x / v.width) * v.seconds;
export const rowHeight = (v: View) => v.height / (v.maxMidi - v.minMidi + 1);
/** Middle of the row for a pitch. */
export const midiToY = (midi: number, v: View) => (v.maxMidi - midi + 0.5) * rowHeight(v);

export function midiRange(notes: Note[]): [number, number] {
  if (!notes.length) return [54, 66];
  const pitches = notes.map((n) => n.midi_note);
  const low = Math.min(...pitches) - 2;
  const high = Math.max(...pitches) + 2;
  const missing = Math.max(0, 12 - (high - low));
  return [low - Math.floor(missing / 2), high + Math.ceil(missing / 2)];
}

export function noteAt(x: number, y: number, notes: Note[], v: View): Note | null {
  const t = xToTime(x, v);
  return (
    notes.find(
      (n) => t >= n.start_time && t <= n.end_time && Math.abs(y - midiToY(n.midi_note, v)) <= rowHeight(v) / 2,
    ) ?? null
  );
}
