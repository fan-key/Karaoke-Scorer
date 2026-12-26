import numpy as np
import pytest

from app.pitch import detect_pitch
from synth import sing


@pytest.mark.parametrize("note", [40, 60, 76])
def test_steady_note(note):
    f = detect_pitch(sing([(note, 1.0)]), 22050)
    voiced = f.midi[~np.isnan(f.midi)]
    assert len(voiced) > 0.8 * len(f.midi)
    assert abs(np.median(voiced) - note) < 0.5


def test_silence_is_unvoiced():
    f = detect_pitch(np.zeros(22050, dtype=np.float32), 22050)
    assert np.isnan(f.midi).all() and np.isfinite(f.level_db).all()


def test_hop_is_independent_of_input_rate():
    f = detect_pitch(sing([(60, 1.0)], sample_rate=44100), 44100)
    assert f.hop_seconds == pytest.approx(256 / 22050)
    assert len(f.midi) == len(f.confidence) == len(f.level_db)
