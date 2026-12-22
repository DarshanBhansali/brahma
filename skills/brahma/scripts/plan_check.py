#!/usr/bin/env python3
"""Check a plan.md written from assets/plan_template.md, compute its waves and coverage, and draw it.

    python -I plan_check.py --plan <spec dir>/plan.md [--requirements <spec dir>/requirements.md]
                            [--previous <older plan.md>] [--progress <spec dir>/progress.md]
                            [--write [--html <path> [--draft]]] [--json]

Reads only the Phases, Milestones and Retired sections and the "### <ID>:" step headings, outside
HTML comments and fenced blocks, so example headings and checkboxes are never taken for milestones.

It fails on: a phase ID that is not P<number>, appears twice, is out of order in the table, or has a
blank goal or checkpoint; a short plan with more than one phase; a milestone ID that is not phase +
number (P1-M3), names a missing phase, appears twice or is listed as retired; a Needs or
Uses-if-present entry naming no milestone, or a Needs on a later phase; a cycle in Needs; a Parallel
other than yes or no; a Size other than S, M, L or blank; a milestone with neither checks nor
"enabling"; a checkpoint naming a check (or a lettered part) that none of its phase's milestones
claims; steps for a milestone in an outline phase, a milestone in a detailed phase with no steps, a
step heading with no steps, or the same step heading twice; and code in the plan: a fenced block
(``` or ~~~), a file path or file name, or a code-like span (a call, an assignment, a dotted or
snake_case name in backticks).

With --previous (the plan it revises) it also fails on a milestone that disappeared without being
listed under "## Retired", a milestone whose outcome moved to a different ID, and a new milestone
whose number is not above every number its phase has used before; an ID whose outcome changed is a
warning. With --requirements it fails on a check in requirements.md (table rows or "- Check N:"
lines) that no milestone claims, a claim of a check that requirements.md does not have, and a bare
claim (8) of a check requirements.md splits into lettered parts (8a, 8b). A check claimed in several
phases is a warning.

Nothing is written when any check fails. --write then rewrites the Waves table (phase by phase; a
milestone marked Parallel: no gets a wave of its own) and plan.svg beside plan.md, and writes the
Coverage table (with --requirements: each check, the milestones and steps that serve it, its proof)
only when plan.md has none. An existing Coverage table is the reviewed record: it is checked, never
rewritten, and fails on a missing row, a claiming milestone it does not name, an open gap or a row for
an unknown check. With --requirements a checkpoint may name only checks requirements.md has, and a
SPEC.md from before 0.12.0 (an "Acceptance criteria" section, checks AC1, AC2) is read as Check 1,
Check 2. With --previous a milestone retired before must stay under "## Retired". With --write and
--html <path> it also writes the plan as one self-contained page, statuses read from --progress
(the IDs leading each Done and Blocked item; a phase's milestones can start only once every earlier
phase's last Checkpoints item says "checkpoint passed" and all that phase's current milestones are done). With --draft
the page says, above everything else, that the plan is a draft awaiting approval (or, once any milestone is done,
that its changes await approval), and "Can start now" becomes what starts once it is approved; --draft without
--write and --html is a usage error. It also fails on a plan
with no detailed phase or an outline phase before a detailed one, a checkpoint that names no check and two requirements checks sharing an ID.
Standard library only; Python 3.9.
"""
import argparse
import json
import re
import sys
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from xml.sax.saxutils import escape

ID = re.compile(r"^P(\d+)-M(\d+)$")
PHASE = re.compile(r"^P(\d+)$")
FILE_EXT = ("py", "sql", "js", "cjs", "ts", "tsx", "jsx", "json", "yaml", "yml", "toml", "ini", "cfg", "sh",
            "ps1", "ipynb", "html", "css", "java", "go", "rs", "rb", "cs", "cpp", "c", "h", "md", "txt", "csv")
PATH = re.compile(r"(?<![\w@])(?:[\w.\-]+[/\\])+[\w.\-]+|\b[\w\-]+\.(?:%s)\b" % "|".join(FILE_EXT))
URLISH = re.compile(r"https?://\S+")
FENCE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.M | re.S)
CALL = re.compile(r"\b[A-Za-z_][\w.]*\([^)\n]*\)")
SPAN = re.compile(r"`([^`\n]+)`")
CODE_SPAN = re.compile(r"[()=\[\]{}]|::|->|\b[A-Za-z_]\w*\.[A-Za-z_]\w*\b|\b[a-z][a-z0-9]*_[a-z0-9_]+\b")
SIZES = {"", "S", "M", "L"}
# The spec folder's own files (and their pre-0.12 names) may be named; they are not code.
SPEC_FILES = {"plan.md", "requirements.md", "progress.md", "research.md", "spec.md", "status.md"}
# Two plain words joined by a slash ("true/false", "read/write") are prose, not a path; a path has a
# file extension, three or more parts, or starts at a root ("./x", "/x", "~/x").
WORD_PAIR = re.compile(r"^[A-Za-z]+/[A-Za-z]+$")
ITEM = re.compile(r"\s*(?:,|\band\b)?\s*(\d+)([a-z]?)(?:\s*-\s*(\d+)([a-z]?))?")


def write_file(path, text):
    """Python 3.9: Path.write_text has no newline argument before 3.10."""
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def attr(value):
    """Text for an HTML or SVG attribute."""
    return escape(str(value), {'"': "&quot;", "'": "&#39;"})


def strip(text):
    """Drop HTML comments; take fenced blocks out so they are reported, not parsed."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    fences = [m.group(0) for m in FENCE.finditer(text)]
    return FENCE.sub("", text), fences


def section(text, title):
    match = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return match.group(1) if match else ""


def section_lines(text, title):
    """The 1-based line numbers of a section's body (its heading excluded); empty when it is absent."""
    match = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not match:
        return set()
    body = match.group(1)
    first = text.count("\n", 0, match.start(1)) + 1
    return set(range(first, first + body.count("\n") + (0 if body.endswith("\n") else 1)))


def cells(line):
    """A table row's cells; an escaped pipe (\\|) stays inside its cell."""
    row = line.strip()
    row = row[1:] if row.startswith("|") else row
    row = row[:-1] if row.endswith("|") and not row.endswith("\\|") else row
    return [p.strip().replace("\\|", "|") for p in re.split(r"(?<!\\)\|", row)]


def table(block):
    rows = [cells(line) for line in block.splitlines() if line.strip().startswith("|")]
    rows = [r for r in rows if not all(re.fullmatch(r":?-{3,}:?", c) or not c for c in r)]
    if not rows:
        return []
    head = [h.lower() for h in rows[0]]
    return [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in rows[1:]]


def ids(cell):
    return [x for x in re.split(r"[,\s]+", cell.strip()) if x and x not in ("-", "—", "none")]


def tokens(text, keyword=True):
    """Checks named in text, as written: "3", "3a"; a range 1-3 is 1, 2 and 3. With keyword, only the
    lists that follow "check" or "checks"; otherwise the whole text is one list."""
    out = []
    # Folders made before 0.12.0 number checks AC1, AC2: read them as Check 1, Check 2.
    text = re.sub(r"\bACs?\s*(?=\d)", "Check " if keyword else "", text)
    starts = [m.end() for m in re.finditer(r"\bchecks?\b", text, re.I)] if keyword else [0]
    for start in starts:
        rest = text[start:]
        while True:
            item = ITEM.match(rest)
            if not item:
                break
            low, letter, high = item.group(1), item.group(2), item.group(3)
            if high and not letter and not item.group(4):
                out += [str(n) for n in range(int(low), int(high) + 1)]
            else:
                out.append(low + letter)
                if high:
                    out.append(high + item.group(4))
            rest = rest[item.end():]
    return out


def number(token):
    return int(re.match(r"\d+", token).group())


def by_number(token):
    return (number(token), token)


def parse(path):
    raw = Path(path).read_text(encoding="utf-8")
    text, fences = strip(raw)
    phases, phase_order, phase_dupes = {}, [], []
    for row in table(section(text, "Phases")):
        pid = row.get("phase", "")
        if pid in phases:
            phase_dupes.append(pid)
            continue
        phase_order.append(pid)
        phases[pid] = {"goal": row.get("goal", ""), "checkpoint": row.get("checkpoint", ""),
                       "detail": row.get("detail", "").lower()}
    milestones, duplicates = {}, []
    for row in table(section(text, "Milestones")):
        mid = row.get("id", "")
        if mid in milestones:
            duplicates.append(mid)
            continue
        cell = row.get("checks", "")
        milestones[mid] = {"outcome": row.get("outcome", ""), "needs": ids(row.get("needs", "")),
                           "uses": ids(row.get("uses if present", "")), "parallel": row.get("parallel", "").lower(),
                           "size": row.get("size", ""), "enabling": cell.strip().lower() == "enabling",
                           "claims": set() if cell.strip().lower() == "enabling" else set(tokens(cell, False))}
    steps, step_heads = {}, []
    current = None
    for line in section(text, "Steps").splitlines():
        head = re.match(r"^### (P\d+-M\d+):", line)
        if head:
            current = head.group(1)
            step_heads.append(current)
            steps.setdefault(current, [])
        elif current and re.match(r"^\s*\d+\.\s+\S", line):
            steps[current].append(re.sub(r"^\s*\d+\.\s+", "", line).strip())
    retired = set(re.findall(r"^\s*(?:[-*]|\|)\s*(P\d+-M\d+)\b", section(text, "Retired"), re.M))
    size = re.search(r"^Plan size:\s*(.+)$", text, re.M)
    return {"raw": raw, "text": text, "fences": fences, "phases": phases, "phase_order": phase_order,
            "phase_dupes": phase_dupes, "milestones": milestones, "duplicates": duplicates, "steps": steps,
            "step_heads": step_heads, "retired": retired, "size": size.group(1).strip().lower() if size else ""}


def sort_key(mid):
    match = ID.match(mid)
    return (int(match.group(1)), int(match.group(2))) if match else (999, 999)


def phase_number(pid):
    match = PHASE.match(pid)
    return int(match.group(1)) if match else 999


def norm(outcome):
    return re.sub(r"\W+", " ", outcome.lower()).strip()


def waves(milestones):
    """Phase by phase, since a phase starts only when the one before it is done; within a phase,
    wave 1 needs nothing in its phase and wave n waits only on earlier waves. A milestone marked
    Parallel: no gets a wave of its own."""
    graph = {m: [n for n in v["needs"] if n in milestones] for m, v in milestones.items()}
    TopologicalSorter(graph).prepare()  # raises CycleError on any cycle, across phases too
    out = []
    for phase in sorted({sort_key(m)[0] for m in milestones}):
        members = {m for m in milestones if sort_key(m)[0] == phase}
        sorter = TopologicalSorter({m: [n for n in graph[m] if n in members] for m in members})
        sorter.prepare()
        while sorter.is_active():
            ready = sorted(sorter.get_ready(), key=sort_key)
            together = [m for m in ready if milestones[m]["parallel"] != "no"]
            out += ([together] if together else []) + [[m] for m in ready if m not in together]
            sorter.done(*ready)
    return out


def serves(claims, token):
    """A claim set serves a checkpoint token: 3 is served by 3 or any lettered part of 3; 3a only by 3a or 3."""
    if token in claims or str(number(token)) in claims:
        return True
    return token.isdigit() and any(re.fullmatch(token + r"[a-z]", c) for c in claims)


def check(path, previous=None):
    plan = parse(path)
    phases, milestones = plan["phases"], plan["milestones"]
    problems, warnings = [], []

    def add(where, problem):
        problems.append({"where": where, "problem": problem})

    if not phases:
        add("Phases", "no phases table")
    if not milestones:
        add("Milestones", "no milestones table")
    for pid in plan["phase_dupes"]:
        add(pid, "phase ID appears twice")
    if plan["phase_order"] != sorted(plan["phase_order"], key=phase_number):
        add("Phases", "rows are not in phase order (P1, P2, ...); the order of the rows is the order of the work")
    details = [phases[p]["detail"] for p in sorted(phases, key=phase_number)]
    if "outline" in details and "detailed" in details[details.index("outline"):]:
        add("Phases", "an outline phase comes before a detailed one: detail phases in order, so the first "
                      "unfinished phase is the detailed one")
    if phases and not any(p["detail"] == "detailed" for p in phases.values()):
        add("Phases", "no detailed phase: build has nothing to do until one phase is detailed")
    if plan["size"].startswith("short") and len(phases) > 1:
        add("Plan size", "a short plan has one phase")
    for pid, phase in phases.items():
        if not PHASE.match(pid):
            add(pid or "Phases", "phase ID is not P<number>")
        if phase["detail"] not in ("detailed", "outline"):
            add(pid, "Detail is not detailed or outline")
        if not phase["goal"].strip():
            add(pid, "no goal")
        if not phase["checkpoint"].strip():
            add(pid, "no checkpoint")
        elif not tokens(phase["checkpoint"]):
            add(pid, "checkpoint names no check: name the checks (Check 1, Checks 2-3) that prove the phase")
    for mid in plan["duplicates"]:
        add(mid, "duplicate milestone ID")
    for mid, m in milestones.items():
        match = ID.match(mid)
        if not match:
            add(mid or "Milestones", "milestone ID is not phase + number (P1-M3)")
            continue
        if f"P{match.group(1)}" not in phases:
            add(mid, f"names phase P{match.group(1)}, which is not in the Phases table")
        if mid in plan["retired"]:
            add(mid, "is listed under Retired; a retired ID is never used again")
        if not m["outcome"]:
            add(mid, "no outcome")
        if m["parallel"] not in ("yes", "no"):
            add(mid, "Parallel is not yes or no")
        if m["size"].upper() not in SIZES:
            add(mid, "Size is not S, M, L or blank")
        if not m["claims"] and not m["enabling"]:
            add(mid, 'names no check and is not marked "enabling"')
        for kind in ("needs", "uses"):
            for dep in m[kind]:
                if dep not in milestones:
                    add(mid, f"{'Needs' if kind == 'needs' else 'Uses if present'} names {dep}, which is not a milestone")
                elif kind == "needs" and sort_key(dep)[0] > sort_key(mid)[0]:
                    add(mid, f"needs {dep}, which is in a later phase")
    try:
        computed = waves(milestones)
    except CycleError as exc:
        computed = []
        add("Milestones", "Needs form a cycle: " + " -> ".join(exc.args[1]))
    for pid, phase in phases.items():
        claims = set().union(*[m["claims"] for mid, m in milestones.items() if mid.startswith(pid + "-")] or [set()])
        stray = sorted({t for t in tokens(phase["checkpoint"]) if not serves(claims, t)}, key=by_number)
        if stray:
            add(pid, "checkpoint names check(s) %s, which no milestone of this phase claims" % ", ".join(stray))
    seen = set()
    for mid in plan["step_heads"]:
        if mid in seen:
            add(mid, "the same step heading appears twice")
        seen.add(mid)
    for mid in milestones:
        detail = phases.get(mid.split("-")[0], {}).get("detail")
        if detail == "outline" and mid in plan["steps"]:
            add(mid, "has steps but its phase is an outline")
        if detail == "detailed" and mid not in plan["steps"]:
            add(mid, "is in a detailed phase but has no steps")
        if mid in plan["steps"] and not plan["steps"][mid]:
            add(mid, "its step heading has no numbered steps")
    for mid in set(plan["steps"]) - set(milestones):
        add(mid, "steps for a milestone that is not in the Milestones table")
    for fence in plan["fences"]:
        add("plan", "a fenced code block: " + fence.splitlines()[0][:60])
    # The Coverage table's Proof column quotes requirements.md's checks, whose proof is a command, a test
    # name or a file by design; the table is checked on its own (reviewed_coverage). What, not how, is the
    # rule for the plan's own prose.
    proof_lines = section_lines(plan["text"], "Coverage")
    for n, line in enumerate(plan["text"].splitlines(), 1):
        if n in proof_lines:
            continue
        bare = URLISH.sub("", line)
        for token in PATH.findall(bare):
            if token.lower() not in SPEC_FILES and not WORD_PAIR.match(token):
                add(f"line {n}", f"a file path or file name: {token}")
        for span in SPAN.findall(bare):
            if CODE_SPAN.search(span):
                add(f"line {n}", f"code in the plan: `{span}`")
        for call in CALL.findall(SPAN.sub("", bare)):
            add(f"line {n}", f"a function call in the plan: {call}")
    claimed = {}
    for mid, m in milestones.items():
        for token in m["claims"]:
            claimed.setdefault(token, set()).add(mid.split("-")[0])
    for token, where in sorted(claimed.items(), key=lambda kv: by_number(kv[0])):
        if len(where) > 1:
            warnings.append({"where": f"Check {token}",
                             "warning": "claimed in phases %s: each claim's test must fully pass when its milestone is "
                                        "done; otherwise split the check into lettered parts" % ", ".join(sorted(where))})
    if previous:
        before = parse(previous)
        old = before["milestones"]
        now_by_outcome = {norm(m["outcome"]): mid for mid, m in milestones.items()}
        used = {}
        for mid in list(old) + list(before["retired"]) + list(plan["retired"]):
            if ID.match(mid):
                used[sort_key(mid)[0]] = max(used.get(sort_key(mid)[0], 0), sort_key(mid)[1])
        for mid in sorted(before["retired"] - plan["retired"], key=sort_key):
            add(mid, 'was retired in the previous plan and must stay under "## Retired"; a retired ID is never used again')
        for mid, m in old.items():
            moved = now_by_outcome.get(norm(m["outcome"]))
            if moved and moved != mid:
                add(mid, f"renumbered: its outcome is now {moved}")
            elif mid not in milestones and mid not in plan["retired"]:
                add(mid, 'is gone from the plan but not listed under "## Retired"')
            elif mid in milestones and norm(milestones[mid]["outcome"]) != norm(m["outcome"]):
                warnings.append({"where": mid, "warning": "outcome changed since the previous plan; give changed work "
                                                          "a new ID and retire the old one"})
        for mid in milestones:
            if mid in old or not ID.match(mid):
                continue
            phase, num = sort_key(mid)
            if num <= used.get(phase, 0):
                add(mid, "is new but its number was used before; a new milestone takes P%d-M%d"
                    % (phase, used.get(phase, 0) + 1))
    return {"plan": str(path), "phases": len(phases), "milestones": len(milestones), "waves": computed,
            "problems": problems, "warnings": warnings}, plan


def requirement_checks(requirements):
    """requirements.md's checks, from its Checks table or "- Check N: ..." lines: [(token, name, proof)]."""
    req = strip(Path(requirements).read_text(encoding="utf-8"))[0]
    block = section(req, "Checks")
    out = []
    # A folder made before 0.12.0: SPEC.md's "Acceptance criteria" table or "- **AC1:** ..." lines.
    legacy = section(req, "Acceptance criteria")
    for row in table(legacy):
        head = re.match(r"\s*AC\s*(\d+[a-z]?)\s*$", row.get("ac", ""), re.I)
        if head:
            proof = row.get("test", "").strip()
            if not proof or proof.lower() in ("run", "manual"):
                proof = row.get("check", "").strip() or proof
            out.append((head.group(1).lower(), row.get("criterion", "").strip(), proof))
    for line in legacy.splitlines():
        head = re.match(r"^\s*[-*]\s*\**AC\s*(\d+[a-z]?)\s*:?\**:?\s*(.*)$", line, re.I)
        if head and not line.strip().startswith("|"):
            out.append((head.group(1).lower(), head.group(2).strip(), ""))
    for row in table(block):
        head = re.match(r"\s*Check\s+(\d+[a-z]?)\s*:?\s*(.*)", row.get("check", ""), re.I)
        if head:
            proof = row.get("test", "").strip()
            if not proof or proof.lower() == "run":
                how = next((v for k, v in row.items() if k.startswith("how")), "")
                proof = how or proof
            out.append((head.group(1).lower(), head.group(2).strip(), proof))
    for line in block.splitlines():
        head = re.match(r"^\s*[-*]\s*Check\s+(\d+[a-z]?)\s*:\s*([^—\-:]+?)\s*(?:[—:-]+\s*(.*))?$", line, re.I)
        if head and not line.strip().startswith("|"):
            out.append((head.group(1).lower(), head.group(2).strip(), (head.group(3) or "").strip()))
    return out


def coverage(requirements, plan):
    """The Coverage table and the problems it finds: checks no milestone claims, claims of checks that do
    not exist, and bare claims of checks that requirements.md splits into lettered parts."""
    milestones, steps = plan["milestones"], plan["steps"]
    checks = requirement_checks(requirements)
    problems = []
    seen = set()
    for token, _, _ in checks:
        if token in seen:
            problems.append({"where": f"Check {token}", "problem": "requirements.md has two checks with this ID"})
        seen.add(token)
    known = {t for t, _, _ in checks}
    split = {str(number(t)) for t in known if not t.isdigit()}
    for mid, m in sorted(milestones.items(), key=lambda kv: sort_key(kv[0])):
        for c in sorted(m["claims"], key=by_number):
            if c in split and c not in known:
                parts = ", ".join(sorted((t for t in known if str(number(t)) == c and t != c), key=by_number))
                problems.append({"where": mid, "problem": f"claims Check {c}, which requirements.md splits into {parts}: "
                                                          "claim the parts it completes"})
            elif c not in known:
                problems.append({"where": mid, "problem": f"claims Check {c}, which requirements.md does not have"})
    for pid, phase in sorted(plan["phases"].items(), key=lambda kv: phase_number(kv[0])):
        for t in sorted(set(tokens(phase["checkpoint"])), key=by_number):
            if t in known:
                continue
            if t in split:
                parts = ", ".join(sorted((k for k in known if str(number(k)) == t), key=by_number))
                problems.append({"where": pid, "problem": f"checkpoint names Check {t}, which requirements.md splits "
                                                          f"into {parts}: name the parts this phase proves"})
            else:
                problems.append({"where": pid, "problem": f"checkpoint names Check {t}, which requirements.md does not have"})
    rows = ["| Check | Milestone and steps | Proof | Gap |", "|---|---|---|---|"]
    serving_of = {}
    for token, name, proof in checks:
        serving = sorted((mid for mid, m in milestones.items() if token in m["claims"]
                          or (token.isdigit() and any(re.fullmatch(token + r"[a-z]", c) for c in m["claims"]))),
                         key=sort_key)
        where = []
        for mid in serving:
            named = [str(i) for i, s in enumerate(steps.get(mid, []), 1)
                     if re.search(rf"\bcheck\s+{re.escape(token)}\b", s, re.I)]
            where.append(f"{mid} step{'s' if len(named) > 1 else ''} {', '.join(named)}" if named else mid)
        serving_of[token] = serving
        if not serving:
            problems.append({"where": f"Check {token}", "problem": "no milestone claims it"})
        proof_cell = proof.replace("|", "\\|")
        rows.append(f"| Check {token}: {name} | {'; '.join(where) or '-'} | {proof_cell} | "
                    f"{'' if serving else 'no milestone claims it'} |")
    if section(plan["text"], "Coverage").strip():
        problems += reviewed_coverage(plan["text"], serving_of)
    return "\n".join(rows), problems


def reviewed_coverage(text, serving_of):
    """An existing Coverage table is the reviewed record: it is checked, never rewritten. Every check
    needs a row naming each milestone that claims it, and no row may show an open gap."""
    problems, rows = [], {}
    for row in table(section(text, "Coverage")):
        head = re.match(r"\s*(?:Check|AC)\s*(\d+[a-z]?)", row.get("check", ""), re.I)
        if head:
            rows[head.group(1).lower()] = row
    for token, serving in serving_of.items():
        row = rows.pop(token, None)
        if row is None:
            problems.append({"where": f"Check {token}", "problem": "the Coverage table has no row for it (add the row, "
                                                                   "or delete the Coverage section to have it written)"})
            continue
        named = " ".join(v for k, v in row.items() if k != "check")
        missing = [m for m in serving if not re.search(rf"\b{re.escape(m)}\b", named)]
        if missing:
            problems.append({"where": f"Check {token}", "problem": "the Coverage row does not name %s, which claims it"
                                                                   % ", ".join(missing)})
        if row.get("gap", "").strip() and row.get("gap", "").strip() not in ("-", "none"):
            problems.append({"where": f"Check {token}", "problem": "the Coverage table shows an open gap: "
                                                                   + row["gap"].strip()})
    for token in rows:
        problems.append({"where": f"Check {token}", "problem": "the Coverage table has a row for a check "
                                                               "requirements.md does not have"})
    return problems


def replace_section(raw, title, body, before=None):
    block = f"## {title}\n\n{body}\n\n"
    if re.search(rf"^## {re.escape(title)}\s*$", raw, re.M):
        return re.sub(rf"^## {re.escape(title)}\s*$.*?(?=^## |\Z)", lambda _: block, raw, count=1, flags=re.M | re.S)
    if before and re.search(rf"^## {re.escape(before)}\s*$", raw, re.M):
        return re.sub(rf"^## {re.escape(before)}\s*$", lambda m: block + m.group(0), raw, count=1, flags=re.M)
    return raw.rstrip() + "\n\n" + block


def leading_ids(progress, title):
    """Milestone IDs that lead an item of a progress.md section: "- P1-M1: ..." or "1. P1-M1 ...". An ID
    mentioned later in the item ("next is P1-M2") does not count."""
    if not progress or not Path(progress).is_file():
        return set()
    block = section(strip(Path(progress).read_text(encoding="utf-8"))[0], title)
    return set(re.findall(r"^\s*(?:[-*]|\d+\.)\s*\**(P\d+-M\d+)\b", block, re.M))


def checkpoint_items(progress):
    """The last Checkpoints item for each phase: {"P1": "checkpoint passed 2026-12-14, ..."}."""
    if not progress or not Path(progress).is_file():
        return {}
    block = section(strip(Path(progress).read_text(encoding="utf-8"))[0], "Checkpoints")
    items = {}
    for pid, rest in re.findall(r"^\s*(?:[-*]|\d+\.)\s*\**(P\d+)\b(?!-)[*:\s]*(.*)$", block, re.M):
        items[pid] = rest
    return items


def passed_phases(progress, phases, milestones, done):
    """Phases whose checkpoint has passed for the plan as it stands: the phase's last Checkpoints item
    says "checkpoint passed" (not failed), and every milestone the phase has now is done. A pass recorded
    before the phase's work was replaced does not count while the replacement is unfinished."""
    out = set()
    for pid, rest in checkpoint_items(progress).items():
        said = rest.lower()
        if "checkpoint passed" not in said or "fail" in said or pid not in phases:
            continue
        members = [m for m in milestones if m.startswith(pid + "-")]
        if members and all(m in done for m in members):
            out.add(pid)
    return out


def statuses(phases, milestones, computed, done, blocked, passed=frozenset()):
    """done; blocked (a recorded blocker); outline (its phase is not detailed yet); can start (in the
    current phase, the first whose checkpoint has not passed, in its earliest unfinished wave, with
    every need done); waiting. A later phase waits for the earlier checkpoints even when it is detailed."""
    done = done & set(milestones)
    out = {}
    pending = sorted(phase_number(p) for p in phases if p not in passed)
    current = pending[0] if pending else None
    first_wave = None
    for wave in computed:
        if sort_key(wave[0])[0] == current and any(m not in done for m in wave):
            first_wave = set(wave)
            break
    for mid, m in milestones.items():
        if mid in done:
            out[mid] = "done"
        elif mid in blocked:
            out[mid] = "blocked"
        elif phases.get(mid.split("-")[0], {}).get("detail") != "detailed":
            out[mid] = "outline"
        elif first_wave and mid in first_wave and all(n in done for n in m["needs"]):
            out[mid] = "can start"
        else:
            out[mid] = "waiting"
    return out


# ---- the drawing and the page share one set of tokens: brahma's dye colours as quiet accents
ACCENTS = ["#2F4A7A", "#5B6B2F", "#A8751A", "#A8322A", "#1E6B6B", "#8A4B2A"]
ACCENTS_DARK = ["#8EA6D6", "#A9BB76", "#E0B45A", "#E58A7E", "#6FC0BE", "#D39B78"]
SANS = "'Segoe UI', system-ui, -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
CARD_W, CARD_H, COL_W, LANE_LABEL, ROW_H = 224, 66, 262, 200, 84
GOAL_CHARS, GOAL_LINES = 26, 4
SVG_STYLE = (
    "<style>"
    "svg{font-family:" + SANS + "}"
    ".lane{fill:var(--lane,#F4F1EA)}.wave{font-size:11.5px;font-weight:600;fill:var(--muted,#6B645C);letter-spacing:.02em}"
    ".pid{font-size:15px;font-weight:700}.goal{font-size:12px;fill:var(--muted,#6B645C)}"
    ".card{fill:var(--card,#FFFFFF);stroke:var(--line,#DDD6CA);stroke-width:1}"
    ".card.outline{stroke-dasharray:4 3;fill:var(--lane,#F4F1EA)}"
    ".mid{font-family:" + MONO + ";font-size:11px;fill:var(--muted,#6B645C)}"
    ".oc{font-size:12.5px;font-weight:600;fill:var(--ink,#1F1B16)}.oc.outline{fill:var(--muted,#6B645C);font-weight:500}"
    ".needs{stroke:var(--edge,#A39A8E);stroke-width:1.2;fill:none}"
    ".uses{stroke:var(--edge,#A39A8E);stroke-width:1.2;fill:none;stroke-dasharray:3 3}"
    ".tip{fill:var(--edge,#A39A8E)}"
    ".dot-done{fill:var(--ok,#3F7D4E)}.dot-can{fill:var(--card,#fff);stroke:var(--go,#2F4A7A);stroke-width:2}"
    ".dot-wait{fill:var(--card,#fff);stroke:var(--edge,#A39A8E);stroke-width:1.4}"
    "</style>")


def wrap(text, width=30, lines=2):
    words, out, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            out.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][: width - 1].rstrip() + "…"
    return out


def text_el(x, y, s, cls, anchor="start", fill=None):
    color = f' fill="{fill}"' if fill else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}"{color}>{escape(s)}</text>'


def draw(phases, milestones, computed, title, framed=True, status=None):
    """A roadmap: one lane per phase, milestones as cards in their wave's column, needs as solid lines and
    uses-if-present as dashed ones. framed=False leaves out the title, for the page, which has its own."""
    status = status or {}
    wave_of = {}  # the wave within its phase, since phases run one after another
    first = {}
    for i, w in enumerate(computed):
        phase = sort_key(w[0])[0]
        first.setdefault(phase, i)
        for m in w:
            wave_of[m] = i - first[phase]
    columns = max(list(wave_of.values()) + [0]) + 1
    top = 64 if framed else 28
    col0 = LANE_LABEL + 24
    spots, lanes, y = {}, [], top + 22
    for k, pid in enumerate(sorted(phases, key=phase_number)):
        per_col = {}
        for m in sorted([m for m in milestones if m.startswith(pid + "-")], key=sort_key):
            per_col.setdefault(wave_of.get(m, 0), []).append(m)
        depth = max([len(v) for v in per_col.values()] or [1])
        goal_lines = len(wrap(phases[pid]["goal"], GOAL_CHARS, GOAL_LINES))
        height = max(18 + depth * ROW_H, 44 + goal_lines * 16)
        for col, ms in per_col.items():
            for j, m in enumerate(ms):
                spots[m] = (col0 + col * COL_W, y + 12 + j * ROW_H)
        lanes.append((pid, y, height, ACCENTS[k % len(ACCENTS)]))
        y += height + 10
    width = col0 + columns * COL_W
    height = y + 8
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
           f'role="img" aria-label="{attr(title)}: roadmap of phases and milestones">', SVG_STYLE]
    if framed:
        out.append(f'<rect width="{width}" height="{height}" fill="var(--bg,#FAFAF7)"/>')
        out.append(f'<text x="16" y="34" style="font-size:20px;font-weight:600" fill="var(--ink,#1F1B16)">'
                   f'{escape(title)}</text>')
    for i in range(columns):
        out.append(text_el(col0 + i * COL_W + 4, top + 10, f"Wave {i + 1}" if i else "Wave 1 of each phase", "wave"))
    for pid, y0, h, color in lanes:
        out.append(f'<rect x="0" y="{y0}" width="{width}" height="{h}" rx="10" class="lane"/>')
        out.append(text_el(16, y0 + 26, pid, "pid", fill=color))
        out.append(text_el(52, y0 + 26, phases[pid]["detail"], "goal"))
        for n, line in enumerate(wrap(phases[pid]["goal"], GOAL_CHARS, GOAL_LINES)):
            out.append(text_el(16, y0 + 46 + n * 16, line, "goal"))
    for mid, m in milestones.items():
        if mid not in spots:
            continue
        x2, y2 = spots[mid]
        for kind in ("needs", "uses"):
            for dep in m[kind]:
                if dep not in spots:
                    continue
                x1, y1 = spots[dep]
                sy, ey = y1 + CARD_H / 2, y2 + CARD_H / 2
                if sort_key(dep)[0] != sort_key(mid)[0]:  # from an earlier phase: down into this lane
                    sx, ex, top_y = x1 + CARD_W / 2, x2 + 40, y2 - 1
                    path = f"M{sx} {y1 + CARD_H} C{sx} {top_y - 24} {ex} {y1 + CARD_H + 24} {ex} {top_y - 7}"
                    out.append(f'<path d="{path}" class="{kind}"/>')
                    out.append(f'<polygon points="{ex},{top_y} {ex - 3.5},{top_y - 7} {ex + 3.5},{top_y - 7}" class="tip"/>')
                    continue
                if x1 == x2:
                    path = f"M{x1} {sy} C{x1 - 22} {sy} {x2 - 22} {ey} {x2 - 7} {ey}"
                else:
                    sx, ex = x1 + CARD_W, x2 - 7
                    mx = (sx + ex) / 2
                    path = f"M{sx} {sy} C{mx} {sy} {mx} {ey} {ex} {ey}"
                out.append(f'<path d="{path}" class="{kind}"/>')
                out.append(f'<polygon points="{x2 - 1},{ey} {x2 - 8},{ey - 3.5} {x2 - 8},{ey + 3.5}" class="tip"/>')
    for pid, y0, h, color in lanes:
        outline = phases[pid]["detail"] != "detailed"
        for mid in sorted([m for m in milestones if m.startswith(pid + "-") and m in spots], key=sort_key):
            x, yy = spots[mid]
            m = milestones[mid]
            st = status.get(mid, "outline" if outline else "waiting")
            dot = {"done": "dot-done", "can start": "dot-can"}.get(st, "dot-wait")
            out.append(f'<rect x="{x}" y="{yy}" width="{CARD_W}" height="{CARD_H}" rx="8" '
                       f'class="card{" outline" if outline else ""}"/>')
            out.append(f'<circle cx="{x + 14}" cy="{yy + 16}" r="4" class="{dot}"/>')
            label = mid + (f"  ·  {m['size'].upper()}" if m["size"] else "")
            out.append(text_el(x + 26, yy + 20, label, "mid"))
            for n, line in enumerate(wrap(m["outcome"], 32, 2)):
                out.append(text_el(x + 14, yy + 40 + n * 16, line, "oc outline" if outline else "oc"))
    out.append("</svg>")
    return "\n".join(out) + "\n"


# ---- the page: the plan as one self-contained HTML document, for an artifact or a browser
PAGE_CSS = """
:root{color-scheme:light dark;--bg:light-dark(#FAFAF7,#14120F);--card:light-dark(#FFFFFF,#1D1A16);--lane:light-dark(#F4F1EA,#1A1814);
--ink:light-dark(#1F1B16,#EDE7DC);--muted:light-dark(#6B645C,#A39A8E);--line:light-dark(#E4DED3,#34302A);--edge:light-dark(#A39A8E,#6F675D);
--go:light-dark(#2F4A7A,#8EA6D6);--bad:light-dark(#A8322A,#E58A7E);--ok:light-dark(#3F7D4E,#7CC28E);--gilt:#B08A3E}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 'Segoe UI',system-ui,-apple-system,BlinkMacSystemFont,Helvetica,Arial,sans-serif;overflow-x:clip}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.wrap{max-width:1180px;margin:0 auto;padding:clamp(20px,4vw,44px) max(4vw,16px) 56px}
.eyebrow{display:flex;gap:8px;align-items:center;font-size:13px;color:var(--muted)}
.eyebrow b{width:8px;height:8px;border-radius:2px;background:var(--gilt);display:inline-block}
h1{font-size:clamp(28px,4vw,38px);line-height:1.1;font-weight:650;letter-spacing:-.015em;margin:10px 0 8px}
.sub{color:var(--muted);margin:0;max-width:75ch}.rule{margin-top:6px;font-size:14px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:1px;background:var(--line);border:1px solid var(--line);
border-radius:12px;overflow:hidden;margin:26px 0 14px}
.stats div{background:var(--card);padding:14px 16px}.stats span{display:block;font-size:13px;color:var(--muted)}
.stats strong{display:block;font-size:26px;font-weight:650;line-height:1.2;margin-top:2px}.stats .ids{font-size:15px;font-weight:600;margin-top:8px}
.bar{display:flex;gap:4px;height:8px;margin-bottom:30px}.bar i{display:block;border-radius:4px;background:var(--line);position:relative;overflow:hidden}
.bar i em{position:absolute;inset:0 auto 0 0;background:var(--c)}
h2{font-size:17px;font-weight:650;margin:34px 0 12px}
.scroll{overflow-x:auto;border:1px solid var(--line);border-radius:12px;background:var(--card);padding:12px}
.scroll svg{display:block;max-width:none;height:auto}
.phase{border:1px solid var(--line);border-radius:12px;background:var(--card);margin-bottom:16px;overflow:hidden}
.ph-head{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:4px 14px;align-items:baseline;padding:16px 18px;border-bottom:1px solid var(--line)}
.chip{font-size:12.5px;font-weight:700;color:var(--c);border:1px solid var(--c);border-radius:6px;padding:1px 7px}
.ph-head h3{margin:0;font-size:16px;font-weight:600;line-height:1.35}
.meta{font-size:13px;color:var(--muted);white-space:nowrap}
.ph-head p{grid-column:2/4;margin:0;font-size:13.5px;color:var(--muted)}
.row{border-top:1px solid var(--line)}.row:first-of-type{border-top:0}
summary{display:grid;grid-template-columns:20px 64px minmax(0,1fr) 150px 92px;gap:10px;align-items:center;padding:11px 18px;cursor:pointer;list-style:none;min-height:44px}
summary::-webkit-details-marker{display:none}
summary:hover{background:var(--lane)}summary:focus-visible{outline:2px solid var(--go);outline-offset:-2px}
.dot{width:10px;height:10px;border-radius:50%;border:1.6px solid var(--edge);background:var(--card)}
.dot.done{background:var(--ok);border-color:var(--ok)}.dot.blocked{border-color:var(--bad);background:var(--bad)}.dot.can{border:2.4px solid var(--go)}.dot.outline{border-style:dashed}
.id{font-size:12.5px;color:var(--muted)}.oc{font-weight:550}.facts{font-size:12.5px;color:var(--muted)}
.st{font-size:12px;font-weight:600;text-align:right;color:var(--muted)}.st.can{color:var(--go)}.st.done{color:var(--ok)}.st.blocked{color:var(--bad)}
.body{padding:0 18px 14px 112px;font-size:14px}.body p{margin:0 0 6px;color:var(--muted)}.body ol{margin:0;padding-left:18px}
.body li{margin:3px 0}
.legend{display:flex;flex-wrap:wrap;gap:8px 22px;margin-top:24px;font-size:13px;color:var(--muted)}
.legend span{display:inline-flex;align-items:center;gap:8px}
.draft{margin:18px 0 0;padding:12px 16px;border:1px solid var(--gilt);border-left-width:4px;border-radius:10px;background:var(--card);font-size:14.5px;max-width:75ch}
.draft strong{color:var(--gilt)}
@media(max-width:720px){summary{grid-template-columns:20px minmax(0,1fr) auto}summary .id{grid-column:2}summary .oc{grid-column:2/4}
summary .facts{grid-column:2/4}summary .st{grid-row:1;grid-column:3}.body{padding-left:48px}.ph-head{grid-template-columns:auto minmax(0,1fr)}
.ph-head .meta{grid-column:2}.ph-head p{grid-column:1/3}}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]) .chip,:root:not([data-theme=light]) .bar em{filter:brightness(1.6)}}
:root[data-theme=dark] .chip,:root[data-theme=dark] .bar em{filter:brightness(1.6)}
"""


def page(plan, computed, title, status, draft=False):
    esc = escape
    phases, milestones, steps, text = plan["phases"], plan["milestones"], plan["steps"], plan["text"]
    ready = sorted([m for m, st in status.items() if st == "can start"], key=sort_key)
    drawing = draw(phases, milestones, computed, title, framed=False, status=status)
    size = re.search(r"^Plan size:\s*(.+)$", text, re.M)
    rule = re.search(r"^Release rule:\s*(.+)$", text, re.M)
    n_done = sum(1 for st in status.values() if st == "done")
    search = (f"The plan for {title}: a roadmap of phases and milestones with their dependencies, status and steps, "
              f"and what can start now. A project plan and dependency view, like a Gantt chart without dates.")
    bars, blocks = [], []
    for k, pid in enumerate(sorted(phases, key=phase_number)):
        ph, color = phases[pid], ACCENTS[k % len(ACCENTS)]
        members = sorted([m for m in milestones if m.startswith(pid + "-")], key=sort_key)
        finished = sum(1 for m in members if status[m] == "done")
        share = 100 * finished / len(members) if members else 0
        bars.append(f'<i style="flex:{max(len(members), 1)};--c:{color}" title="{attr(pid)}: {finished} of {len(members)} done">'
                    f'<em style="width:{share:.0f}%"></em></i>')
        rows = []
        for mid in members:
            m, st = milestones[mid], status[mid]
            facts = []
            if m["needs"]:
                facts.append("needs " + ", ".join(m["needs"]))
            if m["uses"]:
                facts.append("uses " + ", ".join(m["uses"]))
            if m["claims"]:
                facts.append("checks " + ", ".join(sorted(m["claims"], key=lambda c: (int(re.match(r"\d+", c).group()), c))))
            if m["size"]:
                facts.append(m["size"].upper())
            listed = "".join(f"<li>{esc(x)}</li>" for x in steps.get(mid, []))
            body = (f"<ol>{listed}</ol>" if listed else "<p>Steps are written when this phase is reached.</p>")
            if m["parallel"] == "no":
                body = "<p>Runs on its own in its wave.</p>" + body
            cls = {"done": "done", "can start": "can", "outline": "outline", "blocked": "blocked"}.get(st, "")
            rows.append(f'<details class="row" id="{attr(mid)}"><summary><i class="dot {cls}"></i>'
                        f'<span class="id mono">{esc(mid)}</span><span class="oc">{esc(m["outcome"])}</span>'
                        f'<span class="facts">{esc(" · ".join(facts))}</span><span class="st {cls}">{esc(st)}</span>'
                        f'</summary><div class="body">{body}</div></details>')
        detail = "Detailed" if ph["detail"] == "detailed" else "Outline"
        blocks.append(f'<section class="phase" style="--c:{color}"><div class="ph-head"><span class="chip">{esc(pid)}</span>'
                      f'<h3>{esc(ph["goal"])}</h3><span class="meta">{detail} · {finished} of {len(members)} done</span>'
                      f'<p>Done when: {esc(ph["checkpoint"])}</p></div>{"".join(rows)}</section>')
    sub = esc(size.group(1)[:1].upper() + size.group(1)[1:]) if size else ""
    rule_html = f'<p class="sub rule">{esc(rule.group(1))}</p>' if rule else ""
    if draft and n_done:  # a revision or the next phase drafted on top of approved, partly built work
        banner = ('<p class="draft" role="note"><strong>Draft: the changes on this page await your approval.</strong> '
                  'Milestones marked done stay done. This page is redrawn under the same link as the plan changes.</p>')
    elif draft:
        banner = ('<p class="draft" role="note"><strong>Draft, awaiting your approval.</strong> Nothing here is approved or '
                  'built yet. This page is redrawn under the same link as the plan changes.</p>')
    else:
        banner = ""
    ready_label = "Can start once approved" if draft else "Can start now"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="claude:search" content="{attr(search)}">
<style>{PAGE_CSS}</style></head><body><div class="wrap">
<div class="eyebrow"><b></b>brahma plan{" · draft" if draft else ""}</div>
<h1>{esc(title)}</h1><p class="sub">{sub}</p>{rule_html}{banner}
<div class="stats"><div><span>Phases</span><strong>{len(phases)}</strong></div>
<div><span>Milestones</span><strong>{n_done} / {len(milestones)}</strong></div>
<div><span>Waves</span><strong>{len(computed)}</strong></div>
<div><span>{ready_label}</span><div class="ids mono">{esc(", ".join(ready) or "nothing")}</div></div></div>
<div class="bar" aria-label="Progress by phase">{"".join(bars)}</div>
<h2>Roadmap</h2><div class="scroll">{drawing}</div>
<div class="legend"><span><i class="dot can"></i>can start</span><span><i class="dot"></i>waiting</span>
<span><i class="dot outline"></i>outline phase</span><span><i class="dot blocked"></i>blocked</span><span><i class="dot done"></i>done</span>
<span>solid line: needs · dashed: uses if present</span></div>
<h2>Phases</h2>{"".join(blocks)}
</div></body></html>
"""

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--previous", help="the plan this one revises: renumbered, reused or unretired IDs fail")
    parser.add_argument("--requirements", help="requirements.md: coverage problems fail; with --write, the Coverage table")
    parser.add_argument("--progress", help="progress.md: statuses for the page (IDs leading Done and Blocked items)")
    parser.add_argument("--write", action="store_true", help="when every check passes: rewrite Waves and Coverage, write plan.svg")
    parser.add_argument("--html", help="with --write: also write the plan as one self-contained HTML page here")
    parser.add_argument("--draft", action="store_true", help="with --html: mark the page as a draft awaiting approval")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.draft and not (args.write and args.html):
        parser.error("--draft needs --write and --html: it marks the page those write")
    path = Path(args.plan)
    if not path.is_file():
        print(f"plan_check.py: {path} not found", file=sys.stderr)
        return 2
    report, plan = check(path, args.previous)
    block = None
    if args.requirements:
        block, gaps = coverage(args.requirements, plan)
        report["problems"] += gaps
    if args.write and not report["problems"]:
        raw = replace_section(plan["raw"], "Waves", "| Wave | Milestones |\n|---|---|\n" + "\n".join(
            f"| {i} | {', '.join(w)} |" for i, w in enumerate(report["waves"], 1)), before="Steps")
        if block and not section(plan["text"], "Coverage").strip():
            raw = replace_section(raw, "Coverage", block)  # written once; afterwards it is checked, not rewritten
        write_file(path, raw)
        plan = parse(path)
        title = re.sub(r"^#\s*", "", raw.splitlines()[0]) if raw.strip() else "plan"
        done = leading_ids(args.progress, "Done")
        status = statuses(plan["phases"], plan["milestones"], report["waves"], done, leading_ids(args.progress, "Blocked"),
                          passed_phases(args.progress, plan["phases"], plan["milestones"], done))
        svg = path.with_suffix(".svg")
        write_file(svg, draw(plan["phases"], plan["milestones"], report["waves"], title, status=status))
        report["svg"] = str(svg)
        if args.html:
            write_file(args.html, page(plan, report["waves"], title, status, draft=args.draft))
            report["html"] = str(args.html)
    elif args.write:
        report["written"] = "nothing: fix the problems first"
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        for p in report["problems"]:
            print(f"FAIL {p['where']}: {p['problem']}")
        for w in report["warnings"]:
            print(f"WARN {w['where']}: {w['warning']}")
        print(f"{report['phases']} phases, {report['milestones']} milestones, {len(report['waves'])} waves; "
              f"{len(report['problems'])} problems" + ("; nothing written" if args.write and report["problems"] else ""))
    return 1 if report["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
