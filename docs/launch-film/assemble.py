# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=1.26", "pillow>=10.1"]
# ///
"""Assemble the rendered shots on the cue sheet's cuts, finish every frame and add the sound.

Run: uv run assemble.py FRAMES CUES.json SOUND OUT.mp4 [--grain 3.0] [--crf 19]
The finish (darker corners and grain that changes every frame) goes on every
frame, the name card included, so the film is one piece. The film is refused if
its cuts leave the cue sheet or any region of the picture flashes too often.
"""

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from textures import font

# Flashes a second any region may make (WCAG 2.3.1); two opposite swings make one.
FLASH_LIMIT = 3


def name_card(w, h, n):
    """The title on black, coming up over the first third of a second."""
    s = h / 1080
    img = Image.new("RGB", (w, h), (7, 7, 8))
    d = ImageDraw.Draw(img)
    # The initials take the command's orange so the name reav reads out of the title.
    # Each run starts where the whole line's advance puts it, so the spacing matches
    # the title set in one piece.
    title = "Reverse Engineer Any Video"
    bold = font("sans", round(96 * s), 700)
    left = w / 2 - d.textlength(title, font=bold) / 2
    for i, ch in enumerate(title):
        initial = i == 0 or title[i - 1] == " "
        d.text(
            (left + d.textlength(title[:i], font=bold), h * 0.47),
            ch,
            font=bold,
            fill=(214, 122, 92) if initial else (236, 230, 216),
            anchor="ls",
        )
    # The voice has just said the tagline, so the card gives the one thing left: how to get it.
    d.text(
        (w / 2, h * 0.47 + 78 * s),
        "npx skills add kunchenguid/reav",
        font=font("mono", round(30 * s)),
        fill=(214, 122, 92),
        anchor="ms",
    )
    lines = [
        "Made by an agent from a recipe read out of a phone launch film.",
        "No frame, sound or word of that film is used.",
    ]
    for i, line in enumerate(lines):
        d.text(
            (w / 2, h * 0.86 + i * 34 * s),
            line,
            font=font("condl", round(23 * s)),
            fill=(132, 128, 120),
            anchor="ms",
        )
    card = np.asarray(img).astype(np.float32)
    black = np.full_like(card, 7.0)
    return [black + (card - black) * min(1.0, (f + 1) / 8) for f in range(n)]


def finish(frame, k, vignette, strength):
    """Darker corners, and grain that is new on every frame and finest in the mid-tones."""
    rng = np.random.default_rng(1000 + k)
    h, w = frame.shape[:2]
    g = rng.normal(0, 1, (h + 1, w + 1)).astype(np.float32)
    g = (g[:-1, :-1] + g[1:, :-1] + g[:-1, 1:] + g[1:, 1:]) / 2
    y = frame.mean(2) / 255
    amount = strength * (0.45 + 2.2 * y * (1 - y))
    out = frame * vignette[..., None] + (g * amount)[..., None]
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def flashes(path, fps, w, h):
    """For each second starting on a frame, the most brightness swings any screen region makes in it.

    A swing is a change of 0.1 or more in a region's mean relative luminance,
    opposite to the last one, with the darker side under 0.8. Regions are a
    quarter of a 10-degree field at a usual viewing distance.
    """
    qw, qh = w // 4, h // 4
    r, step = round(qh * 41 / 180), max(1, round(qh * 8 / 180))
    ys, xs = np.arange(0, qh - r + 1, step), np.arange(0, qw - r + 1, step)
    dec = subprocess.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-vf",
            f"scale={qw}:{qh}:flags=area",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        stdout=subprocess.PIPE,
    )
    swings, anchor, sign = [], None, None
    while len(raw := dec.stdout.read(qw * qh * 3)) == qw * qh * 3:
        c = np.frombuffer(raw, np.uint8).reshape(qh, qw, 3) / 255.0
        c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        lum = np.pad(
            (c @ [0.2126, 0.7152, 0.0722]).cumsum(0).cumsum(1), ((1, 0), (1, 0))
        )
        y = (
            lum[ys[:, None] + r, xs + r]
            - lum[ys[:, None], xs + r]
            - lum[ys[:, None] + r, xs]
            + lum[ys[:, None], xs]
        ) / (r * r)
        if anchor is None:
            anchor, sign = y, np.zeros(y.shape, np.int8)
            swings.append(np.zeros(y.shape, np.int16))
            continue
        way = np.sign(y - anchor).astype(np.int8)
        swing = (
            (np.abs(y - anchor) >= 0.1)
            & (np.minimum(y, anchor) < 0.8)
            & (way != sign)
            & (way != 0)
        )
        anchor = np.where(swing | ((way == sign) & (sign != 0)), y, anchor)
        sign = np.where(swing, way, sign)
        swings.append(swing.astype(np.int16))
    if dec.wait():
        raise SystemExit("ffmpeg failed while reading the picture back")
    total = np.concatenate(
        [np.zeros((1,) + swings[0].shape, np.int32), np.cumsum(swings, 0)]
    )
    return (total[fps:] - total[:-fps]).max((1, 2))


def main():
    p = argparse.ArgumentParser()
    for name in ("frames", "cues", "sound", "out"):
        p.add_argument(name, type=Path)
    p.add_argument(
        "--grain",
        type=float,
        default=3.0,
        help="grain strength, in 8-bit levels at mid-grey",
    )
    p.add_argument(
        "--crf", type=int, default=19, help="x264 quality; lower is finer and larger"
    )
    a = p.parse_args()
    frames, cues_path, sound, out, grain = a.frames, a.cues, a.sound, a.out, a.grain
    cues = json.loads(cues_path.read_text())
    fps = cues["fps"]
    total = round(cues["duration"] * fps)
    starts = [0] + [round(t * fps) for t in cues["cuts"]]
    shots = sorted(d for d in frames.iterdir() if d.is_dir())
    if len(shots) != len(starts) - 1:
        raise SystemExit(
            f"{len(shots)} rendered shots for {len(starts) - 1} slots before the name card"
        )
    w, h = Image.open(min(shots[0].glob("*.png"))).size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r2 = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2
    vignette = 1 - 0.13 * np.clip(r2 - 0.25, 0, None)
    enc = subprocess.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{w}x{h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-i",
            str(sound),
        ]
        + [
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            str(a.crf),
            "-pix_fmt",
            "yuv420p",
            "-video_track_timescale",
            str(int(fps) * 1000),
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
        ]
        + [
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-movflags",
            "+faststart",
            "-t",
            str(cues["duration"]),
            str(out),
        ],
        stdin=subprocess.PIPE,
    )
    k = 0
    for shot, start, end in zip(shots, starts, starts[1:]):
        files = sorted(shot.glob("*.png"))
        length = end - start
        if len(files) not in (1, length):
            raise SystemExit(f"{shot.name}: {len(files)} frames for a slot of {length}")
        for f in range(length):
            frame = np.asarray(
                Image.open(files[min(f, len(files) - 1)]).convert("RGB")
            ).astype(np.float32)
            enc.stdin.write(finish(frame, k, vignette, grain).tobytes())
            k += 1
    for frame in name_card(w, h, total - starts[-1]):
        enc.stdin.write(finish(frame, k, vignette, grain).tobytes())
        k += 1
    enc.stdin.close()
    if enc.wait() or k != total:
        raise SystemExit(f"encoding failed, or {k} frames were written for {total}")
    probed = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(out),
        ],
        text=True,
    ).strip()
    got = float(probed)
    if abs(got - cues["duration"]) > 2 / fps + 0.05:
        raise SystemExit(
            f"duration {got:.3f} s, recipe {cues['duration']:.3f} s"
        )
    per_second = flashes(out, fps, w, h)
    worst, when = int(per_second.max()), int(per_second.argmax()) / fps
    busy = {
        b["beat"]: int(
            per_second[
                round(b["start"] * fps) : max(
                    round(b["start"] * fps) + 1, round(b["end"] * fps) - fps + 1
                )
            ].max()
        )
        for b in cues["beats"]
    }
    print(
        json.dumps(
            {
                "file": str(out),
                "frames": k,
                "size": [w, h],
                "duration_s": got,
                "most_swings_in_a_second": worst,
                "at_s": when,
                "most_swings_by_beat": busy,
            }
        )
    )
    if worst > 2 * FLASH_LIMIT:
        raise SystemExit(
            f"{worst} brightness swings in the second from {when} s: over {FLASH_LIMIT} flashes a second"
        )


if __name__ == "__main__":
    main()
