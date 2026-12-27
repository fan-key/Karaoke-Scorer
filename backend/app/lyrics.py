"""Finds lyrics in LRCLIB, a free online library of timed lyrics."""
import logging
import re

import httpx
import numpy as np
from pydantic import BaseModel

log = logging.getLogger(__name__)

SEARCH_URL = "https://lrclib.net/api/search"
CLUTTER = re.compile(
    r"\[[^\]]*\]|\([^)]*\)|\bofficial\b.*|\b(lyrics?|music) video\b.*|\b(feat|ft)\b\.?.*|\|.*", re.IGNORECASE)
MAX_SHIFT = 60  # seconds
NEAR = .5  # seconds between a line and a sung phrase to count at all
CLEAR = .05  # how much better the best shift must fit than any other
TIMESTAMP = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


class LyricsUnavailable(Exception):
    """The library couldn't be asked, which is not the same as having no lyrics."""


class Line(BaseModel):
    time: float
    text: str  # empty where the singing pauses


class Lyrics(BaseModel):
    found: bool = True
    query: str
    artist: str = ""
    title: str = ""
    lines: list[Line] = []
    plain: str = ""
    aligned: bool = False  # the lines were matched to the singing in this recording
    offset: float = 0  # the user's own correction: seconds to show lines later; negative is earlier


def _words(text: str) -> str:
    return " ".join(re.sub(r"[^\w'’]|_", " ", text).split())


def search_words(title: str) -> str:
    """The artist and title, without video clutter."""
    return _words(CLUTTER.sub(" ", title)) or _words(title)


def parse_lrc(text: str) -> list[Line]:
    lines = []
    for row in text.splitlines():
        words = re.sub(r"<[\d:.]+>", "", TIMESTAMP.sub("", row))
        for minutes, seconds in TIMESTAMP.findall(row):
            lines.append(Line(time=int(minutes) * 60 + float(seconds), text=" ".join(words.split())))
    return sorted(lines, key=lambda line: line.time)


def _best_shift(lines: list[Line], phrases: np.ndarray) -> tuple[float, float]:
    """How well the lines fit the starts of sung phrases, and the shift that does it; 0 if no shift stands out."""
    times = np.array([line.time for line in lines if line.text])
    if not len(times) or not len(phrases):
        return 0, 0
    shifts = np.arange(-MAX_SHIFT * 10, MAX_SHIFT * 10 + 1) / 10
    away = np.array([np.abs((times + shift)[:, None] - phrases).min(axis=1) for shift in shifts])
    fit = np.clip(1 - away / NEAR, 0, 1).mean(axis=1)
    best = int(fit.argmax())
    if fit[best] - fit[np.abs(shifts - shifts[best]) > 1].max() < CLEAR:
        return 0, 0
    return float(fit[best]), float(shifts[best])


def _search(words: str) -> list[dict]:
    for last_try in (False, True):
        try:
            response = httpx.get(SEARCH_URL, params={"q": words}, timeout=15)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            log.warning("Lyrics search failed: %r", e)
            if last_try:
                raise


def find_lyrics(words: str, duration: float, phrases: list[float]) -> Lyrics | None:
    """The best version for a recording of this length, with singing that starts at these times.

    Versions differ in their intros, and their stated lengths are unreliable, so the singing decides first.
    """
    try:
        wanted = set(_words(words).casefold().split())
        found = []  # (preference, lyrics)
        starts = np.array(phrases)
        for r in _search(words):
            # The library also matches album names, which brings in other songs.
            if not wanted <= set(_words(f"{r['artistName']} {r['trackName']}").casefold().split()):
                continue
            lines = parse_lrc(r["syncedLyrics"] or "")
            if lines or r["plainLyrics"]:
                fit, shift = _best_shift(lines, starts)
                for line in lines:
                    line.time = round(line.time + shift, 2)
                lyrics = Lyrics(query=words, artist=r["artistName"], title=r["trackName"], lines=lines,
                                plain=r["plainLyrics"] or "", aligned=fit > 0)
                found.append(((not lines, -fit, abs((r["duration"] or 0) - duration)), lyrics))
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        raise LyricsUnavailable from e
    return min(found, key=lambda f: f[0])[1] if found else None
