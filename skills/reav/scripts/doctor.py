# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
import shutil

from core import emit

paths = {k: shutil.which(k) for k in ["uv", "ffmpeg", "ffprobe", "npx", "node"]}
emit(
    {
        "paths": paths,
        "missing": [k for k, v in paths.items() if not v],
        "note": "Node 22+ with npx for installation and studio; ffmpeg and ffprobe for media.",
    }
)
