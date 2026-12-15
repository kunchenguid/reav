# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = [
#   "numpy==2.2.6",
#   "scipy==1.15.3",
#   "onnxruntime==1.22.1",
#   "misaki==0.9.4",
#   "num2words==0.5.14",
#   "spacy==3.8.21",
#   "en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl",
#   "tinysoundfont==0.3.7",
# ]
# [tool.uv]
# # tinysoundfont asks for pyaudio only to play live; it is never imported here
# # and has no macOS wheel, so it is left out.
# override-dependencies = ["pyaudio; sys_platform == 'never'"]
# ///
"""The launch film's soundtrack from its cue sheet: narration, score, effects, mix.

    uv run sound.py --cues cues.json --work WORKDIR --out sound.wav

Narration is Kokoro v1.0 (Apache-2.0 weights) run with onnxruntime on misaki's
phonemes. Sampled instruments are GeneralUser GS v2.0.3 (its licence is saved
beside it) played by tinysoundfont; the rest is synthesis. Downloads and the
narration cache live in WORKDIR. Hit, cut, narration and silence times are read
from the cue sheet; the chords and parts below are written for its ten beats.
"""

import argparse
import hashlib
import json
import re
import subprocess
import urllib.request
import wave
from pathlib import Path

import numpy as np
import tinysoundfont
from scipy import ndimage, signal

SR = 48000
BEAT = 1 / 3  # seconds; the 180 BPM grid, heard as eighth notes at 90
SEED = 20261214
VOICE, VOICE_SPEED, VOICE_GAIN = "af_heart", 0.9, 5  # gain in dB before the master
# Kokoro runs a final t into the next word here ("check to against", "craft to
# make"); a fuller vowel and a full stress keep the words apart.
RESPELL = {" əɡˈɛnst": " ʌɡˈɛnst", ". mˌAk": ". mˈAk"}
KOKORO = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
)
GUGS = "https://raw.githubusercontent.com/mrbumpy409/GeneralUser-GS/97049183643d5fc5a9322a69c5b09efb667c6c3a/"
FILES = {  # name in WORKDIR: where it comes from
    "kokoro-v1.0.onnx": KOKORO + "kokoro-v1.0.onnx",
    "voices-v1.0.bin": KOKORO + "voices-v1.0.bin",
    "GeneralUser-GS.sf2": GUGS + "GeneralUser-GS.sf2",
    "GeneralUser-GS-LICENSE.txt": GUGS + "documentation/LICENSE.txt",
}
SHA256 = {
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
    "GeneralUser-GS.sf2": "9575028c7a1f589f5770fccc8cff2734566af40cd26ed836944e9a5152688cfe",
    "GeneralUser-GS-LICENSE.txt": "7b32efefdf95ce38a043799f0659853ddc00fbaa14d8c50f0aca16b9b8b405be",
}
# Kokoro's phoneme table: each symbol's token id, as in the model's config.json.
SYMBOLS = ';:,.!?—…"()“” ̃ʣʥʦʨᵝꭧAIOQSTWYᵊabcdefhijklmnopqrstuvwxyzɑɐɒæβɔɕçɖðʤəɚɛɜɟɡɥɨɪʝɯɰŋɳɲɴøɸθœɹɾɻʁɽʂʃʈʧʊʋʌɣɤχʎʒʔˈˌːʰʲ↓→↗↘ᵻ'
SYMBOL_IDS = (
    "1 2 3 4 5 6 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 31 33 35 36 39 41 "
    "42 43 44 45 46 47 48 50 51 52 53 54 55 56 57 58 59 60 61 62 63 64 65 66 67 68 69 "
    "70 71 72 75 76 77 78 80 81 82 83 85 86 87 90 92 99 101 102 103 110 111 112 113 "
    "114 115 116 118 119 120 123 125 126 128 129 130 131 132 133 135 136 138 139 140 "
    "142 143 147 148 156 157 158 162 164 169 171 172 173 177"
)
VOCAB = dict(zip(SYMBOLS, map(int, SYMBOL_IDS.split()), strict=True))

# The score, in beats. Columns: start, end; the pad's level (dB), cutoff (Hz),
# attack and release (s); the bass's level (0 is none), beats between its notes
# (0 holds one note) and how far each note decays; the bass note; the voicing.
CHORDS = """
0    12   -9  700  2.5  1.0   0    0 0    D1   D3 A3 E4 F4 A4
12   18   -5  1100 1.2  0.15  0.5  0 0    Bb1  Bb2 F3 A3 D4 F4
18   24   -13 700  0.3  0.6   0.45 3 0.8  D1   D3 A3 D4 F4
24   28   -8  900  0.3  0.6   0.8  1 0.5  D1   D3 A3 D4 F4
28   32   -7  1100 0.3  0.6   0.85 1 0.5  Bb1  Bb2 F3 Bb3 D4 F4
32   36   -6  1400 0.3  0.6   0.9  1 0.5  F1   F3 A3 C4 F4 A4
36   41   -5  1900 0.3  0.12  1.0  1 0.5  C2   C3 G3 C4 E4 G4
44   51   -2  1500 0.15 1.0   0.35 0 0    Bb1  Bb2 F3 A3 C4 D4 F4
51   57   -7  1000 0.5  0.9   0.5  0 0.4  D1   D3 A3 E4 F4 A4
57   62   -7  1000 0.5  0.9   0.5  0 0.4  Bb1  Bb2 F3 A3 D4 F4
62   68   -6  1200 0.5  0.9   0.55 0 0.4  F1   F3 A3 C4 G4 A4
68   73   -6  1200 0.5  0.7   0.55 0 0.4  C2   C3 G3 C4 E4 G4
73   79   -8  1100 0.3  0.6   0.8  2 0.5  D1   D3 A3 D4 F4
79   83   -8  1100 0.2  0.6   0.8  2 0.5  Bb1  Bb2 F3 Bb3 D4
83   89   -7  1200 0.2  0.6   0.8  2 0.5  F1   F3 A3 C4 F4
89   94   -7  1300 0.2  0.6   0.8  2 0.5  C2   C3 G3 C4 E4
94   98   -6  1400 0.3  0.5   0.9  1 0.5  G1   G2 D3 G3 Bb3 D4
98   102  -5  1900 0.3  0.5   1.0  1 0.5  A1   A2 E3 A3 D4 E4
102  104  -4  2600 0.2  0.04  1.1  1 0.5  A1   A2 E3 A3 C#4 E4
104  105  -3  1500 .004 0.3   1.0  0 0.85 Bb1  Bb2 F3 Bb3 D4 F4 D5
105  106  -3  2100 .004 0.3   1.0  0 0.85 C2   C3 G3 C4 E4 G4 E5
106  107  -3  3000 .004 0.3   1.0  0 0.85 D2   D3 A3 D4 F4 A4 F5
107  110  -2  4200 .004 1.0   1.0  0 0.85 D1   D2 A2 D3 A3 E4 A4 D5 A5
"""
# Piano, as beat:note:velocity:beats held. A rising question in the hook, its
# falling answer in the explain beat, light echoes in proof.
PIANO = """
0:D4:50:6 0:A4:44:6 4:D5:46:4 6:E5:42:4 8:F5:50:6 12:Bb3:44:5 12:D5:48:4 15:A5:40:3
44:Bb1:66:7 44:Bb2:60:7
51:D3:56:4 53:A3:46:4 51:F5:60:2 53:E5:52:2 55:D5:54:1.5 56:A4:46:3
57:Bb2:56:4 59:F3:46:3 57:D5:58:2 59:F5:54:2 61:A5:50:2
62:F3:56:4 64:C4:46:4 62:A5:62:2 64:G5:54:2 66:F5:54:1.5 67:C5:48:3
68:C3:56:4 70:G3:46:3 68:E5:58:2 70:D5:52:2 72:E5:50:2
73:D5:50:3 73:A5:46:3 79:D5:48:3 79:F5:44:3
83:C5:48:3 83:A5:44:3 89:E5:48:3 89:G5:44:3
"""
PLUCK = {"teardown": 74, "build": 78, "proof": 70, "reassembly": 80}  # first velocity
# The drum chart. Columns: section, sound, beats between strikes, the first
# strike's beat in the section, level at that strike and at the section's end,
# pan, and how far through the section (0 to 1) the part comes in.
DRUMS = """
teardown   kick 3   0   0.6  0.6   0    0
teardown   tick 1   0.5 0.3  0.3   0.5  0
teardown   rim  6   3   0.4  0.4  -0.4  0
build      kick 2   0   0.75 1.0   0    0
build      rim  4   3   0.6  0.9  -0.4  0
build      tom  4   3   0.5  1.0   0.3  0
build      tick 1   0.5 0.35 0.7   0.5  0
build      hat  1   0   0.33 0.5  -0.6  0.45
build      hat  1   0.5 0.17 0.25 -0.6  0.45
explain    hat  4   0   0.14 0.14 -0.4  0
explain    hat  4   2   0.14 0.14  0.4  0
proof      kick 4   0   0.8  0.8   0    0
proof      rim  4   2   0.55 0.55 -0.4  0
proof      tick 1   0.5 0.3  0.3   0.5  0
reassembly kick 2   0   0.8  1.0   0    0
reassembly kick 2   1   0.92 1.0   0    0.6
reassembly hat  1   0   0.25 0.6   0.6  0
reassembly hat  1   0.5 0.1  0.24  0.6  0
reassembly roll 0.5 0   0.1  0.6  -0.2  0.4
"""
# The desk. Each bus: its level in dB before the master, then its hall and room
# sends in dB against that level (- is none). The room widens close sources.
BUSES = """
sub    -15    -   -
bass   -16    -   -
pad    -13.5 -8   -
pulse  -9   -14  -6
piano   2    -7  -5
drums  -12  -17 -10
fx     -14   -5   -
clicks -10    -   -
hits   -9    -9 -12
coda    4    -6   -
"""
DESK = [row.split() for row in BUSES.strip().splitlines()]
GAIN = {k: float(g) for k, g, _, _ in DESK}
HALL = {k: float(h) for k, _, h, _ in DESK if h != "-"}
ROOM = {k: float(r) for k, _, _, r in DESK if r != "-"}


def db(x):
    return 10 ** (x / 20)


def hz(note):
    return 440 * 2 ** ((note - 69) / 12)


def midi(name):
    pitch = "C D EF G A B".index(name[0]) + name.count("#") - name.count("b")
    return pitch + 12 * (int(name[-1]) + 1)


def tsec(dur):
    return np.arange(int(dur * SR)) / SR


def rms(x):
    return float(np.sqrt(np.mean(np.square(x)) + 1e-20))


def over(a, b):
    return round(20 * np.log10(rms(a) / rms(b)), 1)


def filt(x, kind, freq, order=2, zero=False):
    sos = signal.butter(order, freq, kind, fs=SR, output="sos")
    return (signal.sosfiltfilt if zero else signal.sosfilt)(sos, x, axis=0)


def ar(n, attack, release):
    """Raised-cosine attack and release, in seconds, over n samples."""
    env, a, r = np.ones(n), int(attack * SR), int(release * SR)
    env[:a] = np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    env[n - r :] *= np.cos(np.linspace(0, np.pi / 2, r)) ** 2
    return env


def pan(x, where):
    """Equal-power placement of a mono sound, -1 left to 1 right."""
    angle = (where + 1) * np.pi / 4
    return np.outer(x, [np.cos(angle), np.sin(angle)]) * np.sqrt(2)


def put(buf, t, x, gain=1.0, where=0.0):
    i = round(t * SR)
    x = (pan(x, where) if x.ndim == 1 else x)[: max(0, len(buf) - i)]
    buf[i : i + len(x)] += gain * x


def layer(*parts):
    """Sum sounds of different lengths from a common start."""
    out = np.zeros(max(map(len, parts)))
    for x in parts:
        out[: len(x)] += x
    return out


def level(x):
    """Block RMS in dB, 1000 blocks a second: the rate of every gain control."""
    return 10 * np.log10(np.square(x).reshape(len(x) // 48, -1).mean(1) + 1e-12)


def follow(x, attack, release, n):
    """One-pole smoother of a 1 kHz control, returned as a curve of n samples.

    The rise and fall times are in seconds.
    """
    up, down = np.exp(-0.001 / attack), np.exp(-0.001 / release)
    out, state = np.empty(len(x)), 0.0
    for i, v in enumerate(x):
        k = up if v > state else down
        state = k * state + (1 - k) * v
        out[i] = state
    return np.interp(np.arange(n), np.arange(len(x)) * 48 + 24, out)


def reverb(x, rt60, seed, predelay=0.02, low=140):
    """Convolution with a decorrelated stereo noise tail.

    The top of the tail decays in under half the time of the rest, as in a room.
    """
    t = tsec(rt60 * 1.3)
    noise = np.random.default_rng(seed).standard_normal((len(t), 2))
    lows = filt(noise, "low", 4500) * np.exp(-6.91 * t / rt60)[:, None]
    tops = filt(noise, "high", 4500) * np.exp(-6.91 * t / (0.45 * rt60))[:, None]
    ir = filt(lows + tops, "high", low) * np.minimum(1, t / 0.004)[:, None]
    ir = np.r_[np.zeros((int(predelay * SR), 2)), ir / np.sqrt(np.square(ir).sum(0))]
    wet = [signal.fftconvolve(x[:, c], ir[:, c])[: len(x)] for c in (0, 1)]
    return np.stack(wet, 1)


def saw(freq, t, phase):
    return 2 * ((freq * t + phase) % 1) - 1


def pad(rng, notes, dur, cutoff, attack, release):
    """Three detuned, slowly drifting saws per note and channel.

    No two voices share a phase or a drift, so the left and right never line up:
    the bed is wide and its partials keep moving.
    """
    t = tsec(dur + release)
    x = np.zeros((len(t), 2))
    for note in notes:
        for c in (0, 1):
            for cents in rng.uniform(-10, 10, 3):
                rate = 2 * np.pi * rng.uniform(0.15, 0.6)
                # 0.0023 of the frequency is 4 cents of drift either way
                drift = 0.0023 / rate * np.sin(rate * t + rng.uniform(0, 6.28))
                x[:, c] += saw(hz(note + cents / 100), t + drift, rng.random())
    return filt(x, "low", cutoff) * ar(len(t), attack, release)[:, None] / len(notes)


def sub(note, dur, decay):
    """Sine pushed into tanh: the harmonics carry the note on small speakers."""
    t = tsec(dur)
    w = 2 * np.pi * hz(note) * t
    x = np.tanh(1.2 * (np.sin(w) + 0.15 * np.sin(2 * w)))
    return x * ar(len(t), 0.012, 0.07) * (1 - decay + decay * np.exp(-t / 0.2))


def body(note, dur):
    """The bass's audible octave: two saws under a 240 Hz low-pass."""
    t = tsec(dur)
    x = np.stack([saw(hz(note + c), t, 0.25) for c in (-0.07, 0.07)], 1)
    return filt(x, "low", 240) * ar(len(t), 0.008, 0.07)[:, None]


def thump(f_end, f_drop, t_drop, decay, dur=0.7):
    """Sine whose pitch falls by f_drop to f_end: the core of kick, tom and drop."""
    t = tsec(dur)
    phase = 2 * np.pi * np.cumsum(f_end + f_drop * np.exp(-t / t_drop)) / SR
    return np.sin(phase) * np.exp(-t / decay) * ar(len(t), 0.0005, 0.05)


def burst(rng, dur, low, high, decay, stereo=False):
    """Band-limited noise with an instant attack and an exponential decay."""
    t = tsec(dur)
    noise = rng.standard_normal((len(t), 2) if stereo else len(t))
    x = filt(noise, "bandpass", [low, high])
    return (x.T * np.exp(-t / decay) * ar(len(t), 0, dur / 4)).T


def ping(freqs, decays, amps, dur):
    t = tsec(dur)
    parts = zip(freqs, decays, amps, strict=True)
    return sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t / d) for f, d, a in parts)


def sweep(rng, dur, centre, width=0.8):
    """Stereo noise in a band width octaves wide whose centre follows centre(u)."""
    n = int(dur * SR)
    f, t, z = signal.stft(rng.standard_normal((2, n)), SR, nperseg=1024)
    fc = centre(np.clip(t / dur, 0, 1))
    z *= np.exp(-0.5 * (np.log2(np.maximum(f, 20)[:, None] / fc) / width) ** 2)
    return signal.istft(z, SR, nperseg=1024)[1][:, :n].T


def riser(rng, dur, low, high, tone, octaves, power):
    """Noise band and a two-voice glide that climb to the last sample, then stop.

    The level follows u**power: 3 arrives late, under 1 is there from the start.
    """
    u = tsec(dur) / dur
    noise = sweep(rng, dur, lambda v: low * (high / low) ** v**1.5)
    phase = 2 * np.pi * np.cumsum(hz(tone) * 2 ** (octaves * u**2)) / SR
    glide = [np.sin(phase * k) + 0.4 * np.sin(2 * phase * k) for k in (0.997, 1.003)]
    out = (noise + 0.25 * np.stack(glide, 1)) * (u**power)[:, None]
    return out * ar(len(u), 0, 0.004)[:, None]


def whoosh(rng, direction):
    """A noise band that rises, falls and crosses the stereo field in 0.45 s."""
    u = tsec(0.45) / 0.45
    x = sweep(rng, 0.45, lambda v: 500 * 8 ** np.sin(np.pi * v), 0.6)
    angle = (direction * (2 * u - 1) * 0.8 + 1) * np.pi / 4
    return x * (np.sin(np.pi * u) ** 2 * np.stack([np.cos(angle), np.sin(angle)])).T


def shutter(rng, tone=1.0, top=7000):
    """A curtain strike, then a softer second curtain about 36 ms later."""
    out = np.zeros(int(0.13 * SR))
    second = 0.036 + rng.uniform(-0.003, 0.003)
    for at, amp, k in ((0, 1.0, tone), (second, 0.45, 0.8 * tone)):
        freqs = [620 * k, 1480 * k, 3100 * k]
        frame = ping(freqs, [0.009, 0.006, 0.012], [0.5, 0.35, 0.12], 0.06)
        both = amp * layer(burst(rng, 0.04, 1200 * k, top, 0.004), frame)
        out[int(at * SR) :][: len(both)] += both
    return out


def drum(rng, kind, tune=1.0):
    """The kit: a pitched thump or ping under a short noise burst."""
    if kind == "kick":
        beater = 0.2 * burst(rng, 0.03, 700, 3500, 0.004)
        return layer(np.tanh(1.5 * thump(47, 75, 0.03, 0.15)), beater)
    if kind == "tom":
        skin = 0.25 * burst(rng, 0.08, 300, 1600, 0.02)
        return layer(thump(72 * tune, 45 * tune, 0.05, 0.2), skin)
    if kind == "rim":
        wood = ping([510, 1830], [0.02, 0.012], [0.6, 0.5], 0.12)
        return layer(wood, burst(rng, 0.05, 2500, 9000, 0.008))
    if kind == "roll":
        return layer(burst(rng, 0.1, 1500, 9000, 0.03), ping([190], [0.05], [0.5], 0.1))
    return 0.7 * burst(rng, 0.1, 6000, 15000, 0.03 if kind == "hat" else 0.012)


def fetch(work, name):
    path = work / name
    if not path.exists():
        part = path.with_name(name + ".part")
        urllib.request.urlretrieve(FILES[name], part)
        if hashlib.sha256(part.read_bytes()).hexdigest() != SHA256[name]:
            raise SystemExit(f"{name}: the download does not match its checksum")
        part.rename(path)
    return path


def write_wav(path, x, rate=SR, width=3):
    q = np.round(np.clip(x, -1, 1) * (2 ** (8 * width - 1) - 1)).astype("<i4")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1 if x.ndim == 1 else x.shape[1])
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(q.view(np.uint8).reshape(-1, 4)[:, :width].tobytes())


class Narrator:
    """Kokoro lines cached as 24 kHz WAVs; the model loads only on a cache miss."""

    def __init__(self, work):
        self.work, self.model = work, None

    def speak(self, text, speed):
        key = f"{VOICE}|{speed:.2f}|{text}|{RESPELL}".encode()
        path = self.work / "narration" / f"{hashlib.sha256(key).hexdigest()[:16]}.wav"
        if not path.exists():
            path.parent.mkdir(exist_ok=True)
            write_wav(path, self.synthesise(text, speed), 24000, 2)
        with wave.open(str(path)) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768
        return signal.resample_poly(x, 2, 1)

    def synthesise(self, text, speed):
        if self.model is None:
            import onnxruntime
            from misaki import en

            opts, cpu = onnxruntime.SessionOptions(), ["CPUExecutionProvider"]
            opts.intra_op_num_threads = 4
            model = str(fetch(self.work, "kokoro-v1.0.onnx"))
            self.model = onnxruntime.InferenceSession(model, opts, providers=cpu)
            self.styles = np.load(fetch(self.work, "voices-v1.0.bin"))[VOICE]
            self.g2p = en.G2P(trf=False, british=False, fallback=None)
        phonemes = self.g2p(text)[0]
        for said, better in RESPELL.items():
            phonemes = phonemes.replace(said, better)
        if unknown := sorted(set(phonemes) - set(VOCAB)):
            raise SystemExit(f"No Kokoro token for {unknown} in {text!r} ({phonemes})")
        ids = [VOCAB[p] for p in phonemes]
        feed = {
            "tokens": np.array([[0, *ids, 0]], np.int64),
            "style": self.styles[len(ids) - 1].astype(np.float32),
            "speed": np.array([speed], np.float32),
        }
        return self.model.run(None, feed)[0].ravel()


def trim(x):
    """Cut to the spoken part: 40 dB under the line's peak level, with a short tail.

    2 ms (96 samples) are kept ahead of the first sound for the fade-in.
    """
    env = ndimage.uniform_filter1d(np.abs(x), 240)
    loud = np.flatnonzero(env > 0.01 * env.max())
    first, last = max(0, loud[0] - 96), loud[-1]
    x = x[first : last + int(0.08 * SR)].copy()
    return x * ar(len(x), 0.002, 0.08), float(last - first) / SR


def narrate(work, cues):
    """The dry, level-matched voice track and where each line landed."""
    narrator, lines = Narrator(work), []
    voice = np.zeros(round(cues["duration"] * SR))
    for line in cues["narration"]["lines"]:
        slot, speed = line["latest_end"] - line["start"], VOICE_SPEED
        while True:
            x, spoken = trim(narrator.speak(line["text"], speed))
            if spoken <= slot or speed >= 1.1:
                break
            speed = float(min(1.1, np.ceil(speed * spoken / slot * 100) / 100))
        i = round(line["start"] * SR) - 96
        voice[i : i + len(x)] += x * db(-20) / rms(x[: int(spoken * SR)])
        end = round(line["start"] + spoken, 3)
        lines.append(line | {"end": end, "speed": speed, "fits": spoken <= slot})
        if spoken > slot:
            print(f"Too long for its slot even at speed {speed}: {line['text']!r}")
    return voice, lines


def voice_chain(x):
    """High-pass, de-ess, 3:1 compression, a short room; returns stereo."""
    x = filt(x, "high", 80, 4)
    ess = filt(x, "bandpass", [5000, 10000], zero=True)
    cut = follow(np.clip(level(ess) + 42, 0, 12) * 0.8, 0.002, 0.06, len(x))
    x = x - ess * (1 - db(-cut))
    high = level(x) + 24  # dB over the threshold, with a 6 dB soft knee
    squash = np.where(high > 3, high, np.clip(high + 3, 0, None) ** 2 / 12) * (2 / 3)
    x = x * db(-follow(squash, 0.008, 0.12, len(x)))
    x = x + 0.19 * filt(x, "bandpass", [2200, 4500], 1, zero=True)  # +1.5 dB presence
    # Kokoro's hardest vowel onsets stand 19 dB over the line; hold them to 12.
    x = x * limiter(x, -8)
    dry = np.stack([x, x], 1)
    return db(VOICE_GAIN) * (dry + db(-22) * reverb(dry, 0.35, 3, 0.008, 200))


def play(sf2, program, notes, n, bend=0):
    """Render (start s, held s, key, velocity) notes on one soundfont preset."""
    synth = tinysoundfont.Synth(samplerate=SR, gain=0)
    synth.program_select(0, synth.sfload(str(sf2)), 0, program)
    synth.pitchbend(0, 8192 + bend)
    events = [(round(t * SR), 1, k, v) for t, d, k, v in notes]
    events += [(round((t + d) * SR), 0, k, 0) for t, d, k, v in notes]
    out, pos = np.zeros((n, 2), np.float32), 0
    for at, on, key, vel in sorted(events) + [(n, 0, 0, 0)]:
        at = min(max(at, 0), n)
        if at > pos:
            block = synth.generate(at - pos)
            out[pos:at] = np.frombuffer(block, np.float32).reshape(-1, 2)
            pos = at
        synth.noteon(0, key, vel) if on else synth.noteoff(0, key)
    return out.astype(float)


def wide(sf2, program, notes, n):
    """Two takes a few cents apart, one per side: an ensemble instead of a point."""
    left, right = (play(sf2, program, notes, n, b).mean(1) for b in (-200, 200))
    return np.stack([left + 0.25 * right, right + 0.25 * left], 1)


def compose(cues, sf2):
    """Every layer of the music and effects, as stereo buses before the mix."""
    rng = np.random.default_rng(SEED)
    n = round(cues["duration"] * SR)
    bus = {k: np.zeros((n, 2)) for k in GAIN}
    hits, clock, pump = cues["hits"], np.arange(n) / SR, np.zeros(n)
    sampled = ("piano", "coda", "guitar", "marimba", "strings", "taiko", "glock")
    tracks = {k: [] for k in sampled}
    # Section bounds in beats, snapped to the film's frames (an eighth of a beat).
    part = {
        b["beat"]: [round(b[k] / BEAT * 8) / 8 for k in ("start", "end")]
        for b in cues["beats"]
    }

    def note(track, beat, held, key, vel):
        # the sampled piano takes about 4 ms to speak, so it starts that early
        lead = 0.004 if track in ("piano", "coda") else 0
        tracks[track].append((beat * BEAT - lead, held * BEAT, key, int(vel)))

    def strike(kind, beat, gain, where=0.0, tune=1.0):
        put(bus["drums"], beat * BEAT, drum(rng, kind, tune), gain, where)
        if kind == "kick":
            i = round(beat * BEAT * SR)
            pump[i : i + SR // 2] += gain * np.exp(-tsec(0.5) / 0.1)

    def grid(a, e, step, origin):
        """Beats on the section's grid inside a chord, plus the chord's own start."""
        first = origin + np.ceil((a - origin) / step - 1e-6) * step
        return sorted({a, *np.arange(first, e - 1e-6, step)})

    for row in CHORDS.strip().splitlines():
        cells = row.split()
        a, e, gain, cutoff, attack, release, bass, step, decay = map(float, cells[:9])
        root, *notes = map(midi, cells[9:])
        sec = next(k for k, (s0, s1) in part.items() if s0 <= a < s1)
        (s0, s1), lineup = part[sec], sec == "lineup"
        chord = pad(rng, notes, (e - a) * BEAT, cutoff, attack, release)
        if lineup:  # stabs: the first three are short, the fourth rings
            ring = 0.2 if e - a < 2 else 0.45
            chord *= np.exp(-tsec(len(chord) / SR) / ring)[:, None]
        put(bus["hits" if lineup else "pad"], a * BEAT, chord, db(gain))
        if sec in ("hold", "explain", "proof", "reassembly", "lineup"):
            early = 0 if lineup else 0.12
            for key in notes[:5]:
                note("strings", a - early, e - a + early, key, 92 if lineup else 62)
        starts = (grid(a, e, step, s0) if step else [a]) if bass else []
        for b, nxt in zip(starts, [*starts[1:], e]):
            low = sub(root, (nxt - b) * BEAT, decay)
            if sec == "hook":
                low *= np.linspace(0, 1, len(low)) ** 2
            put(bus["sub"], b * BEAT, low, bass * (1 + 0.2 * (a - s0) / (s1 - s0)))
            put(bus["bass"], b * BEAT, body(root + 12, (nxt - b) * BEAT * 0.9), bass)
        order = [0, 0, 1, 0, 2, 0] if sec == "teardown" else [0, 1, 2, 1, 3, 1, 2, 1]
        for b in grid(a, e, 1, s0) if sec in PLUCK else ():
            i, r = round(b - s0), (b - s0) / (s1 - s0)
            key = notes[order[i % len(order)] % len(notes)]
            if sec == "reassembly":
                key = notes[i % 4] + 12 * (i // 4 % 2)
            vel = PLUCK[sec] + 16 * r + 12 * (i % 4 == 0) + rng.integers(-4, 5)
            note("guitar", b, 0.8, key, vel)
            if sec != "teardown" and (sec != "build" or r > 0.2):
                note("marimba", b, 0.8, key + 12, vel - 22)
                if r > 0.45 and sec != "proof":
                    note("marimba", b + 0.5, 0.4, key + 19, vel - 30)
        if lineup:
            for key in (root, root + 12, *notes[2:]):
                note("piano", a, e - a, key, 104 + 3 * (a - s0))
            note("taiko", a, 2, 45, 118)
            note("glock", a, 2, notes[-1] + 12, 84 + 6 * (a - s0))
        if sec == "explain":
            strike("kick", a, 0.55)

    for token in PIANO.split():
        b, name, vel, held = token.split(":")
        note("piano", float(b), float(held), midi(name), int(vel))
    for name, vel in (("D4", 72), ("D3", 56)):
        note("coda", hits["last_note"][0] / BEAT, 1.6, midi(name), vel)

    for row in DRUMS.strip().splitlines():
        sec, kind, *nums = row.split()
        every, first, g0, g1, where, enter = map(float, nums)
        s0, s1 = part[sec]
        for b in np.arange(s0 + first, s1 - 1e-6, every):
            if sec == "proof" and kind == "kick" and b > s1 - 2:
                continue  # the fill below takes the last beat
            r = (b - s0) / (s1 - s0)
            if r >= enter:
                strike(kind, b, g0 + (g1 - g0) * (r - enter) / (1 - enter), where)
    for k, gain in ((0, 0.8), (0.5, 1.0)):  # the fill into the burst
        strike("tom", part["build"][1] - 1 + k, gain, -0.25, 1 + 0.3 * k)
    for k, gain in ((0, 0.6), (0.5, 0.8)):  # the fill into reassembly
        strike("tom", part["proof"][1] - 1 + k, gain, -0.25, 1 + 0.3 * k)
    for k, t in enumerate(hits["locks"]):
        strike("tom", t / BEAT, 0.7 + 0.1 * k, 0.3 * (-1) ** k, 1 + 0.12 * k)
        latch = ping([2100 * 1.06**k, 420], [0.015, 0.01], [0.5, 0.5], 0.08)
        lock = layer(burst(rng, 0.03, 3000, 9000, 0.002), latch)
        put(bus["fx"], t, lock, 1.0, 0.2 * (-1) ** k)
    # Each kick dips the sustained low layers by up to 3 dB so it has room to land.
    for name in ("sub", "bass", "pad"):
        bus[name] *= 1 - 0.3 * np.clip(pump, 0, 1)[:, None]

    for name, dur, low, high, tone, octaves, power, gain in (
        ("hook", 1.5, 300, 4000, "D3", 1, 3, 0.5),
        ("build", 2.0, 400, 6000, "A3", 1, 3, 0.7),
        ("burst", 0.97, 1500, 9000, "A4", 1, 0.7, 0.5),
        ("reassembly", 3.3, 300, 7000, "A3", 2, 3, 0.8),
    ):
        # Each stops 30 ms short: a breath of nothing makes the landing hit harder.
        x = riser(rng, dur, low, high, midi(tone), octaves, power)
        put(bus["fx"], part[name][1] * BEAT - dur - 0.03, x, gain)
    s0, s1 = part["build"]
    fast = [c for c in cues["cuts"] if s0 < c / BEAT < s1 and round(c / BEAT) % 4 == 3]
    for k, t in enumerate(fast):
        put(bus["fx"], t - 0.225, whoosh(rng, (-1) ** k), 0.6)
    for k, t in enumerate(hits["shutter_clicks"]):
        click = shutter(rng, rng.uniform(0.94, 1.06))
        put(bus["clicks"], t, click, rng.uniform(0.85, 1.0), 0.15 * (-1) ** k)
    for t in hits["soft_shutter"]:
        put(bus["fx"], t, filt(shutter(rng, 0.8, 4000), "low", 2500), 0.8, -0.1)
    for t in hits["impact"]:
        drop = thump(31, 62, 0.22, 0.85, 3.0)
        boom = filt(rng.standard_normal(len(drop)), "low", 140, 4)
        drop += 4 * boom * np.exp(-tsec(3) / 0.3)
        thud = 0.5 * burst(rng, 0.2, 60, 1400, 0.02)
        put(bus["hits"], t, np.tanh(1.4 * layer(drop, thud)))
        put(bus["fx"], t, burst(rng, 0.5, 400, 7000, 0.08, True), 0.5)
        note("taiko", t / BEAT, 3, 40, 96)
    for k, t in enumerate(hits["lineup"]):
        low = thump(44, 100, 0.028, 0.25) + 0.6 * thump(98, 30, 0.04, 0.18)
        knock = 0.4 * burst(rng, 0.1, 200, 1200, 0.03)
        # 4 ms of broadband crack: the hit reads as one onset, not a swell
        crack = 1.2 * burst(rng, 0.03, 120, 7000, 0.004)
        put(bus["hits"], t, layer(np.tanh(1.6 * low), knock, np.tanh(crack)))
        ring = 0.05 + 0.03 * k + 0.2 * (k == 3)
        shine = burst(rng, 1.2, 3000 + 900 * k, 17000, ring, True)
        put(bus["hits"], t, shine, 0.3 + 0.07 * k)

    for name, program, target, gain, where in (
        ("piano", 0, "piano", 1.0, None),
        ("coda", 0, "coda", 1.0, None),
        ("guitar", 28, "pulse", 1.0, -0.35),
        ("marimba", 12, "pulse", 2.0, 0.35),
        ("taiko", 116, "hits", 1.5, 0.0),
        ("glock", 9, "hits", 1.2, 0.25),
    ):
        take = play(sf2, program, tracks[name], n)
        bus[target] += gain * (take if where is None else pan(take.mean(1), where))
    bus["pad"] += 2.0 * wide(sf2, 48, tracks["strings"], n)
    # Ping-pong echo of the pulse a dotted sixteenth behind; the teardown stays dry.
    echo = filt(bus["pulse"].mean(1), "low", 2800) * (clock >= part["build"][0] * BEAT)
    for k in range(1, 5):
        d = round(k * 0.75 * BEAT * SR)
        bus["pulse"][d:, k % 2] += 0.42**k * 1.4 * echo[:-d]
    # Air: decorrelated noise above 6 kHz that breathes with the pad.
    air = filt(rng.standard_normal((n, 2)), "high", 6000)
    bus["pad"] += 0.05 * air * follow(db(level(bus["pad"])), 0.05, 0.4, n)[:, None]
    # The burst: the band drops out in 80 ms and leaves the sweep and the clicks.
    s0, s1 = (b * BEAT for b in part["burst"])
    gate = 1 - np.clip((clock - s0) / 0.08 + 0.25, 0, 1) * (clock < s1)
    for name in ("sub", "bass", "pad", "pulse", "drums"):
        bus[name] *= gate[:, None]
    # The fourth hit rings, then drops 14 dB so the last note enters a clear room.
    clear = np.clip((clock - hits["last_note"][0]) / 0.4 + 1, 0, 1)
    for name in bus.keys() - {"coda"}:
        bus[name] *= 1 - 0.8 * np.sin(clear * np.pi / 2)[:, None] ** 2
    return bus


def mix(bus, voice):
    """Sum the buses with their reverb sends and duck the music under the voice."""
    music = sum(db(GAIN[k]) * bus[k] for k in bus)
    for sends, tail in ((HALL, (2.6, 7)), (ROOM, (0.3, 11, 0.004))):
        music += reverb(sum(db(g + GAIN[k]) * bus[k] for k, g in sends.items()), *tail)
    # The key looks 50 ms ahead so the dip is under way when the first phoneme lands.
    key = np.roll(level(voice) > -50, -50).astype(float)
    key[-50:] = 0
    duck = follow(key, 0.08, 0.3, len(music))[:, None]
    presence = filt(music, "bandpass", [1000, 4000], 1, zero=True)
    return (music - 0.3 * duck * presence) * db(-6 * duck)


def ebur128(x, tmp):
    """Integrated loudness, range and true peak as ffmpeg's ebur128 reads them."""
    write_wav(tmp, x)
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(tmp)]
    cmd += ["-af", "ebur128=peak=true", "-f", "null", "-"]
    log = subprocess.run(cmd, capture_output=True, text=True, check=True).stderr
    summary, number = log[log.rindex("Summary:") :], r":\s+(-?[\d.]+)"
    return [float(re.search(k + number, summary)[1]) for k in ("I", "LRA", "Peak")]


def limiter(x, ceiling):
    """Gain that keeps the 4x-oversampled peak under ceiling dBFS.

    The gain is the windowed minimum of what each sample needs, smoothed over the
    same 30 ms: longer than a 36 Hz cycle, so the sub is turned down, not bent.
    """
    peak = np.abs(signal.resample_poly(x, 4, 1, axis=0)).reshape(len(x), -1).max(1)
    need = np.minimum(1, db(ceiling) / np.maximum(peak, 1e-9))
    span = int(0.03 * SR) | 1
    held = ndimage.minimum_filter1d(need, span)
    for _ in range(2):  # two box passes: a triangle no wider than the minimum's window
        held = ndimage.uniform_filter1d(held, span // 2, mode="nearest")
    return held


def master(voice, music, cues, tmp):
    """One gain curve for both stems, so voice + music is still the mix."""
    stems = []
    for x in (voice, music):
        mid, side = x.mean(1), (x[:, 0] - x[:, 1]) / 2
        side = filt(side, "high", 120, zero=True)  # mono below 120 Hz
        stems.append(np.stack([mid + side, mid - side], 1))
    # The fade ends 30 ms before the silence, and every sample after it is zero.
    left = cues["silence"]["start"] - 0.03 - np.arange(len(music)) / SR
    stems = [x * (np.clip(left / 0.6, 0, 1) ** 2)[:, None] for x in stems]
    total, gain = sum(stems), 1.0
    for _ in range(8):
        # 0.5 dB inside the -1.5 dBFS target: an AAC encode adds about 0.2 dB
        curve = gain * limiter(gain * total, -2.0)
        miss = cues["loudness_lufs"] - ebur128(total * curve[:, None], tmp)[0]
        if abs(miss) < 0.05:
            break
        gain *= db(miss)
    return [x * curve[:, None] for x in stems]


def spectrum(x):
    """Band balance, third-octave reach and width by the film's calibration rules."""
    mid, side = x.mean(1), (x[:, 0] - x[:, 1]) / 2
    frames = np.lib.stride_tricks.sliding_window_view(mid, 8192)[::4096]
    power = np.abs(np.fft.rfft(frames * np.hanning(8192), axis=1)) ** 2
    s = power[power.sum(1) > power.sum(1).max() * 1e-4].mean(0)
    f = np.fft.rfftfreq(8192, 1 / SR)
    names, edges = ("sub", "bass", "mid", "presence", "air"), (0, 60, 250, 2000, 6000)
    bands = [s[(f >= a) & (f < b)].sum() for a, b in zip(edges, (*edges[1:], SR / 2))]
    bands = np.round(10 * np.log10(np.array(bands) / s.sum()), 1)
    centre = 25 * 2 ** (np.arange(30) / 3)
    third = [s[(f >= c / 2 ** (1 / 6)) & (f < c * 2 ** (1 / 6))].sum() for c in centre]
    third = 10 * np.log10(np.array(third) / max(third) + 1e-12)
    return {
        "bands_db": dict(zip(names, bands.tolist())),
        "third_octaves_within_20db": int((third > -20).sum()),
        "third_octaves_db": np.round(third, 1).tolist(),
        "side_to_mid_db": over(side, mid),
    }


def onsets(x):
    """Onset times by reav's rule: peaks of log spectral flux at 120 frames a second."""
    y = np.r_[np.zeros(380), signal.resample_poly(x.mean(1), 1, 4)]
    frames = np.lib.stride_tricks.sliding_window_view(y, 480)[::100] * np.hanning(480)
    mag = np.log1p(10 * np.abs(np.fft.rfft(frames, 512)))
    flux = np.maximum(0, np.diff(mag, axis=0, prepend=0)).sum(1)
    box = np.ones(121) / 121
    mean = np.convolve(flux, box, "same")
    sd = np.sqrt(np.maximum(0, np.convolve(flux * flux, box, "same") - mean**2))
    peak = (flux[1:-1] >= flux[:-2]) & (flux[1:-1] >= flux[2:])
    peak &= (flux > mean + 1.5 * sd)[1:-1]
    peak &= flux[1:-1] > 0.05 * np.percentile(flux, 99)
    out = []
    for i in np.flatnonzero(peak) + 1:
        if not out or i - out[-1] >= 9:
            out.append(int(i))
    return np.array(out) / 120


def transient(x, t, span=0.05):
    """Milliseconds from t to the sharpest jump in level above 150 Hz.

    The jump is the energy of the 5 ms after a moment over the 5 ms before it,
    with a floor 40 dB under the loudest point so that silence cannot win.
    """
    i, w, k = round(t * SR), round(span * SR), 120
    seg = filt(x[i - 2 * w : i + 2 * w].mean(1), "high", 150, zero=True)
    energy = ndimage.uniform_filter1d(seg**2, 2 * k)
    energy += 1e-4 * energy.max()
    jump = (energy[2 * k :] / energy[: -2 * k])[w - k : 3 * w - k]
    return round((int(np.argmax(jump)) - w) / SR * 1000, 2)


def report(mixed, voice, music, cues, lines, tmp):
    """Every mix target, measured on the samples that were written."""
    lufs, lra, peak = ebur128(mixed, tmp)
    found, hits = onsets(mixed), cues["hits"]
    build = next(b for b in cues["beats"] if b["beat"] == "build")
    cuts = [c for c in cues["cuts"] if build["start"] <= c < build["end"]]
    near = [float(np.abs(found - c).min()) <= 0.0625 for c in cuts]
    q = np.round(mixed * (2**23 - 1))
    quiet = round(cues["silence"]["start"] * SR)
    v14, m14 = (filt(x, "bandpass", [1000, 4000], zero=True) for x in (voice, music))
    for line in lines:
        a, e = round(line["start"] * SR), round(line["end"] * SR)
        env = ndimage.uniform_filter1d(np.abs(voice[a - 4800 : e, 0]), 240)
        first = np.argmax(env > 0.05 * env.max())
        line["first_sound_ms"] = round((first - 4800) / 48, 1)
        line["voice_over_music_1_4k_db"] = over(v14[a:e], m14[a:e])
    return {
        "duration_s": len(mixed) / SR,
        "sample_rate": SR,
        "bits": 24,
        "integrated_lufs": lufs,
        "loudness_range_lu": lra,
        "true_peak_dbfs": peak,
        "sample_peak_dbfs": round(20 * np.log10(np.abs(mixed).max()), 2),
        "clipped_samples": int((np.abs(q) >= 2**23 - 1).sum()),
        **spectrum(mixed),
        "hit_transient_ms": {
            k: [transient(music, t) for t in v] for k, v in hits.items()
        },
        "lineup_onset_ms": [
            round(1000 * float(np.abs(found - t).min()), 1) for t in hits["lineup"]
        ],
        "build_cuts_with_onset": f"{sum(near)} of {len(cuts)}",
        "silence_from_s": cues["silence"]["start"],
        "silence_is_digital": not q[quiet:].any(),
        "last_sound_s": round(float(np.flatnonzero(q.any(1))[-1] + 1) / SR, 3),
        "narration": lines,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("--cues", "--work", "--out"):
        p.add_argument(flag, type=Path, required=True)
    p.add_argument("--buses", action="store_true", help="also write every bus")
    a = p.parse_args()
    a.work.mkdir(parents=True, exist_ok=True)
    cues, tmp = json.loads(a.cues.read_text()), a.work / "loudness-pass.wav"
    fetch(a.work, "GeneralUser-GS-LICENSE.txt")
    dry, lines = narrate(a.work, cues)
    bus = compose(cues, fetch(a.work, "GeneralUser-GS.sf2"))
    for name, x in bus.items() if a.buses else ():
        write_wav(a.work / f"bus-{name}.wav", x * db(GAIN[name]))
    voice = voice_chain(dry)
    voice, music = master(voice, mix(bus, voice), cues, tmp)
    write_wav(a.out, voice + music)
    write_wav(a.work / "voice.wav", voice)
    write_wav(a.work / "music.wav", music)
    result = report(voice + music, voice, music, cues, lines, tmp)
    tmp.unlink()
    a.out.with_name("sound-report.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "narration"}, indent=2))


if __name__ == "__main__":
    main()
