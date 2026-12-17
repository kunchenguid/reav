# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10.1"]
# ///
"""Frame stills are capped and can be JPEG, so 4K PNG evidence stays small.

save_frame scales the long edge to 1920 by default and writes JPEG when asked.
look.py --jpeg on the shipped 3-frame sting writes a .jpg whose long edge is
at most 1920, and --max-edge 0 keeps PNG.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pictures import save_frame  # noqa: E402

here = Path(__file__).resolve()
scripts = here.parents[1]


def call(script, *args):
    return json.loads(
        subprocess.check_output(
            ["uv", "run", "-q", scripts / (script + ".py"), *args],
            env={**__import__("os").environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
    )


huge = Image.new("RGB", (3840, 2160), (20, 40, 80))
with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    jpg = temp / "cap.jpg"
    got = save_frame(huge, jpg, jpeg=True, max_edge=1920)
    assert got.size == (1920, 1080), got.size
    assert jpg.stat().st_size < 200_000, jpg.stat().st_size
    png = temp / "cap.png"
    got = save_frame(huge, png, jpeg=False, max_edge=1920)
    assert got.size == (1920, 1080), got.size
    native = temp / "full.png"
    got = save_frame(huge, native, jpeg=False, max_edge=0)
    assert got.size == (3840, 2160), got.size

    root = temp / "sting"
    call("fetch", root, "--", here.with_name("sting-3-frames.mp4"))
    call("measure", root)
    jpeg = call("look", root, "frame", "0", "--jpeg")
    assert jpeg["files"][0].endswith(".jpg"), jpeg
    assert max(jpeg["size"]) <= 1920, jpeg["size"]
    assert (root / jpeg["files"][0]).is_file()
    png = call("look", root, "frame", "0", "--max-edge", "0")
    assert png["files"][0].endswith(".png"), png
    assert png["size"] == [640, 360], png["size"]

print("look_frame passed")
