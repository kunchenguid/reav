# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
from core import current, emit, interval, load, main, open_folder, parser


def search_text(text):
    # Limit temporary strings from splitting and folding a single segment.
    if len(text) > 65536:
        raise ValueError(
            "Search phrases and transcript segments must fit in 65536 characters"
        )
    return " ".join(text.split()).casefold()


def query():
    p = parser()
    p.add_argument(
        "view",
        choices=[
            "shots",
            "scores",
            "audio",
            "colour",
            "repeats",
            "captions",
            "chapters",
            "ocr",
            "motion",
            "speech",
            "transnet",
            "transcript",
            "sentences",
        ],
    )
    p.add_argument("start", type=float, nargs="?", default=0.0)
    p.add_argument("end", type=float, nargs="?", default=float("inf"))
    p.add_argument("--contains", help="Find literal text within transcript segments")
    args = p.parse_intermixed_args()
    if args.contains is not None:
        if args.view != "transcript":
            p.error("--contains is only available for transcript")
        phrase = search_text(args.contains)
        if not phrase:
            p.error("--contains needs a nonempty phrase")
    r = args.folder / "measures"
    limit = 64 * 1024**2 if args.contains is not None else None
    d = open_folder(args.folder, limit=limit)["facts"]["duration"]
    a = args.start
    # An end past the last frame is the common way to ask for "to the end";
    # the reply's range says where it was cut.
    b = min(args.end, d)
    v = args.view
    interval(a, b, d)
    if v in ("shots", "motion", "transnet"):
        current(args.folder)

    def read(name):
        return load(r / (name + ".json"), limit=limit)

    def overlaps(x, y):
        return x < b and y > a

    if v == "audio":
        s = read(v)
        data = {
            "tempo": s["tempo"],
            "beats": [t for t in s["beats"] if a <= t < b],
            "silence": [[x, y] for x, y in s["silence"] if overlaps(x, y)],
            "seconds": [
                [i, e, h]
                for i, (e, h) in enumerate(
                    zip(s["energy_db_per_s"], s["brightness_hz"])
                )
                if overlaps(i, i + 1)
            ],
            "whole_video": {k: t for k, t in s.items() if not isinstance(t, list)},
            "seconds_are": "[second, dB RMS of the mono mix over that second, spectral centroid Hz]; "
            "up to 3 dB below a per-channel meter, so quote changes rather than absolute levels",
        }
    elif v in ("colour", "repeats"):
        s = read("visual")
        if v == "colour":
            data = {
                "changes": [[t, x] for t, x in s["palette_boundaries"] if a <= t < b],
                "palettes": [
                    item
                    for item in s["palettes"]
                    if overlaps(item["start"], item["end"])
                ],
            }
        else:
            data = [
                {
                    **item,
                    "stretches": [
                        [x, y]
                        for x, y in item["stretches"]
                        if overlaps(x, y) or overlaps(x + item["lag"], y + item["lag"])
                    ],
                }
                for item in s["repeats"]
            ]
    elif v in ("speech", "motion", "ocr", "transnet"):
        result = read(v)
        rows = result.pop("rows")
        if v == "transnet":
            rows = [
                r
                for r in rows
                if any(a <= r[k] < b for k in ("reav", "transnet") if k in r)
            ]
        else:
            rows = [
                r for r in rows if overlaps(r["start"], r["end"]) or a <= r["start"] < b
            ]
        data = {"whole_video": result, "rows": rows}
        if v == "motion" and result.get("detectors") != read("edits")["detectors"]:
            data["stale"] = (
                "The shot list changed after this ran; run extra.py motion again."
            )
    elif v == "transcript":
        s = read(v)
        if args.contains is not None:
            s.pop("captions", None)
            if "speech" in s:
                s["speech"].pop("rows", None)
        data = {
            "whole_video": {
                k: x for k, x in s.items() if k not in ("segments", "words")
            },
            "segments": [x for x in s["segments"] if overlaps(x["start"], x["end"])],
        }
        if args.contains is None:
            data["words"] = [x for x in s["words"] if a <= x["start"] < b]
        else:
            # Word timings can come from a different track than the wording.
            data["segments"] = [
                x for x in data["segments"] if phrase in search_text(x["text"])
            ]
    elif v == "scores":
        data = [[t, x] for t, x in read(v) if a <= t < b]
    elif v == "shots":
        edits = read("edits")
        shots = [s for s in read(v) if overlaps(s["start_time"], s["end_time"])]
        data = {
            "shots": shots,
            "detectors": edits["detectors"],
            "passes": {
                p: x["limits"]
                for p, x in edits["passes"].items()
                if any(s["pass"] == p for s in shots)
            },
            "other_candidates": [t for t in edits["candidates"] if a <= t < b],
        }
    else:
        data = [
            s for s in read(v) if overlaps(s["start"], s["end"]) or a <= s["start"] < b
        ]
    emit({"view": v, "range": [a, b], "data": data})


main(query)
