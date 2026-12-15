#!/usr/bin/env python3
"""Build the context pack: every changed Python symbol's definition and callers.

Usage:
    python -I context_pack.py --repo <path> --ref <head_sha> --base <base_sha>
                              [--out <pack.json>] --json

For each .py file the diff changes (deletions skipped), parses the file at the
pinned ref (ast) and lists the top-level functions, methods and classes whose
body overlaps a changed hunk. For each such symbol, callers are every line in
the repo at the ref that mentions the symbol's name as a word (git grep -w),
excluding its own definition line. A name shorter than 4 characters is skipped
as too common to grep. Agents verify against the code; the pack only says
where to look.

Output: {"symbols": [{name, kind, file, def_line, end_line, callers:
[{file, line, text}]}], "skipped": [names]}. Exit 0; 2 on git/parse trouble
(the review goes on without a pack).
"""

import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from snapshot import read_manifest

CALLER_CAP = 40
MIN_NAME = 4


def git(repo, *args_):
    proc = subprocess.run(["git", "-C", repo, *args_], capture_output=True,
                          text=True, errors="replace")
    if proc.returncode != 0 and not args_[0] == "grep":  # grep: 1 just means no match
        raise RuntimeError(" ".join(args_[:2]) + ": " + proc.stderr.strip())
    return proc.stdout


def changed_hunks(repo, base, ref):
    """{file: [(start, end)]} of added/kept line ranges per changed .py file."""
    out = git(repo, "diff", "--no-ext-diff", "--no-textconv", "-U0", "%s..%s" % (base, ref))
    hunks, current = {}, None
    for line in out.splitlines():
        if line.startswith("+++ b/"):
            path = line[6:].strip()
            current = path if path.endswith(".py") else None
        elif line.startswith("@@") and current:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if m:
                start = int(m.group(1))
                count = int(m.group(2) or "1")
                if count:
                    hunks.setdefault(current, []).append((start, start + count - 1))
    return hunks


def symbols_at(repo, ref, path, ranges):
    """Defs/classes at ref whose lines overlap the changed ranges."""
    source = git(repo, "show", "%s:%s" % (ref, path))
    tree = ast.parse(source)
    found = []

    def visit(node, prefix=""):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                end = getattr(child, "end_lineno", child.lineno)
                if any(a <= end and child.lineno <= b for a, b in ranges):
                    found.append({
                        "name": child.name,
                        "qualname": prefix + child.name,
                        "kind": type(child).__name__.replace("Def", "").lower(),
                        "file": path,
                        "def_line": child.lineno,
                        "end_line": end,
                    })
                if isinstance(child, ast.ClassDef):
                    visit(child, prefix + child.name + ".")

    visit(tree)
    return found


def callers_of(repo, ref, symbol):
    out = git(repo, "grep", "-n", "-w", symbol["name"], ref, "--", "*.py", "*.sql", "*.md")
    callers = []
    for line in out.splitlines():
        # format: <ref>:<path>:<line>:<text>
        parts = line.split(":", 3)
        if len(parts) < 4:
            continue
        _, path, lineno, text = parts
        if path == symbol["file"] and int(lineno) == symbol["def_line"]:
            continue
        callers.append({"file": path, "line": int(lineno), "text": text.strip()[:160]})
        if len(callers) >= CALLER_CAP:
            callers.append({"file": "(capped)", "line": 0, "text": "more callers past %d" % CALLER_CAP})
            break
    return callers


def main():
    ap = argparse.ArgumentParser(description="changed-symbol definition and caller map")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--ref", help="pinned head sha")
    ap.add_argument("--base", help="pinned base sha")
    ap.add_argument("--input-manifest", help="use this exact base and target")
    ap.add_argument("--out", help="write the pack here as JSON")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    pack = {"symbols": [], "skipped": []}
    try:
        if args.input_manifest:
            manifest = read_manifest(args.input_manifest)
            args.base, args.ref = manifest["base"], manifest["target"]
            pack["input_id"] = manifest["input_id"]
        if not args.base or not args.ref:
            raise ValueError("pinned base and target are required")
        for path, ranges in changed_hunks(args.repo, args.base, args.ref).items():
            try:
                syms = symbols_at(args.repo, args.ref, path, ranges)
            except SyntaxError:
                pack["skipped"].append(path + " (does not parse)")
                continue
            for sym in syms:
                if len(sym["name"]) < MIN_NAME or sym["name"].startswith("__"):
                    pack["skipped"].append(sym["qualname"] + " (name too common)")
                    continue
                sym["callers"] = callers_of(args.repo, args.ref, sym)
                pack["symbols"].append(sym)
    except (RuntimeError, OSError, ValueError) as exc:
        print("context_pack.py: %s" % exc, file=sys.stderr)
        return 2

    text = json.dumps(pack, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text + "\n")
        print(args.out)
    if args.json or not args.out:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
