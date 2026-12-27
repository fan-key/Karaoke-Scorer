"""Processes songs one at a time, because the GPU only has room for one."""
import logging
import os
import threading
import time
from pathlib import Path
from queue import Queue

import soundfile as sf

from app.notes import ANALYSIS_VERSION, build_chart
from app.octaves import steady_octaves
from app.pitch import detect_pitch
from app.separation import separate
from app.sources import UserError, download_youtube, normalise
from app.store import Song, SongStore, Status, write_atomic

log = logging.getLogger(__name__)

FINISHED = (Status.READY, Status.FAILED)


class Pipeline:
    def __init__(self, store: SongStore):
        self.store = store
        self.queue: Queue[str] = Queue()
        self.lock = threading.Lock()

    def start(self) -> None:
        for song in self.store.list():
            if song.status not in FINISHED and song.id not in self.queue.queue:
                song.status, song.error = Status.FAILED, "Processing was interrupted. Try again."
                self.store.save(song)
            elif song.status == Status.READY and self._needs_processing(song):
                self._enqueue(song)
        threading.Thread(target=self._work, daemon=True).start()

    def submit(self, song: Song, upload: Path | None = None) -> Song:
        """Queue a song unless it is already done or on its way. Takes over `upload` if queued."""
        with self.lock:
            existing = self.store.get(song.id)
            if existing and not self._needs_processing(existing):
                return existing
            if upload:
                self.store.folder(song.id).mkdir(exist_ok=True)
                os.replace(upload, self.store.folder(song.id) / "source.bin")
            return self._enqueue(existing or song)

    def _needs_processing(self, song: Song) -> bool:
        outdated = song.status == Status.READY and song.analysis_version != ANALYSIS_VERSION
        return song.status == Status.FAILED or outdated

    def retry(self, song_id: str) -> Song:
        with self.lock:
            song = self.store.get(song_id)
            if song is None or song.status != Status.FAILED:
                raise ValueError("only failed songs can be retried")
            return self._enqueue(song)

    def _enqueue(self, song: Song) -> Song:
        song = song.model_copy(update={"status": Status.PENDING, "error": None})
        self.store.save(song)
        self.queue.put(song.id)
        return song

    def _work(self) -> None:
        while True:
            song_id = self.queue.get()
            try:
                self.process(song_id)
            except Exception:
                log.exception("Could not record the result for song %s", song_id)

    def process(self, song_id: str) -> None:
        song = self.store.get(song_id)
        started = time.monotonic()
        try:
            self._analyse(song)
            song.status = Status.READY
        except UserError as e:
            song.status, song.error = Status.FAILED, str(e)
        except Exception:
            log.exception("Processing failed for song %s", song_id)
            song.status, song.error = Status.FAILED, "Something went wrong while processing this song."
        song.processing_seconds = round(time.monotonic() - started, 1) or 0.1
        self.store.save(song)

    def _analyse(self, song: Song) -> None:
        folder = self.store.folder(song.id)
        master, vocals = folder / "master.flac", folder / "vocals.flac"

        def enter(status: Status) -> None:
            song.status = status
            self.store.save(song)

        if not master.exists():
            if song.source == "youtube":
                enter(Status.DOWNLOADING)
                source, song.title = download_youtube(song.video_id, folder)
                self.store.save(song)
            else:
                source = folder / "source.bin"
            normalise(source, master)
        song.duration = sf.info(master).duration
        for leftover in folder.glob("source.*"):
            leftover.unlink()

        enter(Status.SEPARATING_VOCALS)
        separate(master, vocals, folder / "instrumental.flac")

        enter(Status.EXTRACTING_PITCH)
        audio, sample_rate = sf.read(vocals, dtype="float32")
        mix, _ = sf.read(master, dtype="float32")
        voice = audio.mean(axis=1)
        frames = detect_pitch(voice, sample_rate, mix.mean(axis=1))

        enter(Status.VALIDATING)
        chart = build_chart(frames)
        if not chart.notes:
            raise UserError("No clear melody was found in this song.")
        steady_octaves(chart, voice, sample_rate)
        write_atomic(folder / "chart.json", chart.model_dump_json())
        song.quality, song.analysis_version = chart.quality, ANALYSIS_VERSION
