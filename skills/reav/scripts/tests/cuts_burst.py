# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=2"]
# ///
"""Cut detector on a 3-frame burst, short dissolves, and ordinary camera motion.

A recap of eight stills, three frames each, in one locked frame was read as
one shot: the change-spike pass's three-frame window already held the previous
cut, and similar pictures scored under 0.3. A local-maximum rule without a
ratio then marked pans, jitter and the steps of a dissolve as cuts.

The detector must find the burst, including when stills carry grain and
slight encode jitter, and when similar line drawings share a background;
it must not invent cuts on a pan, jitter, an eased move, a push, a light
step or a glint; a short distinct-picture dissolve is one join, two shots;
a fade to black then a cut is a fade.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cuts import build_shots, find_transitions  # noqa: E402

FPS = 24
W, H = 64, 36


def grey(bg, fg=None, box=None):
    """Every other pixel of a 64x36 grey frame, as video_pass stores them."""
    g = np.full((H, W), bg, np.uint8)
    if fg is not None and box is not None:
        y, x, h, w = box
        g[y : y + h, x : x + w] = fg
    return g.reshape(-1)[::2]


def pack(g):
    return np.asarray(g, np.uint8).reshape(-1)[::2]


def run(frames, scores=None, fps=FPS):
    n = len(frames)
    G = np.stack(frames)
    times = [i / fps for i in range(n)]
    if scores is None:
        scores = [0.05] * n
    found = find_transitions(G, times, fps, scores)
    rows = [
        {
            "time": times[i],
            "kind": kind,
            "pass": name,
            "detector": "reav",
            "transition_s": span,
            "score": s,
        }
        for i, (s, kind, span, name) in sorted(found.items())
    ]
    kept, shots = build_shots(rows, n / fps, fps)
    return kept, shots


def cuts_of(kept):
    return [r for r in kept if r["kind"] == "cut"]


# Eight stills, three frames each, one locked frame: the subject jumps, the
# ground does not. Scene scores stay low, as similar pictures do.
burst = []
for k in range(8):
    burst.extend([grey(40, 220, (10, 4 + k * 6, 16, 12))] * 3)
kept, shots = run(burst)
cuts = [round(r["time"] * FPS) for r in kept if r["kind"] == "cut"]
want = [3, 6, 9, 12, 15, 18, 21]
assert cuts == want, (cuts, [(r["time"], r["kind"], r["pass"]) for r in kept])
assert len(shots) == 8, len(shots)

# Same burst with grain of about 1/255 and slight encode-like jitter: the
# stills are no longer a 0.5 hold, but every cut must still land.
rng = np.random.default_rng(4)
noisy = []
for k in range(8):
    still = np.full((H, W), 40, np.float32)
    still[10:26, 4 + k * 6 : 16 + k * 6] = 220
    for _ in range(3):
        g = still + rng.normal(0, 1.0, still.shape)
        dx, dy = rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15)
        yy, xx = np.indices((H, W), dtype=np.float32)
        x = np.clip(xx - dx, 0, W - 1)
        y = np.clip(yy - dy, 0, H - 1)
        x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
        x1, y1 = np.minimum(x0 + 1, W - 1), np.minimum(y0 + 1, H - 1)
        wx, wy = x - x0, y - y0
        out = (
            g[y0, x0] * (1 - wx) * (1 - wy)
            + g[y0, x1] * wx * (1 - wy)
            + g[y1, x0] * (1 - wx) * wy
            + g[y1, x1] * wx * wy
        )
        noisy.append(pack(np.clip(out, 0, 255)))
kept, shots = run(noisy)
cuts = [round(r["time"] * FPS) for r in kept if r["kind"] == "cut"]
assert cuts == want, (cuts, [(r["time"], r["kind"], r["pass"]) for r in kept])
assert len(shots) == 8, len(shots)

# Similar line drawings on a shared parchment: correlation ~0.78–0.88,
# high enough that a 0.75 same-picture bar hid the cuts.
yy, xx = np.indices((H, W))
parchment = np.full((H, W), 188, np.float32)
parchment += 5 * np.sin(xx / 6.0) + 4 * np.sin(yy / 4.5)
drawings = []
for k in range(8):
    g = parchment.copy()
    g[1:3, :] = 50
    g[-3:, :] = 50
    g[:, 1:3] = 50
    g[:, -3:] = 50
    g[H // 2 - 1 : H // 2 + 1, 4:-4] = 55
    g[4:-4, W // 2 - 1 : W // 2 + 1] = 55
    for x in range(6, W - 6, 8):
        g[4:-4, x] = np.minimum(g[4:-4, x], 110)
    x0 = 8 + k * 3
    g[6:30, x0 : x0 + 2] = 25
    g[8 + k : 11 + k, 8:52] = 25
    y = 7 + k * 2
    g[y : y + 2, 10:50] = 22
    drawings.extend([pack(g)] * 3)
kept, shots = run(drawings)
cuts = [round(r["time"] * FPS) for r in kept if r["kind"] == "cut"]
assert cuts == want, (cuts, [(r["time"], r["kind"], r["pass"]) for r in kept])
assert len(shots) == 8, len(shots)


def blend(a, b, n, hold=12):
    frames = [a] * hold
    for i in range(n):
        t = (i + 1) / (n + 1)
        frames.append(
            np.clip(
                a.astype(np.float32) * (1 - t) + b.astype(np.float32) * t, 0, 255
            ).astype(np.uint8)
        )
    return frames + [b] * hold


def dissolve_shots(n, fps):
    a, b = grey(40, 200, (8, 8, 18, 18)), grey(40, 200, (8, 16, 18, 18))
    kept, shots = run(blend(a, b, n, hold=max(12, round(fps))), fps=fps)
    assert not cuts_of(kept), (
        fps,
        n,
        [(r["time"], r["kind"], r["pass"]) for r in kept],
    )
    assert len(shots) == 2, (fps, n, len(shots), [r["kind"] for r in kept])
    assert any(r["kind"] == "dissolve" for r in kept), (
        fps,
        n,
        [(r["time"], r["kind"], r["pass"]) for r in kept],
    )


# Distinct-picture dissolves main reads as one join, two shots.
dissolve_shots(3, 24)
dissolve_shots(5, 24)
dissolve_shots(5, 25)  # 0.2 s at 25 fps
dissolve_shots(6, 30)  # 0.2 s at 30 fps

# A brightness fade of the same picture is not a new shot.
held = grey(40, 180, (10, 16, 14, 14))
fade = blend(held, np.clip(held.astype(int) + 25, 0, 255).astype(np.uint8), 4)
kept, shots = run(fade)
assert [r["kind"] for r in kept] == [], (
    [(r["time"], r["kind"], r["pass"]) for r in kept]
)
assert len(shots) == 1, len(shots)


def stripes():
    g = np.full((H, W), 40, np.uint8)
    g[:, 0::8] = 220
    g[:, 1::8] = 220
    g[:, 2::8] = 220
    return g


def shift(g, dx, dy=0.0):
    yy, xx = np.indices((H, W), dtype=np.float32)
    x = (xx - dx) % W
    y = (yy - dy) % H
    x0 = np.floor(x).astype(int) % W
    y0 = np.floor(y).astype(int) % H
    wx, wy = x - np.floor(x), y - np.floor(y)
    x1, y1 = (x0 + 1) % W, (y0 + 1) % H
    a = g[y0, x0].astype(np.float32)
    b = g[y0, x1].astype(np.float32)
    c = g[y1, x0].astype(np.float32)
    d = g[y1, x1].astype(np.float32)
    out = (
        a * (1 - wx) * (1 - wy)
        + b * wx * (1 - wy)
        + c * (1 - wx) * wy
        + d * wx * wy
    )
    return pack(np.clip(out, 0, 255))


base = stripes()

# Slow pan, 0.5 px/frame, 240 frames: motion, not cuts or dissolves.
kept, shots = run([shift(base, 0.5 * i) for i in range(240)])
assert kept == [], [(r["time"], r["kind"], r["pass"]) for r in kept]
assert len(shots) == 1, (len(shots), [r["kind"] for r in kept])

# Integer 1 px/frame pan, 150 frames.
kept, shots = run([shift(base, float(i)) for i in range(150)])
assert not cuts_of(kept), [(r["time"], r["kind"], r["pass"]) for r in kept]
assert len(shots) == 1, len(shots)

# Handheld jitter: every frame moves at least one pixel, sometimes two.
# A unique picture, not a stripe period, so a roll is not a false dissolve.
piece = np.full((H, W), 40, np.uint8)
piece[8:24, 10:28] = 210
piece[4:14, 36:54] = 80
piece[20:32, 32:50] = 160
rng = np.random.default_rng(1)
x = 0
jitter = []
for _ in range(150):
    x += 1 + int(rng.random() < 0.35)
    jitter.append(pack(np.roll(piece, x, 1)))
kept, shots = run(jitter)
assert not cuts_of(kept), [(r["time"], r["kind"], r["pass"]) for r in kept]
assert len(shots) == 1, (len(shots), [(r["time"], r["kind"], r["pass"]) for r in kept])

# Eased pan: speed varies, but every frame still moves.
speed = 1 + np.sin(np.linspace(0, np.pi, 150))
x = np.cumsum(speed)
kept, shots = run([pack(np.roll(base, int(round(xi)), 1)) for xi in x])
assert not cuts_of(kept), [(r["time"], r["kind"], r["pass"]) for r in kept]
assert len(shots) == 1, (len(shots), [(r["time"], r["kind"], r["pass"]) for r in kept])


def zoom(g, scale):
    h, w = g.shape
    cy, cx = (h - 1) / 2.0, (w - 1) / 2.0
    yy, xx = np.indices((h, w), dtype=np.float32)
    src_y = np.clip((yy - cy) / scale + cy, 0, h - 1)
    src_x = np.clip((xx - cx) / scale + cx, 0, w - 1)
    y0, x0 = np.floor(src_y).astype(int), np.floor(src_x).astype(int)
    y1, x1 = np.minimum(y0 + 1, h - 1), np.minimum(x0 + 1, w - 1)
    wy, wx = src_y - y0, src_x - x0
    a = g[y0, x0].astype(np.float32)
    b = g[y0, x1].astype(np.float32)
    c = g[y1, x0].astype(np.float32)
    d = g[y1, x1].astype(np.float32)
    out = (
        a * (1 - wx) * (1 - wy)
        + b * wx * (1 - wy)
        + c * (1 - wx) * wy
        + d * wx * wy
    )
    return pack(np.clip(out, 0, 255))


# A slow dolly/zoom push inside one shot is not a dissolve.
kept, shots = run([zoom(piece, 1.0 + 0.004 * i) for i in range(80)])
assert kept == [], [(r["time"], r["kind"], r["pass"]) for r in kept]
assert len(shots) == 1, len(shots)

# A 1 s brightness ramp of the same picture is not a dissolve.
pic = grey(40, 180, (10, 16, 14, 14))
ramp = [pic] * 12
for i in range(24):
    t = (i + 1) / 24
    ramp.append(np.clip(pic.astype(np.float32) + t * 50, 0, 255).astype(np.uint8))
ramp += [np.clip(pic.astype(int) + 50, 0, 255).astype(np.uint8)] * 12
kept, shots = run(ramp)
assert kept == [], [(r["time"], r["kind"], r["pass"]) for r in kept]
assert len(shots) == 1, len(shots)

# A ~1 s fade to black, then a cut, is a fade, not a short dissolve.
a, b = grey(40, 200, (8, 8, 18, 18)), grey(40, 200, (8, 16, 18, 18))
fade_cut = [a] * 24
for i in range(24):
    t = (i + 1) / 24
    fade_cut.append(
        np.clip(a.astype(np.float32) * (1 - t), 0, 255).astype(np.uint8)
    )
fade_cut += [grey(0)] * 8 + [b] * 24
kept, shots = run(fade_cut)
assert not any(r["kind"] == "dissolve" for r in kept), (
    [(r["time"], r["kind"], r["pass"], r["transition_s"]) for r in kept]
)
assert any(r["kind"].startswith("fade") for r in kept), (
    [(r["time"], r["kind"], r["pass"]) for r in kept]
)

# Light stepping every 3 frames in a locked shot is not a burst of cuts.
# Same picture, brighter, with grain like an encode: neighbours can look
# as quiet as a real 3-frame cut, but the composition does not change.
step = np.full((H, W), 40, np.float32)
step[8:26, 12:40] = 160
grain = np.random.default_rng(5)
light = []
for k in range(10):
    level = np.clip(step + k * 10, 0, 255)
    for _ in range(3):
        light.append(pack(level + grain.normal(0, 0.7, step.shape)))
kept, shots = run(light)
assert not cuts_of(kept), [(r["time"], r["kind"], r["pass"]) for r in kept]
assert len(shots) == 1, (len(shots), [(r["time"], r["kind"], r["pass"]) for r in kept])

# A glint sweeping a static chip is not a cut.
chip = np.full((H, W), 40, np.uint8)
chip[8:24, 10:48] = 140
glint = []
for x in range(W):
    g = chip.copy()
    g[:, x : min(W, x + 3)] = np.clip(g[:, x : min(W, x + 3)].astype(int) + 90, 0, 255)
    glint.append(pack(g))
kept, shots = run(glint)
assert not cuts_of(kept), [(r["time"], r["kind"], r["pass"]) for r in kept]
assert len(shots) == 1, (len(shots), [(r["time"], r["kind"], r["pass"]) for r in kept])

print("cuts_burst passed")
