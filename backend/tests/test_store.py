import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.store import Song, SongStore, song_id_for_video

A, B = "a" * 64, "b" * 64


@pytest.mark.parametrize("song_id", ["../x", "", "A" * 64, "a" * 63, "a" * 64 + "\n"])
def test_rejects_unsafe_ids(tmp_path, song_id):
    with pytest.raises(ValueError):
        SongStore(tmp_path).folder(song_id)


def test_lists_newest_first(tmp_path):
    store = SongStore(tmp_path)
    store.save(Song(id=A, title="old", source="upload", created_at="2026-01-01T00:00:00Z"))
    store.save(Song(id=B, title="new", source="upload", created_at="2026-02-01T00:00:00Z"))
    (tmp_path / "incoming.tmp").touch()
    assert [s.title for s in store.list()] == ["new", "old"]
    assert store.get(A).title == "old" and store.get("c" * 64) is None


def test_video_ids_differing_only_in_case_do_not_collide():
    a, b = song_id_for_video("dQw4w9WgXcQ"), song_id_for_video("dQw4w9WgXcq")
    assert a.lower() != b.lower()


def test_saving_while_the_page_polls(tmp_path):
    """Windows refuses to replace a file that is open for reading."""
    store = SongStore(tmp_path)
    song = Song(id=A, title="x", source="upload")
    store.save(song)
    done = threading.Event()

    def poll():
        while not done.is_set():
            assert store.get(A).title == "x"
            assert len(store.list()) == 1

    with ThreadPoolExecutor(3) as pool:
        readers = [pool.submit(poll) for _ in range(3)]
        try:
            for _ in range(300):
                store.save(song)
        finally:
            done.set()
        for reader in readers:
            reader.result()


def test_save_survives_another_program_briefly_holding_the_file(tmp_path):
    store = SongStore(tmp_path)
    song = Song(id=A, title="x", source="upload")
    store.save(song)
    held = open(tmp_path / A / "song.json")
    threading.Timer(.2, held.close).start()
    store.save(song)


def test_one_damaged_record_does_not_hide_the_others(tmp_path):
    store = SongStore(tmp_path)
    store.save(Song(id=A, title="fine", source="upload"))
    store.save(Song(id=B, title="damaged", source="upload"))
    (tmp_path / B / "song.json").write_text("")
    assert [s.title for s in store.list()] == ["fine"]
    assert store.get(B) is None  # so adding the song again repairs it
