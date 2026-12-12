# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10.1"]
# ///
import math

from core import emit, interval, main, open_folder, parser
from pictures import extract


def look():
    p = parser()
    p.add_argument("mode", choices=["frame", "strip", "sheet"])
    p.add_argument("start", type=float)
    p.add_argument("end", type=float, nargs="?")
    p.add_argument("--step", type=float, default=0.25)
    p.add_argument("--crop", nargs=4, type=int)
    a = p.parse_args()
    f = open_folder(a.folder)["facts"]
    d = f["duration"]
    frame = a.mode == "frame"
    if frame != (a.end is None) or (a.crop and not frame):
        p.error("Supply end for sheet or strip only; crop for frame only")
    end = d if frame else a.end
    interval(a.start, end, d)
    if not 0 < a.step < math.inf:
        p.error("Expected a positive step")
    if a.mode == "strip" and end - a.start > 30:
        p.error("Split strips into ranges of at most 30 seconds")
    if a.mode == "sheet" and (end - a.start) / a.step > 2400:
        p.error("Split sheets into ranges of at most 2400 samples")
    r = extract(
        a.folder, f, a.start, end, a.step if a.mode == "sheet" else None, frame, a.crop
    )
    r.pop("times", None)
    emit(r)


main(look)
