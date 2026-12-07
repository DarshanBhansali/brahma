#!/usr/bin/env python3
"""Show, render and compare research briefs from one approved public_brief.json.

Usage:
    python -I research_brief.py show   --brief <spec dir>/public_brief.json
    python -I research_brief.py render --brief <spec dir>/public_brief.json --type <source types>
                                       --out <spec dir>/briefs/<name>.md [--follow-up <file>]
                                       [--terms <spec dir>/do_not_use.txt] [--routes <file>]
                                       [--second-opinion --key-out <spec dir>/run/second_key.json]
    python -I research_brief.py views  --results <spec dir>/results [--key <spec dir>/run/second_key.json]

public_brief.json is what the user approves at step 7:
    {"decision": "", "frame": [""], "options": [{"id": "A", "text": ""}],
     "cruxes": [{"n": 1, "rank": "high", "decides": "B, C vs D", "text": ""}],
     "not_researched": [""], "requirements": [""], "user_sources": ["https://..."],
     "avoid_terms": [""], "window_years": 3, "read_hops": 2, "cap": 8}

show prints the brief as the user reads it, with its SHA-256. render fills assets/research_brief.md
for one source type (or a comma list); with --terms it refuses output holding a withheld term.
--second-opinion keeps only high-rank cruxes and shuffles the options under neutral labels
(Approach 1, 2, ...), so the second opinion judges evidence, not the lead's option names; the
label key goes to --key-out, which stays local. --routes names the routes of one split assignment
(4 or 5 researchers). views reads every results file's crux_views and prints, per crux, what each
researcher and the second opinion favour, marking disagreement; the second opinion's neutral labels
are mapped back to option ids with --key (default: <results>/../run/second_key.json, when present).
"""

import argparse
import hashlib
import json
import random
import re
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "research_brief.md"


def load(path):
    brief = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("decision", "frame", "options", "cruxes", "requirements"):
        if not brief.get(key):
            raise ValueError(f"public brief has no {key}")
    return brief


def frame_text(brief):
    return "\n".join(f"- {line}" for line in brief["frame"])


def options_text(options):
    return "\n".join(f"- {o['id']}. {o['text']}" for o in options)


def cruxes_text(cruxes, not_researched=()):
    lines = [f"- Crux {c['n']} ({c['rank']}; decides {c['decides']}): {c['text']}" for c in cruxes]
    lines += [f"- Not researched (low): {item}" for item in not_researched]
    return "\n".join(lines)


def requirements_text(brief):
    return "\n".join(f"{i}. {r}" for i, r in enumerate(brief["requirements"], 1))


def show(brief):
    text = (f"Decision: {brief['decision']}\n\nFrame:\n{frame_text(brief)}\n\nOptions:\n{options_text(brief['options'])}"
            f"\n\nCruxes (highest rank first):\n{cruxes_text(brief['cruxes'], brief.get('not_researched', []))}"
            f"\n\nRequirements:\n{requirements_text(brief)}\n")
    if brief.get("user_sources"):
        text += "\nSources added for this run:\n" + "\n".join(f"- {u}" for u in brief["user_sources"]) + "\n"
    return text


def neutral(brief, rng):
    """High cruxes only; options shuffled under neutral labels. Returns (options, cruxes, key)."""
    shuffled = list(brief["options"])
    rng.shuffle(shuffled)
    key = {o["id"]: f"Approach {i}" for i, o in enumerate(shuffled, 1)}
    options = [{"id": key[o["id"]], "text": o["text"]} for o in shuffled]

    def relabel(text):
        return re.sub(r"\b([A-Z])\b", lambda m: key.get(m.group(1), m.group(1)), text)

    # Only the decides field names options by id; crux text is left as written.
    cruxes = [dict(c, decides=relabel(c["decides"]))
              for c in brief["cruxes"] if str(c.get("rank", "")).startswith("high")]
    return options, cruxes, key


def render(brief, source_type, follow_up="", second=False, rng=None, routes=""):
    options, cruxes, key = brief["options"], brief["cruxes"], None
    if second:
        options, cruxes, key = neutral(brief, rng or random.Random())
    sources = brief.get("user_sources") or []
    values = {
        "QUESTION": brief["decision"],
        "FRAME": frame_text(brief),
        "OPTIONS": "\n".join(f"- {o['id']}. {o['text']}" for o in options),
        "CRUXES": cruxes_text(cruxes, [] if second else brief.get("not_researched", [])),
        "REQUIREMENTS": requirements_text(brief),
        "SOURCE_TYPE": source_type,
        "CAP": str(brief.get("cap", 8)),
        "WINDOW_YEARS": str(brief.get("window_years", 3)),
        "READ_HOPS": str(brief.get("read_hops", 2)),
        "FOLLOW_UP": follow_up,
        "ROUTES": ("Your routes for this assignment (the other researchers take the rest):\n" + routes.strip())
                  if routes.strip() else "",
        "USER_SOURCES": ("The user added these sources for this run; fetch them through the lead:\n"
                         + "\n".join(f"- {u}" for u in sources)) if sources else "",
        "AVOID_TERMS": ", ".join(brief.get("avoid_terms") or []) or "none",
    }
    text = TEMPLATE.read_text(encoding="utf-8")
    for name, value in values.items():
        text = text.replace("{{" + name + "}}", value)
    left = sorted(set(re.findall(r"\{\{(\w+)\}\}", text)))
    if left:
        raise ValueError(f"unfilled placeholders: {', '.join(left)}")
    return text, key


def withheld(text, terms_path):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import query_check

    return [t for t in query_check.read_terms(terms_path) if query_check.matches(t, text)]


def unlabel(value, key):
    """Map the second opinion's neutral labels (Approach 2) back to option ids (C)."""
    back = {label.lower(): option for option, label in (key or {}).items()}
    return re.sub(r"\bapproach \d+\b", lambda m: back.get(m.group(0).lower(), m.group(0)), str(value), flags=re.I)


def views(folder, key=None):
    if key is None:
        default = Path(folder).resolve().parent / "run" / "second_key.json"
        key = json.loads(default.read_text(encoding="utf-8")) if default.is_file() else {}
    table = {}
    for path in sorted(Path(folder).glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        for view in (data.get("crux_views") or []) if isinstance(data, dict) else []:
            favours = view.get("favours", "")
            if path.stem.endswith("-second"):
                favours = unlabel(favours, key)
            table.setdefault(str(view.get("crux", "")), {})[path.stem] = {
                "favours": favours, "confidence": view.get("confidence", "")}
    report = {}
    for crux, by_file in sorted(table.items()):
        second = {f: v for f, v in by_file.items() if f.endswith("-second")}
        others = {f: v for f, v in by_file.items() if not f.endswith("-second")}
        theirs = {str(v["favours"]).lower() for v in others.values()}
        differs = [f for f, v in second.items() if theirs and str(v["favours"]).lower() not in theirs]
        report[crux] = {"views": by_file, "second_opinion_differs": differs}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Show, render and compare research briefs.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_show = sub.add_parser("show")
    p_show.add_argument("--brief", required=True)
    p_render = sub.add_parser("render")
    p_render.add_argument("--brief", required=True)
    p_render.add_argument("--type", required=True)
    p_render.add_argument("--out", required=True)
    p_render.add_argument("--follow-up")
    p_render.add_argument("--terms")
    p_render.add_argument("--second-opinion", action="store_true")
    p_render.add_argument("--key-out")
    p_render.add_argument("--routes", help="file naming the routes of one split assignment")
    p_views = sub.add_parser("views")
    p_views.add_argument("--results", required=True)
    p_views.add_argument("--key", help="the second opinion's label key (default: <results>/../run/second_key.json)")
    args = parser.parse_args(argv)
    try:
        if args.command == "views":
            key = json.loads(Path(args.key).read_text(encoding="utf-8")) if args.key else None
            print(json.dumps(views(args.results, key), indent=2))
            return 0
        brief = load(args.brief)
        if args.command == "show":
            text = show(brief)
            print(text)
            print("sha256:", hashlib.sha256(Path(args.brief).read_bytes()).hexdigest())
            return 0
        if args.second_opinion and not args.key_out:
            raise ValueError("--second-opinion needs --key-out for the local label key")
        follow = Path(args.follow_up).read_text(encoding="utf-8") if args.follow_up else ""
        routes = Path(args.routes).read_text(encoding="utf-8") if args.routes else ""
        text, key = render(brief, args.type, follow, args.second_opinion, routes=routes)
        hits = withheld(text, args.terms) if args.terms else []
        if hits:
            print(json.dumps({"error": "the brief holds withheld terms", "count": len(hits)}))
            return 1
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        if key:
            Path(args.key_out).write_text(json.dumps(key, indent=1), encoding="utf-8")
        print(json.dumps({"out": str(out), "chars": len(text), "second_opinion": bool(key)}))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}"[:300]}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
