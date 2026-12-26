import { expect, test } from "vitest";
import { midiRange, midiToY, noteAt, timeToX, xToTime } from "./chart";

const view = { startTime: 10, seconds: 12, width: 1200, height: 260, minMidi: 55, maxMidi: 67 };
const note = {
  start_time: 12, end_time: 13, frequency: 261.63, midi_note: 60, note_name: "C4", confidence: 0.9,
};

test("time maps across the width and back", () => {
  expect(timeToX(10, view)).toBe(0);
  expect(timeToX(16, view)).toBe(600);
  expect(xToTime(600, view)).toBe(16);
});

test("rows are evenly spaced with higher notes above lower ones", () => {
  // 13 rows of 20 px; y is the middle of a row.
  expect(midiToY(67, view)).toBe(10);
  expect(midiToY(55, view)).toBe(250);
});

test("range pads the melody and never gets too narrow", () => {
  expect(midiRange([{ ...note, midi_note: 50 }, { ...note, midi_note: 70 }])).toEqual([48, 72]);
  for (const notes of [[], [note]]) {
    const [low, high] = midiRange(notes);
    expect(high - low).toBeGreaterThanOrEqual(12);
  }
  const [low, high] = midiRange([note]);
  expect(low).toBeLessThan(60);
  expect(high).toBeGreaterThan(60);
});

test("finds the note under the pointer", () => {
  expect(noteAt(250, 150, [note], view)).toBe(note);
  expect(noteAt(350, 150, [note], view)).toBeNull();
  expect(noteAt(250, 110, [note], view)).toBeNull();
});
