#!/usr/bin/env python3
"""Run approved mechanical checks on a pinned private target."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_state import atomic_json, digest, private_path, safe_path, unique_strings
from snapshot import check_live, check_materialization, read_manifest, require_excluded


def checks_from(manifest_path, record, approval):
    context = Path(manifest_path).resolve().parent / "context"
    data = (context / "checks.json").read_bytes()
    if digest(data) != approval or record.get("context_files", {}).get("checks.json") != approval:
        raise ValueError("mechanical checks differ from the approved bytes")
    checks = json.loads(data)
    if not isinstance(checks, list) or not checks or any(not isinstance(c, dict) for c in checks):
        raise ValueError("mechanical checks must be a nonempty array of objects")
    unique_strings([c["id"] for c in checks], "mechanical check IDs")
    for check in checks:
        argv = check["argv"]
        if (not isinstance(argv, list) or not argv or
                any(not isinstance(arg, str) or "\0" in arg for arg in argv) or not argv[0]):
            raise ValueError("each approved check requires an executable and argument vector")
        if (type(check["exit"]) is not int or type(check["timeout_seconds"]) is not int
                or check["timeout_seconds"] < 1):
            raise ValueError("each approved check requires an exit expectation and positive time allowance")
        if "stdout" in check and not isinstance(check["stdout"], str):
            raise ValueError("exact stdout expectation must be a string")
    return checks


def run_check(check, tree, input_id):
    result = {"id": check["id"], "input_id": input_id,
              "observed_at": datetime.now(timezone.utc).isoformat(),
              "environment": os.name, "evidence": "pinned input runner"}
    cwd = safe_path(tree, check["cwd"]) if check.get("cwd") else tree
    inherited = {"PATH", "SYSTEMROOT", "WINDIR", "PATHEXT", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL"}
    environment = {key: value for key, value in os.environ.items() if key.upper() in inherited}
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        process = subprocess.run(check["argv"], cwd=cwd, capture_output=True,
                                 timeout=check["timeout_seconds"], env=environment)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return dict(result, status="unavailable", evidence=type(exc).__name__)
    # Preserve output identity without writing possibly private stdout or stderr.
    stdout = process.stdout.replace(b"\r\n", b"\n")
    matches = "stdout" not in check or stdout == check["stdout"].encode("utf-8")
    result.update(status="passed" if matches and process.returncode == check["exit"] else "failed",
                  exit=process.returncode, stdout_sha256=digest(stdout),
                  evidence="observed exit %d and %s" % (process.returncode,
                      "expected output" if matches else "different output"))
    return result


def verify(manifest_path, approval):
    run = read_manifest(manifest_path)
    tree = check_materialization(manifest_path, run)
    checks = checks_from(manifest_path, run, approval)
    gates = []
    for check in checks:
        gates.append(run_check(check, tree, run["input_id"]))
        try:
            check_materialization(manifest_path, run)
        except (OSError, ValueError):
            return {"input_id": run["input_id"], "status": "unavailable",
                    "gates": [], "reason": "captured inputs changed while the check was running"}
    status = "passed" if all(g["status"] == "passed" for g in gates) else (
        "failed" if any(g["status"] == "failed" for g in gates) else "unavailable")
    return {"input_id": run["input_id"], "status": status, "gates": gates,
            "checks_sha256": approval,
            "required_machine_ids": [check["id"] for check in checks]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--approved-checks-sha256")
    ap.add_argument("--out")
    ap.add_argument("--validate-only", help="compare private bytes against this expected input ID")
    ap.add_argument("--validate-current", action="store_true", help="also compare the live worktree and index")
    ap.add_argument("--execution-profile", choices=["trusted-local"],
                    help="explicit approval to execute this trusted local input with normal process access")
    ap.add_argument("--attempt-id", help="reserved independent verification attempt")
    args = ap.parse_args(argv)
    try:
        manifest = private_path(args.repo, args.manifest)
        if args.validate_only:
            record = read_manifest(manifest)
            if record["input_id"] != args.validate_only:
                raise ValueError("pinned input identity changed")
            check_materialization(manifest, record)
            if args.validate_current:
                check_live(Path(args.repo).resolve(), record)
            print(json.dumps({"status": "passed", "input_id": record["input_id"]}))
            return 0
        if not args.out or not args.approved_checks_sha256:
            ap.error("running checks requires --out and --approved-checks-sha256")
        if args.validate_current:
            ap.error("--validate-current requires --validate-only")
        if args.execution_profile != "trusted-local":
            raise ValueError("trusted local execution approval required; no subprocess isolation provided")
        out = private_path(args.repo, args.out)
        require_excluded(Path(args.repo).resolve(), [out])
        if out.exists():
            raise ValueError("retain previous evidence; use a new output path")
        report = verify(manifest, args.approved_checks_sha256)
        if args.attempt_id:
            report["attempt_id"] = args.attempt_id
        report["execution_profile"] = args.execution_profile
        atomic_json(out, report)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(json.dumps({"status": "unavailable", "reason": str(exc)}))
        return 2
    print(json.dumps(report))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
