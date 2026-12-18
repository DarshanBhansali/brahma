#!/usr/bin/env python3
"""Render a review Workflow result as the review page: one card per confirmed finding with
labels, impact, proposed fix, rationale and alternatives; tick boxes; sort, group and filter.

Usage:
    python -I render_artifact.py <result.json> --out <page.html>
                                 [--template <review_artifact.html>] [--extra <extra.json>]
                                 [--fixes <fixes.json>] [--date YYYY-MM-DD] [--meta key=value ...]

Numbers match render_report.py's confirmed table (same order).
A partly finding shows the corrected claim, what does not hold and the finder's claim; a finding
merged in the workflow lists every dimension that raised it; documented_at shows as "acknowledged".
extra.json (written by review mode step 11):
    {"merged": {"14": [24]}, "before_you_test": [7, 13],
     "suggested_order": [{"label": "Before testing", "ids": [7, 13]}]}
    A merged number is folded into the one it is listed under (for duplicates the workflow's
    merge step did not catch).
fixes.json (optional, the status of each finding after fixing, kept by hand): {"<n>": {"status": "fixed|skipped|declined|reverted|open",
    "files": [...], "note": "...", "decision": "the option the user chose"}}
comments.json (written by comments.py merge, review step 12a): each finding's PR comment state
    (posted, draft, split, skip, duplicate), its N-of-M vote, the draft anchor and text, or skip reasons.
verdicts.json (optional, from tests run to confirm or deny findings): {"<finding_id or n>":
    {"verdict": "confirmed|partly|refuted|reading|untestable", "note": "how it was checked"}}
Every finding also carries its file kind (docs, scripts, sql, tests, config/data, other), its slice
and its folder; the page filters on each.

Exit codes: 0 written; 2 bad input, nothing written.
"""

import argparse
import datetime
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("render_report", HERE / "render_report.py")
rr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rr)

_cspec = importlib.util.spec_from_file_location("comments", HERE / "comments.py")
cm = importlib.util.module_from_spec(_cspec)
_cspec.loader.exec_module(cm)

STATUSES = ("open", "fixed", "skipped", "declined", "reverted")
COMMENT_STATES = ("posted", "draft", "split", "skip", "duplicate")
VERDICTS = ("confirmed", "partly", "refuted", "reading", "untestable")


def folder(path):
    p = str(path or "").replace("\\", "/")
    return p.rsplit("/", 1)[0] if "/" in p else "."


def comment_of(c):
    if not c:
        return None
    state = c.get("state", "")
    if state not in COMMENT_STATES:
        raise ValueError("comments.json: #%s has state %r; expected one of %s" % (c.get("n"), state, ", ".join(COMMENT_STATES)))
    d = c.get("draft") or {}
    where = ""
    if d.get("path"):
        where = "%s:%s%s" % (d["path"], ("%s-" % d["start_line"]) if d.get("start_line") else "", d.get("line", ""))
    return {"state": state, "votes": str(c.get("votes") or ""), "where": where, "body": str(d.get("body") or ""),
            "url": str(c.get("url") or ""), "problem": str(c.get("anchor_problem") or ""),
            "skip_reasons": [str(r) for r in c.get("skip_reasons") or [] if r], "note": str(c.get("note") or ""),
            "severity_note": str(c.get("severity_note") or "")}


def verdict_of(v):
    if not v:
        return None
    if isinstance(v, str):
        v = {"verdict": v}
    verdict = str(v.get("verdict", "")).lower()
    if verdict not in VERDICTS:
        raise ValueError("verdicts.json: verdict %r; expected one of %s" % (verdict, ", ".join(VERDICTS)))
    return {"verdict": verdict, "note": str(v.get("note") or "")}


def alternatives(value):
    out = []
    for a in value or []:
        if isinstance(a, dict):
            out.append({"option": str(a.get("option") or a.get("fix") or ""), "tradeoff": str(a.get("tradeoff") or "")})
        elif a:
            out.append({"option": str(a), "tradeoff": ""})
    return [a for a in out if a["option"]]


def load_json(path, default):
    if not path:
        return default
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def build(result, meta, extra, fixes, date, sort="severity", comments=None, verdicts=None):
    comments, verdicts = comments or {}, verdicts or {}
    ordered = rr.numbered_confirmed(result.get("confirmed") or [], sort)
    by_number = {item["display_number"]: item for item in ordered}
    merged = {int(k): [int(x) for x in v] for k, v in (extra.get("merged") or {}).items()}
    folded = {m for dups in merged.values() for m in dups}
    findings = []
    for item in ordered:
        n = item["display_number"]
        if n in folded:
            continue
        dims = rr.dims_of(item) + [by_number[m].get("dimension", "") for m in merged.get(n, []) if m in by_number]
        fx = fixes.get(item.get("finding_id") or str(n)) or {}
        status = fx.get("status", "open")
        if status not in STATUSES:
            raise ValueError("fixes.json: #%s has status %r; expected one of %s" % (n, status, ", ".join(STATUSES)))
        findings.append({
            "n": n,
            "id": item.get("finding_id", ""),
            "confidence": rr.confidence(item),
            "severity": str(item.get("severity", "low")).lower(),
            "dimension": " + ".join(dict.fromkeys(d for d in dims if d)),
            "kind": cm.kind(item.get("file")),
            "folder": folder(item.get("file")),
            "comment": comment_of(comments.get(item.get("finding_id") or "") or comments.get(str(n))),
            "test": verdict_of(verdicts.get(item.get("finding_id") or "") or verdicts.get(str(n))),
            "title": str(item.get("title", "")),
            "where": rr.fmt_where(item),
            "claim": rr.truncate(item.get("claim")),
            "verdict": "partly" if item.get("status") == "partly" else "confirmed",
            "original_claim": rr.truncate(item.get("original_claim")) if item.get("original_claim") else "",
            "not_holding": [rr.truncate(x) for x in item.get("not_holding") or [] if x],
            "documented_at": [str(x) for x in item.get("documented_at") or [] if x],
            "impact": rr.truncate(item.get("impact")),
            "fix": rr.truncate(item.get("suggested_fix")),
            "rationale": rr.truncate(item.get("rationale")),
            "alternatives": alternatives(item.get("alternatives")),
            "decision_needed": bool(item.get("decision_needed")) or bool(alternatives(item.get("alternatives"))),
            "evidence": rr.truncate(item.get("evidence")),
            "reasons": [rr.truncate(r) for r in item.get("reasons") or [] if r],
            "votes": rr.fmt_votes(item.get("votes")),
            "merged": merged.get(n, []),
            "status": status,
            "status_files": fx.get("files") or [],
            "status_note": fx.get("note") or "",
            "decision": fx.get("decision") or "",
        })
    numbers = dict(result.get("numbers") or {})
    roles = meta.get("roles")
    if isinstance(roles, dict) and isinstance(roles.get("roles"), dict):
        roles = roles["roles"]
    roles_text = ", ".join(
        "%s %s×%s/%s" % (k, v.get("count", "-"), v.get("model", "-"), v.get("effort", "-"))
        for k, v in (roles or {}).items() if isinstance(v, dict)
    ) if isinstance(roles, dict) else ""
    return {
        "branch": str(meta.get("branch", "")),
        "base": str(meta.get("base", "")),
        "range": str(meta.get("range", "")),
        "head_sha": str(meta.get("head_sha", "")),
        "mechanical": str(meta.get("mechanical", "")),
        "date": date,
        "numbers": numbers,
        "coverage": result.get("coverage") or {},
        "sort": sort,
        "input_id": meta.get("input_id") or "",
        "cap_excluded": result.get("cap_excluded") or [],
        "suppressed": result.get("suppressed") or [],
        "below_confidence": result.get("below_confidence") or [],
        "design_questions": result.get("design_questions") or [],
        "edge_cases": result.get("edge_cases") or [],
        "inconclusive": result.get("inconclusive") or [],
        "fix_pass": bool(fixes),
        "has_comments": bool(comments),
        "has_verdicts": bool(verdicts),
        "findings": findings,
        "before_you_test": [int(x) for x in extra.get("before_you_test") or []],
        "suggested_order": [{"label": str(s.get("label", "")), "ids": [int(x) for x in s.get("ids") or []]}
                            for s in extra.get("suggested_order") or []],
        "refuted": [{"title": r.get("title", ""), "dimension": r.get("dimension", ""), "file": r.get("file", ""),
                     "reason": rr.truncate(r.get("reason")), "votes": rr.fmt_votes(r.get("votes"))}
                    for r in result.get("refuted") or []],
        "tables": [{"dimension": t.get("dimension", ""), "table": t.get("table") or t.get("markdown") or ""}
                   for t in result.get("tables") or [] if isinstance(t, dict)],
        "notes": [{"dimension": n.get("dimension", ""), "notes": rr.truncate(n.get("notes") or n.get("note"))}
                  for n in result.get("notes") or [] if isinstance(n, dict)],
        "dimensions": [d if isinstance(d, str) else d.get("key", "") for d in meta.get("dimensions") or []],
        "roles": roles_text,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Render the brahma review page.")
    parser.add_argument("result")
    parser.add_argument("--out", required=True)
    parser.add_argument("--template", default=str(HERE.parent / "assets" / "review_artifact.html"))
    parser.add_argument("--extra")
    parser.add_argument("--fixes")
    parser.add_argument("--comments", help="comments.json from comments.py merge")
    parser.add_argument("--verdicts", help="verdicts.json: test verdict per finding")
    parser.add_argument("--sort", choices=("severity", "confidence"), default="severity")
    parser.add_argument("--date")
    parser.add_argument("--meta", nargs="*", default=[], metavar="KEY=VALUE")
    args = parser.parse_args(argv)
    try:
        result = rr.normalize_result(load_json(args.result, {}))
        if not isinstance(result, dict):
            raise ValueError("result must be a JSON object")
        meta = dict(result.get("meta") or {})
        meta.update(rr.parse_meta(args.meta))
        date = args.date or datetime.date.today().isoformat()
        datetime.date.fromisoformat(date)
        data = build(result, meta, load_json(args.extra, {}), load_json(args.fixes, {}), date, args.sort,
                     load_json(args.comments, {}), load_json(args.verdicts, {}))
        template = Path(args.template).read_text(encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("render_artifact.py: %s" % exc, file=sys.stderr)
        return 2
    branch = data["branch"].rsplit("/", 1)[-1] or "branch"
    title = "%s review" % branch
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = template.replace("__TITLE__", title.replace("&", "&amp;").replace("<", "&lt;")).replace("__REVIEW_DATA__", payload)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8", newline="\n")
    print(out.as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
