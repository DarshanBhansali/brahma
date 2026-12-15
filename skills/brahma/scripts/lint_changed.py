#!/usr/bin/env python3
"""Lint and test the files a change touches; report JSON.

Usage:
    python -I lint_changed.py --repo R [--base B] [--files f1 f2 ...]
                              [--python P] [--target-version pyXY]
                              [--tests full|targeted|none]

Changed files:
    --files      the given files (repo-relative or absolute)
    --base B     git diff --name-only B...HEAD plus git status --porcelain
                 (staged, unstaged and untracked)
    neither      git status --porcelain (staged, unstaged and untracked)
Deleted files are retained for consumer test discovery; linters inspect existing files.

Checks (each skipped with a note when the tool is not on PATH):
    ruff check --target-version T --output-format concise   on .py (T from
                    --target-version, default py39)
    sqlfluff lint   on .sql, run from the nearest folder above each file that
                    holds a .sqlfluff (never created; files without one are
                    skipped with a note)
    shellcheck -f gcc   on .sh (a CRLF file is checked as a CR-stripped temp copy)
    P -m pytest -q --tb=line -p no:cacheprovider   with P from --python (default:
                    the interpreter running this script), in each tests folder
                    that holds a changed file, or that sits next to (or above,
                    up to the repo root) a changed .py file's folder.
                    --tests none runs no tests (pull request reviews);
                    --tests full (default) runs each such folder;
                    --tests targeted runs only its changed test files and
                    the test_<module>.py files for changed modules, and the
                    whole folder when none match. With pytest-xdist
                    importable in P, adds -n auto (pytest.parallel says so).

Tool output is reported without source snippets where the tool allows it and
is cut to its last 8000 characters. Prints JSON {ruff: {ok, ran, output},
sqlfluff: {...}, shellcheck: {...}, pytest: {...}, skipped: [...], ok}.
Exit code 1 when a check fails, an applicable tool is unavailable, or nothing ran. Runs no git command that writes.
"""

import argparse
from datetime import datetime, timezone
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from snapshot import check_materialization, read_manifest

MAX_OUTPUT = 8000


def run(cmd, cwd):
    """Run cmd in cwd; return (returncode, combined text output)."""
    proc = subprocess.run(
        cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
    )
    text = proc.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    return proc.returncode, text


def trim(text):
    text = text.strip()
    if len(text) > MAX_OUTPUT:
        return "… (cut)\n" + text[-MAX_OUTPUT:]
    return text


def git_lines(repo, *args):
    proc = subprocess.run(
        ["git", "-c", "core.quotepath=off", "-C", str(repo)] + list(args),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError("git %s failed: %s" % (args[0], err.splitlines()[0] if err else ""))
    return proc.stdout.decode("utf-8", "replace")


def status_files(repo):
    """Paths with staged, unstaged or untracked changes (git status -z)."""
    out = git_lines(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    entries = out.split("\0")
    paths = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        if "R" in code or "C" in code:
            i += 1  # the next entry is the rename source
        paths.append(path)
    return paths


def changed_files(repo, base, files):
    if files:
        result = []
        for name in files:
            path = Path(name)
            if not path.is_absolute():
                path = repo / path
            result.append(path)
        return result
    names = []
    if base:
        names.extend(
            git_lines(repo, "diff", "--name-only", "%s...HEAD" % base).splitlines()
        )
    names.extend(status_files(repo))
    seen = set()
    result = []
    for name in names:
        if name and name not in seen:
            seen.add(name)
            result.append(repo / name)
    return result


def rel(path, root):
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def within(path, root):
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def ancestors(start, repo):
    """start and its parents, stopping at repo (inclusive)."""
    folder = start.resolve()
    top = repo.resolve()
    while True:
        yield folder
        if folder == top or folder.parent == folder:
            return
        folder = folder.parent


def nearest_sqlfluff(path, repo):
    for folder in ancestors(path.parent, repo):
        if (folder / ".sqlfluff").is_file():
            return folder
    return None


def test_dirs(files, repo):
    found = []
    for path in files:
        start = path.parent.resolve()
        hit = None
        for folder in ancestors(start, repo):
            if folder.name in ("tests", "test"):
                hit = folder
                break
        if hit is None and path.suffix.lower() == ".py":
            for folder in ancestors(start, repo):
                if (folder / "tests").is_dir():
                    hit = folder / "tests"
                    break
        if hit is not None and hit not in found:
            found.append(hit)
    return found


def targeted_tests(files, folder):
    """Test files in folder for this change: changed ones, then test_<module>.py per changed module"""
    picked = []
    root = folder.resolve()
    for path in files:
        if path.suffix.lower() != ".py":
            continue
        resolved = path.resolve()
        if root in resolved.parents and path.name.startswith("test_"):
            matches = [resolved]
        else:
            matches = sorted(root.rglob("test_%s.py" % path.stem))
        for match in matches:
            if match not in picked:
                picked.append(match)
    return picked


def result(ok=True, ran=False, output=""):
    return {"ok": ok, "ran": ran, "output": output}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Lint and test changed files.")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--base", help="diff base (B...HEAD)")
    parser.add_argument("--files", nargs="+", help="explicit files to check")
    parser.add_argument("--input-manifest", help="consume the exact private target and diff in this manifest")
    parser.add_argument("--path", help="limit manifest-selected checks to this subtree")
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="interpreter that runs pytest (the repo's test environment)",
    )
    parser.add_argument(
        "--target-version", default="py39", help="ruff target version, e.g. py39"
    )
    parser.add_argument(
        "--tests", choices=("full", "targeted", "none"), default="full",
        help="full: each touched tests folder; targeted: only the tests for the changed files; none: no tests",
    )
    args = parser.parse_args(argv)

    repo = Path(args.repo)
    if not repo.is_dir():
        print("lint_changed.py: repo %s is not a folder" % repo.as_posix(), file=sys.stderr)
        return 2
    try:
        manifest = None
        if args.input_manifest:
            if args.base or args.files:
                raise ValueError("a pinned run gets its changed-file list from the input manifest")
            manifest = read_manifest(args.input_manifest)
            repo = check_materialization(args.input_manifest, manifest)
            prefix = (args.path or "").strip("/")
            names = [p for p in manifest["changed"] if not prefix or p == prefix or p.startswith(prefix + "/")]
            changed = [repo / name for name in names]
        else:
            changed = changed_files(repo, args.base, args.files)
        files = [p for p in changed if p.is_file()]
        deleted = [p for p in changed if not p.exists()]
    except (RuntimeError, OSError, ValueError) as exc:
        print(json.dumps({"status": "unavailable", "ok": False, "reason": str(exc)}))
        return 2

    skipped = []
    report = {}
    by_ext = {}
    for path in files:
        by_ext.setdefault(path.suffix.lower(), []).append(path)

    # ruff
    py = by_ext.get(".py", [])
    if not py:
        report["ruff"] = result(output="no changed .py files")
    elif not shutil.which("ruff"):
        report["ruff"] = result(ok=None, output="ruff not on PATH")
        skipped.append("ruff: not on PATH")
    else:
        code, out = run(
            ["ruff", "check", "--no-cache", "--target-version", args.target_version, "--output-format", "concise"]
            + [rel(p, repo) for p in py],
            repo,
        )
        report["ruff"] = result(code == 0, True, trim(out))

    # sqlfluff
    sql = by_ext.get(".sql", [])
    if not sql:
        report["sqlfluff"] = result(output="no changed .sql files")
    elif not shutil.which("sqlfluff"):
        report["sqlfluff"] = result(ok=None, output="sqlfluff not on PATH")
        skipped.append("sqlfluff: not on PATH")
    else:
        groups = {}
        for path in sql:
            folder = nearest_sqlfluff(path, repo)
            if folder is None:
                skipped.append("sqlfluff: no .sqlfluff above %s" % rel(path, repo))
                continue
            groups.setdefault(folder, []).append(path)
        ok, outputs = True, []
        for folder, paths in groups.items():
            code, out = run(["sqlfluff", "lint"] + [rel(p, folder) for p in paths], folder)
            ok = ok and code == 0
            outputs.append("[%s]\n%s" % (rel(folder, repo) or ".", out.strip()))
        if groups:
            report["sqlfluff"] = result(ok, True, trim("\n".join(outputs)))
        else:
            report["sqlfluff"] = result(ok=None, output="no .sqlfluff config found")

    # shellcheck
    sh = by_ext.get(".sh", [])
    if not sh:
        report["shellcheck"] = result(output="no changed .sh files")
    elif not shutil.which("shellcheck"):
        report["shellcheck"] = result(ok=None, output="shellcheck not on PATH")
        skipped.append("shellcheck: not on PATH")
    else:
        ok, outputs = True, []
        with tempfile.TemporaryDirectory() as tmp:
            for n, path in enumerate(sh):
                data = path.read_bytes()
                target = path
                if b"\r\n" in data:
                    target = Path(tmp) / ("%d_%s" % (n, path.name))
                    target.write_bytes(data.replace(b"\r\n", b"\n"))
                code, out = run(["shellcheck", "-f", "gcc", str(target)], repo)
                out = out.replace(str(target), rel(path, repo))
                out = out.replace(target.as_posix(), rel(path, repo))
                ok = ok and code == 0
                if out.strip():
                    outputs.append(out.strip())
        report["shellcheck"] = result(ok, True, trim("\n".join(outputs)))

    # pytest
    dirs = [] if args.tests == "none" else test_dirs(files + deleted, repo)
    if not dirs:
        report["pytest"] = result(output="tests not run (--tests none)" if args.tests == "none" else "no tests folder touched")
    else:
        python = args.python
        try:
            code, _ = run([python, "-m", "pytest", "--version"], repo)
        except OSError:
            code = None
        if code != 0:
            report["pytest"] = result(ok=None, output="pytest not importable")
            skipped.append("pytest: not installed for %s" % Path(python).as_posix())
        else:
            ok, outputs = True, []
            try:
                xdist, _ = run([python, "-c", "import xdist"], repo)
            except OSError:
                xdist = None
            parallel = ["-n", "auto"] if xdist == 0 else []
            for folder in dirs:
                targets = [folder.name]
                if args.tests == "targeted":
                    picked = targeted_tests(files, folder)
                    if picked:
                        targets = [p.relative_to(folder.parent.resolve()).as_posix() for p in picked]
                code, out = run(
                    [
                        python,
                        "-m",
                        "pytest",
                        "-q",
                        "--tb=line",
                        "-p",
                        "no:cacheprovider",
                    ]
                    + parallel
                    + targets,
                    folder.parent,
                )
                # No collected tests cannot demonstrate a passing test gate.
                ok = ok and code == 0
                tail = out.strip().splitlines()[-1:] if code in (0, 5) else [out.strip()]
                scope = "whole folder" if targets == [folder.name] else "%d test files" % len(targets)
                outputs.append("[%s, %s]\n%s" % (rel(folder, repo), scope, "\n".join(tail)))
            report["pytest"] = result(ok, True, trim("\n".join(outputs)))
            report["pytest"]["python"] = Path(python).as_posix()
            report["pytest"]["tests"] = args.tests
            report["pytest"]["parallel"] = bool(parallel)

    ran = [r for r in report.values() if r["ran"]]
    unavailable = any(r['ok'] is None for r in report.values())
    for check in report.values():
        check['status'] = ('unavailable' if check['ok'] is None else
                           'not_applicable' if not check['ran'] else
                           'passed' if check['ok'] else 'failed')
    overall = bool(ran) and not unavailable and all(r['ok'] is True for r in ran)
    report['status'] = 'passed' if overall else ('failed' if any(r['ok'] is False for r in ran) else 'unavailable')
    report['deleted_files'] = [rel(p, repo) for p in deleted]
    report["skipped"] = skipped
    report["files"] = [rel(p, repo) for p in files]
    report["ok"] = overall
    if manifest is not None:
        try:
            check_materialization(args.input_manifest, manifest)
        except (OSError, ValueError):
            print(json.dumps({"status": "unavailable", "ok": False,
                              "input_id": manifest["input_id"],
                              "reason": "private inputs changed during verification"}))
            return 2
        report["input_id"] = manifest["input_id"]
        report["observed_at"] = datetime.now(timezone.utc).isoformat()
        report["environment"] = str(Path(args.python))
    print(json.dumps(report, indent=2))
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
