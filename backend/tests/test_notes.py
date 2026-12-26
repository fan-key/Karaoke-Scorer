import numpy as np
import pytest

from app.notes import build_chart
from app.pitch import Frames, detect_pitch
from synth import sing

HOP = 256 / 22050


def chart(audio):
    return build_chart(detect_pitch(audio, 22050))


def frames(midi, confidence=None):
    midi = np.array(midi, dtype=float)
    if confidence is None:
        confidence = np.full(len(midi), 0.95)
    return Frames(HOP, midi, np.array(confidence), np.zeros(len(midi)))


def pitches(c):
    return [n.midi_note for n in c.notes]


def test_melody_notes_and_timing():
    c = chart(sing([(60, .5), (None, .2), (62, .5), (64, .5)]))
    assert pitches(c) == [60, 62, 64]
    assert [n.note_name for n in c.notes] == ["C4", "D4", "E4"]
    for n, (start, end) in zip(c.notes, [(0, .5), (.7, 1.2), (1.2, 1.7)]):
        assert abs(n.start_time - start) <= .06 and abs(n.end_time - end) <= .06


def test_vibrato_is_one_note():
    assert pitches(chart(sing([(60, 1.5)], vibrato_semitones=.8))) == [60]


def test_brief_octave_error_corrected():
    c = build_chart(frames([60] * 40 + [72] * 8 + [60] * 40))
    assert pitches(c) == [60]
    assert max(c.frames.midi) == 60


def test_real_octave_leap_kept():
    assert pitches(build_chart(frames([60] * 40 + [72] * 40 + [60] * 40))) == [60, 72, 60]


def test_semitone_step_is_two_notes():
    assert pitches(build_chart(frames([60] * 40 + [61] * 40))) == [60, 61]


def test_repeated_note_split_by_gap():
    assert len(chart(sing([(60, .4), (None, .15), (60, .4)])).notes) == 2


def test_loud_low_confidence_is_uncertain():
    n = round(1 / HOP)
    c = build_chart(frames([60] * 2 * n, [0.95] * n + [0.1] * n))
    assert len(c.uncertain) == 1
    assert c.uncertain[0].start_time == pytest.approx(1, abs=.06)
    assert c.quality == pytest.approx(.5, abs=.06)


def test_silence_has_no_notes():
    c = chart(np.zeros(44100, dtype=np.float32))
    assert c.notes == [] and c.quality == 0


def test_noise_has_no_notes():
    noise = np.random.default_rng(0).normal(0, .1, 44100).astype(np.float32)
    assert chart(noise).notes == []


def test_chart_is_valid_json():
    text = chart(sing([(60, .3), (None, .3)])).model_dump_json()
    assert "NaN" not in text and "null" in text


def test_moderate_confidence_is_trusted_but_low_is_not():
    # On real songs, pitches rated 0.3 to 0.5 matched the vocal's harmonics 80 to 93% of the time.
    assert pitches(build_chart(frames([60] * 40, [0.35] * 40))) == [60]
    assert build_chart(frames([60] * 40, [0.25] * 40)).notes == []
