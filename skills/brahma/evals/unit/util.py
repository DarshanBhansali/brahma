"""Shared helpers for brahma's deterministic eval tests (stdlib only)."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
SCRIPTS = SKILL / "scripts"
REPO = SKILL.parents[1]
# Tests never read the user's personal config overlay.
os.environ["BRAHMA_LOCAL_CONFIG"] = str(SKILL / "evals" / "no-local-config.json")


def temp_problem(temp, repo):
    """Why tests must not run with this temp folder, or None. When Python cannot write to the system temp
    folder (a sandbox, a missing TEMP), it falls back to the current folder: run from the repo, every test
    folder then lands in the repo, and any its cleanup misses is left there as a stray tmp* folder."""
    temp, repo = Path(temp).resolve(), Path(repo).resolve()
    if temp == repo or repo in temp.parents:
        return (f"the temp folder is {temp}, inside the repo at {repo}: tests would leave tmp* folders there. "
                "Set TEMP (or TMPDIR) to a writable folder outside the repo and run again.")
    return None


_problem = temp_problem(tempfile.gettempdir(), REPO)
if _problem:
    raise RuntimeError(_problem)


def run(script, *args, cwd=None):
    """Run a brahma script with python -I; return (exit, stdout, stderr)."""
    proc = subprocess.run(
        [sys.executable, "-I", str(SCRIPTS / script), *map(str, args)],
        capture_output=True, text=True, cwd=cwd,
    )
    return proc.returncode, proc.stdout, proc.stderr


def jout(stdout):
    return json.loads(stdout)
