import { expect, test } from "vitest";
import { detectPitch, levelDb } from "./pitch";

/** A tone with the given harmonic strengths, long enough for one reading. */
function tone(midi: number, rate: number, harmonics = [1, 0.5, 0.33, 0.25], gain = 0.2) {
  const hz = 440 * 2 ** ((midi - 69) / 12);
  return Float32Array.from({ length: 4096 }, (_, i) =>
    harmonics.reduce((sum, a, k) => sum + gain * a * Math.sin((2 * Math.PI * hz * (k + 1) * i) / rate + k), 0),
  );
}

test.each([40, 60.3, 76, 83])("finds MIDI %d at common sample rates", (midi) => {
  for (const rate of [16000, 44100, 48000]) {
    expect(Math.abs(detectPitch(tone(midi, rate), rate)! - midi)).toBeLessThan(0.1);
  }
});

test("a loud second harmonic is not mistaken for the note above", () => {
  expect(detectPitch(tone(50, 48000, [0.3, 1, 0.4]), 48000)).toBeCloseTo(50, 0);
});

test("silence and noise have no pitch", () => {
  expect(detectPitch(new Float32Array(4096), 48000)).toBeNull();
  let seed = 1;
  const noise = Float32Array.from({ length: 4096 }, () => ((seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5) * 0.4);
  expect(detectPitch(noise, 48000)).toBeNull();
});

test("level is in decibels below full scale", () => {
  expect(levelDb(new Float32Array(4096).fill(0.1))).toBeCloseTo(-20);
  expect(levelDb(new Float32Array(4096))).toBeLessThan(-99);
});
