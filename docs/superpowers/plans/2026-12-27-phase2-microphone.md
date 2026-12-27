# Phase 2 Microphone Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Show the singer's pitch and a verdict live on the chart.

**Architecture:** An `AnalyserNode` on the mic is read about 40 times a second. Pure functions detect pitch, gate out leaked music and judge against the chart. A second analyser on the playing audio tells the gate how loud the music is.

**Tech Stack:** Web Audio API, TypeScript, Vitest. No new packages.

**Spec:** `docs/superpowers/specs/2026-12-27-phase2-microphone-design.md`

## Global Constraints
- Tolerance 0.5 semitone; any octave; no verdict when unsure; instrumental only while singing; no audio leaves the browser.
- Do not run GPU jobs together.

## Review Focus
- Leaked music while the singer is silent: no blue line, no verdict.
- Mic unplugged or permission revoked mid-song: singing stops with a message.
- Seeking back and singing a part again: the new line replaces the old one.
- Pausing, or leaving the page while singing: the mic is released on leaving, and nothing is judged while paused.
- Quiet intro: the quiet check waits for audible music instead of learning from silence.

### Task 1: `frontend/lib/pitch.ts`
- Produces: `detectPitch(samples: Float32Array, sampleRate: number): number | null` (MIDI; YIN, 65 to 1050 Hz), `levelDb(samples): number`.
- [ ] Failing tests: tones with harmonics at MIDI 40, 60, 76 within 0.1 at 44.1 and 48 kHz; a strong second harmonic does not cause an octave error; silence and noise give null.
- [ ] Implement, pass, then measure on vocadito, clean and with instrumental 12 dB below the voice.

### Task 2: `frontend/lib/singing.ts`
- Produces: `Point {t, midi}`; `toOctaveOf(midi, target)`; `targetsAt(chart, t): Note[]` (notes within 0.1 s, none in uncertain sections); `judge(midi, targets): "on" | "low" | "high" | null`; `leakOffset(samples: {mic, music}[]): number`; `gateDb(musicDb, offset): number`; `addPoint(points, point): void` (drops points at or after its time when time went back).
- [ ] Failing tests for each rule in the spec, then implement and pass.

### Task 3: Mic and page
- Create `frontend/lib/mic.ts` (`openMic(headphones)`, `micError(e): string`) and `frontend/components/Sing.tsx`; modify `Player.tsx` and `PitchChart.tsx` (blue line, legend).
- [ ] Failing test for `micError`; implement; type check, lint, build.
- [ ] Run in Chrome with a file as the mic: silence, a steady tone against changing notes, blocked mic.

### Task 4: Final review, README, commit.
