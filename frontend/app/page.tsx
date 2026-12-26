"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { addYoutube, listSongs, statusLabel, uploadSong, type Song } from "@/lib/api";

export default function Home() {
  const router = useRouter();
  const [songs, setSongs] = useState<Song[] | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [url, setUrl] = useState("");
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    listSongs().then(setSongs, (e: Error) => setError(e.message));
  }, []);

  async function add(label: string, action: () => Promise<Song>) {
    if (busy) return;
    setBusy(label);
    setError("");
    try {
      router.push(`/songs/${(await action()).id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  }

  const upload = (file?: File) => {
    if (file) void add(`Uploading ${file.name}…`, () => uploadSong(file));
  };

  const submitLink = (e: FormEvent) => {
    e.preventDefault();
    void add("Adding the video…", () => addYoutube(url));
  };

  return (
    <>
      <h1 className="text-4xl font-bold tracking-tight">Pick a song to sing</h1>
      <p className="mt-2 text-muted">Add a song and we&apos;ll work out its melody.</p>

      <div className="mt-8 grid gap-5 md:grid-cols-2">
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            upload(e.dataTransfer.files[0]);
          }}
          className={`flex min-h-44 cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-6 text-center focus-within:border-note hover:border-note ${
            dragging ? "border-note bg-panel" : "border-line"
          }`}
        >
          <span className="text-lg font-semibold">Drop a song here, or choose a file</span>
          <span className="mt-1 text-sm text-muted">MP3, WAV, FLAC, M4A or OGG. Up to 15 minutes and 100 MB.</span>
          <input
            type="file"
            accept="audio/*,.mp3,.wav,.flac,.m4a,.ogg"
            className="sr-only"
            disabled={!!busy}
            onChange={(e) => {
              upload(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </label>

        <form onSubmit={submitLink} className="flex min-h-44 flex-col justify-center rounded-2xl bg-panel p-6">
          <label htmlFor="youtube" className="text-lg font-semibold">
            Or paste a YouTube link
          </label>
          <div className="mt-4 flex gap-2">
            <input
              id="youtube"
              required
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://youtu.be/…"
              className="min-w-0 flex-1 rounded-lg border border-line bg-ink px-3 py-3"
            />
            <button disabled={!!busy} className="rounded-lg bg-note px-5 font-semibold text-ink disabled:opacity-50">
              Add
            </button>
          </div>
        </form>
      </div>

      <p role="status" className="mt-4 min-h-6 text-muted">
        {busy}
      </p>
      {error && (
        <p role="alert" className="rounded-lg border border-bad p-4 text-bad">
          {error}
        </p>
      )}

      <h2 className="mt-8 text-xl font-semibold">Your songs</h2>
      {songs?.length === 0 && <p className="mt-3 text-muted">Nothing here yet. Add your first song above.</p>}
      <ul className="mt-3 divide-y divide-line">
        {songs?.map((song) => (
          <li key={song.id}>
            <Link href={`/songs/${song.id}`} className="flex justify-between gap-4 py-4 hover:text-note">
              <span className="truncate font-medium">{song.title}</span>
              <span className={`shrink-0 ${song.status === "FAILED" ? "text-bad" : "text-muted"}`}>
                {statusLabel(song.status)}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}
