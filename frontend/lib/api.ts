const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export type Status =
  | "PENDING" | "DOWNLOADING" | "SEPARATING_VOCALS" | "EXTRACTING_PITCH" | "VALIDATING" | "READY" | "FAILED";

export type Song = {
  id: string;
  title: string;
  source: "upload" | "youtube";
  status: Status;
  error: string | null;
  duration: number | null;
  quality: number | null;
};

export type Note = {
  start_time: number;
  end_time: number;
  frequency: number;
  midi_note: number;
  note_name: string;
  confidence: number;
};

export type Chart = {
  analysis_version: number;
  quality: number;
  notes: Note[];
  uncertain: { start_time: number; end_time: number }[];
  frames: { hop_seconds: number; midi: (number | null)[]; confidence: number[] };
};

export type LyricLine = { time: number; text: string };

export type Lyrics = {
  found: boolean;
  query: string;
  artist: string;
  title: string;
  lines: LyricLine[];
  plain: string;
  /** Whether the timing was matched to the singing in this recording. */
  aligned: boolean;
  /** Seconds to show lines later; negative is earlier. */
  offset: number;
};

export type AudioKind = "original" | "vocals" | "instrumental";

const LABELS: Record<Status, string> = {
  PENDING: "Waiting in line",
  DOWNLOADING: "Downloading",
  SEPARATING_VOCALS: "Separating the vocals",
  EXTRACTING_PITCH: "Finding the melody",
  VALIDATING: "Checking the result",
  READY: "Ready",
  FAILED: "Failed",
};

export const statusLabel = (status: Status) => LABELS[status];
export const isFinished = (status: Status) => status === "READY" || status === "FAILED";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API + path, init);
  } catch {
    throw new Error("Can't reach the karaoke server. Is it running?");
  }
  if (response.ok) return response.json();
  const body = await response.json().catch(() => null);
  throw new Error(
    typeof body?.detail === "string" ? body.detail : "The karaoke server had a problem. Please try again.",
  );
}

export const uploadSong = (file: File) =>
  request<Song>(`/songs/upload?filename=${encodeURIComponent(file.name)}`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
  });

const post = <T>(path: string, body: object) =>
  request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export const addYoutube = (url: string) => post<Song>("/songs/youtube", { url });
export const getLyrics = (id: string) => request<Lyrics>(`/songs/${id}/lyrics`);
export const searchLyrics = (id: string, query: string) => post<Lyrics>(`/songs/${id}/lyrics`, { query });
export const moveLyrics = (id: string, offset: number) => post<Lyrics>(`/songs/${id}/lyrics/offset`, { offset });

export const listSongs = () => request<Song[]>("/songs");
export const getSong = (id: string) => request<Song>(`/songs/${id}`);
export const retrySong = (id: string) => request<Song>(`/songs/${id}/retry`, { method: "POST" });
export const getChart = (id: string) => request<Chart>(`/songs/${id}/chart`);
export const audioUrl = (id: string, kind: AudioKind) => `${API}/songs/${id}/audio/${kind}`;
