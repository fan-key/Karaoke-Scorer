"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Player } from "@/components/Player";
import { getChart, getSong, isFinished, retrySong, statusLabel, type Chart, type Song, type Status } from "@/lib/api";

const STEPS: Status[] = ["DOWNLOADING", "SEPARATING_VOCALS", "EXTRACTING_PITCH", "VALIDATING"];

export default function SongPage() {
  const { id } = useParams<{ id: string }>();
  const [song, setSong] = useState<Song | null>(null);
  const [chart, setChart] = useState<Chart | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    async function poll() {
      let finished = false;
      try {
        const next = await getSong(id);
        const nextChart = next.status === "READY" ? await getChart(id) : null;
        if (stopped) return;
        setSong(next);
        setChart(nextChart);
        setError("");
        finished = isFinished(next.status);
      } catch (e) {
        if (stopped) return;
        setError((e as Error).message);
      }
      if (!finished) timer = setTimeout(poll, 2000);
    }
    void poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [id, attempt]);

  async function retry() {
    try {
      setSong(await retrySong(id));
      setAttempt((n) => n + 1);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const steps = STEPS.filter((s) => s !== "DOWNLOADING" || song?.source === "youtube");
  const current = song ? steps.indexOf(song.status) : -1;

  return (
    <>
      <Link href="/" className="text-muted hover:text-text">
        ← All songs
      </Link>
      <h1 className="mt-4 text-3xl font-bold tracking-tight break-words">{song?.title ?? (error ? "Song" : "Loading…")}</h1>
      {error && (
        <p role="alert" className="mt-4 rounded-lg border border-bad p-4 text-bad">
          {error}
        </p>
      )}

      {song && !isFinished(song.status) && (
        <section className="mt-8 rounded-2xl bg-panel p-6">
          <p role="status" className="text-xl font-semibold">
            {statusLabel(song.status)}…
          </p>
          <p className="mt-1 text-muted">This can take a few minutes. You can leave this page and come back.</p>
          <ol className="mt-6 space-y-3">
            {steps.map((step, i) => (
              <li
                key={step}
                aria-current={i === current ? "step" : undefined}
                className={i === current ? "font-semibold text-note" : i < current ? "" : "text-muted"}
              >
                <span aria-hidden className="mr-3 inline-block w-4">
                  {i < current ? "✓" : i === current ? "●" : "○"}
                </span>
                {statusLabel(step)}
                {i < current && <span className="sr-only"> (done)</span>}
              </li>
            ))}
          </ol>
        </section>
      )}

      {song?.status === "FAILED" && (
        <section role="alert" className="mt-8 rounded-2xl border border-bad p-6">
          <p className="text-xl font-semibold">This song couldn&apos;t be prepared</p>
          <p className="mt-1 text-muted">{song.error}</p>
          <button onClick={retry} className="mt-5 rounded-lg bg-note px-5 py-3 font-semibold text-ink">
            Retry
          </button>
        </section>
      )}

      {song?.status === "READY" && chart && <Player song={song} chart={chart} />}
    </>
  );
}
