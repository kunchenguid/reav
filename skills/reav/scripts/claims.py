# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
import json
import re
import sys

from core import emit, interval, main, open_folder, parser


def check(c, root, duration):
    if len(json.dumps(c, ensure_ascii=False).encode()) > 32767:
        raise ValueError("Split this claim into smaller claims under 32 KiB")
    if not re.fullmatch("[A-Za-z][A-Za-z0-9_-]*", c["id"]):
        raise ValueError("Invalid id")
    if c["kind"] not in ("measured", "seen", "inferred", "unknown"):
        raise ValueError("Invalid kind")
    if c["confidence"] not in ("low", "medium", "high"):
        raise ValueError("Invalid confidence")
    if c.get("audit") not in (None, "supported", "contradicted", "not shown"):
        raise ValueError("Invalid audit")
    for k in ("title", "why", "evidence", "lens"):
        if not isinstance(c[k], str) or not c[k].strip():
            raise ValueError("Expected text: " + k)
    for k in ("spans", "paths", "frames"):
        if not isinstance(c[k], list) or (not c[k] and k != "frames"):
            raise ValueError("Expected list: " + k)
    for span in c["spans"]:
        if (
            not isinstance(span, list)
            or len(span) != 2
            or any(type(n) not in (int, float) for n in span)
        ):
            raise ValueError("Expected numeric [start,end]")
        interval(*span, duration)
    for t in c["frames"]:
        if type(t) not in (float, int) or not any(x <= t < y for x, y in c["spans"]):
            raise ValueError("Frame outside cited spans")
    for i, name in enumerate(c["paths"]):
        if not isinstance(name, str) or not name or "\0" in name:
            raise ValueError(f"paths[{i}]: expected a relative evidence path")
        file = root / name
        if c["kind"] != "inferred" and file == root / "measures/motion.json":
            raise ValueError("Camera motion is inferred, never measured")
        if (
            not file.is_file()
            or not file.resolve().is_relative_to(root.resolve())
            or name.split("/")[0] not in ("sheets", "frames", "measures")
            or ".." in name.split("/")
        ):
            raise ValueError(f"paths[{i}]: invalid evidence path")


def claims():
    p = parser()
    p.add_argument("action", choices=["add", "check", "list", "get"])
    p.add_argument("id", nargs="?")
    args = p.parse_args()
    if (args.action == "get") != (args.id is not None):
        p.error("Supply one id for get only")
    root = args.folder
    duration = open_folder(root)["facts"]["duration"]
    path = root / "claims.jsonl"
    text = path.read_text(encoding="utf8")
    items = [json.loads(line) for line in text.split("\n") if line.strip()]
    if args.action == "add":
        items.append(json.load(sys.stdin))
    ids = set()
    for c in items:
        check(c, root, duration)
        if c["id"] in ids:
            raise ValueError("Duplicate id")
        ids.add(c["id"])
    if args.action == "get":
        if args.id not in ids:
            raise ValueError("Unknown claim id")
        return emit(next(c for c in items if c["id"] == args.id))
    if args.action == "add":
        with path.open("a", encoding="utf8") as file:
            prefix = "\n" if text and not text.endswith("\n") else ""
            file.write(prefix + json.dumps(items[-1], allow_nan=False) + "\n")
    emit(
        items
        if args.action == "list"
        else {"count": len(items), "path": "claims.jsonl"}
    )


if __name__ == "__main__":
    main(claims)
