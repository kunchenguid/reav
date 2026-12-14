# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
import shutil
import subprocess
import sys

from core import emit

paths = {k: shutil.which(k) for k in ["uv", "ffmpeg", "ffprobe", "npx", "node"]}
emit(
    {
        "paths": paths,
        "missing": [k for k, v in paths.items() if not v],
        "note": "Node 22+ with npx required; ffmpeg and ffprobe for media.",
    }
)

required = ("node", "npx")
missing = [tool for tool in required if not paths[tool]]
if missing:
    sys.exit(f"reav requires Node 22+ and npx. Missing: {', '.join(missing)}.")

for tool in required:
    try:
        version = subprocess.check_output(
            [paths[tool], "--version"], stderr=subprocess.DEVNULL, timeout=5
        ).strip()
    except (OSError, subprocess.SubprocessError):
        sys.exit(f"Cannot run {tool} --version. reav requires Node 22+ and npx.")
    if tool == "node":
        major = version.removeprefix(b"v").split(b".", 1)[0]
        if not major.isdigit() or int(major) < 22:
            sys.exit("reav requires Node 22 or newer on PATH.")
