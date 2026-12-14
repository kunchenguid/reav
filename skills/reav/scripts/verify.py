# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Check a measured evidence folder against the recipe in the reference's folder.

Prints pass or fail per declared claim, keeps the result in the reference's
verify.json for the studio and teardown, and exits 1 when any claim fails.
"""

import sys
from pathlib import Path

from core import Arguments, emit, load, main, open_folder, register, save
from recipe import SCOPE, check, load_recipe, profile


def verify():
    p = Arguments(allow_abbrev=False)
    p.add_argument("folder", type=Path, help="the reference's evidence folder")
    p.add_argument("measured", type=Path, help="the measured animatic or your own cut")
    p.add_argument(
        "--recipe", type=Path, help="default: recipe.json in the reference's folder"
    )
    a = p.parse_args()
    root = a.folder
    open_folder(root)
    own = root / "recipe.json"
    path = a.recipe or own
    r = load_recipe(path)
    got = profile(a.measured)
    claims = check(r, got)
    ok = all(c["pass"] for c in claims)
    run = {
        "recipe": path.name,
        "recipe_sha256": r["_sha256"],
        "measured": {"id": got["id"], "title": got["title"], "folder": a.measured.name},
        "pass": ok,
        "claims": claims,
        "scope": SCOPE,
    }
    kept = root / "verify.json"
    runs = load(kept)["runs"] if kept.exists() else []
    runs = [
        x
        for x in runs
        if (x["recipe_sha256"], x["measured"]["id"])
        != (run["recipe_sha256"], got["id"])
    ]
    save(kept, {"runs": [run, *runs][:12]})
    names = (root / ".reav-files").read_text(encoding="utf8").splitlines()
    fresh = [
        n
        for n in ["verify.json", "recipe.json"]
        if n not in names and (root / n).is_file()
    ]
    if fresh:
        register(root, fresh)
    emit({k: v for k, v in run.items() if k != "recipe_sha256"})
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main(verify)
