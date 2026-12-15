#!/usr/bin/env python3
"""Split a review range into slices: every changed file owned by exactly one slice (the coverage
ledger), each slice with the other changed files it is most linked to as read-only context.

    python -I slice.py --repo <repo> --base <base_sha> --head <head_sha> [--path <subtree>]
                       [--max-lines 2500] [--context 8] [--json]

Slices follow the folder layout under the files' common folder: one per top-level folder, root
files together. A folder over --max-lines splits by its subfolders, then into runs of files in name
order with each test kept beside the module it tests. Context links: a Python import of the
module, a mention of the file's name, or a mention of a SQL object the file defines
(function_<schema>.<name>.sql defines <schema>.<name>). Standard library only.
"""
import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import PurePosixPath

TEXT_LIMIT = 400_000


def git(repo, *args):
    proc = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    if proc.returncode:
        raise RuntimeError("git %s failed: %s" % (args[0], proc.stderr.decode("utf-8", "replace").strip()))
    return proc.stdout


def changed(repo, base, head, path):
    """[(path, changed lines)] for the range; binary files count as one line."""
    out = []
    spec = ["--", path] if path else []
    for line in git(repo, "diff", "--numstat", "-z", "--no-renames", base, head, *spec).decode("utf-8").split("\0"):
        if not line.strip():
            continue
        added, deleted, name = line.split("\t", 2)
        lines = 1 if added == "-" else int(added) + int(deleted)
        out.append((name, lines))
    return out


def common_dir(paths):
    parts = [PurePosixPath(p).parent.parts for p in paths]
    prefix = []
    for level in zip(*parts):
        if len(set(level)) != 1:
            break
        prefix.append(level[0])
    return "/".join(prefix)


def family(name):
    stem = PurePosixPath(name).stem
    return re.sub(r"^test_|_test$", "", stem)


def pack(files, sizes, limit):
    """Runs of files in name order, families kept together, each run at most limit lines when it can be."""
    groups = defaultdict(list)
    for f in sorted(files):
        groups[(str(PurePosixPath(f).parent), family(f))].append(f)
    runs, run, total = [], [], 0
    for _, members in sorted(groups.items()):
        size = sum(sizes[m] for m in members)
        if run and total + size > limit:
            runs.append(run)
            run, total = [], 0
        run.extend(members)
        total += size
    if run:
        runs.append(run)
    return runs


def split(prefix, files, sizes, limit):
    """[(title, files)] for one folder: whole, or by subfolder, or packed runs."""
    total = sum(sizes[f] for f in files)
    if total <= limit:
        return [(prefix or "(root)", files)]
    depth = len(PurePosixPath(prefix).parts) if prefix else 0
    sub = defaultdict(list)
    for f in files:
        parts = PurePosixPath(f).parts
        sub[parts[depth] if len(parts) > depth + 1 else ""].append(f)
    if len(sub) > 1:
        out = []
        for key, members in sorted(sub.items()):
            out += split("/".join(filter(None, [prefix, key])), members, sizes, limit) if key else \
                [("%s (files)" % (prefix or "(root)"), members)] if sum(sizes[m] for m in members) <= limit else \
                [("%s (files %d)" % (prefix or "(root)", n + 1), run) for n, run in enumerate(pack(members, sizes, limit))]
        return out
    runs = pack(files, sizes, limit)
    return [(prefix or "(root)", runs[0])] if len(runs) == 1 else \
        [("%s (part %d)" % (prefix or "(root)", n + 1), run) for n, run in enumerate(runs)]


def defines(name):
    """SQL objects a file defines, from common SQL file naming: schema.obj_ddl.sql, schema.fn_x.sql,
    function_schema.name.sql, table_schema.name.sql."""
    base = PurePosixPath(name).name
    if not base.endswith(".sql"):
        return set()
    stem = re.sub(r"^(function|table|view|procedure)_", "", base[:-4])
    return {stem} if "." in stem else set()


def links(files, texts):
    """Pairwise link counts between changed files (undirected)."""
    score = defaultdict(int)
    names = {f: PurePosixPath(f).name for f in files}
    modules = {f: PurePosixPath(f).stem for f in files if f.endswith(".py")}
    objects = {f: defines(f) for f in files}
    for a in files:
        text = texts.get(a, "")
        if not text:
            continue
        imports = set()
        if a.endswith(".py"):
            for m in re.finditer(r"^\s*(?:from\s+([\w.]+)\s+import\s+\(?([\w ,]+)|import\s+([\w., ]+))", text, re.M):
                found = (m.group(1) or "").split(".") + re.split(r"[\s,]+", m.group(2) or "") + \
                    [p for part in re.split(r"\s*,\s*", m.group(3) or "") for p in part.split(" ")[0].split(".")]
                imports.update(x for x in found if x and x != "as")
        for b in files:
            if a == b:
                continue
            n = 0
            if b in modules and modules[b] in imports:
                n += 2
            if names[b] in text:
                n += 1
            if any(o in text for o in objects[b]):
                n += 2
            if n:
                score[frozenset((a, b))] += n
    return score


def build(repo, base, head, path="", limit=2500, context=8):
    files = changed(repo, base, head, path)
    if not files:
        return {"slices": [], "files": 0, "lines": 0, "ledger": {"ok": True, "missing": [], "twice": []}}
    sizes = dict(files)
    names = [f for f, _ in files]
    prefix = common_dir(names)
    texts = {}
    present = set(git(repo, "ls-tree", "-r", "--name-only", head, "--", *names).decode("utf-8").splitlines())
    for f in names:
        if f in present:
            data = git(repo, "show", "%s:%s" % (head, f))[:TEXT_LIMIT]
            if b"\0" not in data:
                texts[f] = data.decode("utf-8", "replace")
    top = defaultdict(list)
    depth = len(PurePosixPath(prefix).parts) if prefix else 0
    for f in names:
        parts = PurePosixPath(f).parts
        top[parts[depth] if len(parts) > depth + 1 else ""].append(f)
    slices = []
    for key, members in sorted(top.items()):
        folder = "/".join(filter(None, [prefix, key]))
        if key:
            slices += split(folder, members, sizes, limit)
        else:
            slices += [("%s (root files)" % (prefix or "(root)"), members)] if sum(sizes[m] for m in members) <= limit \
                else [("%s (root files %d)" % (prefix or "(root)", n + 1), run)
                      for n, run in enumerate(pack(members, sizes, limit))]
    score = links(names, texts)
    out = []
    for n, (title, own) in enumerate(slices):
        mine = set(own)
        related = defaultdict(int)
        for pair, s in score.items():
            a, b = tuple(pair)
            if (a in mine) != (b in mine):
                related[b if a in mine else a] += s
        ctx = [f for f, _ in sorted(related.items(), key=lambda kv: (-kv[1], kv[0]))[:context]]
        short = re.sub(r"[^a-z0-9]+", "-", (title[len(prefix):] if prefix and title.startswith(prefix) else title).lower()).strip("-")
        out.append({"key": "s%d-%s" % (n + 1, short or "root"), "title": title, "own": sorted(own),
                    "context": ctx, "lines": sum(sizes[f] for f in own),
                    "deleted": sorted(f for f in own if f not in present)})
    owned = [f for s in out for f in s["own"]]
    ledger = {"missing": sorted(set(names) - set(owned)), "twice": sorted({f for f in owned if owned.count(f) > 1})}
    ledger["ok"] = not (ledger["missing"] or ledger["twice"])
    return {"slices": out, "files": len(names), "lines": sum(sizes.values()), "prefix": prefix, "ledger": ledger}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", required=True)
    ap.add_argument("--path", default="")
    ap.add_argument("--max-lines", type=int, default=2500)
    ap.add_argument("--context", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        result = build(a.repo, a.base, a.head, a.path, a.max_lines, a.context)
    except (RuntimeError, OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)[:300]}))
        return 2
    if a.json:
        print(json.dumps(result, indent=2))
    else:
        for s in result["slices"]:
            print("%-28s %5d lines  %2d files  context: %s" % (s["key"], s["lines"], len(s["own"]), ", ".join(s["context"]) or "-"))
        print("ledger:", "ok" if result["ledger"]["ok"] else result["ledger"])
    return 0 if result["ledger"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
