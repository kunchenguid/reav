# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Property test of the recipe check's rule, on generated plans with a fixed seed.

The rule, from the recipe-check plan: a measured shot list whose every cut lies
within the declared tolerance of one planned cut, with no other cut, passes the
cut-time, shot-count, average-shot-length and hook-window claims; the same plan
with one cut moved by half a second fails the cut-time claim. The hook-window
case covers a first planned cut exactly on the window's edge that the detector
finds up to two frames early, which the runbook's trial miscounted.
"""

import json
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from recipe import check, load_recipe

SEED = "reav-recipe-claims-1"
CASES = 2000
rng = random.Random(SEED)


def plan(folder, fps, starts, duration, hook):
    path = folder / "r.json"
    path.write_text(
        json.dumps(
            {
                "fps": fps,
                "duration": duration,
                "shots": [{"start": s} for s in starts],
                "claims": {"hook_window_s": hook},
            }
        )
    )
    return load_recipe(path)


def measured(cuts, n, duration):
    return {
        "cuts": sorted(cuts),
        "shots": n,
        "asl_s": round(duration / n, 3),
        "duration_s": duration,
    }


def failed(results):
    return [r["claim"] for r in results if not r["pass"]]


with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp)
    edge_cases = 0
    for case in range(CASES):
        fps = rng.choice([24, 25, 30, 60])
        # Shots at least 0.25 s apart on the frame grid: closer than a real edit holds.
        gap = max(5, round(0.25 * fps))
        frames, t = [0], 0
        for _ in range(rng.randint(1, 80)):
            t += rng.randint(gap, 12 * fps)
            frames.append(t)
        end = t + rng.randint(gap, 6 * fps)
        starts = [f / fps for f in frames]
        duration = end / fps
        cuts = starts[1:]
        # Half the cases put the hook window's edge exactly on a planned cut.
        on_edge = rng.random() < 0.5
        hook = rng.choice(cuts) if on_edge else rng.uniform(0.5, duration)
        r = plan(folder, fps, starts, duration, hook)
        tol = 2 / fps
        found = [c + rng.choice([-tol, -1 / fps, 0, 1 / fps, tol]) for c in cuts]
        if on_edge:
            i = cuts.index(hook)
            found[i] = hook - rng.choice([1, 2]) / fps
            edge_cases += 1
        results = check(r, measured(found, len(starts), duration))
        assert not failed(results), (case, SEED, failed(results), results)
        moved = list(starts)
        k = rng.randrange(1, len(moved))
        moved[k] += 0.5
        if moved[k] < (moved[k + 1] if k + 1 < len(moved) else duration) - 1 / fps:
            results = check(
                plan(folder, fps, moved, duration, hook),
                measured(found, len(starts), duration),
            )
            assert "cut times within 2 frames" in failed(results), (case, SEED, results)
    print(
        f"{CASES} plans passed, {edge_cases} with a planned cut on the hook edge; seed {SEED}"
    )
