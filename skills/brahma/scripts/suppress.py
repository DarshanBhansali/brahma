#!/usr/bin/env python3
"""Per-repo store of review findings the user declined, and the filter that
keeps their look-alikes from being re-surfaced.

Store: <repo>/.claude/reviews/suppressions.json
    {"version": 1, "entries": [{date, file, dimension, title, claim, reason}]}

Usage:
    python -I suppress.py add --repo <repo> --file <path> --dimension <key>
                              --title "<t>" --claim "<c>" [--reason "<r>"]
    python -I suppress.py list --repo <repo>
    python -I suppress.py apply --repo <repo> --result <result.json>

`add` appends one declined finding (exact duplicates are not re-added);
review mode calls it when the user declines a finding and does not want it raised again.
`apply` reads a review workflow result, moves every confirmed finding and
design question that matches a stored entry into result["suppressed"]
(with `matched`: the entry and the similarity), rewrites the file, and
prints {"suppressed": n, "kept": n}. The report lists them separately; the
user can always resurrect one, which also removes the stored entry by hand.

Matching (standard library, no embeddings): claims are lowercased, split on
non-alphanumerics, and compared by Jaccard word overlap. A finding matches a
stored entry when the files are the same and overlap >= 0.5, or the files
differ but overlap >= 0.8. Exit 0; 2 on bad input.
"""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

# Load by file path: the documented `python -I` invocation excludes script imports.
import importlib.util
_io_spec = importlib.util.spec_from_file_location('brahma_result_io', Path(__file__).with_name('result_io.py'))
_io = importlib.util.module_from_spec(_io_spec)
_io_spec.loader.exec_module(_io)
normalize_result = _io.normalize_result


WORD = re.compile(r"[a-z0-9]+")
SAME_FILE, ANY_FILE = 0.5, 0.8


def store_path(repo):
    return Path(repo) / ".claude" / "reviews" / "suppressions.json"


def load(repo):
    path = store_path(repo)
    if not path.exists():
        return {"version": 1, "entries": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ValueError("%s: not a suppression store" % path.as_posix())
    return data


def save(repo, data):
    path = store_path(repo)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def words(text):
    return set(WORD.findall(str(text or "").lower()))


def norm_file(path):
    return str(path or "").replace("\\", "/").lstrip("./").strip()


def overlap(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def best_match(finding, entries):
    fw = words("%s %s" % (finding.get("title", ""), finding.get("claim", "")))
    ff = norm_file(finding.get("file"))
    best, best_sim = None, 0.0
    for entry in entries:
        sim = overlap(fw, words("%s %s" % (entry.get("title", ""), entry.get("claim", ""))))
        bar = SAME_FILE if ff and ff == norm_file(entry.get("file")) else ANY_FILE
        if sim >= bar and sim > best_sim:
            best, best_sim = entry, sim
    return best, round(best_sim, 3)


def cmd_add(args):
    data = load(args.repo)
    entry = {
        "date": datetime.date.today().isoformat(),
        "file": norm_file(args.file),
        "dimension": args.dimension,
        "title": args.title,
        "claim": args.claim,
        "reason": args.reason or "",
    }
    dup = any(
        e.get("file") == entry["file"] and e.get("title") == entry["title"]
        and e.get("claim") == entry["claim"] for e in data["entries"]
    )
    if not dup:
        data["entries"].append(entry)
        save(args.repo, data)
    print(json.dumps({"added": not dup, "entries": len(data["entries"]),
                      "store": store_path(args.repo).as_posix()}))
    return 0


def cmd_list(args):
    print(json.dumps(load(args.repo)["entries"], indent=2))
    return 0


def cmd_apply(args):
    entries = load(args.repo)["entries"]
    path = Path(args.result)
    result = normalize_result(json.loads(path.read_text(encoding="utf-8")))
    if not isinstance(result, dict):
        raise ValueError("result must be a JSON object")
    suppressed = list(result.get("suppressed") or [])
    moved = 0
    for key in ("confirmed", "design_questions"):
        kept = []
        for finding in result.get(key) or []:
            entry, sim = best_match(finding, entries) if entries else (None, 0.0)
            if entry:
                suppressed.append({**finding, "from": key,
                                   "matched": {**entry, "similarity": sim}})
                moved += 1
            else:
                kept.append(finding)
        result[key] = kept
    result["suppressed"] = suppressed
    if isinstance(result.get("numbers"), dict):
        result["numbers"]["suppressed"] = len(suppressed)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"suppressed": moved, "kept": len(result.get("confirmed") or []),
                      "store_entries": len(entries)}))
    return 0


def main():
    ap = argparse.ArgumentParser(description="review suppression store")
    sub = ap.add_subparsers(dest="command")
    add = sub.add_parser("add")
    for flag in ("--repo", "--file", "--dimension", "--title", "--claim"):
        add.add_argument(flag, required=True)
    add.add_argument("--reason")
    lst = sub.add_parser("list")
    lst.add_argument("--repo", required=True)
    app = sub.add_parser("apply")
    app.add_argument("--repo", required=True)
    app.add_argument("--result", required=True)
    args = ap.parse_args()
    if not args.command:
        ap.print_usage(sys.stderr)
        return 2
    try:
        return {"add": cmd_add, "list": cmd_list, "apply": cmd_apply}[args.command](args)
    except (OSError, ValueError) as exc:
        print("suppress.py: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
