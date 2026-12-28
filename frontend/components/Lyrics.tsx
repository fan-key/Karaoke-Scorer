"use client";

import { useEffect, useRef, useState } from "react";
import { getLyrics, moveLyrics, searchLyrics, type Lyrics as LyricsData, type Song } from "@/lib/api";
import { lineAt } from "@/lib/lyrics";

const STEP = 0.5; // seconds per click
const LEAD = 0.2; // seconds a line starts gliding in before it is sung

export function Lyrics({ song, currentTime }: { song: Song; currentTime: () => number }) {
  const [lyrics, setLyrics] = useState<LyricsData | null>(null);
  const [index, setIndex] = useState(-1);
  const list = useRef<HTMLOListElement>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let gone = false;
    getLyrics(song.id)
      .then((found) => !gone && setLyrics(found))
      .catch((e: Error) => !gone && setError(e.message))
      .finally(() => !gone && setBusy(false));
    return () => {
      gone = true;
    };
  }, [song.id]);

  useEffect(() => {
    if (!lyrics?.lines.length) return;
    const timer = setInterval(() => {
      const now = lineAt(lyrics.lines, currentTime() - lyrics.offset + LEAD);
      setIndex(now);
      // Measured every time, because lines wrap differently when the window changes size.
      const line = list.current?.children[Math.max(now, 0)] as HTMLElement | undefined;
      if (line) list.current!.style.transform = `translateY(${-line.offsetTop - line.offsetHeight / 2}px)`;
    }, 50);
    return () => clearInterval(timer);
  }, [lyrics, currentTime]);

  async function update(change: Promise<LyricsData>) {
    setBusy(true);
    setError("");
    try {
      setLyrics(await change);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const timed = !!lyrics?.lines.length;
  const moved = lyrics?.offset ?? 0;
  // Clicking with the mouse must not leave the button holding on to Space.
  const keepFocus = (e: React.MouseEvent) => e.preventDefault();

  return (
    <section aria-label="Lyrics" className="mt-6">
      {timed ? (
        <div className="h-40 overflow-hidden mask-[linear-gradient(transparent,black_30%,black_70%,transparent)]">
          <ol
            ref={list}
            className="relative top-1/2 text-center text-3xl font-bold break-words transition-transform duration-500 ease-out motion-reduce:transition-none"
          >
            {lyrics.lines.map((line, i) => (
              <li
                key={i}
                aria-current={i === index || undefined}
                className={`py-2 transition duration-500 ease-out motion-reduce:transition-none ${i === index ? "" : "scale-85 opacity-35"}`}
              >
                {line.text || "♪"}
              </li>
            ))}
          </ol>
        </div>
      ) : lyrics?.plain ? (
        <div tabIndex={0} aria-label="Lyrics without timing" className="max-h-56 overflow-y-auto rounded-2xl bg-panel p-5 whitespace-pre-line">
          {lyrics.plain}
        </div>
      ) : (
        <p className="text-muted">
          {lyrics ? "No lyrics were found for this song." : busy ? "Looking for lyrics…" : "No lyrics to show."}
        </p>
      )}

      <details className="mt-3 text-sm text-muted">
        <summary onMouseDown={keepFocus} className="cursor-pointer">
          {timed ? "Wrong words or timing?" : "Search for lyrics"}
        </summary>
        <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-3">
          {timed && (
            <div className="flex items-center gap-2">
              <button
                disabled={busy}
                onMouseDown={keepFocus}
                onClick={() => void update(moveLyrics(song.id, moved - STEP))}
                className="rounded-lg bg-line px-3 py-2 text-text"
              >
                Earlier
              </button>
              <button
                disabled={busy}
                onMouseDown={keepFocus}
                onClick={() => void update(moveLyrics(song.id, moved + STEP))}
                className="rounded-lg bg-line px-3 py-2 text-text"
              >
                Later
              </button>
              <span className="tabular-nums">
                {moved ? `${Math.abs(moved)} s ${moved < 0 ? "earlier" : "later"}` : "Original timing"}
              </span>
            </div>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void update(searchLyrics(song.id, String(new FormData(e.currentTarget).get("query"))));
            }}
            className="flex min-w-0 flex-1 gap-2"
          >
            <input
              key={lyrics?.query}
              type="search"
              name="query"
              required
              maxLength={200}
              aria-label="Artist and title"
              placeholder="Artist and title"
              defaultValue={lyrics?.query}
              className="min-w-0 flex-1 rounded-lg border border-line bg-panel px-3 py-2 text-text"
            />
            <button disabled={busy} className="rounded-lg bg-line px-3 py-2 text-text disabled:opacity-50">
              Search
            </button>
          </form>
        </div>
        {lyrics?.found && (
          <p className="mt-3">
            From lrclib.net: {lyrics.artist} – {lyrics.title}.
            {timed && !lyrics.aligned && " The timing couldn't be checked against the singing, so it may be off."}
          </p>
        )}
      </details>
      {error && (
        <p role="alert" className="mt-3 text-bad">
          {error}
        </p>
      )}
    </section>
  );
}
