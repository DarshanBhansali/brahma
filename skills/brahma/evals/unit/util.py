"""Shared helpers for brahma's deterministic eval tests (stdlib only)."""
import json
import os
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
SCRIPTS = SKILL / "scripts"
# Tests never read the user's personal config overlay.
os.environ["BRAHMA_LOCAL_CONFIG"] = str(SKILL / "evals" / "no-local-config.json")


def run(script, *args, cwd=None):
    """Run a brahma script with python -I; return (exit, stdout, stderr)."""
    proc = subprocess.run(
        [sys.executable, "-I", str(SCRIPTS / script), *map(str, args)],
        capture_output=True, text=True, cwd=cwd,
    )
    return proc.returncode, proc.stdout, proc.stderr


def jout(stdout):
    return json.loads(stdout)
