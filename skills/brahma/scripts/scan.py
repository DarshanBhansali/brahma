#!/usr/bin/env python3
"""Deterministic scanner over a pinned diff's added lines. No model calls.

Usage:
    python -I scan.py --repo <path> --range <base_sha>..<head_sha>
                      [--path <subtree>] [--config <config.json>] --json

Scans only lines the branch adds (git diff -U0). Built-in classes:

    secrets          credential-looking assignments and URLs with passwords.
                     The matched text is NEVER printed: file, line and
                     pattern name only.
    destructive_sql  DROP/TRUNCATE, and DELETE or UPDATE with no WHERE on
                     the statement's line (crude: a cross-line WHERE still
                     trips it, so hits say "needs a look", they do not judge).
    personal_paths   home directories (C:/Users/<name>, /home/<name>,
                     /Users/<name>) in any added line (steering: personal
                     paths never in code, deploy files or docs).

config.json `scanner_patterns` ({class: [regex, ...]}) replaces a class's
patterns; `scanner_exclude` (glob list) skips files. Output:
{"hits": [{class, file, line, pattern, text?}], "counts": {class: n}};
secrets hits carry no text. Exit 0 (clean), 1 (hits), 2 (bad input).
"""

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config_io

DEFAULT_PATTERNS = {
    "secrets": [
        r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|private[_-]?key)\b\s*[:=]\s*[\"'][^\"']{4,}",
        r"(?i)\b[a-z][a-z0-9+.-]*://[^/\s:@\"']+:[^/\s@\"']+@",
        r"(?i)-----BEGIN [A-Z ]*PRIVATE KEY-----",
    ],
    "destructive_sql": [
        r"(?i)^\s*drop\s+(table|schema|function|view|index)\b",
        r"(?i)^\s*truncate\s+table?\b",
        r"(?i)^\s*delete\s+from\s+\S+\s*;?\s*(--.*)?$",
        r"(?i)^\s*update\s+\S+\s+set\s+(?!.*\bwhere\b).*$",
    ],
    "personal_paths": [
        r"(?i)[a-z]:[/\\]users[/\\](?!public\b)[^/\\\s\"']+",
        r"(?<![\w.])/(home|Users)/[^/\s\"']+",
    ],
}
TEXT_LIMIT = 120


def added_lines(repo, rng, path):
    cmd = ["git", "-C", repo, "diff", "--no-ext-diff", "--no-textconv", "-U0", rng]
    if path:
        cmd += ["--", path]
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "git diff failed")
    current, lineno = None, 0
    for raw in proc.stdout.splitlines():
        if raw.startswith("+++ b/"):
            current = raw[6:].strip()
        elif raw.startswith("+++"):
            current = None  # /dev/null: a deleted file
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            lineno = int(m.group(1)) if m else 0
        elif raw.startswith("+") and not raw.startswith("+++"):
            if current is not None:
                yield current, lineno, raw[1:]
            lineno += 1


def main():
    ap = argparse.ArgumentParser(description="deterministic diff scanner")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--range", help="<base_sha>..<head_sha>")
    ap.add_argument("--input-manifest", help="use this exact base and target")
    ap.add_argument("--path", default="")
    ap.add_argument("--config", default=str(Path(__file__).resolve().parent.parent / "assets" / "config.json"))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    patterns = {k: list(v) for k, v in DEFAULT_PATTERNS.items()}
    exclude = []
    try:
        cfg = config_io.load(args.config)
        for k, v in (cfg.get("scanner_patterns") or {}).items():
            patterns[k] = list(v)
        exclude = list(cfg.get("scanner_exclude") or [])
    except OSError:
        pass  # no config: built-ins only
    except ValueError as exc:
        print("scan.py: bad config: %s" % exc, file=sys.stderr)
        return 2
    compiled = {k: [re.compile(p) for p in v] for k, v in patterns.items()}

    hits, counts, manifest = [], {}, None
    try:
        if args.input_manifest:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from snapshot import read_manifest

            manifest = read_manifest(args.input_manifest)
            args.range = manifest["base"] + ".." + manifest["target"]
        if not args.range:
            raise ValueError("pinned input range required")
        for file, lineno, text in added_lines(args.repo, args.range, args.path):
            if any(fnmatch.fnmatch(file, g) for g in exclude):
                continue
            sql_like = file.lower().endswith(".sql")
            for cls, regs in compiled.items():
                if cls == "destructive_sql" and not sql_like:
                    continue
                for reg in regs:
                    if reg.search(text):
                        hit = {"class": cls, "file": file, "line": lineno, "pattern": reg.pattern}
                        if cls != "secrets":
                            hit["text"] = text.strip()[:TEXT_LIMIT]
                        hits.append(hit)
                        counts[cls] = counts.get(cls, 0) + 1
                        break
    except (RuntimeError, OSError, ValueError) as exc:
        print("scan.py: %s" % exc, file=sys.stderr)
        return 2

    out = {"hits": hits, "counts": counts}
    if manifest is not None:
        out["input_id"] = manifest["input_id"]
    if args.json:
        print(json.dumps(out, indent=2))
    else:
        for h in hits:
            print("%s %s:%s (%s)%s" % (h["class"], h["file"], h["line"], h["pattern"],
                                       " " + h["text"] if "text" in h else ""))
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
