"""Windows packaging smoke test for the Credential Provider scanner hand-off."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

import pytest


def test_scanner_executable_writes_utf16_reply_to_pipe() -> None:
    if os.name != "nt":
        pytest.skip("The packaged scanner is a Windows executable.")

    app_dir = Path(__file__).resolve().parents[1]
    scanner = app_dir / "dist" / "LumenScanner" / "LumenScanner.exe"
    assert scanner.is_file(), f"Scanner executable not found: {scanner}"

    # Isolate ProgramData so the build runner has no previous enrollment/settings.
    with tempfile.TemporaryDirectory(prefix="lumen-scanner-smoke-") as tmp:
        env = os.environ.copy()
        env["ProgramData"] = tmp
        completed = subprocess.run(
            [str(scanner)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            timeout=45,
            check=False,
        )

    assert completed.returncode == 0, completed.stderr.decode("utf-8", errors="replace")
    assert completed.stdout, (
        "The scanner started but produced no bytes on inherited stdout. "
        + completed.stderr.decode("utf-8", errors="replace")
    )
    reply = completed.stdout.decode("utf-16-le", errors="replace")
    assert reply.startswith("FAIL\nLumen isn't set up yet."), repr(reply[:500])
