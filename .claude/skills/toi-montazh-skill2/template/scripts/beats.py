"""Бит музыки для той-монтажа.
python3 scripts/beats.py music/трек.mp3 > work/beats.json
Выдаёт: темп, все биты, сильные доли (каждый 4-й бит), громкость на каждом бите.
"""
import json
import subprocess
import sys

import librosa
import numpy as np


def main(path):
    sr = 22050  # читаем через ffmpeg — подходит mp3, m4a, mp4, wav
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True).stdout
    y = np.frombuffer(raw, np.float32).copy()
    dur = len(y) / sr
    tempo, frames = librosa.beat.beat_track(y=y, sr=sr)
    beats = librosa.frames_to_time(frames, sr=sr)
    tempo = float(np.atleast_1d(tempo)[0])

    rms = librosa.feature.rms(y=y)[0]
    t = librosa.frames_to_time(np.arange(len(rms)), sr=sr)
    onset = librosa.onset.onset_strength(y=y, sr=sr)
    to = librosa.frames_to_time(np.arange(len(onset)), sr=sr)

    energy = []
    for i, b in enumerate(beats):
        e = beats[i + 1] if i + 1 < len(beats) else dur
        m = (t >= b) & (t < e)
        energy.append(float(rms[m].mean()) if m.any() else 0.0)
    energy = np.array(energy)
    if energy.max() > 0:
        energy = energy / energy.max()

    # сильная доля: фаза 0..3 с самым сильным атаком
    strength = np.interp(beats, to, onset)
    phase = int(np.argmax([strength[p::4].mean() for p in range(4)])) if len(beats) >= 8 else 0
    downbeats = beats[phase::4]

    out = {
        "file": path,
        "duration": round(dur, 3),
        "tempo": round(tempo, 1),
        "beat_len": round(60.0 / tempo, 3) if tempo else None,
        "beats": [round(float(b), 3) for b in beats],
        "downbeats": [round(float(b), 3) for b in downbeats],
        "energy": [round(float(e), 2) for e in energy],
    }
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
