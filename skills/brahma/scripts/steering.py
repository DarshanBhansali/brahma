"""Resolve the steering rules that apply to a run.

Steering files are project standards (what the work must respect), kept apart
from brahma's own procedure. Two tiers, later wins on the same filename:

  ~/.claude/steering/*.md             global defaults
  <repo>/.claude/steering/*.md        repo overrides (optional)

File format: optional front matter between two `---` lines, then bullet rules.

  ---
  modes: [plan, build, review]     # omit for all modes
  globs: ["**/*.py", "sql/**"]     # omit for always; matched against --files
  ---
  - Rule text, quoted to agents word for word.

Usage:
  python -I steering.py --mode review [--repo <path>] [--files f1 f2 ...] --json

Output: {"files": [{path, modes, globs, rules, applies}], "rules": [{source, rule}]}
`rules` holds only applying files' bullets, in tier order, word for word.
"""

import argparse
import fnmatch
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def parse_file(path):
    """Front matter (modes, globs) and top-level bullet rules."""
    return parse_rule(path, path.read_bytes())


def parse_rule(path, data):
    lines = data.decode("utf-8").splitlines()
    modes, globs = [], []
    body_start = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                body_start = i + 1
                break
            if ":" in lines[i]:
                key, _, value = lines[i].partition(":")
                key, value = key.strip().lower(), value.strip()
                items = [v.strip().strip("'\"") for v in value.strip("[]").split(",") if v.strip()]
                if key == "modes":
                    modes = items
                elif key == "globs":
                    globs = items
        else:  # unterminated front matter: treat the whole file as body
            modes, globs, body_start = [], [], 0
    rules = [
        ln[2:].strip()
        for ln in lines[body_start:]
        if ln.startswith("- ") and ln[2:].strip()
    ]
    return {"path": str(path), "modes": modes, "globs": globs, "rules": rules,
            "version": hashlib.sha256(data).hexdigest()}


def applies(entry, mode, files):
    if entry["modes"] and mode not in entry["modes"]:
        return False
    if entry["globs"] and files:
        norm = [f.replace("\\", "/") for f in files]
        return any(fnmatch.fnmatch(f, g) for f in norm for g in entry["globs"])
    return True  # no globs, or no file list to match against: rules hold


def collect(global_dir, repo):
    """Steering files by name; a repo file replaces the global one of the same name."""
    by_name = {}
    tiers = [Path(global_dir)]
    if repo:
        tiers.append(Path(repo) / ".claude" / "steering")
    for tier in tiers:
        if tier.is_dir():
            for p in sorted(tier.glob("*.md")):
                by_name[p.name] = p
    return list(by_name.values())


def git(repo, *args):
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if proc.returncode:
        raise ValueError("trusted steering revision could not be resolved")
    return proc.stdout


def resolve(global_dir, repo, trusted_ref, mode, files):
    entries = {}
    for path in collect(global_dir, None if trusted_ref else repo):
        record = parse_file(path)
        record["authority"] = "global_steering" if path.parent == Path(global_dir) else "repository_steering"
        entries[path.name] = record
    proposals = []
    if trusted_ref:
        if not repo:
            raise ValueError("trusted steering requires --repo")
        ref = git(repo, "rev-parse", "--verify", "--end-of-options", trusted_ref + "^{commit}").decode().strip()
        paths = git(repo, "ls-tree", "-rz", "--name-only", ref, "--", ".claude/steering/")
        baseline = {}
        for name in paths.decode("utf-8").split("\0"):
            path = Path(name)
            if path.parent != Path(".claude/steering") or path.suffix != ".md":
                continue
            record = parse_rule(path, git(repo, "show", ref + ":" + name))
            record["authority"], record["ref"] = "trusted_baseline", ref
            baseline[path.name] = record["version"]
            entries[path.name] = record
        current = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in collect(Path(repo) / ".claude/steering", None) if not path.is_symlink()
        }
        proposals = [
            {"path": ".claude/steering/" + name, "version": current.get(name),
             "authority": "proposed_amendment"}
            for name in sorted(set(current) | set(baseline)) if current.get(name) != baseline.get(name)
        ]
    out = {"files": list(entries.values()), "rules": [], "proposed_amendments": proposals}
    for name, entry in entries.items():
        entry["applies"] = applies(entry, mode, files)
        if entry["applies"]:
            out["rules"].extend({
                "source": name, "rule": rule, "authority": entry["authority"],
                "version": entry["version"], "path": entry["path"], "ref": entry.get("ref"),
            } for rule in entry["rules"])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", required=True, help="brahma mode (research, plan, change, build, review, fix)")
    ap.add_argument("--repo", default=None, help="repo root; adds <repo>/.claude/steering/")
    ap.add_argument("--files", nargs="*", default=[], help="changed paths, for glob-scoped files")
    ap.add_argument("--global-dir", default=str(Path.home() / ".claude" / "steering"))
    ap.add_argument("--trusted-ref", help="load repository rules from an approved baseline commit")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        out = resolve(args.global_dir, args.repo, args.trusted_ref, args.mode, args.files)
    except (OSError, ValueError) as exc:
        print(f"steering: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(out, indent=2))
    else:
        for r in out["rules"]:
            print(f"{r['source']}: {r['rule']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
