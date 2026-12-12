# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Run with a local copy of Blender Studio's Coffee Run (2020, CC BY 4.0).

The skill's acceptance example requires detecting internal repetition and
palette shifts even when a conservative cut list hides the film's structure.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

scripts = Path(__file__).resolve().parents[1]


def call(script, root, *args):
    raw = subprocess.check_output(
        ["uv", "run", scripts / (script + ".py"), root, *args]
    )
    assert len(raw) <= 32768
    return json.loads(raw)


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "film"
    call("fetch", root, sys.argv[1])
    result = call("measure", root)
    assert any(
        s["flag"] and s["end_time"] - s["start_time"] > 150
        for s in result["long_shots"]
    ), result["long_shots"]
    assert abs(result["repeats"][0]["lag"] - 50) <= 1
    assert abs(result["audio"]["tempo"] - 144) <= 144 * 0.02, result["audio"]["tempo"]
    assert 0 < result["audio"]["cut_alignment"]["chance"] < 1
    body = call("query", root, "colour", "7", "154")["data"]["changes"]
    # Three runs of ten changes each, allowing for compression at the threshold.
    assert 28 <= len(body) <= 32, len(body)
    assert call("look", root, "strip", "55.5", "57")["count"] == 36
    print(
        "Coffee Run passed:",
        result["audio"]["tempo"],
        "BPM,",
        len(body),
        "body changes",
    )
