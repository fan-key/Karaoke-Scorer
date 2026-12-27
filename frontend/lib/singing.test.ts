import { expect, test } from "vitest";
import type { Chart, Note } from "./api";
import { gateDb, judge, leakOffset, pointsFor, record, scoreOf, targetsAt, toOctaveOf, type Moment } from "./singing";

const note = (start_time: number, end_time: number, midi_note: number): Note => ({
  start_time, end_time, midi_note, frequency: 0, note_name: "", confidence: 1,
});
const chart = {
  notes: [note(1, 2, 60), note(2, 3, 64), note(5, 6, 67)],
  uncertain: [{ start_time: 3.05, end_time: 4 }],
} as Chart;

test("any octave counts", () => {
  expect(toOctaveOf(48.2, 60)).toBeCloseTo(60.2);
  expect(toOctaveOf(71, 60)).toBe(59);
  expect(toOctaveOf(60, 60)).toBe(60);
});

test("a singer slightly early or late is matched to the neighbouring note", () => {
  expect(targetsAt(chart, 1.5).map((n) => n.midi_note)).toEqual([60]);
  expect(targetsAt(chart, 1.95).map((n) => n.midi_note)).toEqual([60, 64]);
  expect(targetsAt(chart, 4.5)).toEqual([]);
});

test("uncertain sections are never judged", () => {
  expect(targetsAt(chart, 3.08)).toEqual([]);
});

test("verdict is on pitch within half a semitone, else says which way", () => {
  const targets = targetsAt(chart, 1.5);
  expect(judge(60.5, targets)).toBe("on");
  expect(judge(47.6, targets)).toBe("on");
  expect(judge(59.4, targets)).toBe("low");
  expect(judge(60.6, targets)).toBe("high");
  expect(judge(60, [])).toBeNull();
  expect(judge(64, targetsAt(chart, 1.95))).toBe("on");
});

test("the gate follows the music, so a loud chorus does not count as singing", () => {
  // Leak is 30 dB below whatever is playing.
  const offset = leakOffset(Array.from({ length: 100 }, (_, i) => ({ mic: -60 - (i % 5), music: -30 - (i % 5) })));
  expect(offset).toBeCloseTo(-30);
  expect(-40).toBeLessThan(gateDb(-10, offset)); // leak in a loud part
  expect(-30).toBeGreaterThan(gateDb(-10, offset)); // a voice over it
});

test("a silent room still needs an audible voice", () => {
  expect(gateDb(-100, -30)).toBeGreaterThanOrEqual(-55);
});

test("points fall from full at half a semitone to none at one and a half", () => {
  const targets = targetsAt(chart, 1.5);
  expect([60, 48.5, 61, 59, 61.5, 66].map((midi) => pointsFor(midi, targets))).toEqual([1, 1, 0.5, 0.5, 0, 0]);
  expect(pointsFor(60, [])).toBeNull();
});

/** Sings from one time to another, 40 readings a second like the page. */
function sing(line: Moment[], from: number, to: number, midi: number | null, points: number | null) {
  for (let t = from; t < to; t += 0.025) record(line, { t, midi, points });
}

test("score averages what was heard, and says how much that was", () => {
  const line: Moment[] = [];
  sing(line, 0, 6, 60, 1);
  sing(line, 6, 12, 61, 0.5);
  sing(line, 12, 16, null, 0); // a note the app did not hear
  sing(line, 16, 30, 60, null); // no note to sing here
  const { score, heard } = scoreOf(line);
  expect(score).toBe(75);
  expect(heard).toBeCloseTo(0.75, 1);
});

test("no score before five seconds have been heard", () => {
  const line: Moment[] = [];
  expect(scoreOf(line)).toEqual({ score: null, heard: 0 });
  sing(line, 0, 4.8, 60, 1);
  sing(line, 5, 60, null, 0);
  expect(scoreOf(line).score).toBeNull();
  sing(line, 60, 61, 60, 1);
  expect(scoreOf(line).score).toBe(100);
});

test("singing a part again replaces only that part", () => {
  const line: Moment[] = [];
  sing(line, 0, 20, 60, 0);
  sing(line, 5.01, 15, 62, 1);
  expect(scoreOf(line).score).toBe(50);
  expect(line.filter((m) => m.t > 5.1 && m.t < 14.9).every((m) => m.midi === 62)).toBe(true);
  expect(line.at(-1)?.midi).toBe(60);
});
