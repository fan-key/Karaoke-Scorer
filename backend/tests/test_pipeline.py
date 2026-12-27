import shutil
import threading
import time

import numpy as np
import pytest
import soundfile as sf

from app import pipeline as pipeline_module
from app.notes import Chart
from app.pipeline import Pipeline
from app.sources import UserError, normalise
from app.store import Song, SongStore, Status
from synth import sing

ID = "a" * 64


@pytest.fixture
def store(tmp_path):
    return SongStore(tmp_path / "songs")


def upload(store, audio, song_id=ID):
    folder = store.folder(song_id)
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(audio, folder / "source.bin")
    return Song(id=song_id, title="Test", source="upload")


def record_statuses(store, monkeypatch):
    seen = []
    save = store.save

    def spy(song):
        if not seen or seen[-1] != song.status:
            seen.append(song.status)
        save(song)

    monkeypatch.setattr(store, "save", spy)
    return seen


def wait_for(store, song_id=ID, seconds=90):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        song = store.get(song_id)
        if song and song.status in (Status.READY, Status.FAILED):
            return song
        time.sleep(.02)
    raise AssertionError(f"still {store.get(song_id)}")


def test_upload_becomes_ready(store, wav, separations, monkeypatch):
    seen = record_statuses(store, monkeypatch)
    pipeline = Pipeline(store)
    pipeline.submit(upload(store, wav))
    pipeline.process(ID)

    assert seen == ["PENDING", "SEPARATING_VOCALS", "EXTRACTING_PITCH", "VALIDATING", "READY"]
    song = store.get(ID)
    chart = Chart.model_validate_json((store.folder(ID) / "chart.json").read_text())
    assert [n.midi_note for n in chart.notes] == [60, 64]
    assert song.quality == chart.quality > .8
    assert song.duration == pytest.approx(2, abs=.01) and song.processing_seconds > 0
    assert not list(store.folder(ID).glob("source.*"))


def test_youtube_downloads_first(store, wav, separations, monkeypatch):
    def download(video_id, folder):
        assert video_id == "dQw4w9WgXcQ"
        return shutil.copy(wav, folder / "source.wav"), "Real title"

    monkeypatch.setattr(pipeline_module, "download_youtube", download)
    seen = record_statuses(store, monkeypatch)
    pipeline = Pipeline(store)
    pipeline.submit(Song(id=ID, title="YouTube video", source="youtube", video_id="dQw4w9WgXcQ"))
    pipeline.process(ID)
    assert seen[:3] == ["PENDING", "DOWNLOADING", "SEPARATING_VOCALS"]
    assert store.get(ID).status == "READY" and store.get(ID).title == "Real title"


def test_same_song_is_processed_once(store, wav, monkeypatch):
    entered, release, runs = threading.Event(), threading.Event(), []

    def separate(master, vocals, instrumental):
        runs.append(1)
        entered.set()
        release.wait(10)
        shutil.copy(master, vocals)
        shutil.copy(master, instrumental)

    monkeypatch.setattr(pipeline_module, "separate", separate)
    pipeline = Pipeline(store)
    song = upload(store, wav)
    pipeline.submit(song)
    pipeline.submit(song)
    pipeline.start()
    assert entered.wait(10)
    assert pipeline.submit(song).status == "SEPARATING_VOCALS"
    release.set()
    assert wait_for(store).status == "READY"
    assert pipeline.submit(song).status == "READY"
    time.sleep(.1)
    assert store.get(ID).status == "READY" and len(runs) == 1


def test_old_analysis_is_redone_from_saved_audio(store, wav, separations):
    pipeline = Pipeline(store)
    pipeline.submit(upload(store, wav))
    pipeline.process(ID)
    old = store.get(ID)
    store.save(old.model_copy(update={"analysis_version": 0}))
    assert pipeline.submit(old).status == "PENDING"
    pipeline.process(ID)  # no source file any more: must use master.flac
    assert store.get(ID).status == "READY" and store.get(ID).analysis_version > 0


def test_interrupted_song_fails_then_retry_works(store, wav, separations):
    song = upload(store, wav)
    store.save(song.model_copy(update={"status": Status.SEPARATING_VOCALS}))
    pipeline = Pipeline(store)
    pipeline.start()
    assert store.get(ID).status == "FAILED"
    assert store.get(ID).error == "Processing was interrupted. Try again."
    assert pipeline.retry(ID).error is None
    assert wait_for(store).status == "READY"
    with pytest.raises(ValueError):
        pipeline.retry(ID)


def test_no_melody_fails(store, tmp_path, separations):
    sf.write(tmp_path / "silent.wav", np.zeros(44100), 22050)
    pipeline = Pipeline(store)
    pipeline.submit(upload(store, tmp_path / "silent.wav"))
    pipeline.process(ID)
    song = store.get(ID)
    assert (song.status, song.error) == ("FAILED", "No clear melody was found in this song.")


def test_faint_leakage_in_an_instrumental_is_not_a_melody(store, tmp_path, monkeypatch):
    def separate(master, vocals, instrumental):
        shutil.copy(master, instrumental)
        leak = sing([(60, 1.0), (64, 1.0)], sample_rate=44100) * .005
        sf.write(vocals, np.column_stack([leak, leak]), 44100, subtype="PCM_24")

    monkeypatch.setattr(pipeline_module, "separate", separate)
    sf.write(tmp_path / "band.wav", np.random.default_rng(0).normal(0, .2, 88200), 44100)
    pipeline = Pipeline(store)
    pipeline.submit(upload(store, tmp_path / "band.wav"))
    pipeline.process(ID)
    assert store.get(ID).error == "No clear melody was found in this song."


def test_charts_from_an_older_analysis_are_redone_at_startup(store, wav, separations):
    pipeline = Pipeline(store)
    pipeline.submit(upload(store, wav))
    pipeline.process(ID)
    store.save(store.get(ID).model_copy(update={"analysis_version": 0}))
    pipeline = Pipeline(store)
    pipeline.start()
    assert store.get(ID).analysis_version != 0 or store.get(ID).status != "READY"
    assert wait_for(store).analysis_version > 0


def test_duration_survives_a_crash_right_after_decoding(store, wav, separations):
    song = upload(store, wav)
    normalise(wav, store.folder(ID) / "master.flac")
    pipeline = Pipeline(store)
    pipeline.submit(song)
    pipeline.process(ID)
    assert store.get(ID).duration == pytest.approx(2, abs=.01)


@pytest.mark.parametrize("error,shown", [
    (UserError("Plain reason."), "Plain reason."),
    (RuntimeError("secret detail"), "Something went wrong while processing this song."),
])
def test_error_is_explained_and_worker_continues(store, wav, monkeypatch, caplog, error, shown):
    def separate(master, vocals, instrumental):
        if ID in str(master):
            raise error
        shutil.copy(master, vocals)
        shutil.copy(master, instrumental)

    monkeypatch.setattr(pipeline_module, "separate", separate)
    pipeline = Pipeline(store)
    pipeline.start()
    pipeline.submit(upload(store, wav))
    pipeline.submit(upload(store, wav, "b" * 64))
    assert wait_for(store).error == shown
    assert ("secret detail" in caplog.text) == isinstance(error, RuntimeError)
    assert wait_for(store, "b" * 64).status == "READY"


@pytest.mark.slow
def test_real_pipeline(store, tmp_path):
    voice = sing([(60, 1.0), (64, 1.0), (67, 1.0)], sample_rate=44100, vibrato_semitones=.3)
    noise = np.random.default_rng(0).normal(0, .005, len(voice))
    sf.write(tmp_path / "song.wav", voice + noise, 44100)
    pipeline = Pipeline(store)
    pipeline.submit(upload(store, tmp_path / "song.wav"))
    pipeline.process(ID)
    song = store.get(ID)
    assert song.status == "READY", song.error
    chart = Chart.model_validate_json((store.folder(ID) / "chart.json").read_text())
    assert [n.midi_note for n in chart.notes] == [60, 64, 67]
