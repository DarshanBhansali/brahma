#!/usr/bin/env python3
"""Create the folder for a piece of work and ignore the brahma folders locally.

Usage:
    python -I spec_init.py --repo <path> --slug <slug> [--templates <dir>]

Creates <repo>/.claude/specs/<slug>/requirements.md and progress.md from
<templates>/spec_template.md and <templates>/status_template.md (templates
default to ../assets next to this script). A missing template is replaced by a
minimal heading-only version and a note on stderr. An existing file is never
overwritten. A folder made before 0.12.0 holds SPEC.md and STATUS.md: when one
is there and its new name is not, it is used and reported instead of a new file.

Appends ".claude/specs/" and ".claude/reviews/" to the repo's local ignore list,
.git/info/exclude (found with git rev-parse --git-path, so worktrees work), when
neither that file nor .gitignore has the exact line. The tracked .gitignore is
never edited: a line there is a repo change the user may not want.

Prints JSON: {"spec": path, "status": path, "exclude": path, "exclude_added": [lines]}.
"""

import argparse
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_TEMPLATES = Path(__file__).resolve().parent.parent / "assets"
IGNORE_LINES = (".claude/specs/", ".claude/reviews/")
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

SPEC_HEADINGS = (
    "Goal",
    "Non-goals",
    "Current behaviour",
    "Research summary",
    "Checks",
    "Constraints",
    "Design decisions",
    "Affected areas",
    "Test strategy",
    "Rollout and rollback",
    "Open questions",
)
STATUS_HEADINGS = (
    "Where it is",
    "Done",
    "Next",
    "Not verified",
    "Left as is",
    "Decisions",
)


def minimal(title, headings):
    """Return a heading-only markdown document."""
    parts = ["# %s" % title, ""]
    for heading in headings:
        parts.extend(["## %s" % heading, ""])
    return "\n".join(parts)


def render_template(template, fallback, slug, notes):
    """Return the template text with {{SLUG}} and {{DATE}} filled in."""
    try:
        text = template.read_text(encoding="utf-8")
    except FileNotFoundError:
        notes.append(
            "template %s not found; wrote a heading-only version"
            % template.as_posix()
        )
        text = fallback
    text = text.replace("{{SLUG}}", slug)
    return text.replace("{{DATE}}", datetime.date.today().isoformat())


def write_new(path, text, notes):
    """Write text to path unless it exists; keep the template's line endings."""
    try:
        with path.open("x", encoding="utf-8", newline="") as handle:
            handle.write(text)
    except FileExistsError:
        notes.append("%s already exists; left unchanged" % path.as_posix())


def pick(folder, name, legacy, notes):
    """The file to use: the older name when only it exists, else the current one."""
    if (folder / legacy).exists() and not (folder / name).exists():
        notes.append(
            "%s holds %s from before 0.12.0; using it, not %s"
            % (folder.as_posix(), legacy, name)
        )
        return folder / legacy
    return folder / name


def exclude_path(repo):
    """The repo's .git/info/exclude, resolved through git so a worktree finds the shared one."""
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--git-path", "info/exclude"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return repo / ".git" / "info" / "exclude"
    path = Path(out)
    return path if path.is_absolute() else repo / path


def lines_of(path):
    """The lines of a file without line endings, or an empty set when it is missing."""
    if not path.exists():
        return set()
    return {line.rstrip(b"\r") for line in path.read_bytes().split(b"\n")}


def ensure_excluded(repo):
    """Append the brahma lines that neither .gitignore nor info/exclude has to info/exclude."""
    path = exclude_path(repo)
    present = lines_of(path) | lines_of(repo / ".gitignore")
    missing = [line for line in IGNORE_LINES if line.encode() not in present]
    if not missing:
        return path, []
    path.parent.mkdir(parents=True, exist_ok=True)
    data = path.read_bytes() if path.exists() else b""
    newline = b"\r\n" if b"\r\n" in data else b"\n"
    chunk = b""
    if data and not data.endswith(b"\n"):
        chunk += newline
    for line in missing:
        chunk += line.encode() + newline
    with path.open("ab") as handle:
        handle.write(chunk)
    return path, missing


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Create .claude/specs/<slug>/{requirements,progress}.md and ignore the brahma folders locally."
    )
    parser.add_argument("--repo", required=True, help="repository root")
    parser.add_argument("--slug", required=True, help="work slug, e.g. 1355-revamp")
    parser.add_argument(
        "--templates",
        default=str(DEFAULT_TEMPLATES),
        help="folder with spec_template.md and status_template.md",
    )
    args = parser.parse_args(argv)

    repo = Path(args.repo)
    if not repo.is_dir():
        print("spec_init.py: repo %s is not a folder" % repo.as_posix(), file=sys.stderr)
        return 2
    if not SLUG_RE.match(args.slug) or ".." in args.slug:
        print(
            "spec_init.py: slug %r must be letters, digits, '.', '_' or '-'"
            % args.slug,
            file=sys.stderr,
        )
        return 2

    templates = Path(args.templates)
    notes = []
    folder = repo / ".claude" / "specs" / args.slug
    folder.mkdir(parents=True, exist_ok=True)
    spec = pick(folder, "requirements.md", "SPEC.md", notes)
    status = pick(folder, "progress.md", "STATUS.md", notes)
    jobs = (
        (spec, "spec_template.md", "Requirements", SPEC_HEADINGS),
        (status, "status_template.md", "Progress", STATUS_HEADINGS),
    )
    for target, template_name, title, headings in jobs:
        if target.exists():
            notes.append("%s already exists; left unchanged" % target.as_posix())
            continue
        text = render_template(
            templates / template_name,
            minimal("%s: %s" % (title, args.slug), headings),
            args.slug,
            notes,
        )
        write_new(target, text, notes)
    exclude, added = ensure_excluded(repo)

    for note in notes:
        print("spec_init.py: %s" % note, file=sys.stderr)
    print(
        json.dumps(
            {
                "spec": spec.as_posix(),
                "status": status.as_posix(),
                "exclude": exclude.as_posix(),
                "exclude_added": added,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
