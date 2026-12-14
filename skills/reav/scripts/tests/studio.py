# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Exercise the studio contract on a measured Coffee Run folder, without its media.

The teardown must keep label counts separate from the audit, never promote an
unsupported claim, and keep the last usable pair when an edit is invalid.

The ledger is written the way a reading writes it: the field test found readers
adding 20 to 30 claims one call at a time and editing verdicts by hand, so the
whole candidate ledger goes in with one add, a batch with one bad row writes
nothing and names that row, and verdicts go in one at a time with verdict.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

builder = Path(__file__).resolve().parents[1] / "board.py"
ledger = builder.with_name("claims.py")
source = Path(sys.argv[1])


def claims(root, *args, stdin=None, error=None):
    result = subprocess.run(
        [sys.executable, ledger, root, *args],
        input=stdin,
        text=True,
        capture_output=True,
        check=False,
    )
    if error:
        assert result.returncode and error in result.stderr, result
    else:
        assert not result.returncode, result.stderr
        return json.loads(result.stdout)


def write(root, name, value):
    (root / name).write_text(json.dumps(value), encoding="utf8")


def run(root, data, error=None):
    write(root, "board.json", data)
    result = subprocess.run(
        [sys.executable, builder, root], text=True, capture_output=True, check=False
    )
    if error:
        assert result.returncode and error in result.stderr, result
    else:
        assert not result.returncode, result.stderr
        return json.loads(result.stdout)


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    shutil.copy(source / "manifest.json", root)
    for folder in ["measures", "sheets"]:
        shutil.copytree(source / folder, root / folder, symlinks=True)
    data = json.loads((builder.parents[1] / "assets/board.json").read_text())
    data.update(
        form="Animated short",
        summary="A repeated run changes meaning at each stop.",
        coverage="Overview at one second intervals; no direct listening.",
        sections=[{"start": 7, "end": 44, "name": "First run"}],
        choices=["run", "palette", "stop"],
        findings=["repeat"],
        beat_sheet=[{"start": 7, "end": 44, "beat": "Run", "action": "Keep moving"}],
        shot_list=[
            {"start": 7, "end": 44, "shot": "Side view", "setup": "Track sideways"}
        ],
    )
    for tier, kit, time in zip(
        data["recipe"], ["Paper", "Layers", "Blender"], ["A day", "A week", "Unknown"]
    ):
        tier.update(
            kit=kit, time=time, steps=["Pan across a strip of original scenery."]
        )
    rows = []
    for key, kind, lens, title, evidence in [
        (
            "run",
            "seen",
            "camera and staging",
            "Side view",
            "The runner stays in profile.",
        ),
        (
            "palette",
            "seen",
            "colour and light",
            "Distinct locations",
            "The backdrop changes hue.",
        ),
        (
            "stop",
            "seen",
            "writing and structure",
            "A pause",
            "The run ends at a counter.",
        ),
        (
            "repeat",
            "measured",
            "edit rhythm",
            "Repeat",
            "The strongest lag is 50 seconds.",
        ),
        (
            "take",
            "inferred",
            "edit rhythm",
            "One take",
            "The overview cannot rule out hidden cuts.",
        ),
    ]:
        rows.append(
            {
                "id": key,
                "kind": kind,
                "title": title,
                "lens": lens,
                "evidence": evidence,
                "why": "The repeating route makes changes easy to compare.",
                "spans": [[7, 55]],
                "frames": [],
                "confidence": "medium",
                "paths": [
                    "measures/visual.json"
                    if key == "repeat"
                    else "sheets/overview-001.jpg"
                ],
            }
        )
    (root / "claims.jsonl").write_text("")
    bad = dict(rows[2], id="late", frames=[60])
    batch = "".join(json.dumps(c) + "\n" for c in [*rows, bad])
    claims(root, "add", stdin=batch, error="late: Frame outside cited spans")
    assert (root / "claims.jsonl").read_text() == ""
    added = claims(root, "add", stdin=json.dumps(rows))
    assert added == {"added": [c["id"] for c in rows], "count": len(rows)}
    for c in rows:
        verdict = "not shown" if c["id"] == "take" else "supported"
        claims(root, "verdict", c["id"], verdict)
        c["audit"] = verdict
    claims(root, "verdict", "nobody", "supported", error="Unknown claim id")
    assert claims(root, "list") == rows
    result = run(root, data)
    assert result["labels"]["seen"] == 3 and result["labels"]["measured"] == 1
    assert result["labels"]["inferred"] == 0 and result["audit"]["not shown"] == 1
    # The pre-publication audit must account for every supported finding, even
    # when the missing ID would otherwise still count in the ledger totals.
    audit = [sys.executable, builder.with_name("claims.py"), root, "audit"]
    counts = json.loads(subprocess.check_output(audit))
    assert counts == {"labels": result["labels"], "verdicts": result["audit"]}
    write(root, "board.json", dict(data, findings=[]))
    missing = subprocess.run(audit, check=False, text=True, capture_output=True)
    assert missing.returncode and "repeat" in missing.stderr, missing

    outputs = [root / name for name in ["index.html", "teardown.md"]]
    good = [p.read_bytes() for p in outputs]
    run(root, dict(data, findings=["take"]), "findings[0]")
    data["shot_list"][0]["end"] = 0
    run(root, data, "shot_list[0].end")
    assert good == [p.read_bytes() for p in outputs]

    # A re-check may leave fewer than three choices and invalidate the whole plan.
    data["shot_list"][0]["end"] = 44
    data["choices"] = ["run", "palette"]
    run(root, data, "choices")
    data["mine"] = {
        "subject": "A day at the bakery",
        "tier": data["recipe"][0]["name"],
        "keep": [],
        "shots": [
            {"start": 7, "end": 44, "name": "Morning", "slot": "Pan past the ovens."}
        ],
    }
    run(root, dict(data, choices=["run", "palette", "stop"]), "keep")
    data["rechecks"] = [
        {"claim": "take", "note": "The overview cannot rule out hidden cuts."}
    ]
    run(root, data, "choices")
    data["choices"].append("stop")
    run(root, data, "mine.keep")
    data["mine"]["keep"] = ["stop"]
    run(root, data)

    def choices():
        report = (root / "teardown.md").read_text(encoding="utf8")
        return report.split("## Choices\n", 1)[1].split("\n## ", 1)[0]

    assert "A pause" in choices()
    claims(root, "verdict", "stop", "not shown")
    data["rechecks"].append(
        {"claim": "stop", "note": "The overview does not establish a complete stop."}
    )
    data["withdrawn_choices"] = [data["choices"].pop()]
    lost = data["mine"]["keep"].pop()
    run(root, data, "mine.keep")
    data["mine"]["withdrawn_keep"] = ["take"]
    run(root, data, "mine.withdrawn_keep")
    data["mine"]["withdrawn_keep"] = [lost]
    run(root, data)
    report = (root / "teardown.md").read_text(encoding="utf8")
    assert "Partial update" in report and "My version needs revision" in report
    assert (
        "Side view" in choices()
        and "Distinct locations" in choices()
        and "A pause" not in choices()
        and "One take" not in report
    )
