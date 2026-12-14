# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=2", "pillow>=10.1"]
# ///
"""Draw, score and assemble reav's launch film from its edit list.

Every picture is drawn in code and the music is synthesised, so nothing comes
from the reference film whose reading the recipe was written from. Shot starts
and text cards are read from recipe.json, the same file verify.py checks the
finished film against.

    uv run make.py recipe.json OUT --sans NotoSans.ttf --mono Hack.ttf \
        [--measured FOLDER] [--verify verify.json]

--measured names a reav evidence folder of an earlier render; its first shot
sheet and summary.md fill the hook, the first proof and its terminal. --verify
names the verify.json that run wrote; its newest run fills the second proof.
Without them the film shows stand-ins, so render twice: once, measure and
verify that render, then again with its folder and result. It stops before
scoring if any region of the picture flashes more than three times in a second.
"""

import argparse
import json
import math
import re
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT_W, OUT_H = 1280, 720
# Everything is drawn at twice the output size and scaled down once, so lines and type are antialiased.
W2, H2 = 2 * OUT_W, 2 * OUT_H
RATE = 48000

C = {
    "stage": (12, 12, 13),
    "app": (22, 22, 23),
    "panel": (28, 28, 30),
    "raise": (38, 38, 41),
    "line": (42, 42, 45),
    "line2": (59, 59, 64),
    "fg": (236, 236, 238),
    "fg2": (169, 169, 175),
    "fg3": (127, 127, 134),
    "accent": (91, 158, 255),
    "accent_b": (24, 36, 56),
    "label": (250, 214, 80),
    "paper": (239, 233, 220),
    "ink": (38, 42, 50),
    "pencil": (122, 130, 144),
    "blue": (52, 104, 214),
    "grid": (30, 33, 38),
    "gridline": (46, 50, 57),
    "old": (148, 150, 156),
    "oldink": (54, 56, 60),
    "navy": (10, 22, 44),
    "ok": (30, 140, 72),
}

CREDIT = "Shot sheet by reav"
INSTALL = "npx skills add kunchenguid/reav"
AGENTS = ["claude-code", "codex", "cursor", "gemini-cli"]
# Backdrops step 30 or more grey levels apart so the detector sees each cut, while
# staying dark enough that no step changes relative luminance by 0.1, the flash threshold.
LINEUP = [(30, 42, 80), (30, 100, 96), (66, 40, 104), (124, 90, 30)]

FONTS = {}


def font(kind, size, weight=400):
    key = (kind, size, weight)
    if key not in FONTS:
        f = ImageFont.truetype(FONTS["_" + kind], size)
        if kind == "sans":
            f.set_variation_by_axes([weight, 100])
        FONTS[key] = f
    return FONTS[key]


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def pull(x):
    """Constant speed for most of the move, easing out over its last fifth."""
    x = min(1.0, max(0.0, x))
    v = 2 / 1.8
    return v * x if x < 0.8 else 1 - v * (1 - x) ** 2 / 0.4


def ease_out(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def canvas(colour):
    im = Image.new("RGB", (W2, H2), colour)
    return im, ImageDraw.Draw(im)


def down(im):
    return im.resize((OUT_W, OUT_H), Image.LANCZOS)


def crop(world, cx, cy, w):
    """The 16:9 view of width w (world pixels) centred on cx, cy, at output size."""
    h = w * OUT_H / OUT_W
    cx = min(max(cx, w / 2), world.width - w / 2)
    cy = min(max(cy, h / 2), world.height - h / 2)
    box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    return world.resize((OUT_W, OUT_H), Image.LANCZOS, box=box)


def fit(im, w, h):
    """im scaled up or down to fit inside w by h."""
    k = min(w / im.width, h / im.height)
    return im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)


def text(d, xy, s, f, fill, anchor="la"):
    d.text(xy, s, font=f, fill=fill, anchor=anchor)


def wrap(s, f, width):
    lines, line = [], ""
    for word in s.split():
        trial = (line + " " + word).strip()
        if f.getlength(trial) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


def paragraph(d, x, y, s, f, fill, width, gap=1.3):
    for line in wrap(s, f, width):
        text(d, (x, y), line, f, fill)
        y += f.size * gap
    return y


def tick(d, x, y, s, fill, width):
    d.line([(x, y + s * 0.5), (x + s * 0.38, y + s * 0.88), (x + s, y + s * 0.1)], fill=fill, width=width, joint="curve")


def sketchy_rect(d, box, fill, rng, width=5, passes=2):
    x0, y0, x1, y1 = box
    for _ in range(passes):
        j = lambda: rng.uniform(-6, 6)
        pts = [(x0 + j(), y0 + j()), (x1 + j(), y0 + j()), (x1 + j(), y1 + j()), (x0 + j(), y1 + j()), (x0 + j(), y0 + j())]
        d.line(pts, fill=fill, width=width, joint="curve")


def sketchy_line(d, a, b, fill, rng, width=5):
    j = lambda: rng.uniform(-4, 4)
    d.line([(a[0] + j(), a[1] + j()), ((a[0] + b[0]) / 2 + j(), (a[1] + b[1]) / 2 + j()), (b[0] + j(), b[1] + j())], fill=fill, width=width, joint="curve")


# ---------------------------------------------------------------- the studio window


CHOICES = [
    "Burst of versions, then a hold",
    "Pace swings about fourfold",
    "Pull back from the picture",
    "Teardown, then assembly",
    "Capture, then the result boxed",
    "Lineup cut on four hits",
]
WIN = (120, 110, 2440, 1330)
MONITOR = (760, 214, 2400, 1136)


def studio(recipe, tab, monitor):
    """The reav studio as a flat drawing: choices or recipe panel, monitor and timeline lanes."""
    im, d = canvas(C["stage"])
    x0, y0, x1, y1 = WIN
    d.rounded_rectangle(WIN, 26, fill=C["app"], outline=C["line2"], width=3)
    d.line((x0, y0 + 70, x1, y0 + 70), fill=C["line"], width=3)
    for k in range(3):
        d.ellipse((x0 + 30 + k * 38, y0 + 25, x0 + 52 + k * 38, y0 + 47), fill=C["line2"])
    text(d, (x0 + 170, y0 + 35), "reav studio", font("sans", 32, 600), C["fg2"], "lm")
    tabs = ["Choices", "Recipe", "Evidence"]
    tx = x0 + 40
    for name in tabs:
        f = font("sans", 30, 600 if name.lower() == tab else 400)
        w = f.getlength(name)
        col = C["fg"] if name.lower() == tab else C["fg3"]
        text(d, (tx, y0 + 112), name, f, col, "lm")
        if name.lower() == tab:
            d.rectangle((tx, y0 + 140, tx + w, y0 + 145), fill=C["accent"])
        tx += w + 48
    d.line((x0 + 600, y0 + 70, x0 + 600, y1), fill=C["line"], width=3)
    px, py = x0 + 40, y0 + 190
    if tab == "choices":
        text(d, (px, py), "Ranked choices", font("sans", 26, 600), C["fg3"])
        py += 60
        for i, name in enumerate(CHOICES):
            if i == 0:
                d.rounded_rectangle((px - 16, py - 14, x0 + 580, py + 96), 14, fill=C["accent_b"])
            text(d, (px, py), f"{i + 1:02d}", font("mono", 30), C["accent"] if i == 0 else C["fg3"])
            paragraph(d, px + 70, py - 2, name, font("sans", 32, 500), C["fg"], 440)
            py += 136
    else:
        text(d, (px, py), "Premise", font("sans", 26, 600), C["fg3"])
        py = paragraph(d, px, py + 46, "A 40 s launch film for reav, drawn in code.", font("sans", 28), C["fg"], 520) + 22
        text(d, (px, py), "Choices to carry", font("sans", 26, 600), C["fg3"])
        py += 50
        rows = [("C5", "Flash 8+ versions in about a second, then hold."), ("C4b", "Cut building 3x faster than proving."), ("C2", "Hold 5 s, then pull back to the device."), ("C10", "Teardown first, assembly last, one grid.")]
        for i, (cid, rule) in enumerate(rows):
            d.rounded_rectangle((px - 16, py - 12, x0 + 580, py + 104), 12, fill=C["raise"] if i else C["accent_b"])
            text(d, (px, py), cid, font("mono", 26), C["accent"])
            paragraph(d, px + 90, py - 2, rule, font("sans", 27), C["fg"], 420, 1.25)
            py += 130
        text(d, (px, py + 4), "Toolbox", font("sans", 26, 600), C["fg3"])
        py += 52
        f = font("mono", 24)
        bx = px
        for role in ["stills", "motion", "music", "type"]:
            w = f.getlength(role) + 32
            d.rounded_rectangle((bx, py, bx + w, py + 44), 22, outline=C["accent"], width=3)
            text(d, (bx + w / 2, py + 22), role, f, C["accent"], "mm")
            bx += w + 12
    mx0, my0, mx1, my1 = MONITOR
    d.rectangle(MONITOR, fill=C["stage"])
    if monitor is not None:
        m = fit(monitor, mx1 - mx0, my1 - my0)
        im.paste(m, (int((mx0 + mx1 - m.width) / 2), int((my0 + my1 - m.height) / 2)))
    d.rectangle(MONITOR, outline=C["line2"], width=3)
    ly = my1 + 30
    dur = recipe["duration"]
    lx0, lx1 = mx0 + 150, mx1
    X = lambda t: lx0 + (lx1 - lx0) * t / dur
    for k, name in enumerate(["structure", "cuts", "beats", "loudness"]):
        y = ly + k * 40
        text(d, (mx0, y + 16), name, font("sans", 22), C["fg3"], "lm")
        d.rectangle((lx0, y + 4, lx1, y + 30), fill=C["panel"])
        if name == "structure":
            for i, b in enumerate(recipe["beat_sheet"]):
                d.rectangle((X(b["start"]) + 2, y + 6, X(b["end"]) - 2, y + 28), fill=(40 + 12 * (i % 2), 58 + 12 * (i % 2), 90))
        elif name == "cuts":
            for s in recipe["shots"][1:]:
                d.line((X(s["start"]), y + 4, X(s["start"]), y + 30), fill=C["fg"], width=2)
        elif name == "beats":
            step = 60 / recipe["tempo_bpm"]
            b = recipe.get("beat_offset", 0)
            while b < dur:
                d.line((X(b), y + 12, X(b), y + 22), fill=C["fg3"], width=2)
                b += step * 2
        else:
            # A drawn level, not a measured one, that falls to the floor at the planned silence.
            quiet = min(s["start"] for s in recipe["silences"])
            pts = [(X(t), y + 28 - 20 * (0.55 + 0.35 * math.sin(t * 1.7) * math.sin(t * 0.37))) for t in np.linspace(0, quiet - 0.1, 200)]
            d.line(pts + [(X(quiet), y + 28), (X(dur), y + 28)], fill=C["accent"], width=3)
    return im


# ---------------------------------------------------------------- flat lays on one grid

SLOTS = [
    (256, 128, 896, 512),
    (960, 128, 1600, 512),
    (1664, 128, 2304, 512),
    (256, 640, 1216, 1184),
    (1344, 640, 1792, 896),
    (1856, 640, 2304, 896),
    (1344, 960, 1792, 1184),
    (1856, 960, 2304, 1184),
]
OLD = [
    ("PHONE KIT", ["phone", "tripod", "clamp light"]),
    ("CREATOR KIT", ["camera", "lav mic", "two lights"]),
    ("AS MADE KIT", ["cinema camera", "crew of four"]),
    ("SHOT LIST", ["0:00  wide, hands on desk", "0:04  close on the part", "0:09  insert, screen", "0:14  push in", "0:21  cutaway", "0:32  insert, burst"]),
    ("CAMERA", []),
    ("PROPS", []),
    ("TAPE MARKS", []),
    ("LIGHTS", []),
]
NEW = [
    ("PREMISE", ["subject, length", "same problem"]),
    ("CARRY", ["rule · make", "check · free"]),
    ("TOOLBOX", ["stills · motion", "music · type · edit"]),
    ("BUILD ORDER", ["1  plan and animatic", "2  stills", "3  music", "4  motion", "5  type", "6  assemble, measure"]),
    ("BEAT SHEET", []),
    ("MATERIALS", []),
    ("ANIMATIC", []),
    ("VERIFY", []),
]


def grid_world(parts, fill, ink):
    im, d = canvas(C["grid"])
    for x in range(0, W2, 64):
        d.line((x, 0, x, H2), fill=C["gridline"], width=2)
    for y in range(0, H2, 64):
        d.line((0, y, W2, y), fill=C["gridline"], width=2)
    for (title, rows), box in zip(parts, SLOTS):
        x0, y0, x1, y1 = box
        d.rounded_rectangle((x0 + 10, y0 + 14, x1 + 10, y1 + 14), 22, fill=(20, 22, 26))
        d.rounded_rectangle(box, 22, fill=fill)
        text(d, (x0 + 36, y0 + 34), title, font("sans", 40, 700), ink)
        y = y0 + 104
        for r in rows:
            text(d, (x0 + 36, y), r, font("mono" if r[:1].isdigit() else "sans", 32), ink)
            y += 52
        if title == "CAMERA":
            d.rounded_rectangle((x0 + 60, y0 + 110, x1 - 160, y1 - 30), 14, outline=ink, width=6)
            d.ellipse((x1 - 230, y0 + 120, x1 - 130, y0 + 220), outline=ink, width=6)
        if title == "PROPS":
            d.rectangle((x0 + 70, y0 + 120, x0 + 200, y1 - 30), outline=ink, width=6)
            d.ellipse((x0 + 250, y0 + 120, x0 + 370, y0 + 220), outline=ink, width=6)
        if title == "TAPE MARKS":
            for k in range(3):
                cx = x0 + 100 + k * 120
                d.line((cx - 34, y0 + 120, cx + 34, y0 + 188), fill=ink, width=8)
                d.line((cx - 34, y0 + 188, cx + 34, y0 + 120), fill=ink, width=8)
        if title == "LIGHTS":
            for k in range(2):
                cx = x0 + 120 + k * 170
                d.polygon([(cx - 50, y0 + 200), (cx + 50, y0 + 200), (cx + 20, y0 + 110), (cx - 20, y0 + 110)], outline=ink, width=6)
        if title in ("BEAT SHEET", "MATERIALS", "ANIMATIC", "VERIFY"):
            for k in range(3):
                d.rounded_rectangle((x0 + 36, y0 + 110 + k * 38, x1 - 60 - 60 * k, y0 + 128 + k * 38), 8, fill=ink)
    return im


# ---------------------------------------------------------------- build passage sketches


def sketch(kind, seed):
    rng = np.random.default_rng(seed)
    light = kind in ("rule", "check", "roles", "hits")
    im, d = canvas(C["paper"] if light else C["stage"])
    ink = C["ink"] if light else C["fg"]
    if light:
        for y in range(120, H2, 72):
            d.line((0, y, W2, y), fill=(226, 220, 206), width=2)
    if kind == "rule":
        sketchy_rect(d, (420, 260, 2140, 1160), ink, rng, 7)
        text(d, (500, 330), "RULE", font("sans", 64, 800), C["blue"])
        paragraph(d, 500, 460, "Flash 8+ earlier versions in about a second, then hold the new one with no cut.", font("sans", 76, 500), ink, 1560)
        sketchy_line(d, (500, 960), (1900, 960), C["pencil"], rng, 4)
        text(d, (500, 1000), "no timecode, holds for any length", font("sans", 44), C["pencil"])
    elif kind == "make":
        roles = ["stills", "motion", "music", "type", "edit"]
        x = 260
        for i, r in enumerate(roles):
            w = 340
            d.rounded_rectangle((x, 620, x + w, 820), 40, outline=C["accent"], width=7, fill=C["accent_b"])
            text(d, (x + w / 2, 720), r, font("mono", 56), C["fg"], "mm")
            if i < len(roles) - 1:
                d.line((x + w + 10, 720, x + w + 70, 720), fill=C["fg3"], width=6)
            x += w + 80
        text(d, (260, 400), "MAKE", font("sans", 64, 800), C["accent"])
        text(d, (260, 960), "every part made by a tool role", font("sans", 48), C["fg3"])
    elif kind == "check":
        text(d, (300, 220), "CHECK", font("sans", 64, 800), C["blue"])
        for k in range(8):
            x = 300 + k * 250
            sketchy_rect(d, (x, 520, x + 210, 760), ink, rng, 6)
            text(d, (x + 105, 800), f"F{836 + k}", font("mono", 34), C["pencil"], "ma")
        d.ellipse((1240, 440, 1580, 860), outline=C["blue"], width=9)
        tick(d, 1700, 960, 160, C["ok"], 18)
        text(d, (1900, 1000), "within 2 frames", font("sans", 56, 600), ink)
    elif kind == "free":
        text(d, (300, 260), "FREE", font("sans", 64, 800), C["accent"])
        for k, (name, pos) in enumerate([("subject", 0.7), ("count above eight", 0.35), ("hold length", 0.55)]):
            y = 520 + k * 230
            text(d, (300, y - 70), name, font("sans", 48), C["fg2"])
            d.rounded_rectangle((300, y, 2260, y + 24), 12, fill=C["raise"])
            d.rounded_rectangle((300, y, 300 + 1960 * pos, y + 24), 12, fill=C["accent"])
            d.ellipse((300 + 1960 * pos - 40, y - 28, 300 + 1960 * pos + 40, y + 52), fill=C["fg"])
    elif kind == "roles":
        text(d, (300, 140), "TOOL ROLES", font("sans", 64, 800), C["blue"])
        names = ["scene", "stills", "motion", "voice", "music", "type", "edit"]
        for k, n in enumerate(names):
            x, y = 300 + (k % 4) * 520, 300 + (k // 4) * 420
            sketchy_rect(d, (x, y, x + 300, y + 260), ink, rng, 6)
            if n == "scene":
                d.polygon([(x + 90, y + 90), (x + 170, y + 50), (x + 250, y + 90), (x + 170, y + 130)], outline=ink, width=5)
            if n == "music":
                d.ellipse((x + 90, y + 160, x + 150, y + 210), outline=ink, width=6)
                d.line((x + 150, y + 185, x + 150, y + 60), fill=ink, width=6)
            if n == "type":
                text(d, (x + 150, y + 130), "Aa", font("sans", 110, 700), ink, "mm")
            if n in ("voice", "motion", "stills", "edit"):
                for j in range(5):
                    h = [40, 90, 60, 110, 50][j]
                    d.line((x + 70 + j * 40, y + 130 - h / 2, x + 70 + j * 40, y + 130 + h / 2), fill=ink, width=8)
            text(d, (x + 150, y + 300), n, font("mono", 44), C["blue"], "ma")
    elif kind == "ruler":
        text(d, (300, 260), "TOLERANCE", font("sans", 64, 800), C["accent"])
        d.line((300, 760, 2260, 760), fill=C["fg2"], width=5)
        for k in range(13):
            x = 300 + k * 163
            d.line((x, 700, x, 820), fill=C["fg2"] if k % 4 else C["fg"], width=5)
            text(d, (x, 850), str(836 + k), font("mono", 34), C["fg3"], "ma")
        d.rectangle((300 + 4 * 163, 640, 300 + 8 * 163, 700), fill=C["accent"])
        text(d, (300 + 6 * 163, 580), "± 2 frames", font("sans", 56, 700), C["fg"], "ms")
    elif kind == "hits":
        text(d, (300, 220), "CUT ON THE HIT", font("sans", 64, 800), C["blue"])
        pts = []
        for x in range(300, 2260, 6):
            a = 60 + 220 * sum(math.exp(-((x - c) / 40) ** 2) for c in (700, 1100, 1500, 1900))
            pts.append((x, 760 - a * math.sin(x * 0.21) * rng.uniform(0.6, 1)))
        d.line(pts, fill=ink, width=5)
        for c in (700, 1100, 1500, 1900):
            sketchy_line(d, (c, 420), (c, 1100), C["blue"], rng, 7)
    elif kind == "order":
        text(d, (300, 110), "BUILD ORDER", font("sans", 64, 800), C["accent"])
        steps = ["Plan, then pass the animatic", "Stills", "Music and hits", "Motion", "Type", "Assemble on the edit list", "Measure", "Check every carry row"]
        for k, s in enumerate(steps):
            y = 240 + k * 116
            text(d, (300, y), f"{k + 1}", font("mono", 56), C["accent"])
            text(d, (420, y + 4), s, font("sans", 56), C["fg"])
            tick(d, 2060, y + 6, 56, C["accent"], 9)
    return down(im)


# ---------------------------------------------------------------- the burst and the held card

CARD = (240, 110, 2320, 1180)
BURST_TITLES = ["shot list", "three budgets", "kit and time", "steps", "beats", "materials", "toolbox", "carry rows"]
# Which of the 4x3 blocks each of the eight versions shows. Found by a local search
# against three limits: six or more blocks change at every join, so each join's scene
# score clears the detector's 0.3 cut line; seven or more show in the first and last
# versions, so the cuts in and out stay strong; and no region a quarter of a 10-degree
# field wide swings in brightness more than five times in any second, two flashes,
# which flashes() measures on the finished picture.
BURST = [
    [1, 1, 0, 0, 1, 1, 1, 0, 0, 1, 1, 0],
    [1, 0, 1, 1, 1, 1, 1, 1, 0, 1, 0, 1],
    [1, 0, 0, 0, 0, 1, 0, 1, 1, 0, 0, 1],
    [1, 0, 1, 0, 0, 0, 1, 0, 1, 0, 1, 0],
    [0, 1, 1, 0, 1, 0, 1, 0, 0, 1, 1, 1],
    [0, 1, 1, 1, 0, 1, 1, 1, 1, 0, 1, 1],
    [0, 1, 1, 0, 1, 0, 0, 1, 1, 1, 0, 1],
    [1, 0, 0, 0, 1, 1, 0, 1, 1, 1, 1, 0],
]


def burst_frame(k, mask):
    im, d = canvas(C["stage"])
    x0, y0, x1, y1 = CARD
    d.rounded_rectangle(CARD, 30, fill=(24, 25, 28), outline=C["line2"], width=4)
    d.rectangle((x0 + 4, y0 + 4, x1 - 4, y0 + 90), fill=C["raise"])
    text(d, (x0 + 40, y0 + 47), f"v{k + 1}", font("mono", 44), C["fg2"], "lm")
    text(d, (x0 + 160, y0 + 47), BURST_TITLES[k], font("sans", 40, 600), C["fg2"], "lm")
    gx0, gy0, gx1, gy1 = x0 + 30, y0 + 120, x1 - 30, y1 - 30
    cw, ch = (gx1 - gx0) / 4, (gy1 - gy0) / 3
    for i in range(12):
        r, c = divmod(i, 4)
        bx0, by0 = gx0 + c * cw + 10, gy0 + r * ch + 10
        bx1, by1 = gx0 + (c + 1) * cw - 10, gy0 + (r + 1) * ch - 10
        if mask[i]:
            d.rounded_rectangle((bx0, by0, bx1, by1), 14, fill=(232, 228, 218))
            for j in range(3):
                yy = by0 + 50 + j * 56
                if yy + 16 < by1:
                    d.rounded_rectangle((bx0 + 30, yy, bx1 - 30 - 60 * ((i + j + k) % 3), yy + 18), 9, fill=(196, 192, 182))
        else:
            d.rounded_rectangle((bx0, by0, bx1, by1), 14, outline=C["line"], width=3)
    return down(im)


CARRY = [
    ("RULE", "Flash at least eight earlier versions in about a second, then hold the new one with no cut."),
    ("MAKE", "Eight stills from one drawing script, three frames each; the new one held 2 s under a moving light."),
    ("CHECK", "Measured: seven or more changes in the burst, none in the hold."),
    ("FREE", "The part, the count above eight, the hold's length."),
]


def carry_card(dark=True):
    im, d = canvas(C["stage"] if dark else C["paper"])
    x0, y0, x1, y1 = CARD
    if dark:
        d.rounded_rectangle(CARD, 30, fill=C["panel"], outline=C["accent"], width=4)
    else:
        d.rounded_rectangle((x0 + 14, y0 + 18, x1 + 14, y1 + 18), 30, fill=(214, 206, 190))
        d.rounded_rectangle(CARD, 30, fill=(250, 247, 240), outline=(200, 194, 180), width=4)
    fg = C["fg"] if dark else C["ink"]
    d.rounded_rectangle((x0 + 50, y0 + 50, x0 + 190, y0 + 120), 35, fill=C["accent"] if dark else C["blue"])
    text(d, (x0 + 120, y0 + 85), "C5", font("mono", 40), C["navy"] if dark else (255, 255, 255), "mm")
    text(d, (x0 + 230, y0 + 85), "Choice to carry", font("sans", 48, 600), fg, "lm")
    y = y0 + 190
    for label, body in CARRY:
        text(d, (x0 + 60, y + 6), label, font("sans", 36, 700), C["accent"] if dark else C["blue"])
        y = paragraph(d, x0 + 330, y, body, font("sans", 52), fg, x1 - x0 - 400, 1.28) + 44
    return im


def sweep(base_world, x):
    """A soft band of light at x across the card, as a moving highlight."""
    im = base_world.copy()
    y0, y1 = CARD[1], CARD[3]
    band = Image.new("L", (W2, H2), 0)
    bd = ImageDraw.Draw(band)
    bd.polygon([(x - 160, y1), (x + 40, y1), (x + 360, y0), (x + 160, y0)], fill=46)
    band = band.filter(ImageFilter.GaussianBlur(60))
    mask = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(mask).rounded_rectangle(CARD, 30, fill=255)
    band = Image.fromarray((np.asarray(band, np.uint16) * np.asarray(mask, np.uint16) // 255).astype(np.uint8))
    im.paste(Image.new("RGB", (W2, H2), (255, 255, 255)), (0, 0), band)
    return im


# ---------------------------------------------------------------- the explanation shot


def reference_ticks():
    """A stand-in reference clock: 3:00 of shots about a second long, with a dense burst at 0:32."""
    rng = np.random.default_rng(11)
    t, out = 0.0, []
    while t < 180:
        if 32.5 <= t < 34.2:
            t += 0.11
        else:
            t += float(rng.uniform(0.4, 1.8))
        out.append(t)
    return [x for x in out if x < 180]


def explain_frame(recipe, f, n, ref):
    im, d = canvas(C["stage"])
    L, R = 200, 2360
    ty, by = 380, 1040
    text(d, (L, ty - 90), "Reference clock · 3:00", font("sans", 40, 600), C["fg3"])
    text(d, (L, by - 90), "New film · 0:40", font("sans", 40, 600), C["fg3"])
    d.rectangle((L, ty, R, ty + 60), fill=C["panel"])
    d.rectangle((L, by, R, by + 60), fill=C["panel"])
    X1 = lambda t: L + (R - L) * t / 180
    X2 = lambda t: L + (R - L) * t / recipe["duration"]
    burst = [t for t in ref if 32.4 <= t < 34.3]
    for t in ref:
        if t not in burst:
            d.line((X1(t), ty + 8, X1(t), ty + 52), fill=C["fg3"], width=2)
    new = [s["start"] for s in recipe["shots"][1:]]
    nb = [t for t in new if 14.0 <= t <= 15.0]
    for t in new:
        if t not in nb:
            d.line((X2(t), by + 8, X2(t), by + 52), fill=C["fg3"], width=3)
    p = f / n
    glow = ease(p / 0.2)
    move = ease((p - 0.22) / 0.45)
    # The burst lifts off the reference clock and lands on the new clock at its own place.
    for i, t in enumerate(burst):
        target = nb[min(len(nb) - 1, round(i * (len(nb) - 1) / max(1, len(burst) - 1)))]
        x = X1(t) + (X2(target) - X1(t)) * move
        y = ty + (by - ty) * move
        col = tuple(int(C["fg3"][j] + (C["accent"][j] - C["fg3"][j]) * glow) for j in range(3))
        d.line((x, y + 8, x, y + 52), fill=col, width=4)
    if glow > 0 and move < 0.05:
        text(d, (X1(burst[0]) - 20, ty + 100), "0:32", font("mono", 40), C["accent"])
    mid_y = (ty + by) / 2 + 30
    old_a = 1 - ease((p - 0.45) / 0.15)
    strike = ease((p - 0.28) / 0.17)
    new_a = ease((p - 0.55) / 0.15)
    if old_a > 0:
        f1 = font("mono", 64)
        s = "cut at 0:32"
        w = f1.getlength(s)
        col = tuple(int(C["stage"][j] + (C["fg"][j] - C["stage"][j]) * old_a * glow) for j in range(3))
        text(d, (W2 / 2, mid_y), s, f1, col, "mm")
        if strike > 0:
            d.line((W2 / 2 - w / 2 - 10, mid_y, W2 / 2 - w / 2 - 10 + (w + 20) * strike, mid_y), fill=tuple(int(c * old_a) for c in (230, 90, 80)), width=8)
    if new_a > 0:
        s = "8+ versions in about a second, then hold"
        col = tuple(int(C["stage"][j] + (C["accent"][j] - C["stage"][j]) * new_a) for j in range(3))
        text(d, (W2 / 2, mid_y), s, font("sans", 64, 600), col, "mm")
    if move >= 1:
        a = ease((p - 0.75) / 0.15)
        col = tuple(int(C["stage"][j] + (C["fg2"][j] - C["stage"][j]) * a) for j in range(3))
        text(d, (X2(14.0), by + 100), "0:14", font("mono", 40), col)
    return down(im)


# ---------------------------------------------------------------- terminals and boxed results


def summary_lines(folder):
    """A few real lines from the measured render's summary.md, or stand-ins before there is one."""
    if folder is None:
        return ["36 shots: average 1.111 s", "35 shot changes, 52.5 per minute", "Shot changes in the first 3 / 5 / 10 s: 0 / 0 / 3", "Integrated -16.0 LUFS", "sheets/shots-001.jpg"]
    s = (folder / "summary.md").read_text(encoding="utf8")
    want = [r"^- (\d+ shots: average [\d.]+ s)", r"^- (\d+ shot changes, [\d.]+ per minute)", r"^- (Shot changes in the first 3 / 5 / 10 s: [\d /]+)", r"^- (Integrated -?[\d.]+ LUFS)"]
    out = []
    for w in want:
        m = re.search(w, s, re.MULTILINE)
        if m:
            out.append(m.group(1).strip())
    return out + ["sheets/shots-001.jpg"]


def verify_rows(path):
    if path is None:
        return [("cut times within 2 frames", "35 of 35 planned cuts matched", True), ("shot count", "planned 36, measured 36", True), ("average shot length within 10%", "", True), ("cuts in the first 5 s", "planned 0, measured 0", True), ("integrated loudness within 1 LU", "", True), ("duration within 2 frames and 0.05 s", "", True)], False
    run = json.loads(path.read_text(encoding="utf8"))["runs"][0]
    rows = [(c["claim"], c["detail"].split(";")[0], c["pass"]) for c in run["claims"]]
    return rows, True


def terminal(lines, shown, typed, title):
    im, d = canvas((88, 98, 112))
    for y in range(0, H2, 8):
        v = int(88 + 30 * y / H2)
        d.line((0, y, W2, y), fill=(v, v + 10, v + 24), width=8)
    box = (200, 150, 2360, 1290)
    d.rounded_rectangle((box[0] + 16, box[1] + 24, box[2] + 16, box[3] + 24), 24, fill=(52, 58, 68))
    d.rounded_rectangle(box, 24, fill=(250, 248, 242))
    d.rounded_rectangle((box[0], box[1], box[2], box[1] + 76), 24, fill=(228, 224, 214))
    d.rectangle((box[0], box[1] + 50, box[2], box[1] + 76), fill=(228, 224, 214))
    text(d, ((box[0] + box[2]) / 2, box[1] + 38), title, font("sans", 32, 600), (96, 98, 104), "mm")
    f = font("mono", 46)
    y = box[1] + 140
    cmd = lines[0]
    text(d, (box[0] + 70, y), "$", f, C["blue"])
    text(d, (box[0] + 130, y), cmd[: max(0, typed)], f, C["ink"])
    if typed < len(cmd):
        cx = box[0] + 130 + f.getlength(cmd[:typed])
        d.rectangle((cx + 4, y + 4, cx + 30, y + 54), fill=C["ink"])
    y += 96
    for row in lines[1:shown]:
        if isinstance(row, tuple):
            claim, _, ok = row
            text(d, (box[0] + 70, y), "pass" if ok else "fail", f, C["ok"] if ok else (200, 50, 40))
            text(d, (box[0] + 250, y), claim, f, C["ink"])
        else:
            text(d, (box[0] + 70, y), row, f, C["ink"])
        y += 82
    return down(im)


def boxed_sheet(sheet):
    im, d = canvas((0, 0, 0))
    s = fit(sheet, 1900, 1160)
    x, y = (W2 - s.width) // 2, (H2 - s.height) // 2
    d.rectangle((x - 6, y - 6, x + s.width + 6, y + s.height + 6), outline=(70, 70, 74), width=4)
    im.paste(s, (x, y))
    return down(im)


def boxed_verify(rows, real):
    im, d = canvas((0, 0, 0))
    box = (520, 170, 2040, 1270)
    d.rectangle(box, fill=(246, 243, 236))
    text(d, (box[0] + 80, box[1] + 90), "verify.py · this film", font("mono", 44), (96, 98, 104))
    y = box[1] + 190
    for claim, detail, ok in rows:
        if ok:
            tick(d, box[0] + 80, y + 4, 46, C["ok"], 8)
        text(d, (box[0] + 160, y), claim, font("sans", 44, 500), C["ink"])
        y += 92
    n = sum(1 for r in rows if r[2])
    text(d, (box[0] + 80, box[3] - 220), f"{n} of {len(rows)} claims pass", font("sans", 84, 700), C["ok"] if n == len(rows) else (200, 50, 40))
    text(d, (box[0] + 80, box[3] - 100), "A pass covers only these declared claims." if real else "stand-in result", font("sans", 36), (110, 112, 118))
    return down(im)


def assemble_frame(p):
    """New parts slide from the flat lay's slots into one recipe page."""
    im, d = canvas(C["paper"])
    page = (820, 60, 1740, 1200)
    d.rounded_rectangle((page[0] + 14, page[1] + 18, page[2] + 14, page[3] + 18), 18, fill=(214, 206, 190))
    d.rounded_rectangle(page, 18, fill=(255, 253, 248), outline=(200, 194, 180), width=3)
    targets = []
    y = page[1] + 50
    heights = [80, 180, 100, 200, 70, 70, 70, 70]
    for h in heights:
        targets.append((page[0] + 60, y, page[2] - 60, y + h))
        y += h + 26
    for i, ((title, rows), src, dst) in enumerate(zip(NEW, SLOTS, targets)):
        q = ease((p - i * 0.045) / 0.62)
        box = [src[j] + (dst[j] - src[j]) * q for j in range(4)]
        d.rounded_rectangle(box, 18, fill=C["accent"])
        size = int(40 - 10 * q)
        text(d, (box[0] + 30, box[1] + 22), title, font("sans", size, 700), C["navy"])
    return down(im)


def lineup_frame(k):
    im, d = canvas(LINEUP[k])
    panel = (430, 420, 2130, 1020)
    d.rounded_rectangle(panel, 36, fill=(12, 12, 13))
    text(d, (W2 / 2, 600), INSTALL, font("mono", 66), C["fg2"], "mm")
    text(d, (W2 / 2, 820), f"-a {AGENTS[k]}", font("mono", 120), C["fg"], "mm")
    return down(im)


def name_card():
    # The name is there from the first frame: fading it in off black reads as a fade, not the planned cut.
    im, d = canvas((0, 0, 0))
    text(d, (W2 / 2, 600), "reav", font("sans", 190, 600), C["fg"], "mm")
    text(d, (W2 / 2, 780), "Read the craft. Make your own.", font("sans", 64), C["fg2"], "mm")
    text(d, (W2 / 2, 1180), INSTALL, font("mono", 44), C["fg3"], "mm")
    return down(im)


# ---------------------------------------------------------------- text cards


def overlay_card(frame, card, t):
    a0, a1, s = card
    fade = 4 / 24
    alpha = min(1.0, (t - a0) / fade, (a1 - t) / fade)
    if alpha <= 0:
        return frame
    layer = Image.new("RGBA", (OUT_W, OUT_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if s == CREDIT:
        f = font("sans", 24, 500)
        w = f.getlength(s)
        # Above the band where the shot sheet's own tile captions pass during the pull-back.
        d.rounded_rectangle((34, OUT_H - 146, 62 + w, OUT_H - 110), 10, fill=(12, 12, 13, int(200 * alpha)))
        d.text((48, OUT_H - 120), s, font=f, fill=(236, 236, 238, int(235 * alpha)), anchor="ls")
    else:
        f = font("sans", 38, 500)
        w = f.getlength(s)
        cx, cy = OUT_W / 2, OUT_H - 64
        d.rounded_rectangle((cx - w / 2 - 28, cy - 34, cx + w / 2 + 28, cy + 34), 16, fill=(12, 12, 13, int(214 * alpha)))
        d.text((cx, cy), s, font=f, fill=(255, 255, 255, int(255 * alpha)), anchor="mm")
    out = frame.convert("RGBA")
    out.alpha_composite(layer)
    return out.convert("RGB")


# ---------------------------------------------------------------- the film


def render(recipe, sheet, measured, verify, out, stills=None, span=None):
    fps = recipe["fps"]
    total = round(recipe["duration"] * fps)
    starts = [round(s["start"] * fps) for s in recipe["shots"]] + [total]
    labels = [s["label"] for s in recipe["shots"]]
    name_start = recipe["shots"][-1]["start"]
    cards = [(c["start"], c["end"], c["text"]) for c in recipe["text_cards"] if abs(c["start"] - name_start) > 1e-6]

    hook_world = studio(recipe, "choices", sheet)
    sx0, sy0, sx1, sy1 = MONITOR
    shown = fit(sheet, sx1 - sx0, sy1 - sy0)
    # Open on the sheet's bottom-left four tiles; reav sheets hold 4 by 4 tiles, 324 px apart across and 207 px down.
    k = shown.width / sheet.width
    left = (sx0 + sx1 - shown.width) / 2
    top = (sy0 + sy1 - shown.height) / 2
    start_w = 650 * k
    start_c = (left + 325 * k, top + 621 * k)
    end_c, end_w = (W2 / 2, H2 / 2), W2
    ratio = start_w / end_w
    # The fixed point of a pure zoom from the start view to the end view.
    fixed = tuple((start_c[j] - ratio * end_c[j]) / (1 - ratio) for j in range(2))
    old = grid_world(OLD, C["old"], C["oldink"])
    new = grid_world(NEW, C["accent"], C["navy"])
    held = carry_card(True)
    close = down(carry_card(False))
    recipe_world = studio(recipe, "recipe", down(held))
    ref = reference_ticks()
    measure_cmd = ["uv run measure.py launch", *summary_lines(measured)]
    rows, real = verify_rows(verify)
    verify_cmd = ["uv run verify.py plan launch", *rows]
    statics = {}

    def shot(i, f, n):
        lab = labels[i]
        if lab.startswith("hook"):
            # One zoom about a fixed point, quick to start and slowing only at the end: a slow
            # start and a slow end would read as two holds with a move between, which the
            # detector reports as a boundary.
            q = pull(f / (n - round(0.25 * fps)))
            w = start_w * (end_w / start_w) ** q
            cx = fixed[0] + (end_c[0] - fixed[0]) * w / end_w
            cy = fixed[1] + (end_c[1] - fixed[1]) * w / end_w
            return crop(hook_world, cx, cy, w)
        if lab == "dip to black" or lab.startswith("name card"):
            return statics.setdefault(i, name_card() if lab.startswith("name") else Image.new("RGB", (OUT_W, OUT_H), (0, 0, 0)))
        if lab.startswith("teardown: old"):
            return statics.setdefault(i, down(old))
        if lab.startswith("teardown: closer on the shot"):
            return statics.setdefault(i, crop(old, 860, 940, 1280))
        if lab.startswith("teardown: closer on the three"):
            return statics.setdefault(i, crop(old, 1632, 360, 1520))
        if lab.startswith("sketch"):
            kind = {"rule": "rule", "make": "make", "check": "check", "free": "free", "tool roles": "roles", "two-frame ruler": "ruler", "hits on a waveform": "hits", "build order": "order"}[lab.split(": ")[1]]
            return statics.setdefault(i, sketch(kind, i))
        if lab.startswith("burst"):
            k = int(lab.rsplit(" ", 1)[1]) - 1
            return statics.setdefault(i, burst_frame(k, BURST[k]))
        if lab.startswith("hold"):
            x = CARD[0] - 400 + (CARD[2] - CARD[0] + 600) * (f / n)
            return down(sweep(held, x))
        if lab.startswith("explain: a timecode"):
            return explain_frame(recipe, f, n, ref)
        if lab.startswith("explain: close"):
            return close
        if lab.startswith("explain: pull back"):
            q = ease_out(f / (n - 1))
            sc, sw = (420, 760), 900
            w = sw * (W2 / sw) ** q
            return crop(recipe_world, sc[0] + (W2 / 2 - sc[0]) * q, sc[1] + (H2 / 2 - sc[1]) * q, w)
        if lab.startswith("proof 1: terminal"):
            typed = int(f * 2.2)
            shown = 1 + max(0, (f - 14) // 6)
            return terminal(measure_cmd, shown, typed, "zsh")
        if lab.startswith("proof 1: the shot sheet"):
            return statics.setdefault(i, boxed_sheet(sheet))
        if lab.startswith("proof 2: terminal"):
            typed = int(f * 2.2)
            shown = 1 + max(0, (f - 16) // 5)
            return terminal(verify_cmd, shown, typed, "zsh")
        if lab.startswith("proof 2: the verify"):
            return statics.setdefault(i, boxed_verify(rows, real))
        if lab.startswith("reassembly: new"):
            return statics.setdefault(i, down(new))
        if lab.startswith("reassembly: parts"):
            return assemble_frame(f / n)
        if lab.startswith("lineup"):
            return statics.setdefault(i, lineup_frame(AGENTS.index(lab.split(": ")[1])))
        raise ValueError(f"No drawing for shot {i + 1}: {lab}")

    if span is not None:
        first, last = round(span[0] * fps), round(span[1] * fps)
    else:
        first, last = 0, total
    if stills is not None:
        for t in stills:
            fr = round(t * fps)
            i = max(j for j in range(len(starts) - 1) if starts[j] <= fr)
            img = shot(i, fr - starts[i], starts[i + 1] - starts[i])
            for c in cards:
                if c[0] <= fr / fps < c[1]:
                    img = overlay_card(img, c, fr / fps)
            img.save(out / f"still-{t:06.3f}.png")
        return starts
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OUT_W}x{OUT_H}", "-r", str(fps), "-i", "-",
         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", str(out)],
        stdin=subprocess.PIPE,
    )
    i = 0
    for fr in range(first, last):
        while fr >= starts[i + 1]:
            i += 1
        img = shot(i, fr - starts[i], starts[i + 1] - starts[i])
        t = fr / fps
        for c in cards:
            if c[0] <= t < c[1]:
                img = overlay_card(img, c, t)
        enc.stdin.write(img.tobytes())
    enc.stdin.close()
    if enc.wait():
        raise SystemExit("ffmpeg failed while encoding the picture")
    return starts


# ---------------------------------------------------------------- the music


def tone(freq, dur, rate=RATE):
    t = np.arange(int(dur * rate)) / rate
    return t, np.sin(2 * np.pi * freq * t)


def music(recipe):
    """A pad, a 180 BPM pulse, ticks on the burst, accented hits on the lineup cuts and true silence at the end."""
    dur = recipe["duration"]
    n = int(dur * RATE)
    L = np.zeros(n)
    R = np.zeros(n)
    beat = 60 / recipe["tempo_bpm"]
    starts = {s["label"]: s["start"] for s in recipe["shots"]}
    lineup = [s["start"] for s in recipe["shots"] if s["label"].startswith("lineup")]
    burst = [s["start"] for s in recipe["shots"] if s["label"].startswith("burst")]
    name = recipe["shots"][-1]["start"]
    silence = min(s["start"] for s in recipe["silences"])

    def add(sig, at, gain=1.0, pan=0.0):
        i = int(at * RATE)
        j = min(n, i + len(sig))
        if j > i:
            L[i:j] += sig[: j - i] * gain * (1 - pan) ** 0.5
            R[i:j] += sig[: j - i] * gain * (1 + pan) ** 0.5

    # Pad: A minor, F, C, G, two bars each, with slow swells.
    chords = [[57, 60, 64], [53, 57, 60], [48, 55, 64], [55, 59, 62]]
    bar = 4 * beat
    t0 = 0.0
    k = 0
    while t0 < name:
        seg = min(2 * bar, name - t0)
        for m in chords[k % 4]:
            f0 = 440 * 2 ** ((m - 69) / 12)
            t, s = tone(f0, seg + 1.5)
            s = s + 0.35 * np.sin(2 * np.pi * f0 * 2.003 * t) + 0.2 * np.sin(2 * np.pi * f0 * 0.5 * t)
            env = np.minimum(1, t / 0.8) * np.minimum(1, np.maximum(0, (seg + 1.5 - t) / 1.5))
            add(s * env, t0, 0.05, pan=(-0.3 if m % 2 else 0.3))
        t0 += 2 * bar
        k += 1

    def kick(g):
        t = np.arange(int(0.3 * RATE)) / RATE
        f = 50 + 90 * np.exp(-t * 30)
        return np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 14) * g

    rng = np.random.default_rng(3)

    def hat(g, length=0.05):
        t = np.arange(int(length * RATE)) / RATE
        x = rng.standard_normal(len(t))
        x = np.diff(x, prepend=0)
        # Smoothed, so the hat's energy peaks near 9 kHz: raw differenced noise near the
        # Nyquist rate makes inter-sample peaks far above the sample peak.
        x = np.convolve(x, [0.25, 0.5, 0.25], mode="same")
        return x * np.exp(-t * 90) * g

    teardown = starts["teardown: old recipe's parts flat on a grid"]
    build = starts["sketch: rule"]
    explain = starts["explain: a timecode becomes a rule, one shot"]
    proof = starts["proof 1: terminal measuring, mid-run"]
    b = 0.0
    while b < lineup[0] - 1e-6:
        if b >= teardown:
            slow = explain <= b < proof
            on = (round(b / beat) % 2 == 0) if slow else True
            if on:
                add(kick(0.55 if b >= build else 0.35), b)
            if b >= build and not slow:
                add(hat(0.18), b + beat / 2, pan=0.4)
        b += beat
    for t in burst:
        add(hat(0.35, 0.04), t, pan=-0.2)
    # A rising noise swell into the lineup.
    rise = starts["reassembly: new parts flat on the same grid"]
    t = np.arange(int((lineup[0] - rise) * RATE)) / RATE
    x = rng.standard_normal(len(t))
    x = np.convolve(x, np.ones(8) / 8, mode="same")
    add(x * (t / t[-1]) ** 2 * 0.12, rise)
    for i, t in enumerate(lineup):
        add(kick(1.0), t)
        add(hat(0.6, 0.12), t)
        for m in chords[i % 4]:
            ts, s = tone(440 * 2 ** ((m + 12 - 69) / 12), 0.3)
            add(s * np.exp(-ts * 9), t, 0.22)
    # The last chord on the name card, faded over a second and gone before the planned silence.
    hold = silence - name
    for m in [45, 57, 60, 64, 69]:
        f0 = 440 * 2 ** ((m - 69) / 12)
        t, s = tone(f0, hold)
        fade = np.clip((silence - 0.1 - (name + t)) / 1.0, 0, 1)
        add(s * np.exp(-t * 0.3) * fade * (0.12 if m > 50 else 0.2), name)
    add(kick(0.9), name)
    i = int(silence * RATE)
    L[i:] = 0
    R[i:] = 0
    mix = np.stack([L, R], 1)
    # Rolled off from 14 kHz to nothing at 16 kHz, so inter-sample peaks stay near the
    # sample peaks the soft limiter caps and the true peak stays under -1 dBFS.
    spec = np.fft.rfft(mix, axis=0)
    hz = np.fft.rfftfreq(len(mix), 1 / RATE)
    spec *= np.clip((16000 - hz) / 2000, 0, 1)[:, None]
    mix = np.fft.irfft(spec, n=len(mix), axis=0)
    mix[i:] = 0
    return mix / np.abs(mix).max() * 0.5


def write_wav(path, mix):
    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


def loudness(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, check=True)
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    return float(re.search(r"I:\s+(-?[\d.]+) LUFS", tail).group(1)), float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail).group(1))


def flashes(path, fps):
    """The most brightness swings any screen region makes in one second, and when.

    A swing is a change of 0.1 or more in the region's mean relative luminance,
    opposite to the last one, with the darker side under 0.8; two make one flash
    (WCAG 2.3.1). Regions are 165 px square at 1280x720, a quarter of a 10-degree
    field at a usual viewing distance, measured every 32 px on a quarter-size decode.
    """
    w, h, r, step = OUT_W // 4, OUT_H // 4, 41, 8
    ys, xs = np.arange(0, h - r + 1, step), np.arange(0, w - r + 1, step)
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={w}:{h}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    swings, anchor, sign = [], None, None
    while len(raw := dec.stdout.read(w * h * 3)) == w * h * 3:
        c = np.frombuffer(raw, np.uint8).reshape(h, w, 3) / 255.0
        c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        lum = np.pad((c @ [0.2126, 0.7152, 0.0722]).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        y = (lum[ys[:, None] + r, xs + r] - lum[ys[:, None], xs + r] - lum[ys[:, None] + r, xs] + lum[ys[:, None], xs]) / (r * r)
        if anchor is None:
            anchor, sign = y, np.zeros(y.shape, np.int8)
            swings.append(np.zeros(y.shape, np.int16))
            continue
        way = np.sign(y - anchor).astype(np.int8)
        swing = (np.abs(y - anchor) >= 0.1) & (np.minimum(y, anchor) < 0.8) & (way != sign) & (way != 0)
        anchor = np.where(swing | ((way == sign) & (sign != 0)), y, anchor)
        sign = np.where(swing, way, sign)
        swings.append(swing.astype(np.int16))
    if dec.wait():
        raise SystemExit("ffmpeg failed while reading the picture back")
    total = np.concatenate([np.zeros((1,) + swings[0].shape, np.int32), np.cumsum(swings, 0)])
    per_second = (total[fps:] - total[:-fps]).max((1, 2))
    return int(per_second.max()), int(per_second.argmax()) / fps


def score(recipe, folder):
    """Write the music at the recipe's loudness target, with a soft limit so the true peak stays under -1 dBFS."""
    dry = music(recipe)
    raw = folder / "music-raw.wav"
    target = recipe["loudness_lufs"]
    gain = 1.0
    for _ in range(6):
        mix = limit(dry * gain)
        write_wav(raw, mix)
        lufs, peak = loudness(raw)
        if abs(lufs - target) < 0.1:
            break
        gain *= 10 ** ((target - lufs) / 20)
    out = folder / "music.wav"
    raw.rename(out)
    return out, (lufs, peak)


def limit(x, knee=0.45, ceiling=0.7):
    """Soft-clip everything above the knee so no sample passes the ceiling; quiet passages are untouched."""
    a = np.abs(x)
    over = a > knee
    room = ceiling - knee
    y = a.copy()
    y[over] = knee + room * np.tanh((a[over] - knee) / room)
    return np.sign(x) * y


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("recipe", type=Path)
    p.add_argument("out", type=Path, help="a new folder for the film and its parts")
    p.add_argument("--sans", type=Path, required=True, help="a variable-weight sans-serif font with an open licence")
    p.add_argument("--mono", type=Path, required=True, help="a monospace font with an open licence")
    p.add_argument("--measured", type=Path, help="a reav evidence folder of an earlier render")
    p.add_argument("--verify", type=Path, help="the verify.json written for that render")
    p.add_argument("--span", help="start,end in seconds: make only this stretch of picture, with no sound")
    p.add_argument("--stills", help="comma-separated times in seconds: save these frames as PNG instead of making the film")
    a = p.parse_args()
    FONTS["_sans"], FONTS["_mono"] = str(a.sans), str(a.mono)
    recipe = json.loads(a.recipe.read_text(encoding="utf8"))
    a.out.mkdir(parents=True, exist_ok=False)
    if a.measured:
        sheet = Image.open(a.measured / "sheets/shots-001.jpg").convert("RGB")
    else:
        sheet = Image.new("RGB", (1300, 828), C["app"])
        sd = ImageDraw.Draw(sheet)
        for k in range(16):
            r, c = divmod(k, 4)
            sd.rectangle((4 + c * 324, 26 + r * 206, 324 + c * 324, 206 + r * 206), fill=((k * 53) % 200 + 40, (k * 91) % 200 + 40, (k * 37) % 200 + 40))
            sd.text((6 + c * 324, 4 + r * 206), f"#{k + 1}", font=font("sans", 18, 500), fill=C["label"])
    if a.stills:
        render(recipe, sheet, a.measured, a.verify, a.out, [float(x) for x in a.stills.split(",")])
        return
    picture = a.out / "picture.mp4"
    if a.span:
        render(recipe, sheet, a.measured, a.verify, picture, span=[float(x) for x in a.span.split(",")])
        return
    render(recipe, sheet, a.measured, a.verify, picture)
    most, at = flashes(picture, recipe["fps"])
    if most > 6:
        raise SystemExit(f"A region of the picture flashes more than three times in the second from {at:.3f} s ({most} swings)")
    wav, (lufs, peak) = score(recipe, a.out)
    film = a.out / "reav-launch.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(picture), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-t", str(recipe["duration"]), "-movflags", "+faststart", str(film)],
        check=True,
    )
    print(json.dumps({"film": str(film), "music_lufs": lufs, "music_peak_dbfs": peak, "most_swings_in_a_second": most, "from_s": at}))


if __name__ == "__main__":
    main()
