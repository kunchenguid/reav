# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Verify lists 3-frame planned cuts and short blends as a detector limit.

A locked-frame burst about three frames apart, or a dissolve under 0.2 s, can
still hide from the shot list. The other claims may match; the limit is
listed to look at, never as a pass.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from recipe import check, load_recipe  # noqa: E402


def plan(folder, fps, starts, duration, shots=None):
    path = folder / "r.json"
    path.write_text(
        json.dumps(
            {
                "fps": fps,
                "duration": duration,
                "shots": shots
                if shots is not None
                else [{"start": s} for s in starts],
            }
        )
    )
    return load_recipe(path)


def measured(cuts, n, duration):
    return {
        "cuts": list(cuts),
        "shots": n,
        "asl_s": round(duration / n, 3),
        "duration_s": duration,
    }


with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp)
    fps = 24
    starts = [0, 3 / fps, 6 / fps, 9 / fps, 0.8]
    duration = 1.0
    r = plan(folder, fps, starts, duration)
    results = check(r, measured(starts[1:], len(starts), duration))
    by = {row["claim"]: row for row in results}
    assert by["cut times within 2 frames"]["pass"] is True, by
    limit = by["cut detector"]
    assert limit["pass"] is None, limit
    assert "detector limit, confirm with a window look" in limit["detail"], limit
    assert "3 frames apart" in limit["detail"], limit

    wide = [0, 0.5, 0.8]
    r = plan(folder, fps, wide, duration)
    results = check(r, measured(wide[1:], len(wide), duration))
    assert all(row["claim"] != "cut detector" for row in results), results
    assert all(row["pass"] is True for row in results), results

    blend = [
        {"start": 0},
        {"start": 0.5, "transition": "dissolve", "transition_s": 0.12},
    ]
    r = plan(folder, fps, [0, 0.5], duration, shots=blend)
    results = check(r, measured([0.5], 2, duration))
    by = {row["claim"]: row for row in results}
    assert by["cut times within 2 frames"]["pass"] is True, by
    limit = by["cut detector"]
    assert limit["pass"] is None, limit
    assert "detector limit, confirm with a window look" in limit["detail"], limit
    assert "dissolve" in limit["detail"] and "0.12" in limit["detail"], limit

    long_blend = [
        {"start": 0},
        {"start": 0.5, "transition": "dissolve", "transition_s": 0.5},
    ]
    r = plan(folder, fps, [0, 0.5], duration, shots=long_blend)
    results = check(r, measured([0.5], 2, duration))
    assert all(row["claim"] != "cut detector" for row in results), results

print("detector_limits passed")
