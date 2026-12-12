# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Keep consent ahead of dependency resolution: some wheels include weights."""

import json
import os
import subprocess
from pathlib import Path

from core import emit, load, main, open_folder, parser, save_measure

PACKAGES = {
    "speech": "faster-whisper==1.2.1",
    "ocr": "rapidocr-onnxruntime==1.4.4",
    "motion": "opencv-python-headless>=4.9,<5",
    "transnet": "transnetv2-pytorch==1.0.5",
}


def extra():
    p = parser()
    p.add_argument("view", choices=PACKAGES)
    p.add_argument("--allow-download", action="store_true")
    a = p.parse_args()
    root, view = a.folder.absolute(), a.view
    facts = open_folder(a.folder)["facts"]
    out = root / "measures"
    path = out / (view + ".json")
    cached = path.exists()
    if cached:
        result = load(path)
    else:
        if view == "speech":
            if load(out / "captions.json"):
                return emit(
                    {"skipped": "Use the captions view; platform captions exist."}
                )
            if not facts["audio"]:
                return emit({"skipped": "No audio stream."})
        elif not (out / "edits.json").exists():
            p.error("Run measure.py first.")
        if not (root / facts["media"]).is_file():
            p.error("The managed media is missing.")
        if view != "motion" and not a.allow_download:
            p.error(
                f"Ask before downloading the {view} model and dependencies. Only after consent, add --allow-download."
            )
        cmd = [
            "uv",
            "run",
            "--quiet",
            "--no-project",
            "--python",
            "3.12",
            "--with",
            PACKAGES[view],
            "python",
            str(Path(__file__).absolute().with_name("perception.py")),
            str(root),
            view,
            "--approved",
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            check=False,
            env={
                **os.environ,
                "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
                "HF_HUB_DISABLE_TELEMETRY": "1",
            },
        )
        if proc.returncode:
            raise ValueError(
                f"{view} failed; check package/model availability, memory and media."
            )
        result = json.loads(proc.stdout)
        save_measure(path, result)
    emit(
        {
            **{k: v for k, v in result.items() if k != "rows"},
            "count": len(result["rows"]),
            "cached": cached,
            "path": f"measures/{path.name}",
            "first": result["rows"][:3],
        }
    )


main(extra)
