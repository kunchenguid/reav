# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10.1"]
# ///
"""Frame stills stay native unless --max-edge is passed; --jpeg is optional.

save_frame does not cap by default. look.py --jpeg on the shipped 3-frame
sting writes a .jpg at native size; --max-edge N scales the long edge and
writes a distinct file so the native frame is not overwritten.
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
    native = temp / "full.png"
    got = save_frame(huge, native)
    assert got.size == (3840, 2160), got.size
    jpg = temp / "full.jpg"
    got = save_frame(huge, jpg, jpeg=True)
    assert got.size == (3840, 2160), got.size
    cap = temp / "cap.jpg"
    got = save_frame(huge, cap, jpeg=True, max_edge=1920)
    assert got.size == (1920, 1080), got.size
    assert cap.stat().st_size < 200_000, cap.stat().st_size

    root = temp / "sting"
    call("fetch", root, "--", here.with_name("sting-3-frames.mp4"))
    call("measure", root)
    jpeg = call("look", root, "frame", "0", "--jpeg")
    assert jpeg["files"][0].endswith(".jpg"), jpeg
    assert jpeg["size"] == [640, 360], jpeg["size"]
    assert (root / jpeg["files"][0]).is_file()
    png = call("look", root, "frame", "0")
    assert png["files"][0].endswith(".png"), png
    assert png["size"] == [640, 360], png["size"]
    native = root / png["files"][0]
    small = call("look", root, "frame", "0", "--max-edge", "320")
    assert max(small["size"]) == 320, small["size"]
    assert small["files"][0] != png["files"][0], small
    assert native.is_file() and Image.open(native).size == (640, 360)
    assert "-320" in small["files"][0], small
    both = call("look", root, "frame", "0", "--jpeg", "--max-edge", "320")
    assert both["files"][0].endswith(".jpg") and "-320" in both["files"][0], both
    assert native.is_file()

print("look_frame passed")
