#!/usr/bin/env python3
"""PR comment check for a vetala review: independent checkers re-read each finding and draft a short
inline comment or a skip; several passes vote; nothing is posted without the user's yes.

    prep   Write batches of findings for assets/comment_check.workflow.js, numbered exactly as
           render_report.py numbers them (one order: render_report.ordered_confirmed).
    merge  Combine the workflow's pass results into comments.json: votes per finding, the draft
           whose anchor checks out at the pinned commit, and the skip reasons.
    post   Post chosen drafts as inline PR comments with gh. Without --yes it only prints them.

Usage:
    python -I comments.py prep  --result <review.json> --out-dir <dir> [--batch-size 5] [--comments <comments.json>]
    python -I comments.py merge --result <review.json> --results <pass_results.json> --repo <repo> --head <sha>
                                --out <comments.json>
    python -I comments.py post  --comments <comments.json> --pr <n> --repo-slug <owner/name> --head <sha>
                                (--ids 7,12 | --drafts) [--hostname <host>] [--yes]

comments.json: {"<finding_id>": {"n", "title", "file", "kind", "state": "draft|split|skip|posted|duplicate",
    "votes": "2/3", "post_votes", "passes", "draft": {"path", "start_line", "line", "body"} | null,
    "anchor_problem": "", "skip_reasons": [...], "url": "" }}
A finding is a draft when more than half the passes would post it, split when some but not half would,
skip when none would. A finding already posted (or marked duplicate) keeps that state on a later merge.

Exit codes: 0 ok; 1 a post failed (the rest are not attempted); 2 bad input.
"""

import argparse
import html
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("render_report", HERE / "render_report.py")
rr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rr)

MAX_BODY = 380
# A comment is three bold-labelled lines: **Priority:** HIGH|MEDIUM|LOW, **Claim/impact:**, **Proposed fix:**.
BODY_FORMAT = re.compile(r"\*\*Priority:\*\* (HIGH|MEDIUM|LOW)\n\*\*Claim/impact:\*\* \S.*\n\*\*Proposed fix:\*\* \S.*")
MAX_RANGE = 6
KEEP_STATES = ("posted", "duplicate")
SEVERITIES = ("HIGH", "MEDIUM", "LOW")


def severity_vote(votes, finder):
    """The checkers' severity: the one more than half the passes gave, else the finder's.
    Returns (severity in lower case, its vote count, the passes, a note for the report and page)."""
    given = [str(r.get("severity") or "").upper() for r in votes]
    given = [s for s in given if s in SEVERITIES]
    finder = str(finder or "").lower()
    total = len(votes)
    for s in SEVERITIES:
        k = given.count(s)
        if 2 * k > total:
            voted = s.lower()
            note = ("voted %s (%d/%d)" % (voted, k, total) if voted == finder
                    else "raised %s → voted %s (%d/%d)" % (finder, voted, k, total))
            return voted, k, total, note
    return finder, 0, total, "no majority (%s); finder's %s kept" % (", ".join(s.lower() for s in given), finder)


def kind(path):
    """What sort of file a finding sits in: docs, scripts, sql, tests, config/data or other."""
    p = str(path or "").replace("\\", "/").lower()
    name = p.rsplit("/", 1)[-1]
    if name.startswith("test_") or name.endswith(("_test.py", ".test.js", ".spec.js")) or "/tests/" in "/" + p:
        return "tests"
    if name.endswith(".sql"):
        return "sql"
    if name.endswith((".py", ".js", ".ts", ".sh", ".ipynb", ".cjs", ".mjs", ".ps1")):
        return "scripts"
    if name.endswith((".md", ".rst", ".txt", ".html")):
        return "docs"
    if name.endswith((".json", ".jsonl", ".yml", ".yaml", ".toml", ".ini", ".csv", ".cfg", ".xml")) or name.startswith("."):
        return "config/data"
    return "other"


def load(path, default=None):
    if not path:
        return default
    p = Path(path)
    if default is not None and not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def numbered(result):
    """[(n, item)] in render_report's order: the one numbering every output uses."""
    return [(i["display_number"], i) for i in rr.numbered_confirmed(result.get("confirmed") or [], "severity")]


def prep(args):
    result = rr.normalize_result(load(args.result))
    done = {k for k, v in (load(args.comments, {}) or {}).items() if v.get("state") in KEEP_STATES}
    items = []
    for n, f in numbered(result):
        fid = f.get("finding_id") or str(n)
        if fid in done:
            continue
        items.append({"n": n, "finding_id": fid, "title": f.get("title", ""), "file": f.get("file", ""),
                      "lines": f.get("lines", ""), "severity": f.get("severity", ""), "kind": kind(f.get("file")),
                      "claim": f.get("claim", ""), "evidence": f.get("evidence", ""),
                      "impact": f.get("impact", ""), "suggested_fix": f.get("suggested_fix", "")})
    items.sort(key=lambda x: (x["file"], x["n"]))  # one checker reads one file's findings together
    size = max(1, args.batch_size)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    batches = []
    for b in range(0, len(items), size):
        key = "%02d" % (b // size + 1)
        path = out / ("batch%s.json" % key)
        path.write_text(json.dumps(items[b:b + size], indent=1, ensure_ascii=False), encoding="utf-8")
        batches.append({"key": key, "path": path.as_posix(), "n": [x["n"] for x in items[b:b + size]]})
    print(json.dumps({"findings": len(items), "batches": batches}, indent=1))
    return 0


def git(repo, *args):
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


class Anchors:
    def __init__(self, repo, head):
        self.repo, self.head, self.lengths = repo, head, {}
        code, out = git(repo, "ls-tree", "-r", "--name-only", head)
        self.files = out.splitlines() if code == 0 else []

    def resolve(self, path):
        p = str(path or "").replace("\\", "/")
        while p.startswith("./"):
            p = p[2:]
        if p in self.files:
            return p
        hits = [f for f in self.files if f.endswith("/" + p)]
        return hits[0] if len(hits) == 1 else None

    def check(self, draft):
        """(fixed draft, problem). The line must exist at the pinned commit; a range is at most six lines."""
        path = self.resolve(draft.get("path"))
        if not path:
            return draft, "file not at the pinned commit"
        if path not in self.lengths:
            code, text = git(self.repo, "show", "%s:%s" % (self.head, path))
            self.lengths[path] = len(text.splitlines()) if code == 0 else 0
        line, start = draft.get("line"), draft.get("start_line")
        fixed = dict(draft, path=path)
        if not isinstance(line, int) or not 1 <= line <= self.lengths[path]:
            return fixed, "line outside the file"
        if start is not None and start != line:
            if not isinstance(start, int) or not 1 <= start < line or line - start >= MAX_RANGE:
                return fixed, "bad line range"
        else:
            fixed.pop("start_line", None)
        body = (fixed.get("body") or "").strip()
        if not body:
            return fixed, "empty comment"
        if len(body) > MAX_BODY:
            return fixed, "comment over %d characters" % MAX_BODY
        if not BODY_FORMAT.fullmatch(body):
            return fixed, "not in the Priority / Claim/impact / Proposed fix format"
        return fixed, ""


def merge(args):
    result = rr.normalize_result(load(args.result))
    raw = load(args.results)
    # Accept the bare list, the workflow's {"results": [...]}, or the saved Workflow output that wraps
    # it in {"result": ...} (possibly as a JSON string).
    for _ in range(3):
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError:
                break
        if isinstance(raw, dict):
            raw = raw["results"] if "results" in raw else raw.get("result", [])
    if not isinstance(raw, list):
        raise ValueError("--results: no list of checker verdicts found")
    old = load(args.out, {}) or {}
    by_n = {n: f for n, f in numbered(result)}
    votes = {}
    for r in raw:
        if not isinstance(r, dict) or not isinstance(r.get("n", r.get("report_n")), int):
            continue
        n = r.get("n", r.get("report_n"))
        if n in by_n and r.get("decision") in ("POST", "SKIP"):
            votes.setdefault(n, {})[r.get("pass", 1)] = r
    if raw and not votes:
        raise ValueError("--results: no verdict matches a numbered finding")
    anchors = Anchors(args.repo, args.head)
    out = {}
    for n, f in sorted(by_n.items()):
        fid = f.get("finding_id") or str(n)
        if old.get(fid, {}).get("state") in KEEP_STATES:
            out[fid] = old[fid]
            continue
        v = votes.get(n, {})
        if not v:
            continue
        posts = [v[p] for p in sorted(v) if v[p]["decision"] == "POST"]
        draft, problem = None, ""
        for r in posts:  # first pass whose anchor and text check out; else the first one, flagged
            body = html.unescape(str(r.get("body") or "")).strip()
            cand, prob = anchors.check({"path": r.get("path"), "start_line": r.get("start_line"),
                                        "line": r.get("line"), "body": body})
            if draft is None or (problem and not prob):
                draft, problem = cand, prob
            if not prob:
                break
        k, total = len(posts), len(v)
        state = "draft" if 2 * k > total else ("split" if k else "skip")
        voted, _, _, sev_note = severity_vote([v[p] for p in sorted(v)], f.get("severity"))
        if draft and not problem:  # the posted Priority is the voted severity
            draft = dict(draft, body=re.sub(r"\A\*\*Priority:\*\* (HIGH|MEDIUM|LOW)",
                                            "**Priority:** " + voted.upper(), draft["body"]))
        out[fid] = {"n": n, "title": f.get("title", ""), "file": f.get("file", ""), "kind": kind(f.get("file")),
                    "state": state, "votes": "%d/%d" % (k, total), "post_votes": k, "passes": total,
                    "severity_finder": str(f.get("severity") or "").lower(), "severity_voted": voted,
                    "severity_note": sev_note,
                    "severity_reasons": [str(v[p].get("severity_reason") or "") for p in sorted(v)],
                    "draft": draft, "anchor_problem": problem,
                    "skip_reasons": [str(v[p].get("reason") or "") for p in sorted(v) if v[p]["decision"] == "SKIP"],
                    "url": ""}
    Path(args.out).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    states = {}
    for c in out.values():
        states[c["state"]] = states.get(c["state"], 0) + 1
    print(json.dumps({"written": args.out, "states": states,
                      "anchor_problems": sorted(c["n"] for c in out.values() if c.get("anchor_problem"))}))
    return 0


def post(args):
    comments = load(args.comments)
    by_n = {c["n"]: (fid, c) for fid, c in comments.items()}
    if args.drafts:
        chosen = sorted(n for n, (_, c) in by_n.items() if c["state"] == "draft")
    else:
        chosen = [int(x) for x in str(args.ids or "").split(",") if x.strip()]
    for n in chosen:
        if n not in by_n:
            raise ValueError("#%d has no comment check" % n)
        c = by_n[n][1]
        if c["state"] == "posted":
            raise ValueError("#%d is already posted: %s" % (n, c["url"]))
        if not c.get("draft") or c.get("anchor_problem"):
            raise ValueError("#%d has no postable draft (%s)" % (n, c.get("anchor_problem") or "no draft"))
    for n in chosen:
        fid, c = by_n[n]
        d = c["draft"]
        where = "%s:%s%s" % (d["path"], ("%s-" % d["start_line"]) if d.get("start_line") else "", d["line"])
        if not args.yes:
            print("would post #%d at %s: %s" % (n, where, d["body"]))
            continue
        cmd = ["gh", "api", "-X", "POST", "repos/%s/pulls/%s/comments" % (args.repo_slug, args.pr),
               "-f", "body=" + d["body"], "-f", "commit_id=" + args.head, "-f", "path=" + d["path"],
               "-F", "line=%d" % d["line"], "-f", "side=RIGHT", "--jq", ".html_url"]
        if d.get("start_line"):
            cmd += ["-F", "start_line=%d" % d["start_line"], "-f", "start_side=RIGHT"]
        if args.hostname:
            cmd += ["--hostname", args.hostname]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            msg = (proc.stdout + proc.stderr).strip()
            if "one pending review" in msg:
                msg = ("you have a pending (unsubmitted) review on this PR; GitHub allows one, so single comments "
                       "are refused until it is submitted or deleted")
            print("post failed for #%d at %s: %s" % (n, where, msg), file=sys.stderr)
            Path(args.comments).write_text(json.dumps(comments, indent=1, ensure_ascii=False), encoding="utf-8")
            return 1
        c.update(state="posted", url=proc.stdout.strip())
        print("posted #%d: %s" % (n, c["url"]))
        Path(args.comments).write_text(json.dumps(comments, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="PR comment check for a vetala review.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep")
    p.add_argument("--result", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--batch-size", type=int, default=5)
    p.add_argument("--comments")
    m = sub.add_parser("merge")
    m.add_argument("--result", required=True)
    m.add_argument("--results", required=True)
    m.add_argument("--repo", required=True)
    m.add_argument("--head", required=True)
    m.add_argument("--out", required=True)
    o = sub.add_parser("post")
    o.add_argument("--comments", required=True)
    o.add_argument("--pr", required=True)
    o.add_argument("--repo-slug", required=True)
    o.add_argument("--head", required=True)
    o.add_argument("--hostname")
    g = o.add_mutually_exclusive_group(required=True)
    g.add_argument("--ids")
    g.add_argument("--drafts", action="store_true")
    o.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    try:
        return {"prep": prep, "merge": merge, "post": post}[args.cmd](args)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("comments.py: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
