"use client";

import { useEffect, useRef, type RefObject } from "react";
import type { Chart } from "@/lib/api";
import { midiRange, midiToY, noteAt, rowHeight, timeToX, xToTime, type View } from "@/lib/chart";
import { slotAt, type Moment } from "@/lib/singing";

const SECONDS = 12;
const NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const SHARPS = new Set([1, 3, 6, 8, 10]);

type Props = {
  chart: Chart;
  /** What the user sang, in the melody's octave. */
  voice: RefObject<Moment[]>;
  currentTime: () => number;
  duration: number;
  onSeek: (time: number) => void;
};

function viewAt(canvas: HTMLCanvasElement, time: number, [minMidi, maxMidi]: [number, number]): View {
  // The playhead sits a third of the way across.
  return {
    startTime: time - SECONDS / 3,
    seconds: SECONDS,
    width: canvas.clientWidth,
    height: canvas.clientHeight,
    minMidi,
    maxMidi,
  };
}

function hatch(ctx: CanvasRenderingContext2D): CanvasPattern | null {
  const tile = document.createElement("canvas");
  tile.width = tile.height = 10;
  const t = tile.getContext("2d")!;
  t.strokeStyle = "#ffc45c66";
  t.lineWidth = 2;
  t.beginPath();
  for (const x of [-10, 0, 10]) {
    t.moveTo(x, 10);
    t.lineTo(x + 10, 0);
  }
  t.stroke();
  return ctx.createPattern(tile, "repeat");
}

export function PitchChart({ chart, voice, currentTime, duration, onSeek }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const pointer = useRef<{ x: number; y: number } | null>(null);

  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    const range = midiRange(chart.notes);
    const stripes = hatch(ctx);
    const font = getComputedStyle(canvas).fontFamily;
    let raf = 0;

    function draw() {
      raf = requestAnimationFrame(draw);
      const scale = window.devicePixelRatio || 1;
      const now = currentTime();
      const v = viewAt(canvas, now, range);
      const [w, h] = [Math.round(v.width * scale), Math.round(v.height * scale)];
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      ctx.clearRect(0, 0, v.width, v.height);
      ctx.font = `12px ${font}`;
      ctx.textBaseline = "middle";
      const row = rowHeight(v);

      for (let m = v.minMidi; m <= v.maxMidi; m++) {
        if (SHARPS.has(((m % 12) + 12) % 12)) continue;
        ctx.fillStyle = "#ffffff08";
        ctx.fillRect(0, midiToY(m, v) - row / 2, v.width, row);
      }

      const end = v.startTime + v.seconds;
      for (const u of chart.uncertain) {
        if (u.end_time < v.startTime || u.start_time > end) continue;
        const x = timeToX(u.start_time, v);
        ctx.fillStyle = stripes ?? "#ffc45c33";
        ctx.fillRect(x, 0, timeToX(u.end_time, v) - x, v.height);
      }

      for (const [i, n] of chart.notes.entries()) {
        if (n.end_time < v.startTime || n.start_time > end) continue;
        const x = timeToX(n.start_time, v);
        const bar = Math.max(6, row * 0.8);
        ctx.fillStyle = now >= n.start_time && now < n.end_time ? "#8affbd" : "#3ddc84";
        ctx.beginPath();
        ctx.roundRect(x, midiToY(n.midi_note, v) - bar / 2, Math.max(2, timeToX(n.end_time, v) - x - 1), bar, 4);
        ctx.fill();
        // Faint, and only where the pitch changes and the name fits.
        if (n.midi_note !== chart.notes[i - 1]?.midi_note) {
          ctx.font = `10px ${font}`;
          if (ctx.measureText(n.note_name).width <= timeToX(n.end_time, v) - x) {
            ctx.fillStyle = "#9dacbb99";
            ctx.fillText(n.note_name, x + 1, midiToY(n.midi_note, v) - bar / 2 - 7);
          }
          ctx.font = `12px ${font}`;
        }
      }

      // The raw pitch that was heard, before it was turned into notes.
      const { hop_seconds: hop, midi } = chart.frames;
      ctx.strokeStyle = "#eef3f7aa";
      ctx.lineWidth = 1;
      ctx.beginPath();
      let last: number | null = null;
      for (let i = Math.max(0, Math.floor(v.startTime / hop)); i < midi.length && i * hop < end; i++) {
        const m = midi[i];
        // Lift the pen across silence and sudden leaps, which are usually another voice.
        if (m !== null && last !== null && Math.abs(m - last) < 6) ctx.lineTo(timeToX(i * hop, v), midiToY(m, v));
        else if (m !== null) ctx.moveTo(timeToX(i * hop, v), midiToY(m, v));
        last = m;
      }
      ctx.stroke();

      ctx.strokeStyle = "#5aa9ff";
      ctx.lineWidth = 3;
      ctx.lineJoin = "round";
      ctx.beginPath();
      let before: number | null = null;
      for (const p of voice.current.slice(slotAt(v.startTime), slotAt(end))) {
        const m = p?.midi ?? null; // nothing is kept for parts not sung yet
        if (m !== null) {
          if (before !== null && Math.abs(m - before) < 6) ctx.lineTo(timeToX(p.t, v), midiToY(m, v));
          else ctx.moveTo(timeToX(p.t, v), midiToY(m, v));
        }
        before = m;
      }
      ctx.stroke();

      ctx.fillStyle = "#0b0f14cc";
      ctx.fillRect(0, 0, 34, v.height);
      ctx.fillStyle = "#9dacbb";
      for (let m = v.minMidi; m <= v.maxMidi; m++) {
        const step = ((m % 12) + 12) % 12;
        if (row >= 14 ? !SHARPS.has(step) : step === 0 || step === 7) {
          ctx.fillText(`${NAMES[step]}${Math.floor(m / 12) - 1}`, 6, midiToY(m, v));
        }
      }

      const head = timeToX(now, v);
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(head - 1, 0, 2, v.height);

      const p = pointer.current;
      const n = p && noteAt(p.x, p.y, chart.notes, v);
      if (p && n) {
        const text = `${n.note_name}   ${n.start_time.toFixed(2)}–${n.end_time.toFixed(2)} s   ${Math.round(n.confidence * 100)}% confident`;
        const width = ctx.measureText(text).width + 20;
        const x = Math.min(Math.max(p.x - width / 2, 4), v.width - width - 4);
        const y = p.y > 50 ? p.y - 42 : p.y + 18;
        ctx.fillStyle = "#eef3f7";
        ctx.beginPath();
        ctx.roundRect(x, y, width, 28, 6);
        ctx.fill();
        ctx.fillStyle = "#0b0f14";
        ctx.fillText(text, x + 10, y + 14);
      }
    }
    draw();
    return () => cancelAnimationFrame(raf);
  }, [chart, voice, currentTime]);

  return (
    <canvas
      ref={ref}
      role="img"
      aria-label={`Melody chart with ${chart.notes.length} notes and ${chart.uncertain.length} uncertain sections`}
      className="h-[clamp(14rem,34vh,20rem)] w-full cursor-pointer rounded-2xl bg-panel"
      onPointerMove={(e) => {
        pointer.current = { x: e.nativeEvent.offsetX, y: e.nativeEvent.offsetY };
      }}
      onPointerLeave={() => {
        pointer.current = null;
      }}
      onClick={(e) => {
        const v = viewAt(e.currentTarget, currentTime(), midiRange(chart.notes));
        onSeek(Math.min(Math.max(xToTime(e.nativeEvent.offsetX, v), 0), duration));
      }}
    />
  );
}
