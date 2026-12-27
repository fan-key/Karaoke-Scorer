import numpy as np

from app.notes import build_chart
from app.octaves import steady_octaves
from app.pitch import Frames
from synth import sing


def charted(audio, notes):
    midi = np.repeat(np.array(notes, dtype=float), 50)
    chart = build_chart(Frames(.01, midi, np.full(len(midi), .9), np.zeros(len(midi))))
    steady_octaves(chart, audio, 22050)
    return chart


def doubled(high):
    """The same tune sung by two voices an octave apart."""
    return 1.5 * sing([(m, .5) for m in high]) + sing([(m - 12, .5) for m in high])


def test_doubled_melody_stays_in_one_octave():
    chart = charted(doubled([67, 69, 70, 69, 67]), [67, 69, 58, 57, 67])
    assert [n.midi_note for n in chart.notes] == [67, 69, 70, 69, 67]
    fixed = chart.notes[2]
    assert (fixed.note_name, fixed.frequency) == ("A#4", 466.16)
    assert chart.frames.midi[125] == 70 and chart.frames.midi[25] == 67


def test_real_leaps_by_one_singer_are_kept():
    notes = [57, 69, 57, 55, 67, 55]
    assert [n.midi_note for n in charted(sing([(m, .5) for m in notes]), notes).notes] == notes


def test_upper_voice_is_followed_from_the_start_of_a_doubled_chorus():
    # The notes at 0:57 of a real song, where the chorus was charted low after a low verse.
    audio = np.concatenate([sing([(53, .5)]), doubled([64, 65, 67, 70, 69, 67]), sing([(65, .5)])])
    chart = charted(audio, [53, 64, 65, 55, 58, 57, 67, 65])
    assert [n.midi_note for n in chart.notes] == [53, 64, 65, 67, 70, 69, 67, 65]


def test_doubled_phrase_charted_entirely_low_is_lifted():
    # Like 2:01 of the same song: smooth either way, so only the second voice gives it away.
    audio = np.concatenate([sing([(56, .5), (51, .5)]), doubled([65, 67, 70, 69, 70, 69, 67]), sing([(65, .5)])])
    chart = charted(audio, [56, 51, 53, 55, 58, 57, 58, 57, 67, 65])
    assert [n.midi_note for n in chart.notes] == [56, 51, 65, 67, 70, 69, 70, 69, 67, 65]
