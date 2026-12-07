#!/usr/bin/env python3
"""Re-check the packages a research.md adopted or watches: new security advisories and an expired
valid-until.

Usage:
    python -I research_recheck.py --spec <spec dir> --repo <repo> --terms <spec dir>/do_not_use.txt
                                  [--approved-sha256 <digest>] [--today YYYY-MM-DD]

Reads <spec dir>/recheck.json, written at the end of every research run:
    {"valid_until": "YYYY-MM-DD",
     "packages": [{"name": "", "ecosystem": "pip|npm|rust|maven|go", "advisories": ["GHSA-..."]}],
     "watch":    [ the same shape: the runner-up and packages ideas were borrowed from ]}
"packages" are adopted; "watch" are not, but a new advisory or a change in them could change the
decision. When either list is non-empty it fetches <spec dir>/recheck_request.json, the batch of
GitHub advisory URLs (one package each) whose bytes the user approved once (--approved-sha256),
through query_check.py's checks into a new folder under <spec dir>/recheck/. Withdrawn advisories
are ignored. With both lists empty it only reports whether the valid-until date has passed, and
fetches nothing.

Prints {"new_advisories": {package: [ids]}, "watch_new_advisories": {package: [ids]},
"unavailable": [packages], "valid_until", "expired"} and exits 0 when nothing is new and the research
has not expired, 1 when it has or something is new, 2 when the re-check could not run.
"""

import argparse
import datetime
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))


def advisory_ids(body):
    data = json.loads(body)
    return {a["ghsa_id"] for a in data if isinstance(a, dict) and a.get("ghsa_id") and not a.get("withdrawn_at")}


def recorded(entries):
    return {p["name"].lower(): set(p.get("advisories", [])) for p in entries or []}


def expired(recheck, today):
    valid_until = recheck.get("valid_until")
    return valid_until, bool(valid_until) and today > datetime.date.fromisoformat(valid_until)


def compare(recheck, folder, today):
    """Compare a captured advisory batch with what the research recorded."""
    adopted, watched = recorded(recheck.get("packages")), recorded(recheck.get("watch"))
    seen, new, watch_new = set(), {}, {}
    for entry in json.loads((Path(folder) / "index.json").read_text(encoding="utf-8")):
        name = (parse_qs(urlsplit(entry["url"]).query).get("affects") or [""])[0].lower()
        if name not in adopted and name not in watched or entry.get("status") != "captured":
            continue
        seen.add(name)
        found = advisory_ids((Path(folder) / entry["body"]).read_text(encoding="utf-8"))
        for known, report in ((adopted, new), (watched, watch_new)):
            if name in known and found - known[name]:
                report[name] = sorted(found - known[name])
    valid_until, is_expired = expired(recheck, today)
    return {"new_advisories": new, "watch_new_advisories": watch_new,
            "unavailable": sorted((set(adopted) | set(watched)) - seen), "valid_until": valid_until,
            "expired": is_expired}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Re-check adopted and watched packages for new advisories.")
    parser.add_argument("--spec", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--terms", required=True)
    parser.add_argument("--approved-sha256", help="SHA-256 of recheck_request.json (needed when packages are listed)")
    parser.add_argument("--today", help="YYYY-MM-DD (default: today)")
    args = parser.parse_args(argv)
    today = datetime.date.fromisoformat(args.today) if args.today else datetime.date.today()
    spec = Path(args.spec)
    try:
        import query_check

        recheck = json.loads((spec / "recheck.json").read_text(encoding="utf-8"))
        if not recheck.get("packages") and not recheck.get("watch"):
            valid_until, is_expired = expired(recheck, today)
            report = {"new_advisories": {}, "watch_new_advisories": {}, "unavailable": [],
                      "valid_until": valid_until, "expired": is_expired}
            print(json.dumps(report, indent=2))
            return 1 if is_expired else 0
        if not args.approved_sha256:
            raise ValueError("packages are listed, so --approved-sha256 of recheck_request.json is needed")
        folder = spec / "recheck" / today.isoformat()
        n = 1
        while folder.exists():
            n += 1
            folder = spec / "recheck" / f"{today.isoformat()}-{n}"
        folder.parent.mkdir(parents=True, exist_ok=True)
        terms = query_check.read_terms(args.terms)
        query_check.capture_outbound(args.repo, folder, spec / "recheck_request.json", args.approved_sha256, terms,
                                     policy=query_check.load_policy())
        report = compare(recheck, folder, today)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}"[:300]}))
        return 2
    print(json.dumps(report, indent=2))
    return 1 if report["new_advisories"] or report["watch_new_advisories"] or report["expired"] else 0


if __name__ == "__main__":
    sys.exit(main())
