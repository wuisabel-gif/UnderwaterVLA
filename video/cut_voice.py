#!/usr/bin/env python3
"""
Cut a raw narration recording into one clean wav per line, for make_video.py --voice.

  ffmpeg -i recording.m4a -ac 1 -ar 48000 raw48.wav
  python video/cut_voice.py raw48.wav video/voice_cuts.json video/out/voice

voice_cuts.json maps scene -> [[caption, [[start, end], ...]], ...] in seconds of the raw recording.
Several spans in one line are joined, which is how retakes and false starts are dropped.
A 48 kHz mono wav path in place of the spans replaces the line, level-matched to the recording.
"""
import json
import os
import subprocess
import sys
import wave

import numpy as np

SR, JOIN = 48000, 0.16          # samples per second, pause left where two spans are joined
CLEAN = "highpass=f=80,afftdn=nr=10:nf=-45,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120,loudnorm=I=-16:TP=-1.5:LRA=11"


def snap(x, t, reach=0.07):
    """Move a cut to the quietest 10 ms within reach of t."""
    n, c, r = SR // 100, int(t * SR), int(reach * SR)
    starts = range(max(0, c - r), min(len(x) - n, c + r), n // 2)
    return min(starts, key=lambda i: float(np.sum(x[i:i + n] ** 2))) + n // 2


def main(raw, cuts, out):
    os.makedirs(out, exist_ok=True)
    clean = os.path.join(out, "clean.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af", CLEAN, "-ac", "1", "-ar", str(SR), clean], check=True)
    def load(path):
        with wave.open(path) as w:
            return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32768

    def level(v):                       # loudness of the voiced part, ignoring pauses
        r = np.sqrt(np.mean(v[:len(v) // 960 * 960].reshape(-1, 960) ** 2, axis=1))
        return np.mean(r[r > 0.2 * r.max()])

    x = load(clean)
    manifest, total, fade = {}, 0.0, int(0.012 * SR)
    for scene, lines in json.load(open(cuts, encoding="utf-8")).items():
        manifest[scene] = []
        for i, (caption, spans) in enumerate(lines):
            parts = []
            if isinstance(spans, str):
                y = load(os.path.join(os.path.dirname(os.path.abspath(cuts)), spans))
                parts, spans = [y * level(x) / level(y)], []
            for a, b in spans:
                seg = x[snap(x, a):snap(x, b)].copy()
                seg[:fade] *= np.linspace(0, 1, fade)
                seg[-fade:] *= np.linspace(1, 0, fade)
                parts += [np.zeros(int(JOIN * SR)), seg] if parts else [seg]
            y = np.concatenate(parts)
            name = f"{scene}_{i}.wav"
            with wave.open(os.path.join(out, name), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
                w.writeframes((np.clip(y, -1, 1) * 32767).astype(np.int16).tobytes())
            manifest[scene].append({"caption": caption, "wav": name})
            total += len(y) / SR
    json.dump(manifest, open(os.path.join(out, "voice.json"), "w", encoding="utf-8"), indent=1)
    print(f"{sum(map(len, manifest.values()))} lines, {total:.1f} s of speech")


if __name__ == "__main__":
    main(*sys.argv[1:4])
