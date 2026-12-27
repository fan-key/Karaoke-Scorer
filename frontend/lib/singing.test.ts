import { expect, test } from "vitest";
import type { Chart, Note } from "./api";
import { addPoint, gateDb, judge, leakOffset, targetsAt, toOctaveOf, type Point } from "./singing";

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

test("singing a part again replaces the old line", () => {
  const points: Point[] = [];
  for (const t of [1, 2, 3, 4]) addPoint(points, { t, midi: 60 });
  addPoint(points, { t: 2, midi: 65 });
  expect(points).toEqual([{ t: 1, midi: 60 }, { t: 2, midi: 65 }]);
});
