"""Pitch frames to a melody chart that admits where it is unsure."""
import librosa
import numpy as np
from pydantic import BaseModel
from scipy.ndimage import median_filter

from app.pitch import Frames

ANALYSIS_VERSION = 5  # raise when the same audio would give a different chart

ACTIVE_DB = -35  # relative to the song; sung notes were louder, leakage in instrumentals was below -40
MIN_CONFIDENCE = 0.7  # of CREPE; chosen on real songs for coverage without many stray jumps
MAX_OCTAVE_ERROR = 0.15  # seconds; a longer octave jump is treated as sung
NOTE_GAP = 0.05
PITCH_CHANGE = 0.8  # semitones; wide enough to keep vibrato in one note
PITCH_CHANGE_TIME = 0.08
MIN_NOTE = 0.1
UNCERTAIN_JOIN = 0.1
MIN_UNCERTAIN = 0.3


class Note(BaseModel):
    start_time: float
    end_time: float
    frequency: float
    midi_note: int
    note_name: str
    confidence: float


class Uncertain(BaseModel):
    start_time: float
    end_time: float


class ChartFrames(BaseModel):
    hop_seconds: float
    midi: list[float | None]
    confidence: list[float]


class Chart(BaseModel):
    analysis_version: int
    quality: float
    notes: list[Note]
    uncertain: list[Uncertain]
    frames: ChartFrames


def build_chart(frames: Frames) -> Chart:
    hop = frames.hop_seconds
    active = frames.level_db > ACTIVE_DB
    confident = active & ~np.isnan(frames.midi) & (frames.confidence >= MIN_CONFIDENCE)
    pitch = np.where(confident, frames.midi, np.nan)
    _fix_octaves(pitch, hop)
    # Glide frames inside a corrected octave error were removed.
    curve = np.where(confident, pitch, frames.midi)

    for run in _runs(~np.isnan(pitch), 1):
        pitch[run] = median_filter(pitch[run], size=5, mode="nearest")

    notes, covered = [], np.zeros(len(pitch), dtype=bool)
    for run in _runs(~np.isnan(pitch), NOTE_GAP / hop):
        for part in _split_by_pitch(run[~np.isnan(pitch[run])], pitch, hop):
            start, end = part[0], part[-1] + 1
            if (end - start) * hop < MIN_NOTE:
                continue
            covered[start:end] = True
            midi = float(np.median(pitch[part]))
            notes.append(Note(
                start_time=round(start * hop, 3),
                end_time=round(end * hop, 3),
                frequency=round(440 * 2 ** ((midi - 69) / 12), 2),
                midi_note=round(midi),
                note_name=librosa.midi_to_note(round(midi), unicode=False),
                confidence=round(float(frames.confidence[part].mean()), 3),
            ))

    uncertain = [
        Uncertain(start_time=round(run[0] * hop, 3), end_time=round((run[-1] + 1) * hop, 3))
        for run in _runs(active & ~covered, UNCERTAIN_JOIN / hop)
        if len(run) * hop >= MIN_UNCERTAIN
    ]
    return Chart(
        analysis_version=ANALYSIS_VERSION,
        quality=round(float((active & covered).sum() / max(active.sum(), 1)), 3),
        notes=notes,
        uncertain=uncertain,
        frames=ChartFrames(
            hop_seconds=hop,
            midi=[None if np.isnan(m) else round(float(m), 2) for m in curve],
            confidence=[round(float(c), 2) for c in frames.confidence],
        ),
    )


def _runs(mask: np.ndarray, gap: float) -> list[np.ndarray]:
    """Index ranges of true frames, joined across holes shorter than `gap` frames."""
    index = np.flatnonzero(mask)
    if not len(index):
        return []
    breaks = np.flatnonzero(np.diff(index) - 1 >= gap) + 1
    return [np.arange(part[0], part[-1] + 1) for part in np.split(index, breaks)]


def _fix_octaves(pitch: np.ndarray, hop: float) -> None:
    """Shift brief octave jumps back when the melody returns to where it was."""
    index = np.flatnonzero(~np.isnan(pitch))
    limit = MAX_OCTAVE_ERROR / hop
    k = 1
    while k < len(index):
        base = pitch[index[k - 1]]
        end = k
        while end < len(index) and abs(pitch[index[end]] - base) > 1 and index[end] - index[k] <= limit:
            end += 1
        if end > k and end < len(index) and abs(pitch[index[end]] - base) <= 1:
            jump = index[k:end]
            offset = pitch[jump] - base
            octave = np.abs(np.abs(offset) - 12) <= 1
            if index[k] - index[k - 1] <= limit and octave.mean() >= 0.5:
                pitch[jump] = np.where(octave, pitch[jump] - 12 * np.sign(offset), np.nan)
                k = end
        k += 1


def _split_by_pitch(index: np.ndarray, pitch: np.ndarray, hop: float) -> list[np.ndarray]:
    """Start a new note where the pitch moves away and stays away."""
    parts, start, away = [], 0, None
    for i in range(1, len(index)):
        settled = pitch[index[start:away if away is not None else i]]
        if abs(pitch[index[i]] - np.median(settled)) < PITCH_CHANGE:
            away = None
            continue
        if away is None:
            away = i
        if (index[i] - index[away] + 1) * hop >= PITCH_CHANGE_TIME:
            parts.append(index[start:away])
            start, away = away, None
    parts.append(index[start:])

    # The first swing of a vibrato can look like its own note until the rest is heard.
    merged = [parts[0]]
    for part in parts[1:]:
        if abs(np.median(pitch[part]) - np.median(pitch[merged[-1]])) < PITCH_CHANGE:
            merged[-1] = np.concatenate([merged[-1], part])
        else:
            merged.append(part)
    return merged
