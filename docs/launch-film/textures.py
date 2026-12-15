# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=2", "pillow>=10.1"]
# ///
"""Draw every texture the set uses: film strips, cards, the rule, the slip, the drawing.

Run: uv run textures.py PICTURES CUES.json OUT
PICTURES holds the seven pictures printed on the film. Fonts are looked for in
the usual font folders; set FILM_FONTS to another folder that holds them.
"""

import json
import math
import os
import sys
from itertools import pairwise
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_DIRS = [
    Path(p) for p in os.environ.get("FILM_FONTS", "").split(os.pathsep) if p
] + [
    Path.home() / "Library/Fonts",
    Path("/Library/Fonts"),
    Path.home() / ".local/share/fonts",
    Path("/usr/share/fonts"),
]
FONTS = {
    "sans": "NotoSans.ttf",
    "serif": "NotoSerifDisplay.ttf",
    "cond": "RobotoCondensed-Medium.ttf",
    "condl": "RobotoCondensed-Light.ttf",
    "mono": "HackNerdFontMono-Regular.ttf",
}
_found = {}

# Millimetres. A wide frame three perforations tall, so the bars between
# pictures read as a letterbox when one frame fills the view.
STRIP_W, PITCH, PIC_W, PIC_H = 35.0, 14.25, 22.0, 9.2
PERF_W, PERF_H, PERF_IN, PERF_PITCH = 2.8, 1.98, 2.0, 4.75
BASE = (14, 11, 9)
AMBER = (222, 150, 60)


def font(name, size, weight=None):
    if name not in _found:
        hits = (
            path
            for folder in FONT_DIRS
            if folder.is_dir()
            for path in folder.rglob(FONTS[name])
        )
        _found[name] = next(hits, None)
        if _found[name] is None:
            raise SystemExit(
                f"font {FONTS[name]} not found; set FILM_FONTS to its folder"
            )
    f = ImageFont.truetype(str(_found[name]), size)
    if weight:
        try:
            f.set_variation_by_axes([weight] + ([100] if name == "sans" else []))
        except (OSError, ValueError):
            pass
    return f


def fit(img, w, h, bias=0.5):
    """Crop to the aspect and resize; bias chooses where the crop sits."""
    a = w / h
    iw, ih = img.size
    if iw / ih > a:
        cw = int(ih * a)
        x = int((iw - cw) * bias)
        img = img.crop((x, 0, x + cw, ih))
    else:
        ch = int(iw / a)
        y = int((ih - ch) * bias)
        img = img.crop((0, y, iw, y + ch))
    return img.resize((w, h), Image.LANCZOS)


def strip(out, frames, ppm, code, first=1, blank=()):
    """frames: one picture path per frame, top to bottom. blank: indexes left unexposed."""
    w, h = round(STRIP_W * ppm), round(PITCH * ppm * len(frames))
    img = Image.new("RGBA", (w, h), (*BASE, 255))
    d = ImageDraw.Draw(img)
    pw, ph = round(PIC_W * ppm), round(PIC_H * ppm)
    cache = {}
    for i, path in enumerate(frames):
        y0 = round((i + 0.5) * PITCH * ppm - ph / 2)
        x0 = (w - pw) // 2
        if i not in blank and path:
            if path not in cache:
                cache[path] = fit(Image.open(path).convert("RGB"), pw, ph)
            pic = cache[path]
            mask = Image.new("L", (pw, ph), 0)
            ImageDraw.Draw(mask).rounded_rectangle(
                (0, 0, pw - 1, ph - 1), round(0.35 * ppm), fill=255
            )
            img.paste(pic, (x0, y0), mask)
        else:
            d.rounded_rectangle(
                (x0, y0, x0 + pw, y0 + ph), round(0.35 * ppm), fill=(26, 21, 17, 255)
            )
    # Perforations, both edges.
    n = int(PITCH * len(frames) / PERF_PITCH)
    for k in range(n):
        yc = (k + 0.5) * PERF_PITCH * ppm
        for x in (PERF_IN, STRIP_W - PERF_IN - PERF_W):
            d.rounded_rectangle(
                (
                    x * ppm,
                    yc - PERF_H * ppm / 2,
                    (x + PERF_W) * ppm,
                    yc + PERF_H * ppm / 2,
                ),
                0.5 * ppm,
                fill=(0, 0, 0, 0),
            )
    # Edge print between the perforations and the picture, read along the strip.
    f = font("mono", max(8, round(0.95 * ppm)))
    lab = Image.new("RGBA", (h, round(1.2 * ppm)), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lab)
    for i in range(len(frames)):
        x = round((i + 0.08) * PITCH * ppm)
        ld.text((x, 0), f"{code} {first + i:02d}", font=f, fill=(*AMBER, 235))
        ld.text((x + round(8.6 * ppm), 0), "▸", font=f, fill=(*AMBER, 200))
    lab = lab.rotate(90, expand=True)
    img.alpha_composite(lab, (round(5.05 * ppm), 0))
    img.save(out)
    return img.size


def sound_strip(out, ppm, seed=7, length=150.0):
    """A 16 mm optical sound strip: two clear wavy bands on black, perforated on one edge."""
    w, h = round(16 * ppm), round(length * ppm)
    img = Image.new("RGBA", (w, h), (*BASE, 255))
    rng = np.random.default_rng(seed)
    y = np.arange(h) / ppm
    env = 0.25 + 0.75 * np.abs(np.sin(y / 9.5)) ** 1.5
    sig = sum(
        rng.uniform(0.3, 1) * np.sin(y * rng.uniform(1.5, 9) + rng.uniform(0, 6))
        for _ in range(7)
    )
    amp = np.clip(np.abs(sig) / 3.2 * env, 0.04, 1)
    a = np.asarray(img).copy()
    for cx in (6.2, 9.6):
        half = (0.25 + 1.25 * amp) * ppm
        xs = np.arange(w)[None, :]
        band = np.abs(xs - cx * ppm) < half[:, None]
        a[band] = (236, 232, 222, 255)
    img = Image.fromarray(a)
    d = ImageDraw.Draw(img)
    for k in range(int(length / 7.62)):
        yc = (k + 0.5) * 7.62 * ppm
        d.rounded_rectangle(
            (1.0 * ppm, yc - 0.63 * ppm, 2.83 * ppm, yc + 0.63 * ppm),
            0.3 * ppm,
            fill=(0, 0, 0, 0),
        )
    img.save(out)


CARD_W, CARD_H = 100.0, 62.0
STOCKS = {
    "cream": ((238, 231, 214), (38, 34, 30), (196, 72, 40)),
    "graphite": ((58, 60, 64), (226, 222, 212), (232, 122, 78)),
    "sage": ((168, 182, 162), (30, 38, 32), (122, 52, 30)),
    "vermilion": ((204, 78, 46), (250, 240, 226), (52, 22, 14)),
}
ROWS = [
    ("RULE", "Eight versions in a second,", "then hold the new one."),
    ("MAKE", "One framing. Three frames each.", ""),
    ("CHECK", "Eight changes in the burst.", "None in the hold."),
    ("FREE", "The subject. The count. The length.", ""),
]


def recipe_card(out, stock, ppm=40):
    paper, ink, accent = STOCKS[stock]
    w, h = round(CARD_W * ppm), round(CARD_H * ppm)
    img = Image.new("RGB", (w, h), paper)
    d = ImageDraw.Draw(img)
    m = round(7 * ppm)
    d.text(
        (m, round(6.2 * ppm)),
        "R E C I P E",
        font=font("cond", round(2.5 * ppm)),
        fill=accent,
        anchor="ls",
    )
    d.text(
        (w - m, round(6.2 * ppm)),
        "C5  ·  a choice to carry",
        font=font("condl", round(2.3 * ppm)),
        fill=ink,
        anchor="rs",
    )
    d.line(
        (m, round(8.4 * ppm), w - m, round(8.4 * ppm)),
        fill=ink,
        width=max(2, round(0.12 * ppm)),
    )
    y = 16.6 * ppm
    for label, a, b in ROWS:
        d.text(
            (m, y),
            label,
            font=font("cond", round(2.35 * ppm)),
            fill=accent,
            anchor="ls",
        )
        d.text(
            (round(27 * ppm), y),
            a,
            font=font("serif", round(3.9 * ppm), 500),
            fill=ink,
            anchor="ls",
        )
        if b:
            y += 5.0 * ppm
            d.text(
                (round(27 * ppm), y),
                b,
                font=font("serif", round(3.9 * ppm), 500),
                fill=ink,
                anchor="ls",
            )
        y += 7.2 * ppm
    d.line(
        (m, h - round(8.2 * ppm), w - m, h - round(8.2 * ppm)),
        fill=ink,
        width=max(2, round(0.08 * ppm)),
    )
    d.text(
        (m, h - round(4.4 * ppm)),
        "reav",
        font=font("sans", round(2.9 * ppm), 700),
        fill=ink,
        anchor="ls",
    )
    d.text(
        (w - m, h - round(4.4 * ppm)),
        "read the craft · make your own",
        font=font("condl", round(2.3 * ppm)),
        fill=ink,
        anchor="rs",
    )
    img.save(out)
    # Height map for the pressed type: ink sits lower than the stock.
    g = np.asarray(img.convert("L")).astype(np.float32)
    pg = 0.2126 * paper[0] + 0.7152 * paper[1] + 0.0722 * paper[2]
    press = np.clip(np.abs(g - pg) / 60.0, 0, 1)
    bump = Image.fromarray((255 - press * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(ppm * 0.03)
    )
    bump.save(out.with_name(out.stem + "-bump.png"))


SLIP_ROWS = [
    ("FIRST CUT", "6.0 s"),
    ("SHOTS", "37"),
    ("BURST", "8 in 1 s"),
    ("HOLD", "no cut"),
    ("LINEUP", "4 on 4 hits"),
    ("ENDS IN", "silence"),
]


def proof_slip(out, ppm=40):
    """A printed slip of this film's own rules, each ticked in pencil."""
    paper, ink, accent = STOCKS["cream"]
    w, h = round(CARD_H * ppm), round(CARD_W * ppm)
    img = Image.new("RGB", (w, h), paper)
    d = ImageDraw.Draw(img)
    m = round(6 * ppm)
    d.text(
        (m, round(9 * ppm)),
        "P R O O F",
        font=font("cond", round(2.5 * ppm)),
        fill=accent,
        anchor="ls",
    )
    d.text(
        (w - m, round(9 * ppm)),
        "reav",
        font=font("sans", round(2.6 * ppm), 700),
        fill=ink,
        anchor="rs",
    )
    d.line(
        (m, round(11.6 * ppm), w - m, round(11.6 * ppm)),
        fill=ink,
        width=max(2, round(0.12 * ppm)),
    )
    y = 22.5 * ppm
    rng = np.random.default_rng(5)
    for label, value in SLIP_ROWS:
        d.text(
            (m, y), label, font=font("cond", round(2.3 * ppm)), fill=accent, anchor="ls"
        )
        d.text(
            (round(24 * ppm), y),
            value,
            font=font("serif", round(3.6 * ppm), 500),
            fill=ink,
            anchor="ls",
        )
        x0 = w - m - 5.2 * ppm + rng.normal(0, 0.15 * ppm)
        y0 = y - 1.6 * ppm + rng.normal(0, 0.15 * ppm)
        tick = [
            (x0, y0),
            (x0 + 1.4 * ppm, y0 + 1.7 * ppm),
            (x0 + 5.0 * ppm, y0 - 3.4 * ppm),
        ]
        d.line(tick, fill=(176, 52, 28), width=round(0.42 * ppm), joint="curve")
        d.line((m, y + 3.0 * ppm, w - m, y + 3.0 * ppm), fill=(*ink,), width=1)
        y += 10.6 * ppm
    d.line(
        (m, h - round(11 * ppm), w - m, h - round(11 * ppm)),
        fill=ink,
        width=max(2, round(0.08 * ppm)),
    )
    d.text(
        (m, h - round(6.4 * ppm)),
        "6 of 6 rules",
        font=font("condl", round(2.5 * ppm)),
        fill=ink,
        anchor="ls",
    )
    img.save(out)
    g = np.asarray(img.convert("L")).astype(np.float32)
    pg = 0.2126 * paper[0] + 0.7152 * paper[1] + 0.0722 * paper[2]
    press = np.clip(np.abs(g - pg) / 60.0, 0, 1)
    Image.fromarray((255 - press * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(ppm * 0.03)
    ).save(out.with_name(out.stem + "-bump.png"))


def scribble(d, rng, x0, y0, x1, lines, gap, ink, width):
    """Handwriting stand-in: wavering strokes broken into word-length runs."""
    for i in range(lines):
        y = y0 + i * gap
        x = x0
        while x < x1 - gap:
            run = rng.uniform(gap * 0.8, gap * 3.2)
            pts = [
                (
                    x + t,
                    y
                    + rng.normal(0, gap * 0.09)
                    + math.sin(t / gap * 5 + i) * gap * 0.12,
                )
                for t in np.arange(0, run, gap * 0.18)
            ]
            if len(pts) > 1 and x + run < x1:
                d.line(pts, fill=ink, width=width, joint="curve")
            x += run + gap * rng.uniform(0.4, 0.9)


def version_card(out, k, ppm=24):
    """Eight earlier ways notes on a film were kept, one card each, same size."""
    rng = np.random.default_rng(100 + k)
    w, h = round(CARD_W * ppm), round(CARD_H * ppm)
    m = round(6 * ppm)
    spec = [
        ((232, 214, 150), (40, 44, 92)),  # yellowed index card, blue ink
        ((246, 244, 238), (30, 30, 30)),  # storyboard panels
        ((190, 192, 190), (22, 22, 24)),  # typed shot list on grey
        ((226, 234, 246), (36, 60, 140)),  # ruled notebook
        ((206, 170, 124), (40, 24, 12)),  # kraft with marker
        ((240, 196, 204), (120, 30, 60)),  # carbon copy form
        ((214, 232, 214), (24, 80, 60)),  # graph paper timeline
        ((250, 224, 92), (30, 30, 34)),  # sticky note with marker
    ][k]
    paper, ink = spec
    img = Image.new("RGB", (w, h), paper)
    d = ImageDraw.Draw(img)
    lw = max(2, round(0.22 * ppm))
    if k == 0:
        d.line(
            (m, round(11 * ppm), w - m, round(11 * ppm)), fill=(196, 72, 40), width=lw
        )
        scribble(d, rng, m, 17 * ppm, w - m, 7, 6 * ppm, ink, lw)
    elif k == 1:
        for r in range(2):
            for c in range(3):
                x, y = m + c * (w - 2 * m) / 3, m + r * (h - 2 * m) / 2
                d.rectangle(
                    (
                        x + ppm,
                        y + ppm,
                        x + (w - 2 * m) / 3 - ppm,
                        y + (h - 2 * m) / 2 - 8 * ppm,
                    ),
                    outline=ink,
                    width=lw,
                )
                scribble(
                    d,
                    rng,
                    x + ppm,
                    y + (h - 2 * m) / 2 - 5 * ppm,
                    x + (w - 2 * m) / 3 - ppm,
                    1,
                    3 * ppm,
                    ink,
                    lw,
                )
    elif k == 2:
        f = font("mono", round(2.6 * ppm))
        for i, row in enumerate(
            [
                "0:00  WIDE   hands on desk",
                "0:04  CLOSE  the part",
                "0:09  INSERT screen",
                "0:14  PUSH   in",
                "0:21  CUT    away",
                "0:32  INSERT burst",
                "0:35  HOLD   new part",
            ]
        ):
            d.text((m, m + i * 7 * ppm), row, font=f, fill=ink)
    elif k == 3:
        for i in range(9):
            d.line(
                (m, m + (i + 1) * 5.6 * ppm, w - m, m + (i + 1) * 5.6 * ppm),
                fill=(150, 176, 220),
                width=max(1, lw // 2),
            )
        d.line(
            (round(16 * ppm), 0, round(16 * ppm), h),
            fill=(220, 120, 120),
            width=max(1, lw // 2),
        )
        scribble(d, rng, 19 * ppm, m + 4.6 * ppm, w - m, 8, 5.6 * ppm, ink, lw)
    elif k == 4:
        for i in range(4):
            x = m + i * (w - 2 * m) / 4
            d.rounded_rectangle(
                (x + 2 * ppm, 14 * ppm, x + (w - 2 * m) / 4 - 2 * ppm, 34 * ppm),
                2 * ppm,
                outline=ink,
                width=lw * 3,
            )
            if i < 3:
                d.line(
                    (
                        x + (w - 2 * m) / 4 - 2 * ppm,
                        24 * ppm,
                        x + (w - 2 * m) / 4 + 2 * ppm,
                        24 * ppm,
                    ),
                    fill=ink,
                    width=lw * 3,
                )
        scribble(d, rng, m, 44 * ppm, w - m, 2, 7 * ppm, ink, lw * 2)
    elif k == 5:
        f = font("cond", round(2.4 * ppm))
        for i in range(6):
            y = m + i * 8.4 * ppm
            d.text(
                (m, y),
                ["SCENE", "TAKE", "LENS", "ROLL", "SOUND", "NOTES"][i],
                font=f,
                fill=ink,
            )
            d.rectangle(
                (22 * ppm, y - ppm, w - m, y + 5.4 * ppm),
                outline=ink,
                width=max(1, lw // 2),
            )
            scribble(
                d,
                rng,
                24 * ppm,
                y + 2.4 * ppm,
                w - m - 2 * ppm,
                1,
                4 * ppm,
                (60, 40, 60),
                lw,
            )
    elif k == 6:
        for x in np.arange(0, w, 2 * ppm):
            d.line((x, 0, x, h), fill=(170, 206, 176), width=1)
        for y in np.arange(0, h, 2 * ppm):
            d.line((0, y, w, y), fill=(170, 206, 176), width=1)
        x = m
        for i in range(11):
            run = rng.uniform(3, 12) * ppm
            d.rectangle(
                (x, 22 * ppm, min(w - m, x + run), 34 * ppm),
                outline=ink,
                width=lw,
                fill=(190, 220, 196) if i % 2 else None,
            )
            x += run
            if x > w - m:
                break
        scribble(d, rng, m, 46 * ppm, w - m, 2, 5 * ppm, ink, lw)
    else:
        scribble(d, rng, m, 14 * ppm, w - m, 4, 10 * ppm, ink, lw * 3)
        d.line((m, 8 * ppm, w - m, 8 * ppm), fill=ink, width=lw * 2)
    img.save(out)


def rule(out, ppm=30, length=150, width=15):
    """Ticks and numbers for a steel rule; white where the steel is engraved."""
    w, h = round(length * ppm), round(width * ppm)
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    f = font("cond", round(3.1 * ppm))
    for mm in range(length + 1):
        x = round(mm * ppm)
        tall = 5.4 if mm % 10 == 0 else 3.8 if mm % 5 == 0 else 2.4
        d.line((x, 0, x, tall * ppm), fill=255, width=max(2, round(0.14 * ppm)))
        if mm % 2 == 0 and mm < length:
            d.line(
                (x + ppm / 2, h, x + ppm / 2, h - 1.4 * ppm),
                fill=255,
                width=max(1, round(0.1 * ppm)),
            )
        if mm % 10 == 0 and 0 < mm < length:
            d.text((x + 0.7 * ppm, 5.2 * ppm), str(mm // 10), font=f, fill=255)
    d.text(
        (2 * ppm, h - 5.4 * ppm), "mm", font=font("condl", round(2.2 * ppm)), fill=255
    )
    img.save(out)


def drawing(out, cues, variant=0, size=(4200, 2970)):
    """A measured drawing of this film's own edit: its shots, cuts, pace and sound."""
    w, h = size
    ink = (34, 46, 78)
    red = (196, 72, 40)
    img = Image.new("RGB", size, (255, 255, 255))
    d = ImageDraw.Draw(img)
    thin, mid = 3, 5
    m = 150
    d.rectangle((m, m, w - m, h - m), outline=ink, width=mid)
    # Title block.
    d.rectangle((w - m - 1150, h - m - 330, w - m, h - m), outline=ink, width=mid)
    d.line((w - m - 1150, h - m - 165, w - m, h - m - 165), fill=ink, width=thin)
    d.text(
        (w - m - 1110, h - m - 300), "EDIT, MEASURED", font=font("cond", 78), fill=ink
    )
    d.text(
        (w - m - 1110, h - m - 135),
        "sheet 1 of 1    scale 1 s : 96 mm    40.000 s    24 fps",
        font=font("condl", 50),
        fill=ink,
    )
    dur = cues["duration"]
    cuts = [0.0, *cues["cuts"], dur]
    x0, x1 = m + 260, w - m - 220
    sx = (x1 - x0) / dur
    # Shot blocks.
    top = 620
    for i, (a, b) in enumerate(pairwise(cuts)):
        xa, xb = x0 + a * sx, x0 + b * sx
        d.rectangle((xa, top, xb, top + 330), outline=ink, width=mid)
        if b - a > 1.2:
            d.line((xa, top, xb, top + 330), fill=ink, width=thin)
            d.line((xa, top + 330, xb, top), fill=ink, width=thin)
            d.text(
                ((xa + xb) / 2, top + 400),
                f"{b - a:.3f}",
                font=font("mono", 40),
                fill=ink,
                anchor="mt",
            )
        elif (i % 2) == 0:
            for yy in range(top + 20, top + 330, 26):
                d.line((xa + 4, yy, xb - 4, yy), fill=ink, width=2)
    d.text((m + 60, top + 120), "SHOTS", font=font("cond", 56), fill=ink)
    # Cut ticks with leaders.
    for c in cues["cuts"]:
        x = x0 + c * sx
        d.line((x, top - 90, x, top), fill=red, width=mid)
    d.text((m + 60, top - 110), "CUTS", font=font("cond", 56), fill=red)
    # Beat brackets.
    y = top - 300
    for b in cues["beats"]:
        xa, xb = x0 + b["start"] * sx, x0 + b["end"] * sx
        d.line((xa, y, xa, y + 60), fill=ink, width=thin)
        d.line((xb, y, xb, y + 60), fill=ink, width=thin)
        d.line((xa, y + 30, xb, y + 30), fill=ink, width=thin)
        d.polygon([(xa, y + 30), (xa + 26, y + 18), (xa + 26, y + 42)], fill=ink)
        d.polygon([(xb, y + 30), (xb - 26, y + 18), (xb - 26, y + 42)], fill=ink)
        if xb - xa > 200:
            d.text(
                ((xa + xb) / 2, y - 14),
                b["beat"].upper(),
                font=font("cond", 46),
                fill=ink,
                anchor="mb",
            )
    # Pace curve: changes a minute over a sliding 2 s window.
    py = 1560
    d.line((x0, py + 380, x1, py + 380), fill=ink, width=thin)
    d.line((x0, py, x0, py + 380), fill=ink, width=thin)
    pts = []
    for t in np.arange(0, dur + 1e-6, 0.125):
        n = sum(1 for c in cues["cuts"] if t - 1 <= c < t + 1)
        pts.append((x0 + t * sx, py + 380 - min(360, n * 30 * 360 / 260)))
    d.line(pts, fill=ink, width=mid, joint="curve")
    for v in (60, 120, 180, 240):
        yy = py + 380 - v * 360 / 260
        d.line((x0 - 18, yy, x0, yy), fill=ink, width=thin)
        d.text((x0 - 30, yy), str(v), font=font("mono", 36), fill=ink, anchor="rm")
        for xx in range(int(x0), int(x1), 44):
            d.line((xx, yy, xx + 14, yy), fill=(150, 160, 186), width=2)
    d.text((m + 60, py - 130), "PACE", font=font("cond", 56), fill=ink)
    d.text((m + 250, py - 118), "changes a minute", font=font("condl", 44), fill=ink)
    # Sound: a level band with the hits marked.
    sy = 2180
    rng = np.random.default_rng(11)
    t = np.linspace(0, dur, 1400)
    level = np.interp(
        t,
        [0, 6, 8, 13.6, 14.7, 17, 24.3, 31.3, 34.6, 36.6, 37.9, 40],
        [0.25, 0.4, 0.85, 1.0, 0.7, 0.5, 0.75, 0.95, 1.0, 0.6, 0.0, 0.0],
    )
    level = level * (0.75 + 0.25 * rng.random(len(t)))
    for tt, lv in zip(t, level):
        x = x0 + tt * sx
        d.line((x, sy + 150 - lv * 140, x, sy + 150 + lv * 140), fill=ink, width=2)
    for hit in cues["hits"]["lineup"] + cues["hits"]["impact"]:
        x = x0 + hit * sx
        d.ellipse((x - 16, sy - 40, x + 16, sy - 8), outline=red, width=mid)
        d.line((x, sy - 8, x, sy + 300), fill=red, width=thin)
    d.text((m + 60, sy + 110), "SOUND", font=font("cond", 56), fill=ink)
    xs = x0 + cues["silence"]["start"] * sx
    d.text((xs + 20, sy + 120), "silence", font=font("condl", 44), fill=red)
    # Notes with leaders.
    f = font("condl", 48)
    notes = [
        (14.1, top + 330, "burst: 8 changes in 1 s", 1130),
        (15.8, top + 330, "hold: 0 changes", 1040),
        (3.0, top + 330, "no cut for 6 s", 1040),
        (35.2, top + 330, "4 cuts on 4 hits", 1040),
    ]
    for tt, ya, text, dy in notes:
        x = x0 + tt * sx
        d.line((x, ya, x + 60, ya + dy - 330), fill=ink, width=thin)
        d.line(
            (x + 60, ya + dy - 330, x + 60 + f.getlength(text) + 20, ya + dy - 330),
            fill=ink,
            width=thin,
        )
        d.text((x + 70, ya + dy - 390), text, font=f, fill=ink)
    # Time scale.
    for s in range(int(dur) + 1):
        x = x0 + s * sx
        d.line(
            (x, top + 500 + 60, x, top + 500 + (110 if s % 5 == 0 else 85)),
            fill=ink,
            width=thin,
        )
        if s % 5 == 0:
            d.text(
                (x, top + 500 + 120),
                f"{s}",
                font=font("mono", 38),
                fill=ink,
                anchor="mt",
            )
    d.line((x0, top + 560, x1, top + 560), fill=ink, width=thin)
    d.text((x1 + 30, top + 540), "s", font=font("mono", 38), fill=ink)
    img.save(out)


def main():
    pics, cues_path, tex = (Path(a) for a in sys.argv[1:4])
    tex.mkdir(parents=True, exist_ok=True)
    cues = json.loads(cues_path.read_text())
    P = {
        "".join(p.stem.split("-")[:2]): str(p)
        for p in sorted(pics.iterdir())
        if p.suffix in (".png", ".jpg")
    }
    hero, lamp, waves, desk = P["old1"], P["old2"], P["old3"], P["old4"]
    dome, scope, dunes = P["new1"], P["new2"], P["new3"]
    # The hero strip carries enough pixels for one frame to fill the view.
    strip(
        tex / "strip-hero.png",
        [waves, waves, waves, hero, hero, hero, hero, hero, lamp, lamp],
        88,
        "RV 2361",
        14,
    )
    strip(tex / "strip-old-a.png", [lamp] * 5 + [desk] * 5, 40, "RV 2361", 31)
    strip(tex / "strip-old-b.png", [desk] * 4 + [waves] * 6, 40, "RV 2361", 52)
    strip(
        tex / "strip-old-c.png",
        [waves] * 3 + [hero] * 4 + [desk] * 3,
        40,
        "RV 2361",
        73,
    )
    strip(
        tex / "strip-new.png", [dome] * 4 + [scope] * 3 + [dunes] * 3, 64, "RV 0016", 1
    )
    strip(tex / "strip-blank.png", [None] * 10, 40, "RV 0016", 1, blank=range(10))
    for name, pic in [
        ("old-hero", hero),
        ("old-lamp", lamp),
        ("old-waves", waves),
        ("old-desk", desk),
        ("new-dome", dome),
        ("new-scope", scope),
        ("new-dunes", dunes),
    ]:
        strip(
            tex / f"piece-{name}.png",
            [pic] * 3,
            40,
            "RV 2361" if name.startswith("old") else "RV 0016",
            1,
        )
    sound_strip(tex / "sound-old.png", 40, 7)
    sound_strip(tex / "sound-new.png", 40, 21)
    for stock in STOCKS:
        recipe_card(tex / f"card-{stock}.png", stock)
    for k in range(8):
        version_card(tex / f"version-{k}.png", k)
    rule(tex / "rule.png")
    proof_slip(tex / "slip.png")
    drawing(tex / "drawing.png", cues)
    print("textures written to", tex)


if __name__ == "__main__":
    main()
