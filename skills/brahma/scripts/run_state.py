#!/usr/bin/env python3
"""Atomic sidecar operations for private Brahma specs and reviews.

Pass one operation and an optional JSON payload. Mutating operations after init
require --revision from the last read. Budget amounts are integers in tokens,
microdollars and seconds. Null limits are explicitly uncapped.

observe-open registers a new observation task, readies it and dispatches it in a
single transaction (one task per dispatch). amend-usage corrects the usage of the most recently settled
attempt, only while no later attempt has started.

approve records a newly approved requirements.md and plan.md (a phase detailed, a revision) for a run
already under way: their bytes must match the given SHA-256, the recorded entry takes the new hashes
and an approvals history line, the run moves to the new authority and input, and only the listed
tasks (and their dependents) go stale; accepted and completed work is kept, so resume accepts the
new bytes, and a new requirements.md becomes the run's contract, which verification checks. complete marks a planned milestone done on the build step's own evidence (its reviewer's
verdict), only once its prerequisites are done and its reserved decisions answered; that is enough for the milestones that need it to start; final delivery still goes
through accept. A task registered with "verification_only" (a phase checkpoint, its milestones as
dependencies) goes straight to verifying once they are done, so bind, a verify attempt and accept apply;
a checkpoint proved only by observation is completed with the recorded observation as evidence.
checkout records the branch build was approved to work on, so resume follows it.
"""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sys
import tempfile
import time
from uuid import uuid4


RESOURCES = ("tokens", "microdollars", "seconds")
SCHEMA = 1


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def private_path(repo, path):
    repo = Path(repo).resolve()
    path = Path(path).resolve()
    if not any(root in path.parents for root in (repo / ".claude/specs", repo / ".claude/reviews")):
        raise ValueError("records must be under this repository's .claude/specs or .claude/reviews")
    return path


def safe_path(root, name):
    if not isinstance(name, str) or "\\" in name or "\0" in name:
        raise ValueError("invalid repository path")
    parts = PurePosixPath(name).parts
    if not parts or name != "/".join(parts) or any(
        part in (".", "..") or ":" in part or part.rstrip(" .") != part
        or part.casefold() == ".git" for part in parts
    ):
        raise ValueError("invalid repository path")
    path = Path(root).resolve()
    for part in parts:
        path = path / part
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("linked repository path")
    return path


def path_hash(repo, name):
    path = safe_path(repo, name)
    return digest(path.read_bytes()) if path.exists() else None


def amounts(data, nullable=False):
    if not isinstance(data, dict) or set(data) != set(RESOURCES):
        raise ValueError("supply tokens, microdollars and seconds explicitly")
    for amount in data.values():
        if nullable and amount is None:
            continue
        if type(amount) is not int or amount < 0:
            raise ValueError("resources must be nonnegative integers")
    return data


@contextmanager
def lock_file(path):
    """An advisory OS lock is released even if the process exits abruptly."""
    with path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX)
            yield


def atomic_json(path, value):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", delete=False,
        ) as handle:
            tmp = Path(handle.name)
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        for delay in (0.02, 0.1, None):
            try:
                os.replace(tmp, path)
                break
            except PermissionError as exc:
                if os.name != "nt" or exc.winerror not in (5, 32) or delay is None:
                    raise
                time.sleep(delay)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def unique_strings(items, label):
    if (not isinstance(items, list) or any(not isinstance(x, str) or not x.strip() for x in items)
            or len(set(items)) != len(items)):
        raise ValueError(label + " must be a list of unique nonempty strings")
    return items


def initialize(payload, repo):
    limits = amounts(payload["limits"], nullable=True)
    reserve = amounts(payload["reserve"])
    per_call = amounts(payload["per_call"], nullable=True)
    if any(limit is not None and reserve[key] > limit for key, limit in limits.items()):
        raise ValueError("completion reserve exceeds budget")
    concurrency = payload["concurrency"]
    if type(concurrency) is not int or concurrency < 1:
        raise ValueError("concurrency must be a positive integer")
    diagnosis_after = payload.get("diagnosis_after", 2)
    if type(diagnosis_after) is not int or diagnosis_after < 1:
        raise ValueError("diagnosis threshold must be a positive integer")
    retry_limits = payload["retry_limits"]
    if not isinstance(retry_limits, dict) or any(type(n) is not int or n < 0 for n in retry_limits.values()):
        raise ValueError("retry limits must be nonnegative integers")
    for key in ("contract", "authority", "input_id"):
        if not isinstance(payload[key], str) or not payload[key].strip():
            raise ValueError(key + " identity required")
    notes = payload.get("notes", {})
    if not isinstance(notes, dict) or any(not isinstance(k, str) or not isinstance(v, (str, bool, int)) or isinstance(v, float)
                                          for k, v in notes.items()):
        raise ValueError("notes are a flat object of text, true/false or whole-number values")
    entry = payload.get("entry")
    if entry is not None:
        allowed_modes = ("plan", "build", "review", "change", "fix", "research", "learn", "consolidate")
        if entry["mode"] not in allowed_modes or Path(entry["workspace"]).resolve() != Path(repo).resolve():
            raise ValueError("run entrypoint must match the current workspace")
        if not isinstance(entry["invocation"], str) or not entry["invocation"].strip():
            raise ValueError("run entrypoint requires its private invocation")
        if not isinstance(entry["branch"], str) or not entry["branch"].strip():
            raise ValueError("run entrypoint requires its branch or explicit detached identity")
        for key in ("requirements", "plan"):
            if key in entry:
                artifact = private_path(repo, entry[key]["path"])
                if digest(artifact.read_bytes()) != entry[key]["sha256"]:
                    raise ValueError("approved entrypoint contract bytes changed")
    return {
        "schema": SCHEMA, "run_id": "run-" + uuid4().hex, "revision": 0,
        "contract": payload["contract"], "authority": payload["authority"],
        "input_id": payload["input_id"], "started": time.time(),
        "limits": limits, "per_call": per_call, "reserve": reserve, "concurrency": concurrency,
        "retry_limits": retry_limits, "diagnosis_after": diagnosis_after, "tasks": {}, "attempts": {},
        "checkpoints": {}, "entry": entry, "notes": notes,
        "spent": dict.fromkeys(RESOURCES, 0), "accounting_unavailable": [],
        "interventions": 0, "cancelled": False, "budget_exhausted": False,
    }


def register(state, payload, repo):
    task_id = payload["task_id"]
    tasks = state["tasks"]
    if not isinstance(task_id, str) or not task_id or task_id in tasks:
        raise ValueError("new task ID required")
    dependencies = unique_strings(payload.get("dependencies", []), "dependencies")
    requirements = unique_strings(payload["requirements"], "requirements")
    checks = unique_strings(payload["checks"], "checks")
    paths = unique_strings(payload.get("paths", []), "paths")
    decisions = unique_strings(payload.get("reserved_decisions", []), "reserved decisions")
    if not requirements or not checks or any(dep not in tasks for dep in dependencies):
        raise ValueError("requirements, checks and existing dependencies required")
    for path in paths:
        safe_path(repo, path)
    verification_only = payload.get("verification_only", False)
    if not isinstance(verification_only, bool) or (verification_only and paths):
        raise ValueError("a verification-only task (a phase checkpoint) writes no paths")
    tasks[task_id] = {
        "dependencies": dependencies, "requirements": requirements, "checks": checks,
        "paths": paths, "reserved_decisions": decisions, "decisions": {},
        "status": "planned", "attempts": [], "last_result": None, "verification_only": verification_only,
    }


def ready(state, payload):
    task = state["tasks"][payload["task_id"]]
    if task["status"] not in ("planned", "ready", "blocked", "failed", "stale"):
        raise ValueError("task cannot be readied")
    if any(state["tasks"][dep]["status"] not in ("accepted", "done") for dep in task["dependencies"]):
        task["status"] = "blocked"
        task["reason"] = "dependency not done"
        return
    missing = set(task["reserved_decisions"]) - set(task["decisions"])
    # A phase checkpoint has nothing to implement: once its milestones are done it waits for verification.
    task["status"] = "blocked" if missing else ("verifying" if task.get("verification_only") else "ready")
    task["reason"] = "reserved decisions: " + ", ".join(sorted(missing)) if missing else None


def outstanding(state):
    return [a for a in state["attempts"].values() if a["usage"] is None]


def verification_contract(repo, state, payload):
    from snapshot import read_manifest, require_excluded

    source = payload["verification"]
    paths = {name: private_path(repo, source[name]) for name in ("manifest", "runner", "verdict")}
    require_excluded(Path(repo).resolve(), list(paths.values()))
    if len(set(paths.values())) != len(paths) or any(paths[name].exists() for name in ("runner", "verdict")):
        raise ValueError("reserve new, separate runner and judgment files")
    capture = read_manifest(paths["manifest"])
    context = capture["context_files"]
    if (capture["schema"] != 2 or capture["input_id"] != state["input_id"]
            or context.get("requirements.md") != state["contract"]
            or context.get("authority.json") != state["authority"] or not context.get("checks.json")):
        raise ValueError("verification requires the current approved manifest, contract, authority and check definitions")
    return {name: str(path) for name, path in paths.items()}


def dispatch(state, payload, repo):
    task_id = payload["task_id"]
    task = state["tasks"][task_id]
    if state["cancelled"] or state["budget_exhausted"]:
        raise ValueError("run cannot dispatch")
    if state["authority"] != payload["authority"] or state["input_id"] != payload["input_id"]:
        raise ValueError("stale authority or input")
    kind = payload["kind"]
    resume_action = payload.get("resume_action")
    if state.get("entry") is not None and (not isinstance(resume_action, str) or not resume_action.strip()):
        raise ValueError("record the next observation or recovery action before dispatch")
    # Verification still owns the task while an independent reviewer works.
    required_status = "verifying" if kind == "verify" else "ready"
    if task["status"] != required_status:
        raise ValueError("task is not " + required_status)
    if kind == "implement" and task.get("diagnosis_required"):
        raise ValueError("repeated failure needs diagnosis and a recorded next action")
    limit = state["retry_limits"].get(kind)
    if limit is None:
        raise ValueError("attempt kind lacks a limit")
    if sum(state["attempts"][a]["kind"] == kind for a in task["attempts"]) >= limit:
        raise ValueError("attempt limit reached")
    active = outstanding(state)
    if len(active) >= state["concurrency"]:
        raise ValueError("concurrency limit reached")
    paths = task["paths"] if kind == "implement" else []
    # Windows file ownership is case-insensitive; overlapping owners are unsafe
    # on other hosts too when applying a shared Windows work packet.
    owned = {p.casefold() for a in active for p in a["owned"]}
    if owned.intersection(p.casefold() for p in paths):
        raise ValueError("write ownership overlaps")
    estimate = amounts(payload["allowance"])
    envelope = amounts(payload["enforceable"], nullable=True)
    for key in RESOURCES:
        limit = state["limits"][key]
        bound = state["per_call"][key]
        if bound is not None and estimate[key] > bound:
            raise ValueError("per-call limit exceeded for " + key)
        if (limit is not None or bound is not None) and (
            envelope[key] is None or envelope[key] > estimate[key]
        ):
            raise ValueError("host cannot enforce allowance for " + key)
        if limit is None:
            continue
        used = state["spent"][key] + sum(a["allowance"][key] for a in active)
        if key == "seconds":
            used = max(used, time.time() - state["started"])
        reserve = 0 if kind in ("verify", "handoff") else state["reserve"][key]
        if key in state["accounting_unavailable"] or used + reserve + estimate[key] > limit:
            raise ValueError("shared budget unavailable or insufficient for " + key)
    before = {name: path_hash(repo, name) for name in paths}
    expected = payload.get("expected_effect", {})
    if not isinstance(expected, dict) or any(
        name not in before or (value is not None and (
            not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value)
        ))
        for name, value in expected.items()
    ):
        raise ValueError("expected effects must be within owned files")
    attempt_id = "attempt-" + uuid4().hex
    verification = verification_contract(repo, state, payload) if kind == "verify" and "verification" in payload else None
    state["attempts"][attempt_id] = {
        "task_id": task_id, "kind": kind, "status": "running",
        "contract": state["contract"], "authority": state["authority"], "verification": verification,
        "manifest_sha256": digest(Path(verification["manifest"]).read_bytes()) if verification else None,
        "input_id": state["input_id"], "allowance": estimate, "usage": None,
        "owned": paths, "before": before, "expected_effect": expected,
        "resume_action": resume_action,
        "started": datetime.now(timezone.utc).isoformat(),
    }
    task["attempts"].append(attempt_id)
    task["status"] = "running"
    return attempt_id


def settle(state, payload, repo):
    attempt = state["attempts"][payload["attempt_id"]]
    if attempt["usage"] is not None:
        raise ValueError("attempt already accounted")
    usage = amounts(payload["usage"], nullable=True)
    outcome = payload["outcome"]
    if outcome not in ("produced", "failed", "unavailable", "cancelled"):
        raise ValueError("invalid attempt outcome")
    attempt["usage"] = usage
    for key, amount in usage.items():
        if amount is None:
            if key not in state["accounting_unavailable"]:
                state["accounting_unavailable"].append(key)
            if state["limits"][key] is not None or state["per_call"][key] is not None:
                state["budget_exhausted"] = True
        else:
            state["spent"][key] += amount
            limit = state["limits"][key]
            bound = state["per_call"][key]
            if (((bound is not None or limit is not None) and amount > attempt["allowance"][key]) or
                    (bound is not None and amount > bound) or
                    (limit is not None and state["spent"][key] > limit)):
                state["budget_exhausted"] = True
    task = state["tasks"][attempt["task_id"]]
    late = (attempt["status"] != "running" or attempt["input_id"] != state["input_id"]
            or attempt.get("contract") != state["contract"] or attempt.get("authority") != state["authority"])
    if late:
        attempt["late_outcome"] = outcome
        return
    if outcome == "produced" and attempt.get("verification"):
        try:
            attempt["artifacts"] = {
                key: digest(private_path(repo, path).read_bytes())
                for key, path in attempt["verification"].items()
            }
            if attempt["artifacts"]["manifest"] != attempt["manifest_sha256"]:
                raise ValueError("verification manifest changed")
        except (OSError, ValueError):
            outcome = "unavailable"
            attempt["reason"] = "reserved verification artifacts unavailable"
    attempt["status"] = outcome
    task["last_result"] = payload["attempt_id"]
    task["status"] = {"produced": "verifying", "failed": "failed",
                      "unavailable": "blocked", "cancelled": "blocked"}[outcome]
    if attempt["kind"] == "observe" and outcome == "produced":
        task["status"] = "observed"
    if outcome == "failed" and attempt["kind"] == "implement":
        failure = payload.get("failure_id", "unspecified")
        if not isinstance(failure, str) or not failure.strip():
            raise ValueError("failure identity must be nonempty text")
        attempt["failure_id"] = failure
        repeated = sum(state["attempts"][a].get("failure_id") == failure for a in task["attempts"])
        task["diagnosis_required"] = repeated >= state["diagnosis_after"]
    if attempt["kind"] == "diagnose":
        task["status"] = "blocked"
        task["reason"] = "diagnosis requires a user-authorized next action"


def observe_open(state, payload, repo):
    task_id = payload["task_id"]
    if task_id in state["tasks"]:
        raise ValueError("observation tasks are one per dispatch; use a new task_id")
    register(state, {"task_id": task_id, "requirements": payload["requirements"], "checks": payload["checks"],
                     "dependencies": payload.get("dependencies", [])}, repo)
    ready(state, {"task_id": task_id})
    task = state["tasks"][task_id]
    if task["status"] != "ready":
        raise ValueError("observation task is " + task["status"] + ": " + str(task.get("reason")))
    return dispatch(state, dict(payload, kind="observe"), repo)


def amend_usage(state, payload):
    attempt = state["attempts"][payload["attempt_id"]]
    if attempt["usage"] is None:
        raise ValueError("settle the attempt before amending its usage")
    if outstanding(state) or any(other["started"] > attempt["started"] for other in state["attempts"].values()):
        raise ValueError("usage can be amended only before the next dispatch")
    usage = amounts(payload["usage"], nullable=True)
    for key in RESOURCES:
        old, new = attempt["usage"][key], usage[key]
        state["spent"][key] += (new or 0) - (old or 0)
        limit, bound = state["limits"][key], state["per_call"][key]
        if new is None and (limit is not None or bound is not None):
            state["budget_exhausted"] = True
        elif new is not None and ((bound is not None and new > bound)
                                  or (limit is not None and state["spent"][key] > limit)):
            state["budget_exhausted"] = True
    attempt.setdefault("amendments", []).append(
        {"from": attempt["usage"], "at": datetime.now(timezone.utc).isoformat()})
    attempt["usage"] = usage


def recover(state, payload, repo):
    attempt = state["attempts"][payload["attempt_id"]]
    if attempt["status"] != "running" or attempt["kind"] != "implement":
        raise ValueError("recovery requires an interrupted implementation attempt")
    task = state["tasks"][attempt["task_id"]]
    observed = {name: path_hash(repo, name) for name in attempt["owned"]}
    expected = dict(attempt["before"], **attempt["expected_effect"])
    if observed == attempt["before"]:
        attempt["status"], task["status"] = "interrupted", "ready"
    elif attempt["expected_effect"] and observed == expected:
        attempt["status"], task["status"] = "recovered_effect", "verifying"
    else:
        attempt["status"], task["status"] = "interrupted", "blocked"
        task["reason"] = "ambiguous existing effects or human edits"
    attempt["observed"] = observed


def acceptance_artifacts(repo, attempt):
    paths = attempt.get("verification")
    if not paths or set(attempt.get("artifacts", {})) != set(paths):
        raise ValueError("settled verification artifacts required")
    data = {key: private_path(repo, value).read_bytes() for key, value in paths.items()}
    if any(digest(contents) != attempt["artifacts"][key] for key, contents in data.items()):
        raise ValueError("verification artifact changed after settlement")
    return json.loads(data["runner"]), json.loads(data["verdict"])


def scope_items(repo, attempt):
    _, verdict = acceptance_artifacts(repo, attempt)
    items = verdict.get("unrequested")
    if (not isinstance(items, list) or any(not isinstance(item, dict) or any(
            not isinstance(item.get(key), str) or not item[key].strip()
            for key in ("where", "change", "evidence")) for item in items)):
        raise ValueError("invalid scope evidence")
    return items


def accept(state, payload, repo):
    task = state["tasks"][payload["task_id"]]
    elapsed_limit = state["limits"]["seconds"]
    if (state["cancelled"] or state["budget_exhausted"] or task["status"] != "verifying"
            or (elapsed_limit is not None and time.time() - state["started"] > elapsed_limit)
            or payload["input_id"] != state["input_id"] or payload["authority"] != state["authority"]):
        raise ValueError("run or task cannot accept this evidence")
    last = state["attempts"].get(task["last_result"], {})
    if (last.get("kind") != "verify" or last.get("status") != "produced"
            or last.get("task_id") != payload["task_id"]
            or any(last.get(key) != state[key] for key in ("input_id", "contract", "authority"))):
        raise ValueError("completed independent verification required")
    if payload["attempt_id"] != task["last_result"]:
        raise ValueError("evidence is for a different attempt")
    from snapshot import check_live, check_materialization, read_manifest
    from verify import checks_from

    runner, verdict = acceptance_artifacts(repo, last)
    path = private_path(repo, last["verification"]["manifest"])
    manifest = read_manifest(path)
    if manifest["input_id"] != state["input_id"]:
        raise ValueError("verification manifest is for a different input")
    check_materialization(path, manifest)
    check_live(Path(repo).resolve(), manifest)
    expected_checksum = manifest["context_files"]["checks.json"]
    expected_ids = [check["id"] for check in checks_from(path, manifest, expected_checksum)]
    gates = runner["gates"]
    if (runner.get("attempt_id") != payload["attempt_id"] or runner.get("input_id") != state["input_id"]
            or runner.get("checks_sha256") != expected_checksum or runner.get("status") != "passed"
            or runner.get("required_machine_ids") != expected_ids
            or unique_strings([gate["id"] for gate in gates], "gate IDs") != expected_ids
            or any(gate["status"] != "passed" or gate["input_id"] != state["input_id"]
                   or not isinstance(gate["evidence"], str) or not gate["evidence"].strip() for gate in gates)):
        raise ValueError("required runner gates did not pass against this attempt and input")
    meta = verdict["meta"]
    criteria = verdict["criteria"]
    if (meta.get("attempt_id") != payload["attempt_id"] or meta.get("input_id") != state["input_id"]
            or meta.get("protocol") != "pinned" or verdict.get("pass") is not True
            or verdict.get("protocol_errors") != [] or verdict.get("gates", {}).get("design") != "passed"
            or set(unique_strings([criterion["id"] for criterion in criteria], "criterion IDs")) != set(task["checks"])
            or any(criterion.get("pass") is not True for criterion in criteria)):
        raise ValueError("independent judgment did not pass against this attempt, input and contract")
    if any(identity(item) not in last.get("scope_decisions", {}) for item in scope_items(repo, last)):
        raise ValueError("unrequested changes require explicit scope decisions")
    task["status"], task["evidence"] = "accepted", last["artifacts"]


def approve(state, payload, repo):
    entry = state.get("entry")
    if not entry:
        raise ValueError("approve requires a recorded entrypoint")
    for key in ("authority", "input_id"):
        if not isinstance(payload.get(key), str) or not payload[key].strip():
            raise ValueError(key + " identity required")
    artifacts = payload.get("artifacts") or {}
    if not artifacts or set(artifacts) - {"requirements", "plan"}:
        raise ValueError("approve names requirements and/or plan")
    for key, item in artifacts.items():
        if digest(private_path(repo, item["path"]).read_bytes()) != item["sha256"]:
            raise ValueError(key + " bytes do not match the approved SHA-256")
    stale = unique_strings(payload.get("stale", []), "stale tasks")
    if not set(stale).issubset(state["tasks"]):
        raise ValueError("stale tasks must be registered tasks")
    for key, item in artifacts.items():
        entry[key] = {"path": item["path"], "sha256": item["sha256"]}
    entry.setdefault("approvals", []).append({
        "at": datetime.now(timezone.utc).isoformat(), "authority": payload["authority"],
        "input_id": payload["input_id"], **{key: item["sha256"] for key, item in artifacts.items()}})
    if stale:
        invalidate(state, {"tasks": stale, "input_id": payload["input_id"], "authority": payload["authority"]})
    state["input_id"], state["authority"] = payload["input_id"], payload["authority"]
    if "requirements" in artifacts:
        # The contract is the approved requirements' bytes; verification compares the captured
        # requirements.md against it, so a revised spec must move it too.
        state["contract"] = artifacts["requirements"]["sha256"]


def checkout(state, payload, repo):
    """Record the branch build was approved to work on, so resume follows the build, not planning."""
    entry = state.get("entry")
    branch = payload.get("branch")
    if not entry or payload.get("authority") != state["authority"]:
        raise ValueError("checkout requires a recorded entrypoint and current authority")
    if not isinstance(branch, str) or not branch.strip():
        raise ValueError("checkout requires the branch name")
    from snapshot import git

    if git(repo, "rev-parse", "--abbrev-ref", "HEAD") != branch:
        raise ValueError("the repository is not on " + branch)
    if any(a["status"] == "running" for a in state["attempts"].values()):
        raise ValueError("settle running attempts before changing branch")
    entry.setdefault("checkouts", []).append({"from": entry["branch"], "to": branch,
                                              "at": datetime.now(timezone.utc).isoformat()})
    entry["branch"] = branch


def complete(state, payload):
    task = state["tasks"][payload["task_id"]]
    if payload.get("authority") != state["authority"]:
        raise ValueError("complete requires current authority")
    if task["status"] in ("accepted", "done", "stale", "cancelled"):
        raise ValueError("task cannot be completed from " + task["status"])
    if any(state["attempts"][a]["status"] == "running" for a in task["attempts"]):
        raise ValueError("settle the task's running attempts first")
    waiting = [dep for dep in task["dependencies"] if state["tasks"][dep]["status"] not in ("accepted", "done")]
    if waiting:
        raise ValueError("prerequisites not done: " + ", ".join(waiting))
    missing = set(task["reserved_decisions"]) - set(task["decisions"])
    if missing:
        raise ValueError("reserved decisions unanswered: " + ", ".join(sorted(missing)))
    evidence = payload.get("evidence")
    if not isinstance(evidence, str) or not evidence.strip():
        raise ValueError("complete requires the step's evidence")
    task["status"] = "done"
    task["completion"] = {"evidence": evidence, "at": datetime.now(timezone.utc).isoformat()}


def invalidate(state, payload):
    changed = set(unique_strings(payload["tasks"], "changed tasks"))
    if not changed or not changed.issubset(state["tasks"]):
        raise ValueError("identify affected tasks to invalidate")
    dependents = {}
    for task_id, task in state["tasks"].items():
        for dep in task["dependencies"]:
            dependents.setdefault(dep, []).append(task_id)
    pending = list(changed)
    while pending:
        task_id = pending.pop()
        task = state["tasks"][task_id]
        task["status"] = "stale"
        for attempt_id in task["attempts"]:
            attempt = state["attempts"][attempt_id]
            if attempt["status"] == "running":
                attempt["status"] = "stale"
        for dependent in dependents.get(task_id, []):
            if dependent not in changed:
                changed.add(dependent)
                pending.append(dependent)
    state["input_id"] = payload["input_id"]
    state["authority"] = payload["authority"]


def mutate(state, operation, payload, repo):
    if operation == "task":
        register(state, payload, repo)
    elif operation == "decision":
        task = state["tasks"][payload["task_id"]]
        key, answer = payload["decision_id"], payload["answer"]
        if (key not in task["reserved_decisions"] or key in task["decisions"]
                or not isinstance(answer, str) or not answer.strip()
                or state["authority"] != payload["authority"]):
            raise ValueError("reserved decision requires current authority and a new explicit answer")
        task["decisions"][key] = answer
        state["interventions"] += 1
    elif operation == "ready":
        ready(state, payload)
    elif operation == "bind":
        task = state["tasks"][payload["task_id"]]
        if (state["cancelled"] or task["status"] != "verifying" or outstanding(state)
                or payload["authority"] != state["authority"] or not isinstance(payload["input_id"], str)
                or not payload["input_id"]):
            raise ValueError("bind requires settled work and current authority")
        state["input_id"] = payload["input_id"]
        previous = state["attempts"].get(task["last_result"], {})
        if previous.get("kind") == "verify" and previous.get("input_id") != state["input_id"]:
            task["last_result"] = None
    elif operation == "scope":
        task = state["tasks"][payload["task_id"]]
        attempt = state["attempts"][payload["attempt_id"]]
        if (task["status"] != "verifying" or task["last_result"] != payload["attempt_id"]
                or payload["authority"] != state["authority"] or attempt["status"] != "produced"
                or any(attempt.get(key) != state[key] for key in ("input_id", "contract", "authority"))
                or payload["decision"] != "keep"):
            raise ValueError("scope decision requires current explicit authority to keep the specific change")
        items = scope_items(repo, attempt)
        index = payload["item"]
        if type(index) is not int or not 0 <= index < len(items):
            raise ValueError("scope decision must identify a returned item")
        decisions = attempt.setdefault("scope_decisions", {})
        key = identity(items[index])
        if key in decisions:
            raise ValueError("scope decision already recorded")
        decisions[key] = {"decision": "keep", "authority": payload["authority"]}
        state["interventions"] += 1
    elif operation == "diagnosis":
        task = state["tasks"][payload["task_id"]]
        if (payload["authority"] != state["authority"] or not payload["evidence"] or not payload["decision"]
                or state["attempts"].get(task["last_result"], {}).get("kind") != "diagnose"
                or state["attempts"][task["last_result"]]["status"] != "produced"):
            raise ValueError("record completed diagnosis and the user's next action")
        task["diagnosis"] = {"evidence": payload["evidence"], "decision": payload["decision"]}
        task["diagnosis_required"] = False
        state["interventions"] += 1
    elif operation == "checkpoint":
        attempt_id = payload["attempt_id"]
        attempt = state["attempts"][attempt_id]
        if attempt["status"] != "produced" or attempt["input_id"] != state["input_id"]:
            raise ValueError("checkpoint requires a produced attempt at the current input")
        path = private_path(repo, payload["path"])
        data = path.read_bytes()
        if attempt_id in state["checkpoints"]:
            raise ValueError("attempt already has a checkpoint")
        state["checkpoints"][attempt_id] = {"path": str(path), "sha256": digest(data)}
    elif operation == "dispatch":
        return dispatch(state, payload, repo)
    elif operation == "observe-open":
        return observe_open(state, payload, repo)
    elif operation == "amend-usage":
        amend_usage(state, payload)
    elif operation == "settle":
        settle(state, payload, repo)
    elif operation == "recover":
        recover(state, payload, repo)
    elif operation == "accept":
        accept(state, payload, repo)
    elif operation == "invalidate":
        invalidate(state, payload)
    elif operation == "approve":
        approve(state, payload, repo)
    elif operation == "complete":
        complete(state, payload)
    elif operation == "checkout":
        checkout(state, payload, repo)
    elif operation == "cancel":
        state["cancelled"] = True
        for attempt in outstanding(state):
            if attempt["status"] == "running":
                attempt["status"] = "cancelled"
        for task in state["tasks"].values():
            if task["status"] not in ("accepted", "failed", "stale"):
                task["status"] = "cancelled"


def transact(repo, path, operation, revision, payload):
    path = private_path(repo, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with lock_file(path.with_name(path.name + ".lock")):
        if operation == "init":
            if path.exists():
                raise ValueError("run already exists")
            state = initialize(payload, repo)
        else:
            state = json.loads(path.read_text(encoding="utf-8"))
            if state.get("schema") != SCHEMA:
                raise ValueError("unsupported run schema")
            if operation == "status":
                return state
            if operation == "resume":
                entry = state.get("entry")
                if not entry or Path(entry["workspace"]).resolve() != Path(repo).resolve():
                    raise ValueError("resume requires recorded entrypoint and workspace")
                from snapshot import git

                if git(repo, "rev-parse", "--abbrev-ref", "HEAD") != entry["branch"]:
                    raise ValueError("checkout changed since dispatch; resolve before resuming")
                for key in ("requirements", "plan"):
                    if key in entry and digest(private_path(repo, entry[key]["path"]).read_bytes()) != entry[key]["sha256"]:
                        raise ValueError("approved entrypoint contract bytes changed")
                return {"entry": entry, "run_id": state["run_id"], "revision": state["revision"],
                        "input_id": state["input_id"], "authority": state["authority"],
                        "outstanding": {key: attempt for key, attempt in state["attempts"].items() if attempt["usage"] is None}}
            if operation == "check-checkpoint":
                attempt = state["attempts"][payload["attempt_id"]]
                if attempt["input_id"] != state["input_id"] or state["cancelled"]:
                    raise ValueError("checkpoint is stale or cancelled")
                mark = state["checkpoints"][payload["attempt_id"]]
                saved = Path(mark["path"])
                if digest(private_path(repo, saved).read_bytes()) != mark["sha256"]:
                    raise ValueError("saved checkpoint changed")
                return mark
            if revision != state["revision"]:
                raise ValueError("stale run revision, reread before retry")
            result = mutate(state, operation, payload, repo)
            state["revision"] += 1
            atomic_json(path, state)
            return {"revision": state["revision"], "run_id": state["run_id"], "result": result}
        atomic_json(path, state)
        return state


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("init", "status", "resume", "task", "decision", "ready", "bind",
                                              "dispatch", "settle", "recover", "diagnosis", "accept",
                                              "invalidate", "cancel", "checkpoint", "check-checkpoint", "scope",
                                              "observe-open", "amend-usage", "approve", "complete", "checkout"))
    parser.add_argument("--repo", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--revision", type=int)
    parser.add_argument("--payload")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(Path(args.payload).read_text(encoding="utf-8")) if args.payload else {}
        result = transact(args.repo, args.state, args.operation, args.revision, payload)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print("run_state.py: %s" % exc, file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
