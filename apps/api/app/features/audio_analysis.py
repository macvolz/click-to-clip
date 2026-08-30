"""Audio signal analysis — pure file/stdlib + numpy, no ML model required.

Produces:
- ``energy``: RMS level per 0.5 s window (normalized 0..1)
- ``peaks``:  timestamps of strong local energy peaks
- ``coverage``: fraction of the video that isn't near-silent
"""
from __future__ import annotations

import wave

import numpy as np


def analyze_audio(wav_path: str, window_s: float = 0.5) -> dict:
    with wave.open(wav_path, "rb") as wf:
        if wf.getnchannels() != 1:
            raise ValueError("expected mono wav (pipeline always produces mono)")
        rate = wf.getframerate()
        n = wf.getnframes()
        data = wf.readframes(n)
    pcm = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0

    if pcm.size == 0:
        return {"energy": [], "peaks": [], "coverage": 0.0, "duration": 0.0}

    dur = pcm.size / rate
    win = max(1, int(window_s * rate))
    n_win = max(1, int(dur / window_s))
    trimmed = pcm[: win * n_win]
    frames = trimmed.reshape(n_win, win)

    rms = np.sqrt(np.mean(frames ** 2, axis=1))

    # normalize by the 99.5th percentile so a few loud spikes don't flatten the rest
    ref = np.percentile(rms, 99.5) or 1e-6
    energy = (rms / ref).clip(0, 1).round(4).tolist()

    # local maxima above 1.5x the median
    med = float(np.median(rms[rms > 0])) if (rms > 0).any() else 0.0
    peaks = []
    if med > 0:
        for i in range(1, len(rms) - 1):
            if rms[i] > med * 1.5 and rms[i] >= rms[i - 1] and rms[i] > rms[i + 1]:
                peaks.append(round(i * window_s, 3))
        # de-cluster peaks closer than 1s
    de_clustered: list[float] = []
    for t in peaks:
        if not de_clustered or t - de_clustered[-1] >= 1.0:
            de_clustered.append(t)

    non_silent = float(np.mean(rms > max(med * 0.35, 1e-4))) if rms.size else 0.0
    return {
        "energy": energy,
        "peaks": de_clustered,
        "coverage": round(non_silent, 4),
        "duration": round(dur, 3),
        "sample_rate": rate,
    }
