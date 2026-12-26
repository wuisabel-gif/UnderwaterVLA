"""Write an original light background tune (plucked chords, soft bass, mallet melody) as a stereo wav.

    python video/make_music.py SECONDS out.wav

Everything is synthesised here with numpy: no samples, no third-party music, nothing to license.
The tempo is nudged so the last chord lands about 3.5 s before the end.
"""
import sys
import wave
from functools import lru_cache

import numpy as np

SR = 48000
TAIL = 3.5   # seconds the last chord rings
SWING = 0.08  # how late the off-beat eighths fall, as a fraction of a beat

# name: (bass root, fifth below or above, chord voicing), MIDI note numbers
CHORDS = {
    "C": (48, 43, (60, 64, 67)), "G": (43, 50, (59, 62, 67)), "Am": (45, 52, (60, 64, 69)),
    "F": (41, 48, (60, 65, 69)), "Dm": (50, 45, (62, 65, 69)),
}
# One entry per bar: chord, then melody as (eighth-note position, MIDI note)
A = [
    ("C", [(0, 79), (3, 76), (4, 79), (6, 84)]), ("G", [(0, 83), (3, 79), (4, 74)]),
    ("Am", [(0, 84), (3, 81), (4, 76), (6, 81)]), ("F", [(0, 81), (3, 77), (4, 72)]),
    ("C", [(0, 76), (2, 79), (3, 79), (6, 76)]), ("G", [(0, 74), (3, 79), (4, 83)]),
    ("F", [(0, 81), (2, 84), (3, 81), (4, 77), (6, 74)]), ("C", [(0, 76), (3, 79), (4, 72)]),
]
B = [
    ("Dm", [(0, 77), (2, 81), (4, 86)]), ("G", [(0, 83), (3, 86)]),
    ("C", [(0, 79), (2, 76), (4, 79)]), ("Am", [(0, 76), (3, 81)]),
    ("Dm", [(0, 77), (3, 81), (4, 77)]), ("G", [(0, 79), (2, 83), (4, 79)]),
    ("F", [(0, 81), (2, 79), (3, 77), (4, 81)]), ("G", [(0, 83), (4, 79)]),
]
# (bars, melody instrument or None, shaker). Bars without a melody leave the talking some air.
SECTIONS = [(A, None, False), (A, "marimba", False), (B, "marimba", True), (A, None, True),
            (A, "bells", True), (B, None, True), (A, "marimba", True)]

# partials as (frequency ratio, level, decay in seconds)
MARIMBA = ((1, 1.0, 0.32), (4, 0.22, 0.09), (9.2, 0.06, 0.03))
BELLS = ((1, 0.8, 0.55), (2.76, 0.16, 0.2), (5.4, 0.05, 0.08))
PLUCK = tuple((k, 1 / k ** 1.4, 0.35 / k ** 0.7) for k in range(1, 9))
BASS = ((1, 1.0, 0.45), (2, 0.35, 0.25), (3, 0.12, 0.12))


@lru_cache(maxsize=None)
def tone(midi, partials, seconds):
    t = np.arange(int(seconds * SR)) / SR
    f = 440 * 2 ** ((midi - 69) / 12)
    y = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t / d) for r, a, d in partials)
    y *= np.minimum(1, t / 0.004)                    # soften the attack
    return y * np.minimum(1, (seconds - t) / 0.05)   # no click where the note stops


def compose(seconds):
    n = int(round(seconds * SR))
    bars = max(1, round((seconds - TAIL) / 2.2))
    beat = (seconds - TAIL) / bars / 4
    out = np.zeros((n, 2))
    rng = np.random.default_rng(7)

    def put(y, at, level, pan=0.0):
        i = max(0, int((at + rng.uniform(0, 0.006)) * SR))
        y = y[:max(0, n - i)] * level * rng.uniform(0.88, 1.0)
        out[i:i + len(y)] += np.outer(y, (np.sqrt((1 - pan) / 2), np.sqrt((1 + pan) / 2)))

    def when(bar, eighth):
        return (bar * 4 + eighth / 2 + (SWING if eighth % 2 else 0)) * beat

    for bar in range(bars):
        section, lead, shaker = SECTIONS[bar // 8 % len(SECTIONS)]
        name, melody = section[bar % 8]
        root, fifth, voicing = CHORDS[name]
        if bar >= 4:
            put(tone(root, BASS, 1.0), when(bar, 0), 0.50)
            put(tone(fifth, BASS, 0.8), when(bar, 4), 0.38)
        for eighth in (2, 3, 6, 7):
            for j, m in enumerate(voicing):
                put(tone(m, PLUCK, 0.6), when(bar, eighth) + j * 0.012, 0.17 if eighth % 4 == 2 else 0.10, -0.35)
        if lead:
            for eighth, m in melody:
                if lead == "marimba":
                    put(tone(m, MARIMBA, 1.2), when(bar, eighth), 0.30, 0.3)
                else:
                    put(tone(m + 12, BELLS, 1.8), when(bar, eighth), 0.13, 0.3)
        if shaker:
            for eighth in range(8):
                hiss = np.diff(rng.standard_normal(int(0.07 * SR)), 2)
                hiss *= np.exp(-np.arange(len(hiss)) / SR / 0.018)
                put(hiss, when(bar, eighth), 0.012 if eighth % 4 == 2 else 0.006, 0.15)
    for j, m in enumerate((36, 48, 60, 64, 67, 72, 76)):
        put(tone(m, tuple((r, a, d * 3) for r, a, d in PLUCK), TAIL), bars * 4 * beat + j * 0.045, 0.24)

    # small room: convolve with a decaying noise burst, a different one for each ear
    size = int(0.9 * SR)
    room = rng.standard_normal((size, 2)) * np.exp(-np.arange(size) / SR / 0.22)[:, None]
    room /= np.sqrt((room ** 2).sum(0))
    m = n + size
    out += 0.18 * np.fft.irfft(np.fft.rfft(out, m, axis=0) * np.fft.rfft(room, m, axis=0), m, axis=0)[:n]

    t = np.arange(n) / SR
    out *= (np.minimum(1, t / 1.0) * np.minimum(1, (seconds - t) / 1.5))[:, None]
    return out * 0.7 / np.abs(out).max()


def check():
    """The tune can't be heard in a test, but its strong beats can be checked against the chords."""
    for name, melody in A + B:
        chord = {m % 12 for m in CHORDS[name][2]}
        for eighth, m in melody:
            assert eighth not in (0, 4) or m % 12 in chord, (name, eighth, m)


def main(argv):
    check()
    pcm = (compose(float(argv[0])) * 32767).astype("<i2")
    with wave.open(argv[1], "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


if __name__ == "__main__":
    main(sys.argv[1:])
