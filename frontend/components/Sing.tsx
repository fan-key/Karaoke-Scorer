"use client";

import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import type { Chart } from "@/lib/api";
import { micError, openMic } from "@/lib/mic";
import { detectPitch, levelDb } from "@/lib/pitch";
import {
  gateDb, judge, leakOffset, pointsFor, record, scoreOf, targetsAt, toOctaveOf, type Moment, type Verdict,
} from "@/lib/singing";

const TICK = 25; // ms
const CHECK_TICKS = 120; // 3 s of audible music
const MUSIC_AUDIBLE = -40; // dB; quieter music teaches nothing about how much leaks
const MIC_MUTED = -95; // dB; a working mic always has some noise
// shortcut: fixed allowance for speaker, mic and analysis delay; measure it if timing gets scored or on Bluetooth.
const DELAY = 0.1;
const NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

const VERDICTS: Record<Verdict, { text: string; className: string }> = {
  on: { text: "✓ Perfect", className: "text-note" },
  low: { text: "▲ Too low – go higher", className: "text-warn" },
  high: { text: "▼ Too high – go lower", className: "text-warn" },
};

type Props = {
  chart: Chart;
  audio: RefObject<HTMLAudioElement | null>;
  voice: RefObject<Moment[]>;
  currentTime: () => number;
  onSeek: (time: number) => void;
  singing: boolean;
  /** Called with true to start the instrumental, and false to stop. */
  onSinging: (on: boolean) => void;
  /** Shown on the left while not singing. */
  children: ReactNode;
};

export function Sing({ chart, audio, voice, currentTime, onSeek, singing, onSinging, children }: Props) {
  const [headphones, setHeadphones] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [heard, setHeard] = useState("");
  const [result, setResult] = useState<ReturnType<typeof scoreOf> | null>(null);
  const meter = useRef<HTMLMeterElement>(null);
  const graph = useRef<{ context: AudioContext; music: AnalyserNode } | null>(null);
  const release = useRef<(() => void) | null>(null);
  const gone = useRef(false);

  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
      release.current?.();
      void graph.current?.context.close();
      graph.current = null;
    };
  }, []);

  function stop(problem = "") {
    release.current?.();
    release.current = null;
    setVerdict(null);
    setHeard("");
    setMessage("");
    setError(problem);
    onSinging(false);
  }

  async function start() {
    if (!audio.current) return;
    setStarting(true);
    setError("");
    try {
      if (!graph.current) {
        const context = new AudioContext();
        const music = context.createAnalyser();
        context.createMediaElementSource(audio.current).connect(music).connect(context.destination);
        graph.current = { context, music };
      }
      await graph.current.context.resume();
      const stream = await openMic(headphones);
      if (gone.current) return stream.getTracks().forEach((track) => track.stop());
      listen(stream);
    } catch (e) {
      setError(micError(e));
    } finally {
      setStarting(false);
    }
  }

  function listen(stream: MediaStream) {
    const { context, music } = graph.current!;
    const source = context.createMediaStreamSource(stream);
    const mic = context.createAnalyser();
    mic.fftSize = music.fftSize = 4096;
    source.connect(mic);

    const micSamples = new Float32Array(mic.fftSize);
    const musicSamples = new Float32Array(music.fftSize);
    if (audio.current?.ended) onSeek(0);
    let from = currentTime();
    let previous = from;
    const check: { mic: number; music: number }[] = [];
    let offset: number | null = null;
    let musicDb = -100;
    let recent: number[] = [];
    let candidate: { verdict: Verdict; ticks: number } | null = null;
    let lastMidi: number | null = null;
    let lastVoice = 0;
    let lastScore = 0;
    let lastVerdict = 0;

    const timer = setInterval(() => {
      const player = audio.current;
      if (!player) return;
      if (player.ended) return stop();
      mic.getFloatTimeDomainData(micSamples);
      music.getFloatTimeDomainData(musicSamples);
      const micDb = levelDb(micSamples.subarray(-2048));
      if (meter.current) meter.current.value = micDb;
      if (player.paused) {
        recent = [];
        candidate = null;
        lastVoice = performance.now();
        setVerdict(null);
        return setMessage("Paused");
      }
      // Leaked music arrives late and rings on, so let its level fall slowly.
      musicDb = Math.max(levelDb(musicSamples.subarray(-2048)), musicDb - 1);

      const position = currentTime();
      if (Math.abs(position - previous) > 0.5) {
        // The user moved to another part of the song.
        from = position;
        recent = [];
        candidate = null;
      }
      previous = position;

      if (offset === null) {
        const muted = micDb < MIC_MUTED;
        const quiet = musicDb < MUSIC_AUDIBLE;
        setMessage(
          muted
            ? "Your microphone is silent – check that it isn't muted"
            : quiet
              ? "Stay quiet – waiting for louder music…"
              : "Stay quiet for a moment…",
        );
        if (!muted && !quiet) check.push({ mic: micDb, music: musicDb });
        if (check.length < CHECK_TICKS) return;
        // Echo cancellation needs the first second to settle.
        offset = leakOffset(check.slice(CHECK_TICKS / 3));
        lastVoice = performance.now();
        voice.current = [];
        setResult(scoreOf([]));
        return onSeek(from);
      }

      const now = performance.now();
      const t = position - DELAY;
      const targets = targetsAt(chart, t);
      // Not heard, until a pitch below says otherwise.
      record(voice.current, { t, midi: null, points: targets.length ? 0 : null });
      if (now - lastScore > 250) {
        lastScore = now;
        setResult(scoreOf(voice.current));
      }
      const pitch = micDb > gateDb(musicDb, offset) ? detectPitch(micSamples, context.sampleRate) : null;
      if (pitch === null) {
        recent = [];
        candidate = null;
        if (now - lastVerdict > 400) setVerdict(null);
        if (now - lastVoice > 400) setHeard("");
        if (!targets.length) lastVoice = Math.max(lastVoice, now - 1000);
        setMessage(
          !targets.length
            ? "Wait for the next note"
            : now - lastVoice > 2000
              ? "Can't hear you clearly – sing closer, turn the music down, or stop and press Sing again"
              : "Sing!",
        );
        return;
      }

      lastVoice = now;
      // The middle of a few readings ignores a single wrong one.
      recent = [...recent.slice(-4), pitch];
      if (recent.length < 3) return;
      const midi = [...recent].sort((a, b) => a - b)[recent.length >> 1];
      const nearest = Math.round(midi);
      setHeard(`${NAMES[((nearest % 12) + 12) % 12]}${Math.floor(nearest / 12) - 1}`);

      lastMidi = toOctaveOf(midi, targets[0]?.midi_note ?? lastMidi ?? midi);
      record(voice.current, { t, midi: lastMidi, points: pointsFor(midi, targets) });

      const judged = judge(midi, targets);
      if (!judged) {
        candidate = null;
        if (now - lastVerdict > 400) setVerdict(null);
        return setMessage("Wait for the next note");
      }
      candidate = { verdict: judged, ticks: candidate?.verdict === judged ? candidate.ticks + 1 : 1 };
      if (candidate.ticks >= 4) {
        lastVerdict = now;
        setVerdict(judged);
      }
    }, TICK);

    const [track] = stream.getAudioTracks();
    track.onended = () => stop("The microphone was disconnected.");
    release.current = () => {
      clearInterval(timer);
      track.onended = null;
      track.stop();
      source.disconnect();
    };
    onSinging(true);
  }

  const shown = verdict && VERDICTS[verdict];
  return (
    <section aria-label="Sing along">
      <div className="flex min-h-20 flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1 basis-64">
          {singing ? (
            <>
              <p className="min-h-6 font-semibold">{!shown && message}</p>
              <div className="mt-1 flex items-center gap-3 text-sm text-muted">
                <meter ref={meter} aria-label="Microphone level" min={-70} max={0} className="w-28" />
                <span>{heard ? `You: ${heard}` : "Listening"}</span>
              </div>
            </>
          ) : (
            <>
              {children}
              <label className="mt-1 flex items-center gap-2 text-sm text-muted">
                <input
                  type="checkbox"
                  checked={headphones}
                  onChange={(e) => setHeadphones(e.target.checked)}
                  className="size-4 accent-voice"
                />
                I&apos;m using headphones
              </label>
            </>
          )}
        </div>
        <div className="flex flex-wrap items-center justify-end gap-x-6 gap-y-3">
          {shown && <p className={`text-2xl font-bold ${shown.className}`}>{shown.text}</p>}
          {result && (
            <div role="group" aria-label="Score" className="text-right">
              <p className="text-3xl font-bold tabular-nums">
                {result.score ?? "–"}
                <span className="text-base font-normal text-muted"> / 100</span>
              </p>
              <p className="text-sm text-muted tabular-nums">Heard {Math.round(result.heard * 100)}%</p>
            </div>
          )}
          <button
            onClick={() => (singing ? stop() : void start())}
            onMouseDown={(e) => e.preventDefault()}
            disabled={starting}
            className={`h-14 rounded-full px-7 font-semibold disabled:opacity-50 ${singing ? "bg-line" : "bg-voice text-ink"}`}
          >
            {starting ? "Starting…" : singing ? "Stop singing" : "Sing"}
          </button>
        </div>
      </div>
      <p className="mt-2 text-sm text-muted">
        {singing
          ? "Changed your computer's volume? Stop and press Sing again, or the app may judge the music instead of you."
          : "Your voice shows as a blue line, and any octave counts. Without headphones, keep the volume low and sit close. Nothing you sing is recorded."}
      </p>
      {error && (
        <p role="alert" className="mt-4 rounded-lg border border-bad p-4 text-bad">
          {error}
        </p>
      )}
    </section>
  );
}
