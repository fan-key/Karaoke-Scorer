# Phase 1 Reference Melody Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn an uploaded audio file or YouTube link into an inspectable, timestamped lead-melody chart.

**Architecture:** A local FastAPI service stores each song in its own folder and processes songs one at a time in a background thread: acquire, normalise, separate, detect pitch, build notes, validate. A Next.js app adds songs, polls status, and draws the chart on a canvas synchronised to an audio element.

**Tech Stack:** Python 3.11, FastAPI, PyTorch, Demucs, librosa pYIN, yt-dlp, pytest; Next.js, TypeScript, Tailwind, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-26-phase1-reference-melody-design.md`

## Global Constraints

- Windows 11, Python 3.11, Node 20, 6 GB GPU with CPU fallback. Paths contain spaces: pass subprocess arguments as lists, never through a shell.
- Python pins: `librosa>=0.11,<1` (1.x needs Python 3.12+), `demucs==4.1.0`, `yt-dlp[default,deno]`, `imageio-ffmpeg`. Install `torch==2.14.1` from `https://download.pytorch.org/whl/cu126`.
- `vitest@^3`: version 5 does not support Node 20.
- FFmpeg comes from `imageio_ffmpeg.get_ffmpeg_exe()` and Deno from the yt-dlp extra. No system installs. There is no `ffprobe`, so use no yt-dlp postprocessors.
- Limits: 100 MB, 15 minutes. `YOUTUBE_ENABLED` defaults to on. No cookies, DRM circumvention or private videos.
- Backend listens on `127.0.0.1:8000`; CORS allows only `http://localhost:3000`.
- Stored audio is 44.1 kHz FLAC, all derived from one stereo master.
- Statuses: `PENDING, DOWNLOADING, SEPARATING_VOCALS, EXTRACTING_PITCH, VALIDATING, READY, FAILED`.
- No fake analysis output. Tests may stub stages; the app may not.
- Tests needing Demucs or the network are marked `slow` or `network`. Run fast tests, frontend tests and the slow test as concurrent commands, but never two GPU jobs at once.

## Review Focus

- A YouTube link copied from a playlist, share button, Short or with a timestamp: that one video is added (Task 4).
- The same song added again while still processing: one song, one job (Task 5).
- The backend stopped mid-song: after restart it shows FAILED, and Retry completes it (Task 5).
- An instrumental or silent track: FAILED with "no clear melody", never an empty READY chart (Task 5).
- Filenames with non-English characters, quotes or emoji: accepted, title shown intact (Task 6).

## Files

```
backend/
  requirements.txt  pytest.ini
  app/
    pitch.py        audio -> pitch frames
    notes.py        pitch frames -> chart
    separation.py   master -> vocals + instrumental
    sources.py      YouTube, decoding, normalising
    store.py        song records and folders
    pipeline.py     stage order and background worker
    main.py         HTTP routes
  tests/            one test file per module, synth.py for generated audio
frontend/
  app/page.tsx                 add and list songs
  app/songs/[id]/page.tsx      progress, player, chart
  components/PitchChart.tsx    canvas drawing and pointer input
  lib/api.ts                   types and requests
  lib/chart.ts                 pure geometry
README.md  .gitignore
```

---

### Task 1: Pitch detection

**Files:** Create `.gitignore`, `backend/requirements.txt`, `backend/pytest.ini`, `backend/app/__init__.py`, `backend/app/pitch.py`, `backend/tests/synth.py`, `backend/tests/test_pitch.py`

**Interfaces:**
- Produces: `Frames` frozen dataclass with `hop_seconds: float`, `midi: np.ndarray` (NaN when unvoiced), `confidence: np.ndarray` (0 to 1), `level_db: np.ndarray` (RMS relative to the track's peak); all arrays equal length.
- Produces: `detect_pitch(audio: np.ndarray, sample_rate: int) -> Frames` for mono float audio.
- Produces for tests: `synth.sing(notes: list[tuple[int | None, float]], sample_rate=22050, vibrato_semitones=0.0) -> np.ndarray`. Each pair is MIDI note (None for silence) and seconds. Tones use several harmonics, continuous phase and 5 ms fades.

- [ ] **Step 1:** Run `git init`. Ignore `backend/.venv`, `backend/data`, `node_modules`, `.next`, `__pycache__`. Commit the existing `docs/`.
- [ ] **Step 2:** Create `backend/.venv`, write requirements, install torch from the cu126 index and then the requirements. Verify `torch.cuda.is_available()` prints `True`. If it does not, record that and continue on CPU.
- [ ] **Step 3:** Write failing tests:

```python
@pytest.mark.parametrize("note", [40, 60, 76])
def test_steady_note(note):
    f = detect_pitch(sing([(note, 1.0)]), 22050)
    voiced = f.midi[~np.isnan(f.midi)]
    assert len(voiced) > 0.8 * len(f.midi)
    assert abs(np.median(voiced) - note) < 0.5

def test_silence_is_unvoiced():
    f = detect_pitch(np.zeros(22050, dtype=np.float32), 22050)
    assert np.isnan(f.midi).all() and np.isfinite(f.level_db).all()

def test_hop_is_independent_of_input_rate():
    f = detect_pitch(sing([(60, 1.0)], sample_rate=44100), 44100)
    assert f.hop_seconds == pytest.approx(256 / 22050)
    assert len(f.midi) == len(f.confidence) == len(f.level_db)
```

- [ ] **Step 4:** Run `python -m pytest tests/test_pitch.py`; expect import failure.
- [ ] **Step 5:** Implement: resample to 22050 Hz, `librosa.pyin` with C2 to C6, frame 2048, hop 256; RMS uses the same frame and hop. Confidence is pYIN's voiced probability.
- [ ] **Step 6:** Run again; expect PASS. Commit.

### Task 2: Notes, uncertainty and quality

**Files:** Create `backend/app/notes.py`, `backend/tests/test_notes.py`

**Interfaces:**
- Consumes: `Frames`, `detect_pitch`, `sing`.
- Produces: Pydantic models `Note(start_time, end_time, frequency, midi_note: int, note_name, confidence)`, `Uncertain(start_time, end_time)`, `ChartFrames(hop_seconds, midi: list[float | None], confidence: list[float])`, `Chart(analysis_version: int, quality: float, notes, uncertain, frames)`.
- Produces: `ANALYSIS_VERSION = 1`, `build_chart(frames: Frames) -> Chart`. No melody gives `notes == []` and `quality == 0`.

- [ ] **Step 1:** Write failing tests. `chart(x)` means `build_chart(detect_pitch(x, 22050))`; `frames(...)` builds `Frames` directly.

```python
def test_melody_notes_and_timing():
    c = chart(sing([(60, .5), (None, .2), (62, .5), (64, .5)]))
    assert [n.midi_note for n in c.notes] == [60, 62, 64]
    assert [n.note_name for n in c.notes] == ["C4", "D4", "E4"]
    for n, (s, e) in zip(c.notes, [(0, .5), (.7, 1.2), (1.2, 1.7)]):
        assert abs(n.start_time - s) <= .06 and abs(n.end_time - e) <= .06

def test_vibrato_is_one_note():
    assert [n.midi_note for n in chart(sing([(60, 1.5)], vibrato_semitones=.8)).notes] == [60]

def test_brief_octave_error_corrected():      # 60 x40 frames, 72 x8, 60 x40
    assert [n.midi_note for n in build_chart(frames([60]*40 + [72]*8 + [60]*40)).notes] == [60]

def test_real_octave_leap_kept():
    assert [n.midi_note for n in build_chart(frames([60]*40 + [72]*40 + [60]*40)).notes] == [60, 72, 60]

def test_repeated_note_split_by_gap():
    assert len(chart(sing([(60, .4), (None, .15), (60, .4)])).notes) == 2

def test_loud_low_confidence_is_uncertain():  # 1 s confident, 1 s loud at confidence .1
    c = build_chart(low_confidence_second_half())
    assert len(c.uncertain) == 1 and c.uncertain[0].start_time == pytest.approx(1, abs=.06)
    assert c.quality == pytest.approx(.5, abs=.06)

def test_silence_and_noise_have_no_notes():
    noise = np.random.default_rng(0).normal(0, .1, 44100).astype(np.float32)
    assert chart(np.zeros(44100, dtype=np.float32)).notes == [] and chart(noise).notes == []

def test_chart_is_valid_json():               # NaN must become null
    assert "NaN" not in chart(sing([(60, .3), (None, .3)])).model_dump_json()
```

- [ ] **Step 2:** Run `python -m pytest tests/test_notes.py`; expect import failure.
- [ ] **Step 3:** Implement in this order. Values are named constants and starting points for Task 9.
  1. Vocal-active: `level_db > -40`. Confident: active, voiced, confidence at least 0.5.
  2. Shift a run of at most 150 ms by an octave when it sits 11 to 13 semitones from both neighbours and those agree within 1 semitone.
  3. Median-filter confident pitch over 5 frames, never across unvoiced gaps.
  4. End a note at a gap of 50 ms or more. Start a new one when pitch stays at least 0.8 semitones from the current note's median for 80 ms, back-dated to the first deviating frame.
  5. Drop notes under 100 ms. `midi_note` is the rounded median; `frequency` is the median sung; `confidence` is the mean.
  6. Uncertain: active frames outside every note, joined across gaps under 100 ms, kept from 300 ms.
  7. Quality: active frames inside notes divided by active frames.
- [ ] **Step 4:** Run again; expect PASS. Commit.

### Task 3: Vocal separation

**Files:** Create `backend/app/separation.py`, `backend/tests/test_separation.py`

**Interfaces:**
- Produces: `separate(master: Path, vocals: Path, instrumental: Path) -> None`, writing FLAC with exactly the master's sample rate and length.

- [ ] **Step 1:** Write failing tests:
  - `test_out_of_memory_retries_on_cpu`: stub internal `_run(audio, device)` to raise `torch.cuda.OutOfMemoryError` for `"cuda"`, with CUDA reported available; assert devices tried are `["cuda", "cpu"]` and both files exist.
  - `test_real_separation_keeps_timeline` (`slow`): 5 s of `sing` plus noise at 44.1 kHz; assert both outputs have the master's frame count and rate, and that vocals + instrumental are finite and not silent.
- [ ] **Step 2:** Run them; expect import failure.
- [ ] **Step 3:** Implement with `demucs.api.Separator(model="htdemucs").separate_tensor`. Instrumental is the sum of all non-vocal stems. Pad or trim to master length. Prevent clipping by scaling both stems by the same factor. Release the model and call `torch.cuda.empty_cache()` before a CPU retry.
- [ ] **Step 4:** Run fast and slow tests; expect PASS. The first slow run downloads the model. Commit.

### Task 4: Sources

**Files:** Create `backend/app/sources.py`, `backend/tests/test_sources.py`

**Interfaces:**
- Produces: `UserError(Exception)`, whose text is safe to show to users.
- Produces: `MAX_BYTES = 100 * 1024 * 1024`, `MAX_SECONDS = 900`.
- Produces: `parse_youtube_id(url: str) -> str`, `download_youtube(video_id: str, folder: Path) -> tuple[Path, str]` (file and title), `check_audio(path: Path) -> None`, `normalise(src: Path, dst: Path) -> float` (seconds).

- [ ] **Step 1:** Write failing tests:

```python
@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL123&index=4",
    "https://youtu.be/dQw4w9WgXcQ?si=abc&t=42", "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
    "https://music.youtube.com/watch?v=dQw4w9WgXcQ", "https://www.youtube.com/shorts/dQw4w9WgXcQ",
    "youtube.com/live/dQw4w9WgXcQ", "  https://www.youtube.com/embed/dQw4w9WgXcQ "])
def test_accepts(url): assert parse_youtube_id(url) == "dQw4w9WgXcQ"

@pytest.mark.parametrize("url", ["", "hello", "https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ",
    "file:///c:/x", "http://127.0.0.1/watch?v=dQw4w9WgXcQ",
    "https://www.youtube.com/playlist?list=PL123", "https://youtu.be/short"])
def test_rejects(url):
    with pytest.raises(UserError): parse_youtube_id(url)
```

  Also: a WAV normalises to 44.1 kHz stereo with duration within 1 ms; text renamed `.mp3` is rejected; an `.m3u8` or FFmpeg concat file pointing at a real local WAV is rejected; audio over the limit is rejected (lower `MAX_SECONDS` in the test) and leaves no `dst`; with `yt_dlp.YoutubeDL` stubbed, over-long and live videos are rejected before download, and private, age-restricted and unknown errors give distinct plain messages. One `network` test downloads a short, openly licensed video.
- [ ] **Step 2:** Run them; expect import failure.
- [ ] **Step 3:** Implement. FFmpeg uses `-nostdin -vn`, `-protocol_whitelist file` and a `-format_whitelist` of common audio containers (mp3, flac, wav, ogg, aac, aiff, mov/mp4/m4a, matroska/webm), so an upload cannot reference other files. Stop decoding just past the limit and then reject. Write to a temporary name and use `os.replace`. yt-dlp uses `noplaylist`, `format: bestaudio/best`, `max_filesize`; read info first and check duration and live state before downloading.
- [ ] **Step 4:** Run fast and network tests as concurrent commands; expect PASS. If YouTube refuses the download, report the exact error rather than skipping. Commit.

### Task 5: Store and pipeline

**Files:** Create `backend/app/store.py`, `backend/app/pipeline.py`, `backend/tests/test_store.py`, `backend/tests/test_pipeline.py`

**Interfaces:**
- Consumes: everything produced by Tasks 1 to 4.
- Produces: `Status` string enum; Pydantic `Song(id, title, source: Literal["upload","youtube"], video_id: str | None, status, error: str | None, duration: float | None, quality: float | None, analysis_version: int | None, processing_seconds: float | None, created_at: datetime)`.
- Produces: `song_id_for_video(video_id) -> str`, the SHA-256 of `"youtube:" + video_id`. Raw video IDs are case-sensitive but Windows folders are not, so two videos could otherwise collide.
- Produces: `SongStore(root: Path)` with `folder(song_id) -> Path` (raises `ValueError` unless 64 lowercase hex), `get(song_id) -> Song | None`, `list() -> list[Song]` newest first, `save(song) -> None` (atomic).
- Produces: `Pipeline(store)` with `start()`, `submit(song: Song) -> Song`, `retry(song_id) -> Song` (raises `ValueError` unless FAILED), `process(song_id) -> None`.
- Folder contents: `song.json`, `source.*`, `master.flac`, `vocals.flac`, `instrumental.flac`, `chart.json`.

- [ ] **Step 1:** Write failing tests with separation and downloading stubbed (the vocal stub copies the master):
  - `folder` rejects `"../x"`, `""`, uppercase hex and 63 characters.
  - Upload goes through the exact status order without DOWNLOADING; YouTube includes it.
  - READY has a parseable chart, quality, duration and processing time, and `source.*` is gone.
  - Submitting an existing song while PENDING, mid-process or READY returns it and runs separation once in total.
  - Submitting a FAILED song, or a READY one with an older `analysis_version`, queues it again; the latter reuses `master.flac`.
  - `start()` turns a song left in SEPARATING_VOCALS into FAILED with "Processing was interrupted. Try again."; `retry` then reaches READY.
  - Silent audio ends FAILED with "No clear melody was found in this song."
  - A `UserError` shows its own text; any other exception shows "Something went wrong while processing this song." and is logged with a traceback. The worker then processes the next song.
- [ ] **Step 2:** Run them; expect import failure.
- [ ] **Step 3:** Implement with one daemon thread and `queue.Queue`; a lock covers `submit` and `retry`. `process` skips acquisition if `master.flac` exists, otherwise uses `source.*` or downloads. Write `chart.json` atomically before setting READY.
- [ ] **Step 4:** Add one `slow` test running the real pipeline on a generated voice over quiet noise, asserting it ends READY, or FAILED only with the no-melody message. Demucs may not treat a synthetic tone as a voice, so note accuracy is judged in Task 9.
- [ ] **Step 5:** Run fast and slow tests as concurrent commands; expect PASS. Commit.

### Task 6: HTTP API

**Files:** Create `backend/app/main.py`, `backend/tests/test_api.py`

**Interfaces:**
- Consumes: `SongStore`, `Pipeline`, `sources`.
- Produces: `create_app(data_dir: Path) -> FastAPI` and `app`. Routes as in the spec, with `POST /songs/upload?filename=...` taking the raw file as the request body, so the size limit applies while streaming. `POST /songs/youtube` takes `{"url": "..."}`.
- Errors are `{"detail": "<plain message>"}`: 400 bad input, 403 YouTube disabled, 404 unknown or malformed ID, 409 not ready or not retryable, 413 too large.

- [ ] **Step 1:** Write failing `TestClient` tests with separation stubbed: upload to READY to chart; the ID equals the file's SHA-256; oversized upload gives 413 and leaves no temporary file; non-audio gives 400; filename `Señorita "live" 🎤 夜.mp3` gives that title without the extension; `YOUTUBE_ENABLED=0` gives 403; chart before READY gives 409; `Range: bytes=0-99` on audio gives 206 with 100 bytes; an audio kind outside the three names is rejected; a foreign origin gets no CORS header.
- [ ] **Step 2:** Run them; expect import failure.
- [ ] **Step 3:** Implement. Stream to a temporary file in the data folder while hashing, call `check_audio`, then move it into the song folder only if the song needs processing. Always remove the temporary file. Serve audio with `FileResponse`. Run blocking work off the event loop. Start the pipeline in the app lifespan.
- [ ] **Step 4:** Run the full fast suite; expect PASS. Commit.

### Task 7: Add songs and show progress

**Files:** Scaffold `frontend/` (Next.js 16, App Router, TypeScript, Tailwind, no `src`); create `lib/api.ts`, `lib/api.test.ts`, `app/page.tsx`, `app/songs/[id]/page.tsx`

**Interfaces:**
- Produces: types `Song`, `Chart`, `Note`, `Status` matching the backend; `uploadSong(file: File)`, `addYoutube(url: string)`, `listSongs()`, `getSong(id)`, `retrySong(id)`, `getChart(id)`, `audioUrl(id, kind)`, `isFinished(status)`, `statusLabel(status)`. Failed requests throw `Error` with the backend's `detail`, or "Can't reach the karaoke server. Is it running?" on network failure.

- [ ] **Step 1:** Write failing Vitest tests: error detail is surfaced; network failure gives the exact message; the filename is URL-encoded; only READY and FAILED are finished; every status has a label.
- [ ] **Step 2:** Implement `lib/api.ts`; run `npx vitest run`; expect PASS.
- [ ] **Step 3:** Build Home: keyboard-accessible file picker that also accepts drops, YouTube field, song list with status, errors in a `role="alert"`. Adding a song opens its page.
- [ ] **Step 4:** Build the processing view: poll every 2 s until finished, show the steps with the current one marked in a live region, and show the FAILED reason with Retry.
- [ ] **Step 5:** Run type check, lint, tests and build, concurrently where independent. With both servers running, verify in a browser: upload, bad file, bad link, Retry. Commit.

### Task 8: Player and melody chart

**Files:** Create `frontend/lib/chart.ts`, `lib/chart.test.ts`, `components/PitchChart.tsx`; modify `app/songs/[id]/page.tsx`

**Interfaces:**
- Produces: `View { startTime; seconds; width; height; minMidi; maxMidi }`, `timeToX(t, view)`, `xToTime(x, view)`, `midiToY(midi, view)`, `midiRange(notes): [number, number]` (2 semitones of padding, at least 12 wide), `noteAt(x, y, notes, view): Note | null`.
- Produces: `<PitchChart chart currentTime={() => number} duration onSeek={(t) => void} />`.

- [ ] **Step 1:** Write failing tests: `xToTime` reverses `timeToX`; a higher note has a smaller y; `midiRange` for one note and for none is valid; `noteAt` hits inside and misses outside.
- [ ] **Step 2:** Implement; run `npx vitest run`; expect PASS.
- [ ] **Step 3:** Build the canvas: 12 s window with the playhead at one third, drawn by `requestAnimationFrame` reading `audio.currentTime`, scaled for device pixel ratio. Green bars for notes, thin line for raw pitch, hatched labelled bands for uncertain sections, note names on the axis. Click seeks; hover shows name, times and confidence.
- [ ] **Step 4:** Build the player: play/pause, labelled seek slider, volume, and Original / Vocals / Instrumental. Switching restores position and play state after `loadedmetadata`. Show melody confidence, with a visible warning below 60%.
- [ ] **Step 5:** Run type check, lint, tests and build. In a browser verify playing, seeking by chart and slider, switching mid-song, pausing and hover. Commit.

### Task 9: Prove it on real songs

**Files:** Create `README.md`; modify `backend/app/notes.py` constants and tests only if evidence calls for it

- [ ] **Step 1:** Write README: setup, both start commands, test commands, `YOUTUBE_ENABLED`, updating yt-dlp, the YouTube terms note, known limits.
- [ ] **Step 2:** Get at least three real songs from the user, one with harmonies. Process each and record duration, processing time, quality, note count and uncertain time.
- [ ] **Step 3:** The user plays each chart against the vocals and reports wrong passages. Inspect `frames` there and tune constants, rerunning all note tests after each change. Raise `ANALYSIS_VERSION` when output changes.
- [ ] **Step 4:** If wrong notes persist where pYIN itself is wrong, not the note grouping, stop and propose trying CREPE.
- [ ] **Step 5:** Run every suite once more. Add measured results and remaining limits to the README. Commit. Phase 1 is complete only when the user agrees the charts follow the lead melody.
