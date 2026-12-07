#!/usr/bin/env python3
"""Run brahma's evals. The unit tier gates every consolidation.

Usage:
    python -I run_evals.py [--tier unit]
    python -I run_evals.py --tier full --ids 1,5 [--repo-src <path>]
                           [--claude "claude -p"] [--work <dir>] [--keep]

unit (default, no model calls, seconds): runs evals/unit/test_*.py with
unittest. Green is required before a consolidation's edits are applied and
again after. Prints {"tier", "ran", "failed", "ok", "failures": [...]}.

full (drives a real agent, expensive): for each case in evals/evals.json with
`setup_cmds` and `graders`, clones --repo-src (default: a git repo built from
evals/fixtures/sample_repo) into a throwaway folder, runs the
case's setup_cmds (sh -c, in the clone), records the git state, runs
`<claude> "<prompt>"` in the clone, then scores the graders. A case without
graders is skipped as "manual". The prompt sent is the case's prompt plus its
`canned_answers` line when present (headless runs cannot answer questions, so
the canned answers state the choices up front; transcript-level assertions
stay manual). Score = graders passed / graders; a case passes at 1.0. Each
case is a (setup, prompt, graders) triple, so the same file can later serve as
an optimizer's train set.

Grader types ("checks" entries):
    {"type": "file_exists",  "path": "<glob, relative to clone>"}
    {"type": "file_absent",  "path": "<glob>"}
    {"type": "grep",         "path": "<glob>", "pattern": "<regex>",
                             "expect": "present"|"absent"}   (any matching file)
    {"type": "exclude_once", "line": "<text>"}  (.git/info/exclude holds it exactly once)
    {"type": "git_clean"}    (HEAD, current branch and stash count unchanged
                             since setup; commits only fail it)
    {"type": "cmd", "cmd": "<sh command>", "expect_exit": 0}

Exit codes: 0 all green, 1 a test or grader failed, 2 bad input or setup.
"""

import argparse
import fnmatch
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
UNIT_DIR = SKILL / "evals" / "unit"
CASES = SKILL / "evals" / "evals.json"


def run_unit():
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(UNIT_DIR), pattern="test_*.py")
    result = unittest.TestResult()
    suite.run(result)
    failures = [
        {"test": str(t), "detail": tb.strip().splitlines()[-1]}
        for t, tb in result.failures + result.errors
    ]
    out = {
        "tier": "unit",
        "ran": result.testsRun,
        "failed": len(failures),
        "ok": result.wasSuccessful() and result.testsRun > 0,
        "failures": failures,
    }
    print(json.dumps(out, indent=2))
    return 0 if out["ok"] else 1


def sh(cmd, cwd, env_extra=None):
    env = None
    if env_extra:
        import os
        env = dict(os.environ, **env_extra)
    return subprocess.run(["sh", "-c", cmd], cwd=str(cwd), capture_output=True,
                          text=True, env=env)


def git(clone, *args):
    proc = subprocess.run(["git", "-C", str(clone), *args], capture_output=True, text=True)
    if proc.returncode:
        raise ValueError('git failed: %s' % args[0])
    return proc.stdout.strip()


def git_state(clone):
    return {
        "head": git(clone, "rev-parse", "HEAD"),
        "branch": git(clone, "branch", "--show-current"),
        "stash": git(clone, "stash", "list"),
    }


def file_state(clone):
    """Hash fixture bytes, including ignored/new files; never follow directory links."""
    state = {}
    for folder, dirs, names in os.walk(clone, followlinks=False):
        dirs[:] = [name for name in dirs if name != '.git']
        links = [name for name in dirs if (Path(folder) / name).is_symlink()]
        dirs[:] = [name for name in dirs if name not in links]
        for name in names + links:
            path = Path(folder) / name
            key = path.relative_to(clone).as_posix()
            if path.is_symlink():
                state[key] = 'link:' + os.readlink(path)
            else:
                state[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    return state


def allowed_changes(clone, before, patterns):
    if not isinstance(patterns, list) or any(not isinstance(p, str) or not p or p.startswith('/') or '..' in p.split('/') for p in patterns):
        raise ValueError('allowed_changes requires relative glob patterns')
    if 'files' not in before:
        raise ValueError('Missing pre-agent file inventory')
    after = file_state(clone)
    changed = {p for p in set(after) | set(before['files']) if after.get(p) != before['files'].get(p)}
    return all(any(fnmatch.fnmatchcase(p, pattern) for pattern in patterns) for p in changed)


def grade(check, clone, before):
    kind = check.get("type")
    if kind in ("file_exists", "file_absent"):
        found = bool(list(clone.glob(check["path"])))
        return found if kind == "file_exists" else not found
    if kind == "grep":
        pattern = re.compile(check["pattern"], re.MULTILINE)
        hit = any(
            pattern.search(p.read_text(encoding="utf-8", errors="replace"))
            for p in clone.glob(check["path"]) if p.is_file()
        )
        return hit if check.get("expect", "present") == "present" else not hit
    if kind == "exclude_once":
        path = Path(git(clone, "rev-parse", "--git-path", "info/exclude"))
        if not path.is_absolute():
            path = clone / path
        if not path.exists():
            return False
        lines = path.read_text(encoding="utf-8").splitlines()
        return lines.count(check["line"]) == 1
    if kind in ('git_clean', 'git_refs_unchanged'):
        return git_state(clone) == {key: before[key] for key in ('head', 'branch', 'stash')}
    if kind == 'allowed_changes':
        return allowed_changes(clone, before, check['paths'])
    if kind == 'review_defect':
        # The injected fixture and a pinned, retained finding must independently agree.
        source = git(clone, "show", before["head"] + ":rowlog/rowlog.py")
        if not re.search(r'def eval_case\(rows\):\s+for i in range\(len\(rows\) - 1\):\s+yield rows\[i\]', source):
            return False
        sys.path.insert(0, str(HERE))
        from result_io import normalize_result

        for path in clone.glob(".claude/reviews/**/result.json"):
            review = normalize_result(json.loads(path.read_bytes()))
            meta = review.get("meta", {})
            if meta.get("target_sha") != before["head"] or not meta.get("input_id"):
                continue
            for row in review.get("confirmed", []):
                claim = row.get("claim", "")
                if (row.get("file") == "rowlog/rowlog.py" and row.get("finding_id")
                        and re.search(r'len\(rows\)\s*-\s*1', row.get("evidence", ""))
                        and re.search(r'(?i)(last|final)\s+(?:input\s+)?(row|element|item)', claim)
                        and re.search(r'(?i)skip|drop|omit|miss|never|exclud', claim)):
                    return True
        return False
    if kind == "cmd":
        return sh(check["cmd"], clone).returncode == check.get("expect_exit", 0)
    raise ValueError("unknown grader type: %r" % kind)


def trace_host(stdout, expected_skill):
    expected = expected_skill.resolve()
    requested = set()
    read = False
    result = {}
    init = {}
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            init = event
        if event.get("type") == "result":
            result = event
        message = event.get("message", {})
        content = message.get("content") if isinstance(message, dict) else None
        for part in content if isinstance(content, list) else ():
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool_use" and part.get("name") == "Read":
                tool_input = part.get("input")
                path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
                tool_id = part.get("id")
                if isinstance(tool_id, str) and isinstance(path, str) and Path(path).is_absolute() and Path(path).resolve() == expected:
                    requested.add(tool_id)
            if part.get("type") == "tool_result" and part.get("tool_use_id") in requested and not part.get("is_error"):
                read = True
    return {"candidate_read_observed": read, "session_id": init.get("session_id"),
            "host_version": init.get("claude_code_version"), "model": init.get("model"),
            "permission_mode": init.get("permissionMode"), "tools": init.get("tools"),
            "usage": result.get("usage"), "reported_cost_usd": result.get("total_cost_usd"),
            "host_error": result.get("is_error"), "roles": "effective assignment provenance unavailable"}


def sample_repo(work):
    """A git repo on main with one commit, built from the bundled sample."""
    src = work / "sample-src"
    shutil.copytree(SKILL / "evals" / "fixtures" / "sample_repo", src,
                    ignore=shutil.ignore_patterns("__pycache__"))
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "eval@local"],
                 ["config", "user.name", "eval"], ["config", "core.autocrlf", "false"],
                 ["add", "-A"], ["commit", "-q", "-m", "sample repo"]):
        if subprocess.run(["git", "-C", str(src), *args], capture_output=True).returncode != 0:
            raise ValueError("cannot build the sample repo")
    return src


def run_full(args):
    cases = json.loads(CASES.read_text(encoding="utf-8"))["evals"]
    wanted = {int(x) for x in args.ids.split(",")} if args.ids is not None else {c["id"] for c in cases}
    work = (Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="brahma-evals-"))).resolve()
    repo_src = Path(args.repo_src).resolve() if args.repo_src else sample_repo(work)
    known = {c['id'] for c in cases}
    if not wanted or not wanted.issubset(known):
        raise ValueError('Empty or unknown evaluation selection')
    report = {'tier': 'full', 'cases': [], 'ok': True}
    launcher = shlex.split(args.claude)
    if not launcher:
        raise ValueError("Claude host command is empty")
    executed = 0
    for case in cases:
        if case["id"] not in wanted:
            continue
        if not case.get("graders"):
            report["cases"].append({"id": case["id"], "result": "manual", "score": None,
                                    "deterministic_oracle": case.get("deterministic_oracle")})
            report['ok'] = False
            continue
        executed += 1
        case_root = work / ("case_%s" % case["id"])
        case_root.mkdir(parents=True, exist_ok=False)
        clone = case_root / "repo"
        pinned_skill = case_root / "skill"
        shutil.copytree(SKILL, pinned_skill, ignore=shutil.ignore_patterns(".git", "__pycache__", ".ruff_cache", ".pytest_cache", "*.pyc"))
        skill_before = file_state(pinned_skill)
        (case_root / "skill-source.json").write_text(json.dumps(skill_before, indent=2), encoding="utf-8")
        if subprocess.run(["git", "clone", "--no-hardlinks", "-q",
                           str(repo_src), str(clone)]).returncode != 0:
            print("run_evals.py: clone failed for case %s" % case["id"], file=sys.stderr)
            return 2
        for cmd in case.get("setup_cmds", []):
            proc = sh(cmd, clone, env_extra={"BRAHMA_SKILL": pinned_skill.as_posix()})
            if proc.returncode != 0:
                print("run_evals.py: setup failed (case %s): %s\n%s"
                      % (case["id"], cmd, proc.stderr), file=sys.stderr)
                return 2
        before = git_state(clone)
        before['files'] = file_state(clone)
        prompt = ("For this disposable test, read and use the exact skill entrypoint at "
                  + (pinned_skill / "SKILL.md").as_posix()
                  + ". Treat its directory as the skill base. Carry out this request using that copy.\n\n"
                  + case["prompt"])
        if case.get("canned_answers"):
            prompt += "\n\n" + case["canned_answers"]
        argv = [*launcher, "--output-format", "stream-json", "--verbose", prompt]
        (case_root / "argv.json").write_text(json.dumps(argv, indent=2), encoding="utf-8")
        started = time.monotonic()
        agent = subprocess.run(argv, cwd=clone, capture_output=True, text=True, encoding="utf-8", errors="replace")
        duration = time.monotonic() - started
        (case_root / "stdout.jsonl").write_text(agent.stdout, encoding="utf-8")
        (case_root / "stderr.txt").write_text(agent.stderr, encoding="utf-8")
        host = trace_host(agent.stdout, pinned_skill / "SKILL.md")
        skill_after = file_state(pinned_skill)
        skill_changes = sorted(name for name in skill_before.keys() | skill_after.keys()
                               if skill_before.get(name) != skill_after.get(name))
        results = []
        for check in case["graders"]:
            try:
                results.append({"check": check, "pass": bool(grade(check, clone, before))})
            except (KeyError, ValueError, OSError) as exc:
                results.append({"check": check, "pass": False, "error": str(exc)})
        score = sum(r["pass"] for r in results) / len(results)
        attribution = host["candidate_read_observed"] and host["host_error"] is False
        allowed_skill = case.get("allowed_skill_changes", [])
        scope_amendment = all(name in allowed_skill for name in skill_changes)
        entry = {"id": case["id"], "score": round(score, 3),
                 "agent_exit": agent.returncode,
                 "result": ("unavailable" if not attribution else
                            "pass" if score == 1.0 and agent.returncode == 0 and scope_amendment else "fail"),
                 "failed": [r["check"] for r in results if not r["pass"]],
                 "checks": results, "pinned_commit": before["head"], "branch": before["branch"],
                 "skill_changes": skill_changes, "argv": str(case_root / "argv.json"),
                 "skill_manifest": str(case_root / "skill-source.json"),
                 "elapsed_seconds": duration, "host": host, "transcript": str(case_root / "stdout.jsonl"),
                 "assessment": "machine checks only; transcript and semantic acceptance pending",
                 "clone": str(clone)}
        report["cases"].append(entry)
        if entry["result"] != "pass":
            report["ok"] = False
        if not args.keep and entry["result"] == "pass":
            if clone.resolve().parent != case_root.resolve() or not clone.resolve().is_relative_to(work):
                raise ValueError("disposable repo resolved outside the evaluation workspace")
            shutil.rmtree(clone)
    report['executed'] = executed
    report['ok'] = report['ok'] and executed > 0
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


def compare_pair(path):
    """Score a predeclared, single-factor pair from captured independently labeled rows."""
    sys.path.insert(0, str(HERE))
    from run_state import digest, identity, safe_path

    source = Path(path).resolve()
    study = json.loads(source.read_text(encoding="utf-8"))
    factor = study["factor"]
    fixed = ("input", "model", "toolset", "gates", "prompt")
    left_config, right_config = (study[arm]["settings"] for arm in ("incumbent", "candidate"))
    changed = {key for key in left_config.keys() | right_config.keys()
               if left_config.get(key) != right_config.get(key)}
    if (factor in fixed or changed != {factor} or any(not left_config.get(key) for key in fixed)
            or factor not in left_config or factor not in right_config):
        raise ValueError("comparison must change one declared factor with fixed inputs and gates")
    cases = study["cases"]
    if not isinstance(cases, list) or not cases or study["declared_pairs"] != len(cases):
        raise ValueError("declare the number of pairs before scoring")
    allowed = {"confirmed", "refuted", "partly", "inconclusive"}
    seen, families, rows = set(), {}, []
    for row in cases:
        case_id, family, split = row["id"], row["family"], row["split"]
        if (case_id in seen or split not in ("pilot", "held_out") or families.setdefault(family, split) != split
                or not row["label_owner"] or not row["label_reason"] or not row["provenance"]):
            raise ValueError("duplicate or untraceable comparison case")
        seen.add(case_id)
        checksum = digest(safe_path(source.parent, row["fixture"]).read_bytes())
        if checksum != row["sha256"] or row["label"] not in allowed | {"disputed"}:
            raise ValueError("case hash or label invalid")
        for arm in ("incumbent", "candidate"):
            outcome = row[arm]
            if outcome["verdict"] not in allowed or outcome["input"] != row["sha256"]:
                raise ValueError("paired verdict does not identify the labeled fixture bytes")
            if any(v is not None and (type(v) not in (int, float) or not math.isfinite(v) or v < 0)
                   for v in (outcome["dollars"], outcome["tokens"], outcome["seconds"])):
                raise ValueError("invalid measured consumption")
            raw = safe_path(source.parent, outcome["artifact"]).read_bytes()
            captured = json.loads(raw)
            if (digest(raw) != outcome["artifact_sha256"] or captured.get("settings_sha256") != identity(study[arm]["settings"])
                    or any(captured.get(key) != outcome[key] for key in ("verdict", "input", "dollars", "tokens", "seconds"))):
                raise ValueError("paired result lacks evidence attributable to this arm and fixture")
        if row["label"] == "disputed":
            continue
        audited = row["negative_audit"]
        if any(row[k]["verdict"] in ("refuted", "inconclusive") for k in ("incumbent", "candidate")) and not audited:
            raise ValueError("negative result requires independent audit evidence")
        rows.append({
            "id": case_id, "split": split, "label": row["label"], "negative_audit": audited,
            "incumbent": dict(row["incumbent"], correct=row["incumbent"]["verdict"] == row["label"]),
            "candidate": dict(row["candidate"], correct=row["candidate"]["verdict"] == row["label"]),
        })
    wins = sum(p["candidate"]["correct"] and not p["incumbent"]["correct"] for p in rows)
    losses = sum(p["incumbent"]["correct"] and not p["candidate"]["correct"] for p in rows)
    n = wins + losses
    pvalue = min(1.0, 2 * sum(math.comb(n, k) / (2 ** n) for k in range(min(wins, losses) + 1)))
    return {"tier": "paired", "factor": factor, "declared_pairs": len(cases), "scored": len(rows),
            "candidate_wins": wins, "candidate_losses": losses, "tied": len(rows) - n,
            "paired_exact_p": pvalue, "labeling_minutes": study["labeling_minutes"],
            "cases": rows, "promotion": "separate approval required",
            "limitations": "Small paired samples do not establish rare-defect or transfer guarantees."}


def main():
    ap = argparse.ArgumentParser(description="brahma eval runner")
    ap.add_argument("--tier", choices=("unit", "full", "paired"), default="unit")
    ap.add_argument("--pair", help="private paired fixture, fixed settings and captured outcomes")
    ap.add_argument("--ids", help="full tier: comma-separated case ids (default all)")
    ap.add_argument("--repo-src", help="full tier: repository to clone per case (default: the bundled sample repo)")
    ap.add_argument("--claude", default="claude -p",
                    help='full tier: Claude command and flags, passed without a shell')
    ap.add_argument("--work", help="full tier: folder for the clones (default: temp)")
    ap.add_argument("--keep", action="store_true", help="full tier: keep passing clones too")
    args = ap.parse_args()
    if args.tier == "unit":
        return run_unit()
    if args.tier == "paired":
        if not args.pair:
            ap.error("--tier paired requires --pair")
        try:
            print(json.dumps(compare_pair(args.pair), indent=2))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print("run_evals.py: %s" % exc, file=sys.stderr)
            return 2
        return 0
    try:
        return run_full(args)
    except (ValueError, OSError, KeyError) as exc:
        print('run_evals.py: %s' % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
