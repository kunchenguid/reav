# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""The skill must report missing Node and npx instead of provisioning them."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as empty_path:
    result = subprocess.run(
        [sys.executable, Path(__file__).resolve().parents[1] / "doctor.py"],
        env={**os.environ, "PATH": empty_path},
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0, result
    assert "Node 22+" in result.stderr and "npx" in result.stderr, result
