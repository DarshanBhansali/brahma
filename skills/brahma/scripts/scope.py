#!/usr/bin/env python3
"""Scope a branch for review: changed files by type, line counts, design docs,
and which review dimensions apply.

Usage:
    python -I scope.py --repo R --base B --branch BR [--ref C] [--path P]
                       --dims-file <dimensions.json> [--config <config.json>]
                       [--python <interpreter>]

--ref is the commit to read (default BR), e.g. a snapshot.py sha; the branch
name still sets the slug for design docs.

Runs (read-only) git diff --name-only and git diff --numstat over B...BR,
restricted to P when given. Buckets: py, ipynb, sql, sql_ddl (a .sql whose
content on BR has CREATE/ALTER/DROP TABLE/VIEW/SCHEMA/INDEX/SEQUENCE), sh,
unit (.service/.timer), md, ini_cron (.ini, .cron, crontab, cron in the path),
other.

Design docs: <repo>/.claude/specs/<slug>/requirements.md (SPEC.md in older folders) whose slug matches the branch
slug (branch with non-alphanumerics replaced by '-'; a match is equality or one
slug appearing inside the other as whole '-'-separated words); any *.md on BR
named registry.md, design.md or spec*.md; any docs/**/*.md on BR with a heading
containing "acceptance". With --path, branch docs are looked for under P only.

Dimensions: applies_when {"always": true} or {"any_glob": [...]} (fnmatch on
changed paths; a leading "**/" also matches top-level files) or
{"any_type": [...]} (a non-empty bucket). Files the branch deletes do not
select a dimension: globs and buckets are matched against the paths that
still exist at C. An entry with "requires":
"design_docs" is inapplicable when no design doc was found (nothing to trace
against).

Team rule files: .claude/skills/*/rules.md and canonical.md at C, plus the
"ref:path" entries the config's team_rules lists for this repo (keyed by the
origin's owner/name, else the top-level folder name), for rules not merged yet.
Each is {ref, path, read} (read is the git show command), or {..., missing:
true} when that ref:path does not exist.

Libraries: top-level modules the changed .py files at C import that are neither
the standard library nor a file or folder name in the repo. Each is {name, path,
source, site_packages, used_in}: path from the config's library_sources
(source "config"), else where --python finds it without importing it
(importlib.util.find_spec, run with -I; source "interpreter"), else null
(source "unresolved").

Acknowledged limitations: lines of the project's own docs at C that contain a
config.json acknowledged_markers phrase (case-insensitive), e.g. "known weak
spot". Docs read: the .md files under P when --path is given, else the changed
.md files and the .md files in a folder that holds a changed file. Each is
{path, line, text} (text cut at 300 characters); at most 60.

Decisions: the rows of --decisions (memory/decisions.md) whose "Applies to"
names review or all, word for word: [{date, decision}].

Prints JSON {range, files_by_type, counts: {files, added, removed, deleted},
design_docs, acknowledged, decisions, rule_files, libraries, suggested_preset:
{preset, reasons}, applicable: [{key, title, light_mode}], inapplicable:
[keys]}. suggested_preset is skip (docs only),
quick (small, no SQL, shell, units or cron), deep (DDL, units, cron, a risky
path name, or a large diff) or standard.
Prints no file contents except the acknowledged doc lines.
"""

import argparse
import json
import re
import subprocess
import sys
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config_io

DDL_RE = re.compile(
    r"^\s*(CREATE|ALTER|DROP)\s+(TABLE|VIEW|SCHEMA|INDEX|SEQUENCE)",
    re.IGNORECASE | re.MULTILINE,
)
ACCEPTANCE_RE = re.compile(r"^\s{0,3}#{1,6}\s.*acceptance", re.IGNORECASE | re.MULTILINE)
HERE = Path(__file__).resolve().parent
RULE_FILE_RE = re.compile(r"^\.claude/skills/[^/]+/(rules|canonical)\.md$")
IMPORT_RE = re.compile(
    r"^[ \t]*(?:from[ \t]+([A-Za-z_]\w*)[\w.]*[ \t]+import\b"
    r"|import[ \t]+([A-Za-z_][\w.]*(?:[ \t]*,[ \t]*[A-Za-z_][\w.]*)*))",
    re.MULTILINE,
)
# Run by --python with -I: where each top-level module would load from. find_spec on a
# top-level name locates it without running it.
RESOLVE_SRC = """
import importlib.util, json, os, sys, sysconfig
std = [os.path.normcase(sysconfig.get_paths()[k]) for k in ("stdlib", "platstdlib")]
out = {}
for name in json.loads(sys.argv[1]):
    try:
        spec = importlib.util.find_spec(name)
    except Exception:
        spec = None
    if spec is None:
        out[name] = None
        continue
    origin = spec.origin if spec.has_location else None
    locs = list(spec.submodule_search_locations or [])
    path = locs[0] if locs else origin
    norm = os.path.normcase(path or "")
    in_std = bool(path) and "site-packages" not in norm and any(norm.startswith(p) for p in std)
    out[name] = {"path": path, "stdlib": name in sys.builtin_module_names or in_std}
print(json.dumps(out))
"""
BUCKETS =("py", "ipynb", "sql", "sql_ddl", "sh", "unit", "md", "ini_cron", "other")
# Preset suggestion: the size and kind of the diff pick how much review it gets.
QUICK_MAX_LINES = 80
DEEP_MIN_LINES = 800
DEEP_TYPES = ("sql_ddl", "unit", "ini_cron")
QUICK_TYPES = ("py", "md", "other")
RISKY_PATH_RE = re.compile(
    r"auth|secret|credential|passw|token|grant|permission|deploy", re.IGNORECASE
)


class GitError(Exception):
    """A git command failed."""


def git(repo, *args):
    """Run a read-only git command in repo and return stdout as text."""
    cmd = ["git", "-c", "core.quotepath=off", "-C", str(repo)] + list(args)
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise GitError(
            "git %s failed: %s" % (" ".join(args[:2]), err[0] if err else proc.returncode)
        )
    return proc.stdout.decode("utf-8", "replace")


def git_blob(repo, branch, path):
    """Return the text of path on branch, or None when it does not exist there."""
    proc = subprocess.run(
        ["git", "-C", str(repo), "show", "%s:%s" % (branch, path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout.decode("utf-8", "replace")


def bucket_of(path):
    """Return the bucket name for a changed path (sql_ddl decided separately)."""
    pure = PurePosixPath(path)
    name = pure.name.lower()
    suffix = pure.suffix.lower()
    if suffix == ".py":
        return "py"
    if suffix == ".ipynb":
        return "ipynb"
    if suffix == ".sql":
        return "sql"
    if suffix == ".sh":
        return "sh"
    if suffix in (".service", ".timer"):
        return "unit"
    if suffix == ".md":
        return "md"
    if (
        suffix in (".ini", ".cron")
        or name == "crontab"
        or any("cron" in part.lower() for part in pure.parts)
    ):
        return "ini_cron"
    return "other"


def under(path, prefix):
    """True when path is prefix or lies below it (prefix may be empty)."""
    if not prefix:
        return True
    return path == prefix or path.startswith(prefix + "/")


def glob_match(path, pattern):
    """fnmatch, case-insensitive; a leading **/ also matches at the top level."""
    low_path = path.lower()
    low_pat = pattern.lower().replace("\\", "/")
    if fnmatchcase(low_path, low_pat):
        return True
    while low_pat.startswith("**/"):
        low_pat = low_pat[3:]
        if fnmatchcase(low_path, low_pat):
            return True
    return False


def slug_of(text):
    return re.sub(r"[^A-Za-z0-9]", "-", text)


def slugs_match(a, b):
    a, b = a.lower().strip("-"), b.lower().strip("-")
    if not a or not b:
        return False
    return ("-%s-" % a) in ("-%s-" % b) or ("-%s-" % b) in ("-%s-" % a)


# The requirements file, and its name in folders made before 0.12.0.
SPEC_NAMES = ("requirements.md", "SPEC.md")


def find_design_docs(repo, branch, prefix, ref=None, include_live_specs=True):
    """Return the design-doc paths (repo-relative, forward slashes)."""
    found = []
    branch_slug = slug_of(branch)
    branch = ref or branch
    specs = repo / ".claude" / "specs"
    if include_live_specs and specs.is_dir():
        for spec in sorted(p for n in SPEC_NAMES for p in specs.glob("*/" + n)):
            if slugs_match(spec.parent.name, branch_slug):
                found.append(spec.relative_to(repo).as_posix())
    listing = git(repo, "ls-tree", "-r", "--name-only", branch)
    for path in listing.splitlines():
        if not path.lower().endswith(".md") or not under(path, prefix):
            continue
        pure = PurePosixPath(path)
        name = pure.name.lower()
        parts = [p.lower() for p in pure.parts[:-1]]
        if (
            len(pure.parts) == 4
            and parts[:2] == [".claude", "specs"]
            and pure.name in SPEC_NAMES
            and slugs_match(pure.parts[2], branch_slug)
        ):
            found.append(path)
        elif name in ("registry.md", "design.md") or (
            name.startswith("spec") and name.endswith(".md")
        ):
            found.append(path)
        elif "docs" in parts:
            text = git_blob(repo, branch, path)
            if text is not None and ACCEPTANCE_RE.search(text):
                found.append(path)
    seen = set()
    return [p for p in found if not (p in seen or seen.add(p))]


ACK_MAX = 60
ACK_CHARS = 300


def find_acknowledged(repo, ref, listing, prefix, paths, markers):
    """Return doc lines at ref that state a known limitation: [{path, line, text}]."""
    words = [m.lower() for m in markers or [] if isinstance(m, str) and m.strip()]
    if not words:
        return []
    if prefix:
        docs = [p for p in listing if p.lower().endswith(".md") and under(p, prefix)]
    else:
        folders = {str(PurePosixPath(p).parent) for p in paths}
        docs = [
            p for p in listing
            if p.lower().endswith(".md") and (p in paths or str(PurePosixPath(p).parent) in folders)
        ]
    found = []
    for path in sorted(set(docs)):
        text = git_blob(repo, ref, path)
        if text is None:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            low = line.lower()
            if any(w in low for w in words):
                found.append({"path": path, "line": number, "text": line.strip()[:ACK_CHARS]})
                if len(found) >= ACK_MAX:
                    return found
    return found


def read_decisions(path):
    """Rows of decisions.md that apply to review, word for word: [{date, decision}]."""
    rows = []
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return rows
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or not re.match(r"\d{4}-\d{2}-\d{2}$", cells[0]):
            continue
        applies = cells[-1].lower()
        if "review" in applies or applies == "all":
            rows.append({"date": cells[0], "decision": "|".join(cells[1:-1]).strip()})
    return rows


def repo_key(repo):
    """owner/name from the origin URL, else the top-level folder name (config team_rules key)."""
    try:
        url = git(repo, "remote", "get-url", "origin").strip()
    except GitError:
        url = ""
    match = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$", url)
    return match.group(1) if match else Path(repo).resolve().name


def ref_exists(repo, spec):
    proc = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", spec],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return proc.returncode == 0


def find_rule_files(repo, ref, listing, config):
    """Load team rules from a trusted baseline or independently configured source."""
    found, seen = [], set()
    repo_posix = Path(repo).as_posix()

    def add(at, path, missing=False):
        if path in seen:
            return
        seen.add(path)
        item = {"ref": at, "path": path, "read": "git -C %s show %s:%s" % (repo_posix, at, path),
                "authority": "trusted_baseline" if at == ref else "configured_rule"}
        if missing:
            item["missing"] = True
        else:
            item["version"] = git(repo, "rev-parse", "%s:%s" % (at, path)).strip()
        found.append(item)

    for path in listing:
        if RULE_FILE_RE.match(path):
            add(ref, path)
    rules = config.get("team_rules") or {}
    if not isinstance(rules, dict):
        raise ValueError("config team_rules must be an object")
    for entry in rules.get(repo_key(repo)) or []:
        at, sep, path = str(entry).partition(":")
        if not (sep and at and path):
            raise ValueError("team_rules entry %r is not ref:path" % entry)
        missing = not ref_exists(repo, "%s:%s" % (at, path))
        pinned = at if missing else git(repo, "rev-parse", "--verify", "--end-of-options", at + "^{commit}").strip()
        add(pinned, path, missing=missing)
    return found


def imported_modules(repo, ref, py_paths):
    """{top-level module: [changed files importing it]}"""
    used = {}
    for path in py_paths:
        text = git_blob(repo, ref, path)
        if text is None:
            continue
        for match in IMPORT_RE.finditer(text):
            if match.group(1):
                names = [match.group(1)]
            else:
                names = [n.strip().split(".")[0] for n in match.group(2).split(",")]
            for name in names:
                files = used.setdefault(name, [])
                if path not in files:
                    files.append(path)
    return used


def resolve_modules(python, names):
    """{name: {path, stdlib} or None} from python; {} when it cannot run"""
    if not names:
        return {}
    try:
        proc = subprocess.run(
            [python, "-I", "-c", RESOLVE_SRC, json.dumps(names)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
        )
        if proc.returncode != 0:
            return {}
        return json.loads(proc.stdout.decode("utf-8", "replace"))
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}


def find_libraries(repo, ref, listing, py_paths, config, python):
    """Modules the changed Python imports from outside the repo and the standard library."""
    used = imported_modules(repo, ref, py_paths)
    local = set()
    for path in listing:
        pure = PurePosixPath(path)
        local.update(pure.parts[:-1])
        if pure.suffix == ".py":
            local.add(pure.stem)
    std = set(getattr(sys, "stdlib_module_names", ())) | set(sys.builtin_module_names)
    names = sorted(n for n in used if n not in local and n not in std and n != "__future__")
    sources = config.get("library_sources") or {}
    if not isinstance(sources, dict):
        raise ValueError("config library_sources must be an object")
    resolved = resolve_modules(python, [n for n in names if n not in sources])
    libraries = []
    for name in names:
        item = {"name": name, "used_in": used[name][:3]}
        spot = resolved.get(name) if isinstance(resolved, dict) else None
        if name in sources:
            item.update(path=sources[name], source="config", site_packages=False)
        elif spot and spot.get("stdlib"):
            continue
        elif spot and spot.get("path"):
            path = str(spot["path"])
            item.update(
                path=path,
                source="interpreter",
                site_packages="site-packages" in path.replace("\\", "/").lower(),
            )
        else:
            item.update(path=None, source="unresolved", site_packages=False)
        libraries.append(item)
    return libraries


def load_dims(path):
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict):
        data = data.get("dimensions", [])
    if not isinstance(data, list):
        raise ValueError("dims file must be a list or {\"dimensions\": [...]}")
    return data


def evaluate(dims, paths, files_by_type, has_design_docs):
    applicable, inapplicable = [], []
    for dim in dims:
        key = dim.get("key")
        when = dim.get("applies_when") or {"always": True}
        if when.get("always"):
            hit = True
        else:
            hit = False
            for pattern in when.get("any_glob") or []:
                if any(glob_match(p, pattern) for p in paths):
                    hit = True
                    break
            for kind in when.get("any_type") or []:
                if files_by_type.get(kind):
                    hit = True
        if not hit:
            inapplicable.append(key)
            continue
        if dim.get("requires") == "design_docs" and not has_design_docs:
            inapplicable.append(key)
            continue
        applicable.append(
            {"key": key, "title": dim.get("title", key), "light_mode": False,
             "coverage_groups": dim.get("coverage_groups", [])}
        )
    return applicable, inapplicable


def deletion_obligations(repo, target, deleted):
    """Locate unchanged consumers of a removed path or Python import."""
    obligations = []
    for name in deleted:
        path = Path(name)
        patterns = [re.escape(name), r"(^|[^[:alnum:]_.-])" + re.escape(path.name).replace(r"\-", "-")
                    + r"([^[:alnum:]_.-]|$)"]
        if path.suffix == ".py":
            module = re.escape(path.stem)
            patterns.append(r"^[[:space:]]*(from|import)[[:space:]]+([[:alnum:]_]+\.)*" + module
                            + r"([[:space:].,]|$)")
        argv = ["git", "-C", str(repo), "grep", "-l", "-I", "-E"]
        for pattern in patterns:
            argv.extend(["-e", pattern])
        proc = subprocess.run([*argv, target, "--"], capture_output=True, text=True, errors="replace")
        if proc.returncode not in (0, 1):
            raise ValueError("deleted consumer search unavailable")
        consumers = [line.partition(":")[2] for line in proc.stdout.splitlines()][:20]
        if consumers:
            obligations.append({
                "removed": name, "support": consumers, "status": "requires_verification",
                "coverage_groups": ["interfaces", "intent_behavior", "verification"],
            })
    return obligations


def suggest_preset(files_by_type, paths, added, removed):
    """Return {"preset", "reasons"}: skip, quick, standard or deep."""
    kinds = [k for k, v in files_by_type.items() if v]
    lines = added + removed
    if kinds == ["md"]:
        return {"preset": "skip", "reasons": ["docs-only diff"]}
    reasons = []
    for kind in DEEP_TYPES:
        if files_by_type.get(kind):
            reasons.append("touches %s files" % kind)
    risky = [p for p in paths if RISKY_PATH_RE.search(p)]
    if risky:
        reasons.append("risky path: %s" % ", ".join(risky[:3]))
    if lines >= DEEP_MIN_LINES:
        reasons.append("%d changed lines (>= %d)" % (lines, DEEP_MIN_LINES))
    if reasons:
        return {"preset": "deep", "reasons": reasons}
    if lines <= QUICK_MAX_LINES and all(k in QUICK_TYPES for k in kinds):
        return {
            "preset": "quick",
            "reasons": [
                "%d changed lines (<= %d), no SQL, shell, units or cron"
                % (lines, QUICK_MAX_LINES)
            ],
        }
    return {"preset": "standard", "reasons": ["%d changed lines" % lines]}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Scope a branch for review.")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--base")
    parser.add_argument("--branch", required=True)
    parser.add_argument("--ref", help="commit to read instead of the branch tip")
    parser.add_argument("--input-manifest", help="scope a private input manifest")
    parser.add_argument("--path", help="restrict to this subtree (repo-relative)")
    parser.add_argument("--dims-file", required=True, help="dimensions.json")
    parser.add_argument(
        "--config", default=str(HERE.parent / "assets" / "config.json"),
        help="config.json (team_rules, library_sources), with the local overlay (config_io.py)",
    )
    parser.add_argument(
        "--python", default=sys.executable,
        help="interpreter that locates the libraries (the one the tests run with)",
    )
    parser.add_argument(
        "--decisions", default=str(HERE.parent / "memory" / "decisions.md"),
        help="decisions.md (rows that apply to review are passed on word for word)",
    )
    args = parser.parse_args(argv)

    repo = Path(args.repo)
    prefix = (args.path or "").replace("\\", "/").strip("/")
    ref = args.ref or args.branch
    rng = "%s...%s" % (args.base, ref)
    spec = ["--", prefix] if prefix else []
    try:
        input_id = None
        if args.input_manifest:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from snapshot import read_manifest

            manifest = read_manifest(args.input_manifest)
            args.base, ref = manifest["base"], manifest["target"]
            input_id = manifest["input_id"]
            rng = "%s..%s" % (args.base, ref)
        if not args.base:
            raise ValueError("base required")
        dims = load_dims(args.dims_file)
        names = git(repo, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--name-only", rng, *spec).splitlines()
        numstat = git(repo, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--numstat", rng, *spec).splitlines()
        paths = [p for p in names if p and under(p, prefix)]
        kept = set(git(repo, "diff", "--no-ext-diff", "--no-renames", "--name-only", "--diff-filter=d", rng, *spec).splitlines())
        live = [p for p in paths if p in kept]
        obligations = deletion_obligations(repo, ref, [p for p in paths if p not in kept])
        files_by_type = {b: [] for b in BUCKETS}
        for path in paths:
            kind = bucket_of(path)
            if kind == "sql":
                text = git_blob(repo, ref, path)
                if text is not None and DDL_RE.search(text):
                    kind = "sql_ddl"
            files_by_type[kind].append(path)
        added = removed = 0
        for line in numstat:
            fields = line.split("\t", 2)
            if len(fields) == 3:
                added += int(fields[0]) if fields[0].isdigit() else 0
                removed += int(fields[1]) if fields[1].isdigit() else 0
        candidate_docs = []
        if input_id:
            candidate_docs = find_design_docs(repo, args.branch, prefix, ref, include_live_specs=False)
            design_docs = []
            if "requirements.md" in manifest["context_files"]:
                from snapshot import check_materialization

                check_materialization(args.input_manifest, manifest)
                design_docs = [str(Path(args.input_manifest).resolve().parent / "context" / "requirements.md")]
        else:
            design_docs = find_design_docs(repo, args.branch, prefix, ref)
        config = config_io.load(args.config)
        if not isinstance(config, dict):
            raise ValueError("config must be a JSON object")
        listing = git(repo, "ls-tree", "-r", "--name-only", ref).splitlines()
        policy_ref = git(repo, "merge-base", args.base, ref).strip()
        policy_listing = git(repo, "ls-tree", "-r", "--name-only", policy_ref).splitlines()
        rule_files = find_rule_files(repo, policy_ref, policy_listing, config)
        policy_changes = [
            {"path": path, "authority": "proposed_amendment"}
            for path in git(repo, "diff", "--name-only", "--no-renames", policy_ref, ref).splitlines()
            if RULE_FILE_RE.match(path) or path.startswith((".claude/steering/", ".claude/skills/"))
            or Path(path).name in ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md")
            or path in (".claude/settings.json", ".claude/settings.local.json")
        ]
        libraries = find_libraries(
            repo, ref, listing, files_by_type["py"], config, args.python
        )
        acknowledged = find_acknowledged(
            repo, ref, listing, prefix, paths, config.get("acknowledged_markers")
        )
        decisions = read_decisions(args.decisions)
    except (GitError, OSError, ValueError) as exc:
        print("scope.py: %s" % exc, file=sys.stderr)
        return 2

    live_set = set(live)
    live_by_type = {k: [p for p in v if p in live_set] for k, v in files_by_type.items()}
    applicable, inapplicable = evaluate(dims, live, live_by_type, bool(design_docs))
    if obligations and "runtime_compat" in inapplicable:
        risk = next(d for d in dims if d["key"] == "runtime_compat")
        applicable.append({"key": risk["key"], "title": risk["title"], "light_mode": False,
                           "coverage_groups": risk.get("coverage_groups", []), "why": "deleted consumer interface"})
        inapplicable.remove("runtime_compat")
    result = {
        "range": rng,
        "files_by_type": {k: v for k, v in files_by_type.items() if v},
        "counts": {
            "files": len(paths), "added": added, "removed": removed,
            "deleted": len(paths) - len(live),
        },
        "design_docs": design_docs,
        "candidate_design_docs": [{"ref": ref, "path": path} for path in candidate_docs],
        "acknowledged": acknowledged,
        "decisions": decisions,
        "rule_files": rule_files,
        "policy_changes": policy_changes,
        "coverage_obligations": obligations,
        "input_id": input_id,
        "libraries": libraries,
        "suggested_preset": suggest_preset(files_by_type, paths, added, removed),
        "applicable": applicable,
        "inapplicable": inapplicable,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
