#!/usr/bin/env python3
"""Seed the research do-not-use list with names the machine already knows.

Usage:
    python -I research_terms.py --repo <repo> --out <spec dir>/do_not_use.txt [--config <config.json>]

Collects the repository folder name, each git remote's host, owner and repository
name, git user.name and user.email (with the email's local part and organisation
domain), and from config (with the user's local overlay) the private domains, the
team-rule keys and owners (not their repository words, which are often generic),
and the in-house library names and folder names in library_sources; plus the home
folder name and the machine's host name. Generic words (github,
com, gmail, main, ...) and anything shorter than three characters are skipped.

Appends the new terms under a "# seeded" comment, keeps every existing line, never
removes anything, and prints {"file", "added", "kept"}. Show the list to the user:
they can add or remove lines before the public brief is approved.
"""

import argparse
import json
import re
import socket
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config_io

GENERIC = {"github", "gitlab", "bitbucket", "com", "org", "net", "edu", "gov", "io", "co", "uk", "www", "git",
           "users", "noreply", "gmail", "googlemail", "outlook", "hotmail", "live", "yahoo", "icloud", "proton",
           "protonmail", "main", "master", "origin", "src", "code", "repo", "repos", "project", "projects",
           "downloads", "documents", "desktop", "home", "user", "admin", "localhost", "local", "mail"}
DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "assets" / "config.json"


def git(repo, *args):
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def remote_parts(url):
    match = re.match(r"^(?:[a-z+]+://)?(?:[^@/]+@)?([^/:]+)[:/]+([^/]+)/([^/]+?)(?:\.git)?/?$", url.strip())
    return match.groups() if match else ()


def domain_labels(host):
    labels = [p for p in host.lower().split(".") if p]
    return [host.lower()] + [p for p in labels[:-1] if p not in GENERIC]


def collect(repo, config_path=None):
    repo = Path(repo).resolve()
    terms = [repo.name]
    for line in git(repo, "remote", "-v").splitlines():
        fields = line.split()
        if len(fields) >= 2:
            parts = remote_parts(fields[1])
            if parts:
                host, owner, name = parts
                terms += [owner, name, f"{owner}/{name}"]
                if host.lower() not in ("github.com", "gitlab.com", "bitbucket.org"):
                    terms += domain_labels(host)
    name = git(repo, "config", "user.name")
    if name:
        terms += [name] + [part for part in name.split() if len(part) >= 3]
    email = git(repo, "config", "user.email")
    if "@" in email:
        local, _, domain = email.partition("@")
        terms += [email, local]
        if "noreply" not in domain:
            terms += domain_labels(domain)
    config = config_io.load(config_path or DEFAULT_CONFIG)
    research = config.get("research") or {}
    for domain in research.get("private_domains") or []:
        terms += domain_labels(domain)
    for key in (config.get("team_rules") or {}):
        terms += [key, key.split("/")[0]]
    for name, path in (config.get("library_sources") or {}).items():
        terms.append(name)
        if isinstance(path, str) and path.strip():
            terms.append(Path(path).name)
    terms += [Path.home().name, socket.gethostname().split(".")[0]]
    seen, out = set(), []
    for term in terms:
        term = term.strip()
        low = term.lower()
        if len(term) < 3 or low in GENERIC or low in seen:
            continue
        seen.add(low)
        out.append(term)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="Seed the research do-not-use list.")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--config")
    args = parser.parse_args(argv)
    try:
        found = collect(args.repo, args.config)
        path = Path(args.out)
        existing = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        present = {line.strip().lower() for line in existing if line.strip() and not line.startswith("#")}
        added = [t for t in found if t.lower() not in present]
        if added:
            lines = existing + (["", "# seeded by research_terms.py; remove any line that is not private"] + added)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join(lines).lstrip("\n") + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}))
        return 2
    print(json.dumps({"file": str(path), "added": added, "kept": len(present)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
