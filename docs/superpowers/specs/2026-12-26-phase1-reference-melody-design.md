# Phase 1: Song in, reference melody out

Status: approved 2026-12-27. Items marked **(call)** were chosen by Claude, not stated by the user.

## Intent

The full product scores ordinary singers against the real melody of a song, with no hand-made charts.
Phase 1 proves the part everything else depends on: getting a trustworthy, timestamped lead melody out of a normal recording.
If the charts are poor, scoring built on them is meaningless, so this comes first and alone.

## Goals

- Add a song by uploading an audio file or pasting a YouTube link.
- Separate vocals and instrumental, extract the melody as notes, and show it.
- Mark uncertain sections instead of presenting them as accurate.
- Let a person check the chart by ear against the audio.
- Never process the same song twice for the same analysis version.

## Non-goals

Microphone, scoring, search, lyrics, accounts, history, chart editing, PostgreSQL, deployment.

## Anti-goals

- Fake or placeholder analysis results anywhere.
- A chart that looks confident where the detector was guessing.
- Audio and chart drifting apart in time.

## Constraints

- Windows 11, Python 3.11, Node 20, GTX 1660 Ti Max-Q with 6 GB. Must fall back to CPU.
- FFmpeg is missing. Use the copy bundled with the `imageio-ffmpeg` Python package.
- yt-dlp needs a JavaScript runtime for YouTube. Its Node minimum is 22, so use Deno, installed through yt-dlp's Python package.
- Demucs gets only important bug fixes, one reason to keep separation swappable.
- The newest librosa needs Python 3.13. Pin the newest version that supports 3.11.

## Song sources

User decision: uploaded files or a YouTube link.

This replaces the original brief's "authorized providers only" rule for YouTube.
Downloading from YouTube is against its terms of service unless YouTube or the rights holder permits it.
It is a reasonable risk to weigh for private use and a serious one for a public site.
YouTube import is therefore its own module behind one setting, `YOUTUBE_ENABLED`, on by default for local use **(call)**.
It handles ordinary public videos only: no DRM circumvention, account cookies or private videos.

## Approaches

**Where processing runs**
1. *Chosen:* our own FastAPI service on this PC, using its GPU. Free and private; limited to one song at a time.
2. Hosted separation API. Less setup, but paid, and audio leaves the machine.
3. In the browser. No server, but too slow and memory-hungry for full songs.

**Pitch detection**
1. *Chosen:* pYIN on the isolated vocals. Already in librosa and gives a voicing probability per frame.
2. CREPE. Possibly stronger on difficult vocals, but another neural model to run. It is the replacement if real songs show pYIN is not good enough.

**Storage**
1. *Chosen:* one folder per song with audio and JSON. Easy to inspect, nothing to install.
2. PostgreSQL now. Not useful until there are sessions to query; planned for Phase 4.

## What the user sees

**Home:** a file drop area, a YouTube link field, and a list of songs already added with their status.

**Song page while processing:** the current step, using DOWNLOADING (YouTube only), SEPARATING_VOCALS, EXTRACTING_PITCH, VALIDATING. PENDING when waiting behind another song. FAILED shows a plain reason and a Retry button.

**Song page when ready:**

```
 Song title                          Melody confidence: 87%
 [Play]  0:42 ----o------------ 3:51   (Original) (Vocals) (Instrumental)

 E4 |            =====          |
 D4 |      ====                 |  ====
 C4 | ====             ??????   |
    +---------------------------|---------------> time
                             playhead
 ==== detected note    ???? uncertain
```

- The chart scrolls with playback; clicking it seeks.
- Switching between the three tracks keeps the position.
- Hovering a note shows its name, times and confidence.
- Dark interface, green reference notes. Uncertain sections differ by pattern as well as colour.

## Pipeline

1. **Accept.** Upload: stream to disk with a size limit and verify it really is decodable audio. YouTube: accept only YouTube hosts, extract the video ID, ignore playlists, check duration before downloading.
2. **Limits (call):** 100 MB and 15 minutes.
3. **Identify.** Song ID is the SHA-256 of the uploaded bytes, or of the YouTube video ID (IDs are case-sensitive, Windows folders are not). A ready result with the current analysis version is returned immediately.
4. **Normalise.** FFmpeg decodes to one 44.1 kHz stereo master. Every later file derives from it, so all share one timeline.
5. **Separate.** Demucs `htdemucs` in two-stem mode. On GPU memory exhaustion, retry on CPU.
6. **Extract pitch.** pYIN on mono vocals, range C2 to C6, producing time, frequency, MIDI, confidence and voiced flag per frame.
7. **Clean up.** Drop low-confidence frames, smooth isolated spikes, correct brief octave jumps that return, group stable frames into notes, discard fragments too short to be notes.
8. **Mark uncertainty.** Where the vocal stem has clear energy but pitch confidence is low, record an uncertain section.
9. **Validate.** Quality is the share of vocal-active time covered by confident notes. No usable notes means FAILED with an explanation. Low quality means READY with a visible warning.

Audio is stored as FLAC, not MP3 **(call)**: MP3 loses quality and adds a small timing offset, which matters when scoring timing. YouTube audio is converted straight to it.

One background worker processes one song at a time because the GPU has 6 GB **(call)**. A job interrupted by a restart becomes FAILED with Retry.

## API

| Request | Result |
|---|---|
| `POST /songs/upload?filename=` (file as request body) | song |
| `POST /songs/youtube` (`url`) | song |
| `GET /songs` | list of songs |
| `GET /songs/{id}` | title, source, duration, status, error, quality |
| `POST /songs/{id}/retry` | song, valid only when FAILED |
| `GET /songs/{id}/chart` | chart, only when READY |
| `GET /songs/{id}/audio/{original\|vocals\|instrumental}` | FLAC with range support for seeking |

The page polls `GET /songs/{id}` while processing. Song IDs are validated before touching the file system.

Chart:

```json
{
  "analysis_version": 1,
  "quality": 0.87,
  "notes": [
    {"start_time": 1.20, "end_time": 1.65, "frequency": 261.63,
     "midi_note": 60, "note_name": "C4", "confidence": 0.96}
  ],
  "uncertain": [{"start_time": 14.2, "end_time": 16.0}],
  "frames": {"hop_seconds": 0.0116, "midi": [60.02, null], "confidence": [0.97, 0.12]}
}
```

`midi_note` is the nearest whole note; `frequency` is the median actually sung. `frames` keeps the raw curve for later scoring and vibrato.
The brief's separate per-note `timestamp` is omitted because `start_time` already carries it **(call)**.

## Structure

- `backend/`: FastAPI routes, song storage, worker, and separate modules for sources, separation, pitch detection and note building. Separation and pitch detection are plain functions, so replacing one means replacing one module.
- `frontend/`: Next.js, TypeScript, Tailwind. Canvas chart, driven by the audio element's own playback position.

## Errors the user can meet

Unsupported or corrupt file; too large or too long; invalid link; video private, removed, blocked or age-restricted; YouTube import broken or disabled; separation failure; no clear melody found. Each has its own plain message. Technical detail goes to the server log.

## Proof it works

Automated:
- Generated melodies with known notes: correct note, within 50 cents, starts and ends within 60 ms.
- Silence and noise produce no confident notes.
- A brief octave error is corrected; a real sung octave leap is kept.
- Adding the same song twice processes it once.
- Bad files, bad links and unsafe IDs are rejected.
- One test runs the real pipeline end to end, including Demucs.

By measurement, not by ear (changed 2026-12-27, the user cannot judge pitch by listening): notes are compared with expert annotations on recordings held back from tuning. Results are in the README. Pitch detection is CREPE, which replaced pYIN after it did better on real songs.

## Known risks

- Harmonies, backing vocals and heavy reverb may produce wrong notes. Confidence marking reduces this but cannot catch a harmony detected confidently.
- YouTube changes often break downloads. Updating yt-dlp is the usual fix; uploading always remains available.
- Speed on this GPU is unmeasured. Record processing time per song.

## Left to the builder

Thresholds for confidence, note grouping and minimum note length, tuned against the tests and real songs. Visual detail within the direction above.
