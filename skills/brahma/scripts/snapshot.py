#!/usr/bin/env python3
"""Pin review inputs and optionally materialize them inside a private run folder.

Tracked working changes use exact captured bytes, with deletions represented in
the tree. Untracked files require explicit --include paths. The snapshot screens
new bytes before persistence and never changes the live index, refs or files.
An unchanged file that screening blocks is left out and listed in screened_out;
a changed or included one stops the capture.
"""

import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_state import atomic_json, digest, identity, lock_file, private_path, safe_path
from scan import DEFAULT_PATTERNS


SCREENED_SUFFIXES = {
    ".csv", ".tsv", ".parquet", ".xls", ".xlsx", ".sqlite", ".sqlite3",
    ".db", ".pem", ".key", ".pfx", ".p12", ".kdbx", ".zip",
}
SCREENED_DIRS = {".claude", ".aws", ".ssh", ".git", ".gnupg", ".config"}
SCREENED_NAMES = re.compile(r"(^\.env($|\.)|credential|secret|^id_(rsa|ed25519|ecdsa)(\.|$))", re.I)


def git_bytes(repo, *args, env=None, data=None):
    proc = subprocess.run(
        ["git", "-C", str(repo), *args], input=data, capture_output=True, env=env,
    )
    if proc.returncode:
        raise RuntimeError("git %s failed (exit %d)" % (args[0], proc.returncode))
    return proc.stdout


def git(repo, *args, **kwargs):
    return git_bytes(repo, *args, **kwargs).decode("utf-8").strip()


def entries(data):
    return [p.decode("utf-8") for p in data.split(b"\0") if p]


def commit(repo, ref):
    return git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")


def tree(repo, ref):
    output = {}
    for entry in entries(git_bytes(repo, "ls-tree", "-rz", ref)):
        meta, name = entry.split("\t", 1)
        mode, kind, oid = meta.split()
        output[name] = (mode, kind, oid)
    return output


def blobs(repo, oids):
    """Read many blobs with one `git cat-file --batch`, not one process per file."""
    wanted = sorted(set(oids))
    if not wanted:
        return {}
    out = git_bytes(repo, "cat-file", "--batch", data="".join(oid + "\n" for oid in wanted).encode("ascii"))
    found, pos = {}, 0
    for oid in wanted:
        end = out.index(b"\n", pos)
        header = out[pos:end].decode("ascii").split()
        if len(header) != 3 or header[1] != "blob" or header[0] != oid:
            raise RuntimeError("git cat-file --batch: unexpected entry for %s" % oid)
        size = int(header[2])
        found[oid] = out[end + 1:end + 1 + size]
        pos = end + 1 + size + 1
    return found


def changed_paths(repo, base, head):
    return sorted(set(entries(git_bytes(repo, "diff", "--name-only", "--no-renames", "-z", base, head))))


def screen(name, data):
    path = Path(name)
    parts = tuple(part.casefold() for part in path.parts)
    policy_text = (parts in ((".claude", "claude.md"), (".claude", "settings.json"))
                   or (path.suffix.casefold() == ".md" and parts[:2] == (".claude", "steering"))
                   or (len(parts) == 4 and parts[:2] == (".claude", "skills") and parts[-1] == "rules.md"))
    screened_dirs = SCREENED_DIRS.intersection(parts)
    if (screened_dirs - ({".claude"} if policy_text else set())
            or path.suffix.casefold() in SCREENED_SUFFIXES or SCREENED_NAMES.search(path.name)):
        raise ValueError("selected input blocked by private path screening")
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        raise ValueError("selected input must be UTF-8 text") from None
    if "\0" in text or any(re.search(pattern, text) for pattern in DEFAULT_PATTERNS["secrets"]):
        raise ValueError("selected input blocked by content screening")


def capture_changes(repo, head, includes):
    untracked = set(entries(git_bytes(repo, "ls-files", "--others", "--exclude-standard", "-z")))
    if len(set(includes)) != len(includes) or set(includes) - untracked:
        raise ValueError("--include requires unique, unignored, untracked files")
    changed = set(entries(git_bytes(repo, "diff", "--name-only", "--no-renames", "-z", head)))
    captured = {}
    for name in sorted(changed | set(includes)):
        location = safe_path(repo, name)
        if not location.exists():
            if name in includes:
                raise ValueError("selected untracked input disappeared before capture")
            captured[name] = None
            continue
        info = location.stat()
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("modified linked, non-file or submodule input unavailable")
        data = location.read_bytes()
        screen(name, data)
        mode = "100755" if info.st_mode & stat.S_IXUSR else "100644"
        captured[name] = (mode, data)
    return captured, len(untracked - set(includes))


def index_bytes(repo):
    return git_bytes(repo, "ls-files", "--stage", "-z")


def working_source(repo, head, index):
    return {"kind": "worktree", "head": head, "index_sha256": digest(index),
            "checkout": git(repo, "rev-parse", "--symbolic-full-name", "HEAD")}


def snapshot(repo, head, captured, indexed):
    if not captured:
        return head
    indexed_modes = {}
    for entry in entries(indexed):
        info, name = entry.split("\t", 1)
        mode, _, stage = info.split()
        if stage != "0":
            raise ValueError("unmerged tracked inputs cannot be captured")
        indexed_modes[name] = mode
    if os.name == "nt":
        captured = {
            name: None if value is None else (indexed_modes.get(name, value[0]), value[1])
            for name, value in captured.items()
        }
    if any(value is not None and value[0] not in ("100644", "100755") for value in captured.values()):
        raise ValueError("unsupported tracked file mode")
    fd, index = tempfile.mkstemp(prefix="brahma-index-")
    os.close(fd)
    os.unlink(index)
    env = dict(os.environ, GIT_INDEX_FILE=index)
    try:
        git(repo, "read-tree", head, env=env)
        staged = []
        zero_oid = "0" * len(head)
        for name, value in captured.items():
            if value is None:
                staged.append(f"0 {zero_oid}\t{name}\0")
            else:
                mode, data = value
                oid = git(repo, "hash-object", "-w", "--stdin", data=data)
                staged.append(f"{mode} {oid}\t{name}\0")
        git(repo, "update-index", "-z", "--index-info", env=env, data="".join(staged).encode())
        target = git(repo, "write-tree", env=env)
    finally:
        Path(index).unlink(missing_ok=True)
    if target == git(repo, "rev-parse", head + "^{tree}"):
        return head
    return git(repo, "-c", "user.name=Brahma snapshot", "-c", "user.email=snapshot@local",
               "commit-tree", target, "-p", head, "-m", "brahma private working snapshot")


def planned_files(repo, head, captured, changed=()):
    """Files to materialize, and unchanged files left out because screening blocks them."""
    base = tree(repo, head)
    files, screened_out = {}, []
    for name in base.keys() - captured.keys():
        mode, kind, _ = base[name]
        if kind != "blob" or mode not in ("100644", "100755"):
            raise ValueError("linked or submodule inputs are unavailable for private materialization")
    contents = blobs(repo, [base[name][2] for name in base.keys() - captured.keys()])
    for name in sorted(base.keys() | captured.keys()):
        if name in captured:
            if captured[name] is not None:
                files[name] = captured[name][1]
            continue
        data = contents[base[name][2]]
        try:
            screen(name, data)
        except ValueError:
            if name in changed:
                raise
            screened_out.append(name)  # unchanged: left out and listed, not a stop
            continue
        files[name] = data
    return files, screened_out


def materialize(root, files, modes):
    for name, data in files.items():
        path = safe_path(root, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as handle:
            handle.write(data)
        if os.name != "nt":
            path.chmod(0o700 if modes[name] == "100755" else 0o600)


def read_manifest(path):
    path = Path(path).resolve()
    record = json.loads(path.read_text(encoding="utf-8"))
    content = {key: value for key, value in record.items() if key != "input_id"}
    if record.get("schema") not in (1, 2) or record.get("input_id") != identity(content):
        raise ValueError("invalid input manifest identity")
    return record


def check_materialization(manifest_path, record):
    root = Path(manifest_path).resolve().parent
    for section in ("target_files", "context_files"):
        directory = root / ("target" if section == "target_files" else "context")
        if directory.is_symlink() or getattr(directory, "is_junction", lambda: False)():
            raise ValueError("linked private input directory")
        names = {
            p.relative_to(directory).as_posix() for p in directory.rglob("*")
            if p.is_file() or p.is_symlink() or getattr(p, "is_junction", lambda: False)()
        }
        if names != set(record[section]):
            raise ValueError("private input file set changed during verification")
        for name, checksum in record[section].items():
            path = safe_path(directory, name)
            if digest(path.read_bytes()) != checksum:
                raise ValueError("private input changed during verification")
            if section == "target_files" and record["schema"] == 2 and os.name != "nt":
                mode = "100755" if path.stat().st_mode & stat.S_IXUSR else "100644"
                if mode != record["target_modes"][name]:
                    raise ValueError("private input executable mode changed during verification")
    return root / "target"


def check_live(repo, record):
    source = record.get("source", {})
    indexed = index_bytes(repo)
    if source.get("kind") != "worktree" or source != working_source(repo, commit(repo, "HEAD"), indexed):
        raise ValueError("pinned evidence is historical; checkout or index differs from the captured delivery target")
    names = {entry.split("\t", 1)[1] for entry in entries(indexed)} | set(record["included_untracked"])
    names |= set(record["target_files"]) | set(record["changed"])
    names -= set(record.get("screened_out", [])) - set(record["changed"])
    for name in names:
        path = safe_path(repo, name)
        expected = record["target_files"].get(name)
        if expected is None and not path.exists():
            continue
        if (expected is None or not path.is_file() or digest(path.read_bytes()) != expected
                or (os.name != "nt" and bool(path.stat().st_mode & stat.S_IXUSR) !=
                    (record["target_modes"][name] == "100755"))):
            raise ValueError("pinned evidence is historical; live delivery bytes or mode changed")
    if set(record["included_untracked"]) - set(entries(git_bytes(repo, "ls-files", "--others", "--exclude-standard", "-z"))):
        raise ValueError("pinned evidence is historical; included paths changed admission")


def require_excluded(repo, paths):
    names = {path.relative_to(repo).as_posix() for path in paths}
    tracked = set(entries(git_bytes(repo, "ls-files", "-z")))
    if tracked & names:
        raise ValueError("private capture destination contains a tracked path")
    data = "".join(name + "\0" for name in sorted(names)).encode("utf-8")
    try:
        excluded = entries(git_bytes(repo, "check-ignore", "--no-index", "-z", "--stdin", data=data))
    except RuntimeError:
        raise ValueError("private capture destination must be Git-excluded") from None
    if set(excluded) != names:
        raise ValueError("private capture destination must be Git-excluded")


def preflight(repo, args, head, captured):
    if not args.base or not args.materialize:
        raise ValueError("--manifest requires --base and --materialize")
    target = private_path(repo, args.manifest)
    if target.name in ("target", "context", ".capture.lock"):
        raise ValueError("invalid manifest file name")
    target_dir = target.parent / "target"
    context_dir = target.parent / "context"
    if target.exists() or target_dir.exists() or context_dir.exists():
        raise ValueError("capture already exists, use a new run folder")
    side_inputs = {}
    for name, source in (("requirements.md", args.contract), ("checks.json", args.checks),
                         ("authority.json", args.authority)):
        if source:
            side_inputs[name] = Path(source).read_bytes()
            screen(name, side_inputs[name])
    changed = set(changed_paths(repo, commit(repo, args.base), head)) | set(captured)
    files, screened_out = planned_files(repo, head, captured, changed)
    if len({name.casefold() for name in files}) != len(files):
        raise ValueError("captured paths collide on a case-insensitive host")
    paths = [target, target.parent / ".capture.lock"]
    paths += [safe_path(target_dir, name) for name in files]
    paths += [safe_path(context_dir, name) for name in side_inputs]
    require_excluded(repo, paths)
    return target, files, side_inputs, screened_out


def capture_manifest(repo, target, files, side_inputs, base, head, omitted, includes, source, screened_out=()):
    modes = {name: mode for name, (mode, _, _) in tree(repo, head).items()}
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema": 2, "base": base, "target": head, "source": source,
        "omitted_untracked_count": omitted, "included_untracked": includes,
        "changed": changed_paths(repo, base, head), "target_modes": modes,
        "target_files": {name: digest(data) for name, data in files.items()},
        "context_files": {name: digest(data) for name, data in side_inputs.items()},
        "screened_out": sorted(screened_out),
    }
    manifest["input_id"] = identity(manifest)
    with lock_file(safe_path(target.parent, ".capture.lock")):
        directories = (target.parent / "target", target.parent / "context")
        if target.exists() or any(path.exists() for path in directories):
            raise ValueError("capture already exists, use a new run folder")
        with tempfile.TemporaryDirectory(prefix=".capture-", dir=target.parent) as stage:
            stage = Path(stage)
            for path in directories:
                (stage / path.name).mkdir()
            materialize(stage / "target", files, modes)
            materialize(stage / "context", side_inputs, dict.fromkeys(side_inputs, "100644"))
            published = []
            try:
                for path in directories:
                    (stage / path.name).rename(path)
                    published.append(path)
                atomic_json(target, manifest)
            except BaseException:
                for path in published:
                    path.rename(stage / path.name)
                raise
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--include", action="append", default=[])
    parser.add_argument("--base")
    parser.add_argument("--ref", help="use a committed target instead of capturing working changes")
    parser.add_argument("--manifest", help="new JSON path under this repo's private run directory")
    parser.add_argument("--materialize", action="store_true")
    parser.add_argument("--contract")
    parser.add_argument("--checks")
    parser.add_argument("--authority")
    args = parser.parse_args(argv)
    try:
        repo = Path(git(args.repo, "rev-parse", "--show-toplevel")).resolve()
        if args.ref:
            if args.include:
                raise ValueError("cannot include working files with --ref")
            head = commit(repo, args.ref)
            omitted = 0
            captured, indexed = {}, b""
            source = {"kind": "commit", "ref": head}
        else:
            head = commit(repo, "HEAD")
            indexed = index_bytes(repo)
            source = working_source(repo, head, indexed)
            captured, omitted = capture_changes(repo, head, args.include)
        if args.manifest:
            manifest_path, files, side, screened = preflight(repo, args, head, captured)
            base = commit(repo, args.base)
        if not args.ref and source != working_source(repo, commit(repo, "HEAD"), index_bytes(repo)):
            raise ValueError("checkout or index changed during capture")
        target = head if args.ref else snapshot(repo, head, captured, indexed)
        result = {"sha": target, "snapshot": target != head, "head": head,
                  "omitted_untracked_count": omitted}
        if args.manifest:
            result["input"] = capture_manifest(repo, manifest_path, files, side, base, target,
                                               omitted, args.include, source, screened)
    except (RuntimeError, OSError, ValueError) as exc:
        print("snapshot.py: %s" % exc, file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
