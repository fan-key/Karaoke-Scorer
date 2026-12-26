import pytest
import soundfile as sf
import yt_dlp

from app import sources
from app.sources import UserError, check_audio, download_youtube, normalise, parse_youtube_id


ID = "dQw4w9WgXcQ"


@pytest.mark.parametrize("url", [
    f"https://www.youtube.com/watch?v={ID}&list=PL123&index=4",
    f"https://youtu.be/{ID}?si=abc&t=42",
    f"https://m.youtube.com/watch?v={ID}",
    f"https://music.youtube.com/watch?v={ID}",
    f"https://www.youtube.com/shorts/{ID}",
    f"youtube.com/live/{ID}",
    f"  https://www.youtube.com/embed/{ID} ",
])
def test_accepts_youtube_links(url):
    assert parse_youtube_id(url) == ID


@pytest.mark.parametrize("url", [
    "", "hello", "https://[bad", "file:///c:/x",
    f"https://youtube.com.evil.com/watch?v={ID}",
    f"http://127.0.0.1/watch?v={ID}",
    "https://www.youtube.com/playlist?list=PL123",
    "https://youtu.be/short",
])
def test_rejects_other_links(url):
    with pytest.raises(UserError):
        parse_youtube_id(url)




def test_normalise_keeps_timeline(wav, tmp_path):
    assert normalise(wav, tmp_path / "m.flac") == pytest.approx(2.0, abs=.001)
    info = sf.info(tmp_path / "m.flac")
    assert (info.samplerate, info.channels) == (44100, 2)


def test_rejects_text_named_mp3(tmp_path):
    path = tmp_path / "song.mp3"
    path.write_text("not audio " * 100)
    with pytest.raises(UserError):
        check_audio(path)


@pytest.mark.parametrize("text", [
    "#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\n{wav}\n#EXT-X-ENDLIST\n",
    "ffconcat version 1.0\nfile '{wav}'\n",
])
def test_upload_cannot_reference_other_files(wav, tmp_path, text):
    path = tmp_path / "song.mp3"
    path.write_text(text.format(wav=wav.as_posix()))
    with pytest.raises(UserError):
        check_audio(path)
    with pytest.raises(UserError):
        normalise(path, tmp_path / "m.flac")


def test_rejects_long_audio(wav, tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "MAX_SECONDS", .5)
    with pytest.raises(UserError, match="long"):
        normalise(wav, tmp_path / "m.flac")
    assert [p.name for p in tmp_path.iterdir()] == ["in.wav"]


def fake_youtube(monkeypatch, info=None, error=None):
    downloads = []

    class FakeYoutubeDL:
        def __init__(self, options):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def extract_info(self, url, download):
            if error:
                raise yt_dlp.utils.DownloadError(error)
            return info

        def process_ie_result(self, info, download):
            downloads.append(info)

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYoutubeDL)
    return downloads


@pytest.mark.parametrize("info,message", [
    ({"title": "x", "duration": 901}, "long"),
    ({"title": "x", "duration": None, "live_status": "is_live"}, "live"),
])
def test_rejects_video_before_downloading(tmp_path, monkeypatch, info, message):
    downloads = fake_youtube(monkeypatch, info=info)
    with pytest.raises(UserError, match=message):
        download_youtube(ID, tmp_path)
    assert downloads == []


@pytest.mark.parametrize("error,message", [
    ("Private video. Sign in if you've been granted access", "private"),
    ("Sign in to confirm your age. This video may be inappropriate", "age-restricted"),
    ("Video unavailable. This video has been removed", "unavailable"),
    ("nsig extraction failed", "upload"),
])
def test_explains_youtube_errors(tmp_path, monkeypatch, error, message):
    fake_youtube(monkeypatch, error=error)
    with pytest.raises(UserError, match=message) as e:
        download_youtube(ID, tmp_path)
    assert error not in str(e.value)


@pytest.mark.network
def test_downloads_real_video(tmp_path):
    # "Big Buck Bunny" trailer by the Blender Foundation, Creative Commons Attribution.
    path, title = download_youtube("YE7VzlLtp-4", tmp_path)
    assert "Bunny" in title
    check_audio(path)
