# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=2", "pillow>=10.1"]
# ///
import math

from core import (
    brief,
    current,
    emit,
    load,
    main,
    open_folder,
    parser,
    save,
    save_measure,
)
from pictures import extract
from sound import audio
from visual import colours, scenes


def measure():
    root = parser().parse_args().folder
    m = open_folder(root)
    f = m["facts"]
    out = root / "measures"
    if "sheets" not in m:
        edits = scenes(out, f)
        save_measure(out / "edits.json", edits)
        visual = colours(out, f)
        sound = audio(
            root / f["media"],
            f,
            [r["time"] for r in edits["boundaries"] if r["kind"] == "cut"],
        )
        save_measure(out / "audio.json", sound)
        m["barcode"] = "measures/barcode.png"
        m["sheets"] = extract(
            root,
            f,
            0,
            f["duration"],
            max(1, math.ceil(f["duration"] / 600)),
            overview=True,
        )
        save(root / "manifest.json", m)
    else:
        current(root)
        edits, visual, sound = [
            load(out / (key + ".json")) for key in ("edits", "visual", "audio")
        ]
    emit(
        {
            "facts": brief(f),
            "frames": edits["frames"],
            "shots": len(edits["boundaries"]) + 1,
            "boundaries": edits["kinds"],
            "detectors": edits["detectors"],
            "passes": {p: v["limits"] for p, v in edits["passes"].items()},
            "long_shots": edits["long_shots"][:10],
            "long_count": len(edits["long_shots"]),
            "palette_changes": len(visual["palette_boundaries"]),
            "repeats": [
                {**r, "stretches": r["stretches"][:5]} for r in visual["repeats"]
            ],
            "audio": {k: v for k, v in sound.items() if not isinstance(v, list)},
            "captions": len(load(out / "captions.json")),
            "pictures": [m["barcode"], *m["sheets"]["files"]],
            "samples": m["sheets"]["count"],
            "step": m["sheets"]["step"],
            "limits": "First 10 long shots and 5 stretches per lag; see measures/ for all. Boundaries, repeats and pulse are estimates; check them in strips.",
        }
    )


main(measure)
