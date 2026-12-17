# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Write measured shots as start seconds, end seconds and a label."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from core import current, emit, interval, load, main, open_folder, parser


def shot_csv():
    p = parser()
    p.add_argument("output", type=Path)
    args = p.parse_args()
    # Compare directories by identity, including on case-insensitive volumes.
    parent = args.output.parent.resolve(strict=True)
    if any(path.samefile(args.folder) for path in (parent, *parent.parents)):
        p.error("Choose a CSV path outside the evidence folder")
    limit = 64 * 1024**2
    duration = open_folder(args.folder, limit=limit)["facts"]["duration"]
    current(args.folder, limit=limit)
    shots = load(args.folder / "measures/shots.json", limit=limit)
    # Check the whole timeline before creating a file an editor might import.
    previous = 0
    for number, shot in enumerate(shots, 1):
        start, end = shot["start_time"], shot["end_time"]
        if type(start) not in (int, float) or type(end) not in (int, float):
            raise ValueError(f"Expected times in seconds at shot {number}")
        interval(start, end, duration)
        if start != previous or shot["shot"] != number:
            raise ValueError(f"Broken shot list at shot {number}")
        previous = end
    if not shots or previous != duration:
        raise ValueError("Incomplete shot list")

    # Publish a complete file in one step, without replacing an existing path.
    temp = TemporaryDirectory(dir=parent)
    published = False
    try:
        staged = Path(temp.name) / "shots.csv"
        with staged.open("x", newline="", encoding="utf8") as output:
            writer = csv.writer(output)
            for number, shot in enumerate(shots, 1):
                writer.writerow(
                    [shot["start_time"], shot["end_time"], f"Shot {number}"]
                )
        args.output.hardlink_to(staged)
        published = True
    finally:
        try:
            temp.cleanup()
        except OSError as exc:
            state = "written" if published else "not written"
            raise SystemExit(
                f"{args.output} {state}. Could not clean up {temp.name}: {exc}"
            ) from exc
    emit({"csv": str(args.output), "shots": len(shots)})


main(shot_csv)
