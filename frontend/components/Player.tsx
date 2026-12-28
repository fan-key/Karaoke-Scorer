"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Lyrics } from "@/components/Lyrics";
import { PitchChart } from "@/components/PitchChart";
import { Sing } from "@/components/Sing";
import { audioUrl, type AudioKind, type Chart, type Song } from "@/lib/api";
import type { Moment } from "@/lib/singing";

const KINDS: [AudioKind, string][] = [
  ["original", "Original"],
  ["vocals", "Vocals"],
  ["instrumental", "Instrumental"],
];

const clock = (t: number) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;

export function Player({ song, chart }: { song: Song; chart: Chart }) {
  const audio = useRef<HTMLAudioElement>(null);
  // Where to continue once a newly chosen track has loaded.
  const resume = useRef<{ time: number; playing: boolean } | null>(null);
  const [kind, setKind] = useState<AudioKind>("original");
  // The latest choice, for Sing: it finishes starting after the click that began it.
  const chosen = useRef<AudioKind>("original");
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [volume, setVolume] = useState(1);
  const [error, setError] = useState("");
  const [singing, setSinging] = useState(false);
  const voice = useRef<Moment[]>([]);
  const duration = song.duration ?? 0;

  const currentTime = useCallback(() => resume.current?.time ?? audio.current?.currentTime ?? 0, []);

  const play = () =>
    audio.current?.play().catch((e: Error) => {
      // Switching track or pausing cancels a pending play; that is not a failure.
      if (e.name !== "AbortError") setError("The audio couldn't be played. Is the karaoke server running?");
    });

  const seek = useCallback(
    (to: number) => {
      const t = Math.min(Math.max(to, 0), duration);
      if (resume.current) resume.current.time = t;
      else if (audio.current) audio.current.currentTime = t;
      setTime(t);
    },
    [duration],
  );

  function switchTo(next: AudioKind) {
    if (next === chosen.current || !audio.current) return;
    chosen.current = next;
    resume.current ??= { time: audio.current.currentTime, playing: !audio.current.paused };
    setError("");
    setKind(next);
  }

  function onSinging(on: boolean) {
    setSinging(on);
    if (!audio.current) return;
    if (!on) {
      if (resume.current) resume.current.playing = false;
      return audio.current.pause();
    }
    // Never the original: its singer leaking into the mic would look like perfect singing.
    switchTo("instrumental");
    if (resume.current) resume.current.playing = true;
    else void play();
  }

  function loaded() {
    const at = resume.current;
    resume.current = null;
    if (!at || !audio.current) return;
    audio.current.currentTime = at.time;
    if (at.playing) void play();
  }

  function toggle() {
    if (!audio.current) return;
    setError("");
    if (resume.current) {
      resume.current.playing = !resume.current.playing;
      setPlaying(resume.current.playing);
    } else if (audio.current.paused) void play();
    else audio.current.pause();
  }

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      // A control reached with the keyboard keeps its own use of Space.
      if (e.code !== "Space" || e.ctrlKey || e.altKey || e.metaKey || (e.target as Element).closest("button, a, summary, input[type=checkbox], input[type=search]")) return;
      e.preventDefault();
      if (!e.repeat) toggle();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  // Clicking a button with the mouse must not leave it holding on to Space.
  const keepFocus = (e: React.MouseEvent) => e.preventDefault();

  return (
    <section className="mt-6">
      <Sing
        chart={chart}
        audio={audio}
        voice={voice}
        currentTime={currentTime}
        onSeek={seek}
        singing={singing}
        onSinging={onSinging}
      >
        <p className="text-muted">
          Melody confidence: <strong className="text-text">{Math.round(chart.quality * 100)}%</strong>
        </p>
      </Sing>
      {chart.quality < 0.6 && (
        <p className="mt-3 rounded-lg border border-warn p-4 text-warn">
          Much of this melody is uncertain, so the chart may be wrong in places.
        </p>
      )}

      <div className="mt-4">
        <PitchChart chart={chart} voice={voice} currentTime={currentTime} duration={duration} onSeek={seek} />
      </div>
      <div className="mt-3 flex items-center gap-4">
        <button
          onClick={toggle}
          onMouseDown={keepFocus}
          title="Space"
          aria-keyshortcuts="Space"
          className="h-14 w-24 shrink-0 rounded-full bg-note font-semibold text-ink"
        >
          {playing ? "Pause" : "Play"}
        </button>
        <span className="w-10 text-right tabular-nums">{clock(time)}</span>
        <input
          type="range"
          aria-label="Position in song"
          aria-valuetext={`${clock(time)} of ${clock(duration)}`}
          min={0}
          max={duration}
          step={0.1}
          value={Math.min(time, duration)}
          onChange={(e) => seek(Number(e.target.value))}
          className="min-w-0 flex-1 accent-note"
        />
        <span className="w-10 tabular-nums">{clock(duration)}</span>
      </div>

      <Lyrics song={song} currentTime={currentTime} />

      <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted">
        <li>
          <span aria-hidden className="mr-2 inline-block h-3 w-6 rounded bg-note" />
          Melody
        </li>
        <li>
          <span
            aria-hidden
            className="mr-2 inline-block h-3 w-6 bg-[repeating-linear-gradient(135deg,var(--color-warn)_0_2px,transparent_2px_6px)]"
          />
          Uncertain
        </li>
        <li>
          <span aria-hidden className="mr-2 inline-block h-px w-6 bg-text align-middle" />
          Original singer
        </li>
        <li>
          <span aria-hidden className="mr-2 inline-block h-1 w-6 rounded bg-voice align-middle" />
          You
        </li>
      </ul>

      <audio
        ref={audio}
        crossOrigin="anonymous"
        src={audioUrl(song.id, kind)}
        preload="auto"
        onLoadedMetadata={loaded}
        onPlay={() => setPlaying(true)}
        onPause={() => !resume.current && setPlaying(false)}
        onTimeUpdate={() => !resume.current && setTime(audio.current?.currentTime ?? 0)}
        onError={() => {
          resume.current = null;
          setPlaying(false);
          setError("The audio couldn't be loaded. Is the karaoke server running?");
        }}
      />

      <div className="mt-5 flex flex-wrap items-center justify-between gap-5">
        <div role="group" aria-label="What to listen to" className="flex rounded-lg bg-panel p-1">
          {KINDS.map(([value, label]) => (
            <button
              key={value}
              aria-pressed={kind === value}
              disabled={singing && value !== "instrumental"}
              onClick={() => switchTo(value)}
              onMouseDown={keepFocus}
              className={`rounded-md px-4 py-2 disabled:opacity-40 ${kind === value ? "bg-line font-semibold" : "text-muted hover:text-text"}`}
            >
              {label}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-3 text-muted">
          Volume
          <input
            type="range"
            min={0}
            max={1}
            step={0.01}
            value={volume}
            onChange={(e) => {
              setVolume(Number(e.target.value));
              if (audio.current) audio.current.volume = Number(e.target.value);
            }}
            className="accent-note"
          />
        </label>
      </div>
      {error && (
        <p role="alert" className="mt-4 rounded-lg border border-bad p-4 text-bad">
          {error}
        </p>
      )}
    </section>
  );
}
