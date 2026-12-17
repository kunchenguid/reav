# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Export measured timings even after the media has been removed."""

import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

script = Path(__file__).resolve().parents[1] / "shot_csv.py"


def test_shot_csv():
    def export(*, error=None):
        result = subprocess.run(
            [sys.executable, "-B", script, root, output], capture_output=True, text=True
        )
        if error:
            assert result.returncode and error in result.stderr, result
            return
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["shots"] == len(shots)
        with output.open(newline="", encoding="utf8") as file:
            return list(csv.reader(file))

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "evidence"
        root.mkdir()
        measures = root / "measures"
        measures.mkdir()
        output = root / "segments.csv"
        export(error="outside the evidence folder")
        assert not output.exists()
        alternate = root.with_name("EVIDENCE")
        if alternate.exists():
            output = alternate / "segments.csv"
            export(error="outside the evidence folder")
            assert not output.exists()
        output = Path(temp) / "segments.csv"
        edits = measures / "edits.json"
        edits.write_text('{"boundaries":[]}')
        for edges in ([0, 0.125], [0, 0.041708, 2.9, 3], list(range(2001))):
            facts = {"duration": edges[-1], "media": "media/local.mp4"}
            (root / "manifest.json").write_text(
                json.dumps({"schema": "reav/1", "facts": facts})
            )
            shots = [
                {"shot": i, "start_time": a, "end_time": b}
                for i, (a, b) in enumerate(zip(edges, edges[1:]), 1)
            ]
            (measures / "shots.json").write_text(json.dumps(shots))
            assert export() == [
                [str(s["start_time"]), str(s["end_time"]), f"Shot {s['shot']}"]
                for s in shots
            ]
            original = output.read_bytes()
            export(error="File exists")
            assert output.read_bytes() == original
            output.unlink()

        shots[-1]["start_time"] -= 0.5
        (measures / "shots.json").write_text(json.dumps(shots))
        export(error="shot list")
        assert not output.exists()
        shots[-1]["start_time"] = shots[-2]["end_time"]
        shots[-1]["end_time"] -= 0.25
        (measures / "shots.json").write_text(json.dumps(shots))
        export(error="Incomplete shot list")
        assert not output.exists()
        shots[0]["start_time"] = False
        (measures / "shots.json").write_text(json.dumps(shots))
        export(error="Expected times in seconds")
        assert not output.exists()
        with (measures / "shots.json").open("wb") as file:
            file.truncate(64 * 1024**2 + 1)
        export(error="64 MiB")
        assert not output.exists()
        (measures / "shots.json").write_text("[]")
        edits.write_text("{}")
        export(error="earlier reav")
        assert not output.exists()


if __name__ == "__main__":
    test_shot_csv()
    print("Shot CSV passed")
