import re
import subprocess

import numpy as np

from core import ff


def rhythm(onsets):
    # 120 envelopes/s; score a dominant pulse, not a claim of metre or downbeat.
    if len(onsets) < 480 or not np.any(onsets):
        return None, []
    x = np.array(onsets)
    x = np.minimum(x, x.mean() * 6)
    x -= x.mean()
    corr = np.fft.irfft(abs(np.fft.rfft(x, n=2 * len(x))) ** 2)[:900]
    if corr[0] <= 0:
        return None, []
    corr /= corr[0]
    lag = max(range(36, 104), key=lambda k: corr[k] + 0.5 * corr[2 * k])
    if corr[lag] < 0.08:
        return None, []
    # Refine spacing over eight cycles to reduce cumulative grid drift.
    period = max(range(8 * lag - 12, 8 * lag + 13), key=lambda k: corr[k]) / 8
    grid = np.arange(0, len(x), period)
    phase = max(
        range(round(period)),
        key=lambda i: x[(grid[grid + i < len(x)] + i).astype(int)].mean(),
    )
    return round(7200 / period, 2), [
        round(i / 120, 4) for i in np.arange(phase, len(x), period)
    ]


def audio(media, f, cuts):
    if not f["audio"]:
        return {
            "tempo": None,
            "beats": [],
            "energy_db_per_s": [],
            "brightness_hz": [],
            "silence": [],
            "status": "no audio",
        }
    cmd = ff(
        media,
        "-map",
        "0:a:0",
        "-v",
        "info",
        "-af",
        "silencedetect=n=-45dB:d=0.3,ebur128=peak=true:framelog=verbose",
        "-f",
        "null",
        "-",
    )
    log = subprocess.run(cmd, capture_output=True, check=True).stderr.decode(
        errors="replace"
    )

    def reading(key):
        match = re.findall(key + r":\s+(-?[\d.]+)", log)
        return float(match[-1]) if match else None

    silence = [
        [float(a), float(b)]
        for a, b in re.findall(
            r"silence_start: (\S+).*?silence_end: (\S+)", log, re.DOTALL
        )
    ]
    energy = []
    brightness = []
    onsets = []
    prev = np.zeros(257)
    tail = np.zeros(380)
    with subprocess.Popen(
        ff(
            media,
            "-map",
            "0:a:0",
            "-af",
            "aresample=12000:async=1:first_pts=0",
            "-ac",
            "1",
            "-f",
            "f32le",
            "-",
        ),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as process:
        while chunk := process.stdout.read(48000):
            y = np.frombuffer(chunk, dtype="<f4")
            energy.append(round(float(10 * np.log10(max(1e-12, (y * y).mean()))), 2))
            samples = np.r_[tail, y, np.zeros(-len(y) % 100)]
            tail = samples[-380:]
            windows = np.lib.stride_tricks.sliding_window_view(samples, 480)[
                ::100
            ] * np.hanning(480)
            spectra = abs(np.fft.rfft(windows, 512))
            mean = spectra.mean(0)
            brightness.append(
                round(float(mean @ np.linspace(0, 6000, 257) / (mean.sum() + 1e-10)), 1)
            )
            mag = np.log1p(10 * spectra)
            onsets.extend(
                np.maximum(0, np.diff(mag, axis=0, prepend=prev[None, :])).sum(1)
            )
            prev = mag[-1]
        if process.wait():
            raise ValueError("Audio decoding failed")
    tempo, beats = rhythm(onsets)
    beats = [t for t in beats if t < f["duration"]]
    result = {
        "tempo": tempo,
        "beats": beats,
        "energy_db_per_s": energy,
        "brightness_hz": brightness,
        "silence": silence,
        "lufs": reading("I"),
        "range_lu": reading("LRA"),
        "true_peak_dbfs": reading("Peak"),
    }
    if beats:
        result["cut_alignment"] = cut_alignment(beats, cuts, f["duration"])
    return result


def cut_alignment(beats, cuts, duration):
    """Hard cuts within an eighth of a second of the beat grid, against chance.

    Soft transitions are left out: their time is the middle of a blend, not an edit point.
    """
    radius = 0.125
    covered = sum(min(t + radius, duration) - max(0, t - radius) for t in beats)
    indexes = np.searchsorted(beats, cuts)
    hits = sum(
        any(abs(t - b) <= radius for b in beats[max(0, i - 1) : i + 1])
        for i, t in zip(indexes, cuts)
    )
    return {
        "hits": int(hits),
        "total": len(cuts),
        "radius_s": radius,
        "chance": round(covered / duration, 4),
        "counts": "hard cuts only",
    }
