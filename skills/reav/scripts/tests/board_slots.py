# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Board slots for compare, viewer-review, and extracted look/sound facts.

verify.json already feeds the studio; compare.md lives in the other folder, so
compare and review have to be written onto the board. Optional to_words, offset,
enter, leave and delivery render when present. Bad enums are refused.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

here = Path(__file__).resolve()
scripts = here.parents[1]
builder = scripts / "board.py"


def call(script, *args, error=None):
    result = subprocess.run(
        ["uv", "run", "-q", scripts / (script + ".py"), *map(str, args)],
        capture_output=True,
        text=True,
        check=False,
        env={**__import__("os").environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    if error:
        assert result.returncode and error in result.stderr, result
        return
    assert not result.returncode, result.stderr
    return json.loads(result.stdout) if result.stdout.strip() else None


def part(report, start, end):
    _, opened, rest = report.partition(start)
    body, closed, _ = rest.partition(end)
    assert opened and closed, (start, end)
    return body


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "sting"
    call("fetch", root, "--", here.with_name("sting-3-frames.mp4"))
    call("measure", root)
    duration = json.loads((root / "manifest.json").read_text())["facts"]["duration"]
    board = json.loads((scripts.parent / "assets/board.json").read_text())
    board.update(
        form="Sting",
        summary="A held card under the score.",
        coverage="Shot sheets and summary only.",
        sections=[{"start": 0, "end": duration, "name": "Hold"}],
        choices=["hold", "card", "score"],
        beat_sheet=[{"start": 0, "end": 8, "beat": "Hold", "action": "Show the card"}],
        materials=[
            {
                "beat": "Hold",
                "what": "One card",
                "count": 1,
                "role": "stills",
                "how": "Drawn in code",
            }
        ],
        compare={
            "folder": "made",
            "gaps": ["B's pictures are flatter: 9% of the frame is shaded against 34%"],
            "pairs": [],
            "note": "Opened the pairs; light does not match.",
        },
        review={
            "verdict": "gaps",
            "findings": [
                {
                    "lens": "sound and music",
                    "note": "The reference's music decays under the end card; the made film cuts to silence.",
                    "holds": False,
                    "checked": "edit list; window 0:00-0:00.125",
                }
            ],
        },
    )
    board["recipe"].update(
        premise="A sting for a new card.",
        duration=8,
        carry=[
            {
                "choice": k,
                "rule": "Hold the card with no cut.",
                "make": "One still, held.",
                "check": "Look at the hold.",
                "free": "The subject.",
            }
            for k in board["choices"]
        ],
        look=[
            {
                "class": "Card",
                "beats": ["Hold"],
                "reference": "A lit card, literal on the noun.",
                "ours": "A drawn card.",
                "finish": "Grain on the stock.",
                "role": "stills",
                "to_words": "literal",
                "offset": "key image on the noun, +0 frames",
                "enter": "fade up from black",
                "leave": "hard cut to black",
                "gap": "none",
            }
        ],
        sound=[
            {
                "layer": "voice",
                "reference": "No speech.",
                "ours": "No voice.",
                "role": "none",
                "enter": "none",
                "leave": "none",
                "delivery": "none",
                "gap": "none",
            },
            {
                "layer": "music",
                "reference": "A score under the hold that decays at the end.",
                "ours": "A tone.",
                "role": "none",
                "enter": "under the first picture",
                "leave": "hard cut to silence",
                "gap": "Tones will not reach a scored track.",
            },
            {
                "layer": "effects",
                "reference": "None heard.",
                "ours": "None.",
                "role": "none",
                "gap": "none",
            },
        ],
        toolbox=[
            {
                "role": "stills",
                "use": "The card",
                "route": "Local: drawn in code",
                "check": "Open the frame",
            }
        ],
        build=[
            {
                "step": "Draw the card",
                "role": "stills",
                "makes": "One still",
                "check": "Open it",
            }
        ],
    )
    (root / "claims.jsonl").write_text(
        "".join(
            json.dumps(
                {
                    "id": key,
                    "kind": "seen",
                    "title": key,
                    "lens": "edit rhythm",
                    "evidence": "The shot list is one hold.",
                    "why": "The sting is a held card.",
                    "spans": [[0, duration]],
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
    (root / "board.json").write_text(json.dumps(board))
    call("board", root)
    report = (root / "teardown.md").read_text()
    look = part(report, "### Look to carry\n", "### Sound to carry\n")
    sound = part(report, "### Sound to carry\n", "## Toolbox\n")
    assert "- Picture to words: literal" in look, look
    assert "- Offset: key image on the noun, +0 frames" in look, look
    assert "- Enter: fade up from black" in look, look
    assert "- Leave: hard cut to black" in look, look
    assert "- Enter: under the first picture" in sound, sound
    assert "- Leave: hard cut to silence" in sound, sound
    assert "- Delivery: none" in sound, sound
    assert "## Compare" in report and "B's pictures are flatter" in report, report
    assert "## Viewer review" in report and "sound and music · falls short" in report, (
        report
    )
    page = (root / "index.html").read_text()
    assert '"to_words":"literal"' in page and '"verdict":"gaps"' in page, page
    assert "Viewer review" in page and "Compare" in page, page
    assert "<dt>Offset</dt>" in page, page

    del board["recipe"]["look"][0]["to_words"]
    (root / "board.json").write_text(json.dumps(board))
    call("board", root)
    look = part((root / "teardown.md").read_text(), "### Look to carry\n", "### Sound to carry\n")
    assert "- Offset: key image on the noun, +0 frames" in look, look
    assert "- Picture to words:" not in look, look
    page = (root / "index.html").read_text()
    assert "<dt>Offset</dt>" in page, page
    assert '"offset":"key image on the noun, +0 frames"' in page, page

    board["recipe"]["look"][0]["to_words"] = "decorative"
    (root / "board.json").write_text(json.dumps(board))
    call("board", root, error="to_words")
    board["recipe"]["look"][0]["to_words"] = "literal"
    board["review"]["verdict"] = "fine"
    (root / "board.json").write_text(json.dumps(board))
    call("board", root, error="review.verdict")

print("board_slots passed")
