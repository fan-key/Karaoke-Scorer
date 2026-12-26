"""Generated singing-like tones with known notes."""
import numpy as np


def sing(notes, sample_rate=22050, vibrato_semitones=0.0):
    parts = []
    phase = 0.0
    for note, seconds in notes:
        n = round(seconds * sample_rate)
        if note is None:
            parts.append(np.zeros(n))
            continue
        t = np.arange(n) / sample_rate
        midi = note + vibrato_semitones * np.sin(2 * np.pi * 5.5 * t)
        phases = phase + np.cumsum(2 * np.pi * 440 * 2 ** ((midi - 69) / 12) / sample_rate)
        phase = phases[-1]
        tone = sum(np.sin(k * phases) / k for k in range(1, 6))
        fade = np.minimum(1, np.minimum(np.arange(n), np.arange(n)[::-1]) / (0.005 * sample_rate))
        parts.append(0.2 * tone * fade)
    return np.concatenate(parts).astype(np.float32)
