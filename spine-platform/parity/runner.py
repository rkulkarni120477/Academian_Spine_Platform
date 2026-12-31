"""Launch the reference oracle without inheriting credentials or app configuration."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run_oracle(output: Path) -> subprocess.CompletedProcess:
    allowed = {"systemroot", "windir", "path", "temp", "tmp", "localappdata", "lang"}
    env = {key: value for key, value in os.environ.items() if key.lower() in allowed}
    env.update(
        PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", AWS_EC2_METADATA_DISABLED="true"
    )
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            str(HERE / "oracle.py"),
            "--output",
            str(output.resolve()),
        ],
        env=env,
        cwd=HERE.parent,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=240,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"Reference capture failed:\n{result.stdout}\n{result.stderr}"
        )
    return result
