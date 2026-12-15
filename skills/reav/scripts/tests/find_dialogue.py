# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Find dialogue without reading a whole transcript into the reply."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

script = Path(__file__).resolve().parents[1] / "query.py"


def test_find_dialogue():
    def query(*args, error=None):
        result = subprocess.run(
            [sys.executable, "-B", script, root, *args], capture_output=True, text=True
        )
        if error:
            assert result.returncode and error in result.stderr, result
            return
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "manifest.json").write_text(
            '{"schema":"reav/1","facts":{"duration":1000,"media":"media/local.mp4"}}'
        )
        (root / "measures").mkdir()
        transcript = root / "measures/transcript.json"
        line = {"start": 1, "end": 3, "text": "Die Straße   (A)."}
        other = {"start": 3, "end": 4, "text": "Next."}
        word = {"start": 3, "end": 4, "text": "Next."}
        data = {"method": "captions", "segments": [line, other], "words": [word]}
        transcript.write_text(json.dumps(data))
        assert query("transcript")["data"] == {
            "whole_video": {"method": "captions"},
            "segments": [line, other],
            "words": [word],
        }
        match = query("transcript", "2", "3", "--contains", " STRASSE (a). ")
        assert query("transcript", "--contains", " STRASSE (a). ", "2", "3") == match
        assert match["data"]["segments"] == [line]
        assert match["data"]["whole_video"]["method"] == "captions"
        assert query("transcript", "3", "--contains", "die")["data"]["segments"] == []
        assert (
            query("transcript", "0", "1", "--contains", "die")["data"]["segments"] == []
        )
        assert query("transcript", "--contains", ".*")["data"]["segments"] == []
        query("shots", "--contains", "line", error="transcript")
        query("transcript", "--contains", "  ", error="empty")
        transcript.write_text(
            json.dumps(dict(data, segments=[dict(line, text="x" * 65537)]))
        )
        query("transcript", "--contains", "die", error="65536")
        with transcript.open("wb") as file:
            file.truncate(64 * 1024**2 + 1)
        query("transcript", "--contains", "die", error="64 MiB")
        data["segments"].extend(
            {"start": n, "end": n + 1, "text": "More speech."} for n in range(5, 1000)
        )
        transcript.write_text(json.dumps(data))
        assert "limit" in query("transcript")
        hits = query("transcript", "--contains", "straße")["data"]
        assert hits["segments"] == [line] and not hits.get("words")
        rows = [dict(segment) for segment in data["segments"]]
        speech = {"model": "tiny", "language": "de"}
        captions = [
            dict(row, track="de", kind="embedded", words=[]) for row in rows
        ]
        for method, extra, expected in (
            ("faster-whisper", {"speech": dict(speech, rows=rows)}, {"speech": speech}),
            ("embedded subtitles", {"captions": captions}, {}),
        ):
            transcript.write_text(json.dumps(dict(data, method=method, **extra)))
            for bounds in ([], ["2", "3"]):
                assert query("transcript", *bounds, "--contains", "straße")["data"] == {
                    "whole_video": {"method": method, **expected},
                    "segments": [line],
                }
        transcript.write_text(
            '{"method":"none","segments":[],"words":[],"reason":"No speech"}'
        )
        empty = query("transcript", "--contains", "line")["data"]
        assert empty["segments"] == [] and empty["whole_video"]["reason"] == "No speech"


if __name__ == "__main__":
    test_find_dialogue()
    print("Dialogue search passed")
