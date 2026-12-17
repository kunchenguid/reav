# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Verify lists 3-frame planned cuts as a detector limit, never as a pass.

A locked-frame burst about three frames apart can still hide from the shot
list. The other claims may match; the limit is listed to look at.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from recipe import check, load_recipe  # noqa: E402


def plan(folder, fps, starts, duration):
    path = folder / "r.json"
    path.write_text(
        json.dumps(
            {
                "fps": fps,
                "duration": duration,
                "shots": [{"start": s} for s in starts],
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

print("detector_limits passed")
