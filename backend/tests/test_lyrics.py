import httpx
import pytest

from app import lyrics
from app.lyrics import LyricsUnavailable, find_lyrics, parse_lrc, search_words
from app.store import Song, Status
from test_api import client  # noqa: F401


def entry(artist="The Testers", track="My Song", duration=200.0, synced="[00:01.00]la", plain="la"):
    return {"artistName": artist, "trackName": track, "duration": duration, "syncedLyrics": synced, "plainLyrics": plain}


@pytest.fixture
def library(monkeypatch):
    """Replaces lrclib.net. Set .results, or an exception to raise; .asked lists the searches."""

    class Library:
        results, asked = [], []

    lib = Library()
    lib.asked = []

    def get(url, params, timeout):
        lib.asked.append(params["q"])
        if isinstance(lib.results, Exception):
            raise lib.results
        return httpx.Response(200, json=lib.results, request=httpx.Request("GET", url))

    monkeypatch.setattr(lyrics.httpx, "get", get)
    return lib


@pytest.mark.parametrize("title, words", [
    ("The Testers - My Song [Official Music Video - 4K Film Restored]", "The Testers My Song"),
    ("The Testers - My Song (Official Lyric Video)", "The Testers My Song"),
    ("The Testers – Don't Stop | Official Video HD", "The Testers Don't Stop"),
    ("01. my_song", "01 my song"),
    ("[Untitled]", "Untitled"),
])
def test_video_clutter_is_removed_from_the_title(title, words):
    assert search_words(title) == words


def test_timed_lines_are_read_in_order():
    text = "[ar:Someone]\n[00:12.50] <00:12.50>second <00:13.00>line\n[00:05.1][01:05.10]chorus\n[00:20.00]\nnot timed"
    assert [(line.time, line.text) for line in parse_lrc(text)] == [
        (5.1, "chorus"), (12.5, "second line"), (20.0, ""), (65.1, "chorus")]


def test_closest_length_wins_and_other_songs_are_ignored(library):
    library.results = [
        entry(duration=260.0),
        entry(track="Another", duration=200.0),
        entry(duration=203.0, synced="[00:09.00]right"),
        entry(duration=200.0, synced=None),
    ]
    found = find_lyrics("testers MY song", 200.0, [])
    assert found.lines[0].text == "right"


def test_untimed_lyrics_are_used_only_without_timed_ones(library):
    library.results = [entry(synced=None, plain="one\ntwo")]
    found = find_lyrics("My Song", 200.0, [])
    assert found.lines == [] and found.plain == "one\ntwo"
    library.results = [entry(synced=None, plain=None)]
    assert find_lyrics("My Song", 200.0, []) is None


PHRASES = [10.0, 14.5, 17.0, 23.5, 26.0, 33.0, 41.5, 44.0]


def lrc(times):
    return "\n".join(f"[{int(t // 60):02}:{t % 60:05.2f}]line {i}" for i, t in enumerate(times))


def test_lines_are_moved_to_where_the_singing_starts(library):
    # An album version whose intro is 12 s longer, against one of the right length that fits nowhere.
    library.results = [
        entry(duration=200.0, synced=lrc([3, 9.2, 20.4, 21.1, 29.7, 37.3, 38.8, 52.6])),
        entry(duration=212.0, synced=lrc([t + 12 for t in PHRASES])),
    ]
    found = find_lyrics("My Song", 200.0, PHRASES)
    assert found.aligned
    assert [line.time for line in found.lines] == pytest.approx(PHRASES, abs=.11)


def test_an_unclear_match_is_left_alone_and_marked(library):
    library.results = [entry(synced=lrc(range(10, 50, 2)))]
    found = find_lyrics("My Song", 200.0, [float(t) for t in range(0, 100, 2)])  # fits equally well everywhere
    assert not found.aligned and found.lines[0].time == 10


@pytest.mark.parametrize("reply", [httpx.ConnectError("offline"), {"message": "odd"}, [{"unexpected": 1}]])
def test_a_failed_lookup_is_not_mistaken_for_no_lyrics(library, reply):
    library.results = reply
    with pytest.raises(LyricsUnavailable):
        find_lyrics("My Song", 200.0, [])


@pytest.fixture
def song(client):  # noqa: F811
    store = client.app.state.pipeline.store
    saved = Song(id="a" * 64, title="The Testers - My Song (Official Video)", source="upload",
                 status=Status.READY, duration=200.0)
    store.save(saved)
    (store.folder(saved.id) / "chart.json").write_text('{"notes": []}')
    return f"/songs/{saved.id}/lyrics"


def test_lyrics_are_looked_up_once_and_kept(client, song, library):  # noqa: F811
    library.results = [entry()]
    assert client.get(song).json()["lines"] == [{"time": 1.0, "text": "la"}]
    assert client.get(song).json()["artist"] == "The Testers"
    assert library.asked == ["The Testers My Song"]


def test_no_match_is_remembered_but_being_offline_is_not(client, song, library):  # noqa: F811
    library.results = httpx.ConnectError("offline")
    response = client.get(song)
    assert response.status_code == 502 and "offline" not in response.json()["detail"]
    library.results = []
    assert client.get(song).json()["found"] is False
    client.get(song)
    assert len(library.asked) == 3  # twice while offline, once after


def test_timing_is_remembered_and_a_new_search_resets_it(client, song, library):  # noqa: F811
    library.results = [entry()]
    client.get(song)
    assert client.post(song + "/offset", json={"offset": 1.5}).json()["offset"] == 1.5
    assert client.get(song).json()["offset"] == 1.5
    assert client.post(song + "/offset", json={"offset": 1000}).status_code == 422
    library.results = [entry(track="Other")]
    changed = client.post(song, json={"query": "Testers Other"}).json()
    assert (changed["title"], changed["offset"]) == ("Other", 0)


def test_a_search_without_a_match_keeps_the_old_lyrics(client, song, library):  # noqa: F811
    library.results = [entry()]
    client.get(song)
    library.results = []
    assert client.post(song, json={"query": "nothing"}).status_code == 404
    assert client.post(song, json={"query": "  "}).status_code == 422
    assert client.get(song).json()["title"] == "My Song"


def test_one_brief_failure_is_retried(library, monkeypatch):
    library.results = [entry()]
    working, failures = lyrics.httpx.get, [httpx.ReadTimeout("slow")]
    monkeypatch.setattr(lyrics.httpx, "get", lambda *a, **k: working(*a, **k) if not failures else _raise(failures.pop()))
    assert find_lyrics("My Song", 200.0, []).title == "My Song"


def _raise(error):
    raise error
