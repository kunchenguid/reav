# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=2"]
# ///
"""Cut detector on a 3-frame fixed-framing burst and a short cross-dissolve.

A recap of eight stills, three frames each, in one locked frame was read as
one shot: the change-spike pass's three-frame window already held the previous
cut, and similar pictures scored under 0.3. A four-frame dissolve was read as
one shot because the blend test's shortest window is a quarter second.

The detector must find those cuts; a later verify pass that never sees them
would report a pass.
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


def run(frames, scores=None):
    n = len(frames)
    G = np.stack(frames)
    times = [i / FPS for i in range(n)]
    if scores is None:
        scores = [0.05] * n
    found = find_transitions(G, times, FPS, scores)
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
    kept, shots = build_shots(rows, n / FPS, FPS)
    return kept, shots


# Eight stills, three frames each, one locked frame: the subject jumps, the
# ground does not. Scene scores stay low, as similar pictures do.
burst = []
for k in range(8):
    burst.extend(
        [grey(40, 220, (10, 4 + k * 6, 16, 12))] * 3
    )
kept, shots = run(burst)
cuts = [round(r["time"] * FPS) for r in kept if r["kind"] == "cut"]
want = [3, 6, 9, 12, 15, 18, 21]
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


# A three-frame cross-dissolve between two holds, shorter than 0.25 s.
a, b = grey(40, 200, (8, 8, 18, 18)), grey(40, 200, (8, 16, 18, 18))
kept, shots = run(blend(a, b, 3))
kinds = [r["kind"] for r in kept]
assert any(k in ("dissolve", "cut", "wipe-or-move") for k in kinds), (
    [(r["time"], r["kind"], r["pass"], r["transition_s"]) for r in kept]
)
assert len(shots) >= 2, (len(shots), kinds)

# A brightness fade of the same picture is not a new shot.
held = grey(40, 180, (10, 16, 14, 14))
fade = blend(held, np.clip(held.astype(int) + 25, 0, 255).astype(np.uint8), 4)
kept, shots = run(fade)
assert [r["kind"] for r in kept] == [], (
    [(r["time"], r["kind"], r["pass"]) for r in kept]
)
assert len(shots) == 1, len(shots)

print("cuts_burst passed")
