# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""The recipe check end to end on Agent 327: Operation Barbershop.

Pass the link in agent-327-cuts.json or an authorized local copy. The recipe in
agent-327-recipe.json is the 65-shot plan a blind trial of the runbook wrote
after this film. Its animatic, measured with reav's own fetch and measure, must
pass every declared claim; the same recipe with one cut moved by half a second
must fail the cut-time claim and only that one. Its first cut sits exactly on
the 10 s hook window's edge, and its black shot must render black. The studio
and teardown.md show both results, and compare sets the reference beside the
animatic.

field-test-recipe.json carries what made 6 of 12 animatics in the field test
fail without a fault in the plan: a title card popping on and off a long flat
take, which read as two cuts, and a shot left to the palette right after a mid
grey, which the old palette filled with a purple of the same brightness so the
detector saw no cut. A card that runs from a cut into a flat grey shot must
not move that cut either. Its animatic must pass every declared claim. Two own
colours too close in brightness to show a cut are refused before rendering, and
so is a card set just inside a flat shot, as a round-two explainer plan had it:
the short flat stretch it leaves reads as a fade and moves the cut.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

here = Path(__file__).resolve()
scripts = here.parents[1]
recipe = json.loads(here.with_name("agent-327-recipe.json").read_text())


def call(script, *args, ok=True):
    result = subprocess.run(
        ["uv", "run", scripts / (script + ".py"), *map(str, args)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode == 0) == ok, (script, result.returncode, result.stderr)
    assert len(result.stdout.encode()) <= 32768
    return json.loads(result.stdout)


def measured(root, source):
    call("fetch", root, "--", source)
    return call("measure", root)


with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    ref, anim = temp / "film", temp / "animatic"
    measured(ref, sys.argv[1])
    (ref / "recipe.json").write_text(json.dumps(recipe))
    made = call("animatic", ref / "recipe.json", temp / "out/animatic.mp4")
    assert made["shots"] == 65 and Path(made["edl"]).is_file()
    edl = Path(made["edl"]).read_text().splitlines()
    assert len(edl) == 66 and edl[2].startswith("2,") and edl[2].endswith(",240")
    measured(anim, made["animatic"])

    passed = call("verify", ref, anim)
    claims = {c["claim"]: c["pass"] for c in passed["claims"]}
    assert passed["pass"] and all(claims.values()), passed
    assert set(claims) == {
        "cut times within 2 frames",
        "shot count",
        "average shot length within 10%",
        "cuts in the first 10 s",
        "integrated loudness within 1 LU",
        "duration within 2 frames and 0.05 s",
    }, claims
    assert "only these declared claims" in passed["scope"]

    shots = recipe["shots"]
    i = next(k for k, s in enumerate(shots) if s["label"].startswith("D5 "))
    moved = dict(recipe, shots=[dict(s) for s in shots])
    moved["shots"][i]["start"] += 0.5
    (temp / "moved.json").write_text(json.dumps(moved))
    failed = call("verify", ref, anim, "--recipe", temp / "moved.json", ok=False)
    assert not failed["pass"]
    assert [c["claim"] for c in failed["claims"] if not c["pass"]] == [
        "cut times within 2 frames"
    ], failed
    assert "missed 1:52.000; unplanned 1:51.500" in failed["claims"][0]["detail"]

    # The black shot G1 (3:24.5 to 3:25.75) is pure black, with no band or label.
    black = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            "205",
            "-i",
            made["animatic"],
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    assert black and max(black) <= 2, max(black)

    side = call("compare", ref, anim)
    rows = {r["measure"]: r for r in side["rows"]}
    assert rows["shots"]["b"] == 65 and rows["longest shot s"]["b"] == 20.5
    assert (anim / "compare.md").is_file()

    # The studio and teardown.md show both runs, the current recipe's first.
    board = json.loads((scripts.parent / "assets/board.json").read_text())
    board.update(
        form="Animated short",
        summary="Long holds break into fast runs that end on a wide.",
        coverage="Shot sheets and summary only.",
        sections=[{"start": 0, "end": 231.521, "name": "Whole film"}],
        choices=["holds", "runs", "black"],
        beat_sheet=[
            {"start": 0, "end": 26, "beat": "Arrive", "action": "Show the place"}
        ],
        materials=[
            {
                "beat": "Arrive",
                "what": "A high wide of the place",
                "count": 1,
                "role": "scene",
                "how": "Blender, camera locked",
            }
        ],
    )
    board["recipe"].update(
        premise="A night shift at a bakery, cut to the same pace.",
        duration=recipe["duration"],
        carry=[
            {
                "choice": key,
                "rule": "Hold long, then break into a fast run that ends on a wide.",
                "make": "Blender scenes rendered on the edit list.",
                "check": "Measured: the run's changes a minute against the holds'.",
                "free": "The subject and the number of runs.",
            }
            for key in board["choices"]
        ],
        toolbox=[
            {
                "role": "scene",
                "use": "Every shot",
                "route": "Local: Blender",
                "check": "Frame count matches the edit list",
            }
        ],
        build=[
            {
                "step": "Render the edit list",
                "role": "scene",
                "makes": "All shots",
                "check": "verify.py passes",
            }
        ],
    )
    (ref / "board.json").write_text(json.dumps(board))
    (ref / "claims.jsonl").write_text(
        "".join(
            json.dumps(
                {
                    "id": key,
                    "kind": "measured",
                    "title": key,
                    "lens": "edit rhythm",
                    "evidence": "From the shot list.",
                    "why": "It sets the pace.",
                    "spans": [[0, 30]],
                    "frames": [],
                    "confidence": "medium",
                    "paths": ["measures/shots.json"],
                    "audit": "supported",
                }
            )
            + "\n"
            for key in board["choices"]
        )
    )
    call("board", ref)
    teardown = (ref / "teardown.md").read_text()
    part = teardown.split("## Recipe check")[1]
    assert part.index("**Pass**: recipe.json") < part.index("**Fail**: moved.json")
    assert "an earlier or other recipe than recipe.json" in part
    assert "FAIL cut times within 2 frames" in part
    assert '"verify":[{"recipe":"recipe.json"' in (ref / "index.html").read_text()
    field = here.with_name("field-test-recipe.json")
    tag = call("animatic", field, temp / "out/field.mp4")
    measured(temp / "field-anim", tag["animatic"])
    tagged = call("verify", ref, temp / "field-anim", "--recipe", field)
    assert tagged["pass"], tagged

    close = json.loads(field.read_text())
    close["shots"][5]["color"] = [106, 106, 106]
    close["shots"][6]["color"] = [100, 100, 100]
    (temp / "close.json").write_text(json.dumps(close))
    refused = subprocess.run(
        ["uv", "run", scripts / "animatic.py", temp / "close.json", temp / "out/close.mp4"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert refused.returncode and "differ by 6 grey levels" in refused.stderr, refused

    inset = json.loads(field.read_text())
    inset["text_cards"][1] = {"start": 30.3, "end": 32.5, "text": "TAKE 2"}
    (temp / "inset.json").write_text(json.dumps(inset))
    refused = subprocess.run(
        ["uv", "run", scripts / "animatic.py", temp / "inset.json", temp / "out/inset.mp4"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert refused.returncode and "leaves 0.30 s of flat colour" in refused.stderr, refused

    print(
        "recipe check passed:",
        passed["claims"][0]["detail"],
        "|",
        failed["claims"][0]["detail"],
    )
