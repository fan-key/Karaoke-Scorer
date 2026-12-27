"""Keeps the melody in one octave when two voices sing it an octave apart."""
import librosa
import numpy as np

from app.notes import Chart

WINDOW = 0.093  # seconds; long enough to tell the harmonics of low voices apart
# How strong the other octave must be, relative to the charted note, to be a second voice.
# Few of 819 notes by solo singers (vocadito) reach these: about 3% and 1%.
VOICE_ABOVE = 0.5
VOICE_BELOW = 0.9
LOWER_VOICE_COST = 1.0  # semitones per note; the upper of two voices is heard as the tune


def steady_octaves(chart: Chart, vocals: np.ndarray, sample_rate: int) -> None:
    """Move notes to another voice's octave where that voice exists and the melody flows better."""
    notes = chart.notes
    if not notes:
        return
    # Cheapest path through the melody, where jumps and following a lower voice cost.
    paths = {0: (0.0, [])}
    previous = notes[0].midi_note
    for note in notes:
        audio = vocals[int(note.start_time * sample_rate):int(note.end_time * sample_rate)]
        shifts = _possible_shifts(audio, sample_rate, note.frequency)
        paths = {
            shift: min(
                (cost + abs(note.midi_note + shift - previous - before) + LOWER_VOICE_COST * (shift < max(shifts)), path + [shift])
                for before, (cost, path) in paths.items()
            )
            for shift in shifts
        }
        previous = note.midi_note
    _, shifts = min(paths.values())

    hop, curve = chart.frames.hop_seconds, chart.frames.midi
    for note, shift in zip(notes, shifts):
        if not shift:
            continue
        for i in range(round(note.start_time / hop), min(round(note.end_time / hop), len(curve))):
            if curve[i] is not None and abs(curve[i] - note.midi_note) < 6:
                curve[i] = round(curve[i] + shift, 2)
        note.midi_note += shift
        note.frequency = round(note.frequency * 2 ** (shift / 12), 2)
        note.note_name = librosa.midi_to_note(note.midi_note, unicode=False)


def _possible_shifts(audio: np.ndarray, sample_rate: int, frequency: float) -> list[int]:
    size = int(WINDOW * sample_rate)
    audio = np.pad(audio, (0, max(0, size - len(audio))))
    windows = np.lib.stride_tricks.sliding_window_view(audio, size)[:: size // 4] * np.hanning(size)
    # Square root, so one loud harmonic does not drown out the rest.
    level = np.sqrt(np.abs(np.fft.rfft(windows, 2 * size))).mean(axis=0)
    hz = np.fft.rfftfreq(2 * size, 1 / sample_rate)

    harmonics = np.arange(1, 8)
    weights = 0.8 ** (harmonics - 1)

    def strength(f: float) -> float:
        """Energy at the harmonics, minus energy halfway between them, which belongs to a lower voice."""
        return max(
            float(weights @ (np.interp(g * harmonics, hz, level) - 0.5 * np.interp(g * (harmonics - 0.5), hz, level)))
            for g in f * 2 ** (np.array([-30, -15, 0, 15, 30]) / 1200)
        )

    own = strength(frequency)
    shifts = [0]
    if strength(2 * frequency) >= VOICE_ABOVE * own:
        shifts.append(12)
    if strength(frequency / 2) >= VOICE_BELOW * own:
        shifts.append(-12)
    return shifts
