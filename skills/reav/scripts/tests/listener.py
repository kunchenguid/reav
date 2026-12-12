# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Hosted listening must require consent and a private key before reading media."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

script = Path(__file__).resolve().parents[1] / "listen.py"
marker = "disposable-key-must-not-appear"


def refused(home, reason, *options, **env):
    result = subprocess.run(
        [sys.executable, "-B", script, home / "unavailable", *options],
        env={"HOME": str(home), **env},
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1 and not result.stdout
    assert marker not in result.stderr
    assert reason in result.stderr and "sound character unknown" in result.stderr


with tempfile.TemporaryDirectory() as temp:
    home = Path(temp)
    refused(home, "No agreement", GEMINI_API_KEY=marker)
    if os.name == "posix":
        refused(home, "Missing Gemini key", "--agree-audio")
        key = home / ".config/reav/gemini.key"
        key.parent.mkdir(parents=True)
        key.write_text(marker, encoding="ascii")
        key.chmod(0o644)
        refused(home, "must be private", "--agree-audio")
        key.unlink()
        key.symlink_to(script)
        refused(home, "Cannot read private", "--agree-audio")
    print("Hosted listener consent and credential checks passed.")
