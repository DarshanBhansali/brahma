#!/usr/bin/env python3
"""Check a research.md against what was actually captured before it is shown.

Usage:
    python -I research_check.py --research <spec dir>/research.md --captures <spec dir>/captures
                                [--results <spec dir>/results] [--claims <spec dir>/claims.json]
                                [--repo <repo>] [--reader <spec dir>/reader_<n>.json]

Reads every batch index.json under --captures and checks:
  - "## Decision" has a **Recommendation:**, a **Confidence:** of high, medium or low, a
    **Runner-up:**, a **Strongest case against:**, a **What would change it:**, a
    **Holds for:** and an **Adopt:** line, each filled in;
  - "## Problem and frame" fills in **Scope:**, **Scale:** and **Timeline:** (a value or
    "unknown");
  - "## Options" names "Do nothing";
  - "## Plan of action" has numbered steps, each with a Done when and a citation ([n] or [Ln]) unless
    tagged decision, rollout or scheduled; at least one gate step with an If it fails (or a
    **No gate:** line); and a **Not doing:** line;
  - every "Crux n" listed under "## Cruxes" has a row in "## Evidence by crux", and every row
    has a Valid until date (YYYY-MM-DD);
  - every source in "## Sources" starts with a kind tag ([peer-reviewed], [preprint],
    [official-docs], [org-engineering-blog], [vendor], [personal-blog], [forum], [code])
    and names a URL, a DOI or an arXiv id;
  - each source was fetched: at least one of its identifiers is a captured URL, or appears
    in a captured URL or captured body (PDF bytes included), so a paper cited by DOI whose
    arXiv page was read passes; nothing is cited from memory;
  - every entry of "## In-house evidence" (`L1. <path>:<first>-<last> "<quote>"`) names a
    file under --repo (or an absolute path) whose lines hold the quote, whitespace aside;
  - every [n] and [Ln] in the text has an entry, and every source is cited somewhere;
  - a frame whose **Problem:** is unknown has a What would change it that says when doing
    nothing wins;
  - every "strong" row of "Evidence by crux" has at least two distinct sources ([n] or [Ln]),
    at least two of them read in full (a ';'-part of its Read in full cell that says no, not,
    abstract, partial, snippet, page, landing or listing marks the refs it names, or all of
    them), an Agree or conflict cell that does not start with "conflict", and does not rest
    only on vendor, personal-blog or forum sources;
  - with --results (the researchers' saved returns), every source of a "strong" row that a
    researcher recorded was recorded with read "full";
  - with --claims (the claim checker's return), no claim was refuted, and every "strong" row
    has at least two of its sources admitted for that crux;
  - with --reader (the last reader check's return), the reader could act: can_act is true and no gap
    blocks acting; a missing or malformed file fails;
  - every row of the "## Open source" table has a Maturity of production, small-maintained,
    demo-tutorial, hobby or abandoned and a Legitimacy of ok, suspicious or unconfirmed, and
    every project on the "**Adopt:**" line is in that table as production and ok, with a Runtime
    support cell starting yes, meets or any and a Security cell starting none or no open advisory.

Tables are read by header, so column order may change. An older research.md with "Evidence by
requirement" is read the same way.

Prints a JSON report and exits 0 when clean, 1 when anything but "uncited" or
"no_researcher_record" is found, 2 when a file cannot be read.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

URL = re.compile(r"https?://[^\s<>\"')\]]+")
DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>\])]+", re.I)
ARXIV = re.compile(r"(?:arxiv[:\s]*|arxiv\.org/(?:abs|pdf|html)/)(\d{4}\.\d{4,5})(?:v\d+)?", re.I)
TEXT_TYPES = (".json", ".html", ".xml", ".txt", ".md")
KINDS = ("peer-reviewed", "preprint", "official-docs", "org-engineering-blog", "vendor", "personal-blog",
         "forum", "code")
WEAK_KINDS = {"vendor", "personal-blog", "forum"}
MATURITY = ("production", "small-maintained", "demo-tutorial", "hobby", "abandoned")
LEGITIMACY = ("ok", "suspicious", "unconfirmed")
CONFIDENCE = ("high", "medium", "low")
DECISION_LINES = ("Recommendation", "Confidence", "Runner-up", "Strongest case against", "What would change it",
                  "Holds for", "Adopt")
FRAME_LINES = ("Scope", "Scale", "Timeline")
NOT_READ = re.compile(r"\b(no|not|abstracts?|partial|snippets?|page|landing|listing)\b", re.I)
IN_HOUSE = re.compile(r'^\s*(L\d+)\.\s*`?(.+?):(\d+)(?:-(\d+))?`?\s+"(.+)"\s*$')
REF = re.compile(r"\b(L?\d+)\b")
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


def norm_url(url):
    url = url.rstrip(".,;:")
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = parts.path.rstrip("/")
    return f"{host}{path}" + (f"?{parts.query}" if parts.query else "")


def norm_doi(doi):
    return doi.rstrip(".,;:").lower()


def section(text, title):
    match = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return match.group(1) if match else ""


def labelled(block, label):
    """The text after **label:**, up to the next bold label or heading; None when the label is absent."""
    match = re.search(rf"\*\*{re.escape(label)}:\*\*(.*?)(?=^\s*(?:[-*]\s*)?\*\*[A-Z][^*\n]*:\*\*|^#|\Z)",
                      block, re.M | re.S)
    if not match:
        return None
    return re.sub(r"<!--.*?-->", "", match.group(1), flags=re.S).strip()


def evidence_block(text):
    return section(text, "Evidence by crux") or section(text, "Evidence by requirement")


def table_rows(block):
    rows = []
    for line in block.splitlines():
        line = line.strip()
        if line.startswith("|") and not re.fullmatch(r"\|[\s|:-]+\|?", line):
            rows.append([c.strip() for c in line.strip("|").split("|")])
    return rows


def columns(header, *names):
    lowered = [h.lower() for h in header]
    return [lowered.index(name) if name in lowered else None for name in names]


def read_captures(folder):
    urls, haystack = set(), []
    for index in Path(folder).rglob("index.json"):
        for entry in json.loads(index.read_text(encoding="utf-8")):
            if entry.get("status") != "captured":
                continue
            urls.add(norm_url(entry["url"]))
            haystack.append(entry["url"].lower())
            for key in ("text", "body"):
                name = entry.get(key)
                path = index.parent / name if name else None
                if not path or not path.is_file():
                    continue
                if path.suffix in TEXT_TYPES:
                    haystack.append(path.read_text(encoding="utf-8", errors="replace").lower())
                elif path.suffix == ".pdf":
                    haystack.append(path.read_bytes().decode("latin-1").lower())
    return urls, "\n".join(haystack)


def read_results(folder):
    """url or doi -> set of `read` values the researchers recorded."""
    records = {}
    for path in Path(folder).rglob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        for source in (data.get("sources") or []) if isinstance(data, dict) else []:
            read = str(source.get("read", "")).lower()
            for key in (source.get("url"), source.get("doi")):
                if key:
                    ident = norm_doi(key) if DOI.fullmatch(str(key).strip()) else norm_url(str(key))
                    records.setdefault(ident, set()).add(read)
    return records


def parse_sources(text):
    sources = {}
    for match in re.finditer(r"^\s*(\d+)\.\s*(.*)$", section(text, "Sources"), re.M):
        sources[int(match.group(1))] = match.group(2)
    return sources


def parse_in_house(text):
    entries, malformed = {}, []
    for line in section(text, "In-house evidence").splitlines():
        if not re.match(r"^\s*L\d+\.", line):
            continue
        match = IN_HOUSE.match(line)
        if not match:
            malformed.append(line.strip()[:80])
            continue
        ref, path, first, last, quote = match.groups()
        entries[ref] = {"path": path, "first": int(first), "last": int(last or first), "quote": quote}
    return entries, malformed


def squash(text):
    return re.sub(r"\s+", " ", text).strip().lower()


def in_house_problems(entries, malformed, repo):
    problems = [{"entry": line, "problem": 'not of the form L1. <path>:<first>-<last> "<quote>"'} for line in malformed]
    for ref, entry in sorted(entries.items()):
        path = Path(entry["path"])
        path = path if path.is_absolute() else Path(repo) / path
        if not path.is_file():
            problems.append({"entry": ref, "problem": f"{entry['path']} is not a file"})
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        if not 1 <= entry["first"] <= entry["last"] <= len(lines):
            problems.append({"entry": ref, "problem": f"lines {entry['first']}-{entry['last']} are outside the file"})
            continue
        if squash(entry["quote"]) not in squash(" ".join(lines[entry["first"] - 1:entry["last"]])):
            problems.append({"entry": ref, "problem": "the quote is not in those lines"})
    return problems


def kind_of(entry):
    match = re.match(r"\[([a-z-]+)\]", entry.strip())
    return match.group(1) if match and match.group(1) in KINDS else None


def cited_refs(text):
    body = re.split(r"^## (?:Sources|In-house evidence)\s*$", text, flags=re.M)[0]
    numbers, locals_ = set(), set()
    for group in re.findall(r"\[((?:L?\d+)(?:\s*[,–-]\s*L?\d+)*)\]", body):
        for part in re.split(r"\s*,\s*", group):
            if part.startswith("L"):
                locals_.add(part)
                continue
            bounds = re.split(r"\s*[–-]\s*", part)
            if len(bounds) == 2:
                numbers.update(range(int(bounds[0]), int(bounds[1]) + 1))
            else:
                numbers.add(int(bounds[0]))
    return numbers, locals_


def identifiers(entry):
    return ([("url", norm_url(u)) for u in URL.findall(entry)]
            + [("doi", norm_doi(d)) for d in DOI.findall(entry)]
            + [("arxiv", a) for a in ARXIV.findall(entry)])


def row_refs(cell):
    """Sources in an evidence cell: numbers and L refs."""
    refs = set(REF.findall(cell))
    return sorted(r for r in refs if r.startswith("L")), sorted({int(r) for r in refs if not r.startswith("L")})


def read_claims(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data.get("claims", []) if isinstance(data, dict) else []


def crux_of(cell):
    match = re.search(r"\bCrux (\d+)\b", cell)
    return f"Crux {match.group(1)}" if match else None


def unread_refs(cell, refs):
    """Refs a Read-in-full cell marks as not read in full. A ';'-separated part with an unread word covers
    the refs it names ("19 abstract only"), or every ref when it names none ("abstract only")."""
    unread = set()
    for part in cell.split(";"):
        if not NOT_READ.search(part):
            continue
        named = {r for r in REF.findall(part)} & set(refs)
        unread |= named or set(refs)
    return unread


def strength_problems(text, sources, records, claims):
    problems, missing_records, dates = [], [], []
    rows = table_rows(evidence_block(text))
    if not rows:
        return problems, missing_records, dates
    col_sources, col_read, col_strength, col_valid, col_agree = columns(
        rows[0], "sources", "read in full", "strength", "valid until", "agree or conflict")
    if None in (col_sources, col_read, col_strength):
        return [{"problem": "evidence table needs Sources, Read in full and Strength columns"}], missing_records, dates
    admitted = {}
    for claim in claims or []:
        for check in claim.get("checks", []):
            if str(check.get("disposition", "")).lower() == "admit":
                admitted.setdefault(claim.get("crux"), set()).add(str(check.get("cite", "")).strip("[] "))
    for cells in rows[1:]:
        if len(cells) <= max(col_sources, col_read, col_strength):
            continue
        if col_valid is None or col_valid >= len(cells) or not DATE.search(cells[col_valid]):
            dates.append({"row": cells[0], "problem": "no valid-until date (YYYY-MM-DD)"})
        if not cells[col_strength].lower().startswith("strong"):
            continue
        local_refs, numbers = row_refs(cells[col_sources])
        if len(numbers) + len(local_refs) < 2:
            problems.append({"row": cells[0], "problem": "strong with fewer than two sources"})
        refs = [str(n) for n in numbers] + local_refs
        unread = unread_refs(cells[col_read], refs)
        if len(refs) - len(unread) < 2 and len(refs) >= 2:
            problems.append({"row": cells[0], "problem": "strong but not read in full (fewer than two sources read in full)"})
        if col_agree is not None and col_agree < len(cells) and cells[col_agree].strip().lower().startswith("conflict"):
            problems.append({"row": cells[0], "problem": "strong but its sources conflict"})
        kinds = {kind_of(sources.get(n, "")) for n in numbers}
        if numbers and not local_refs and kinds <= WEAK_KINDS:
            problems.append({"row": cells[0], "problem": "strong on vendor, blog or forum sources only"})
        if claims is not None:
            confirmed = admitted.get(crux_of(cells[0]), set()) & ({str(n) for n in numbers} | set(local_refs))
            if len(confirmed) < 2:
                problems.append({"row": cells[0], "problem": "strong with fewer than two sources admitted by the claim check"})
        if records is None:
            continue
        for n in numbers:
            if str(n) in unread:
                continue
            reads = set()
            for kind, ident in identifiers(sources.get(n, "")):
                reads |= records.get(ident, set())
            if not reads:
                missing_records.append(n)
            elif "full" not in reads:
                problems.append({"row": cells[0], "problem": f"source {n} was not read in full per the researcher"})
    return problems, sorted(set(missing_records)), dates


def claim_problems(claims):
    problems = []
    for claim in claims:
        for check in claim.get("checks", []):
            if str(check.get("disposition", "")).lower() == "refute":
                problems.append({"claim": str(claim.get("claim", ""))[:120], "cite": check.get("cite"),
                                 "problem": "refuted by the claim check", "why": str(check.get("why", ""))[:200]})
    return problems


RUNTIME_OK = ("yes", "meets", "any")
SECURITY_OK = re.compile(r"^(?:none\b|no open advisor)", re.I)


def adopt_blockers(cells, col_runtime, col_security):
    """Why an adopted project's row does not show it runs on the target runtime with no open advisory."""
    blockers = []
    runtime = cells[col_runtime].strip().lower() if col_runtime is not None and col_runtime < len(cells) else ""
    if not runtime or runtime.split()[0].strip(":,;") not in RUNTIME_OK:
        blockers.append("its Runtime support cell does not start with yes, meets or any")
    security = cells[col_security].strip() if col_security is not None and col_security < len(cells) else ""
    if not SECURITY_OK.match(security):
        blockers.append("its Security cell does not start with none or no open advisory")
    return blockers


def maturity_problems(text):
    problems, adoptable, blocked = [], set(), {}
    rows = table_rows(section(text, "Open source"))
    if rows:
        col_maturity, col_legit, col_runtime, col_security = columns(
            rows[0], "maturity", "legitimacy", "runtime support", "security")
        if col_maturity is None:
            problems.append({"problem": "open-source table has no Maturity column"})
        if col_legit is None:
            problems.append({"problem": "open-source table has no Legitimacy column"})
        for cells in rows[1:]:
            values = {}
            for name, col, allowed in (("maturity", col_maturity, MATURITY), ("legitimacy", col_legit, LEGITIMACY)):
                if col is None:
                    continue
                value = cells[col].lower().split()[0] if col < len(cells) and cells[col].strip() else ""
                values[name] = value
                if value not in allowed:
                    problems.append({"project": cells[0], "problem": f"{name} {value or 'missing'!r} is not one of {', '.join(allowed)}"})
            if values.get("maturity") == "production" and values.get("legitimacy") == "ok":
                adoptable.add(cells[0].strip("*` ").lower())
                blocked[cells[0].strip("*` ").lower()] = adopt_blockers(cells, col_runtime, col_security)
    adopt = re.search(r"^\*\*Adopt:\*\*\s*(.+)$", section(text, "Decision") or section(text, "Borrow-or-adopt recommendation"), re.M)
    if not adopt:
        problems.append({"problem": "no **Adopt:** line"})
    else:
        named = [a.strip("*` .").lower() for a in re.split(r",|;| and ", re.sub(r"<!--.*?-->", "", adopt.group(1)))]
        for name in named:
            if name and name != "none" and name not in adoptable:
                problems.append({"project": name, "problem": "adopted but not listed as production and legitimacy ok in the open-source table"})
            elif name in blocked:
                problems.extend({"project": name, "problem": f"adopted but {why}"} for why in blocked[name])
    return problems


def decision_problems(text):
    problems = []
    decision = section(text, "Decision")
    for label in DECISION_LINES:
        value = labelled(decision, label)
        if not value:
            problems.append({"problem": f"the Decision has no {label} line" if value is None
                             else f"the Decision's {label} line is empty"})
        elif label == "Confidence" and value.split()[0].strip(".,:;").lower() not in CONFIDENCE:
            problems.append({"problem": f"confidence {value.split()[0]!r} is not one of {', '.join(CONFIDENCE)}"})
    frame = section(text, "Problem and frame")
    for label in FRAME_LINES:
        if not labelled(frame, label):
            problems.append({"problem": f"the frame does not say the {label.lower()} (a value or unknown)"})
    if not re.search(r"\bdo nothing\b", section(text, "Options"), re.I):
        problems.append({"problem": "the options do not include do nothing"})
    problem = labelled(frame, "Problem")
    if problem and problem.lower().startswith("unknown"):
        change = labelled(decision, "What would change it") or ""
        if not re.search(r"\bdo(?:ing)? nothing\b", change, re.I):
            problems.append({"problem": "the problem is unknown but What would change it does not say when doing nothing wins"})
    return problems


PLAN_STEP = re.compile(r"^\s*(\d+)\.\s+(.*\S)\s*$", re.M)
UNCITED_TAGS = ("decision", "rollout", "scheduled")


def plan_problems(text):
    """The Plan of action: numbered steps, each with a Done when; a cited claim unless it is a
    decision, rollout or scheduled step; a gate with an If it fails (or a No gate line); a Not doing line."""
    block = re.sub(r"<!--.*?-->", "", section(text, "Plan of action"), flags=re.S)
    if not block.strip():
        return [{"problem": "no Plan of action"}]
    problems, gate = [], False
    steps = PLAN_STEP.findall(block)
    if not steps:
        problems.append({"problem": "the Plan of action has no numbered steps"})
    for number, step in steps:
        tags = re.match(r"\*\*[^*]+\*\*\s*\(([^)]*)\)", step)
        tags = [t.strip().lower() for t in re.split(r"[;,]", tags.group(1))] if tags else []
        if not re.search(r"done when:", step, re.I):
            problems.append({"step": int(number), "problem": "no Done when"})
        if not any(t in UNCITED_TAGS for t in tags) and not re.search(r"\[L?\d+\]", step):
            problems.append({"step": int(number), "problem": "cites no source or [Ln]"})
        if "gate" in tags:
            gate = True
            if not re.search(r"if it fails:", step, re.I):
                problems.append({"step": int(number), "problem": "a gate step needs If it fails"})
    if not gate and not labelled(block, "No gate"):
        problems.append({"problem": "the Plan of action has no gate step and no **No gate:** line"})
    if not labelled(block, "Not doing"):
        problems.append({"problem": "the Plan of action has no **Not doing:** line"})
    return problems


def reader_problems(path):
    """The last reader check: it must have read the file and been able to act. Fails closed."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [{"problem": f"the reader check cannot be read: {type(exc).__name__}"}]
    if not isinstance(data, dict) or not isinstance(data.get("can_act"), bool) or not isinstance(data.get("gaps", []), list):
        return [{"problem": "the reader check has no can_act true or false, or its gaps are not a list"}]
    problems = []
    if not data["can_act"]:
        problems.append({"problem": "the reader could not act on research.md"})
    for gap in data.get("gaps", []):
        if isinstance(gap, dict) and gap.get("blocks") is True:
            problems.append({"section": str(gap.get("section", ""))[:80], "problem": "a gap blocks acting: "
                             + str(gap.get("problem", ""))[:200]})
    return problems


def crux_problems(text):
    listed = sorted({int(n) for n in re.findall(r"\bCrux (\d+)\b", section(text, "Cruxes").split("### Not researched")[0])})
    covered = {int(n) for cells in table_rows(evidence_block(text))[1:] for n in re.findall(r"\bCrux (\d+)\b", cells[0])}
    return [{"crux": n, "problem": "no row in Evidence by crux"} for n in listed if n not in covered]


def default_repo(research):
    path = Path(research).resolve()
    if path.parent.parent.name == "specs" and path.parent.parent.parent.name == ".claude":
        return path.parents[3]
    return Path.cwd()


def check(research, captures, results=None, claims=None, repo=None, reader=None):
    text = Path(research).read_text(encoding="utf-8")
    captured, haystack = read_captures(captures)
    records = read_results(results) if results else None
    claim_list = read_claims(claims) if claims else None
    sources = parse_sources(text)
    in_house, malformed = parse_in_house(text)
    report = {"sources": len(sources), "in_house_entries": len(in_house), "unfetched": [], "no_identifier": [],
              "no_kind": [], "unknown_citations": [], "uncited": []}
    for n, entry in sorted(sources.items()):
        if kind_of(entry) is None:
            report["no_kind"].append(n)
        idents = identifiers(entry)
        if not idents:
            report["no_identifier"].append(n)
            continue
        fetched = any((ident in captured if kind == "url" else ident.lower() in haystack) for kind, ident in idents)
        if not fetched:
            report["unfetched"].append({"source": n, "identifiers": [i for _, i in idents]})
    numbers, local_refs = cited_refs(text)
    report["unknown_citations"] = sorted(numbers - set(sources)) + sorted(local_refs - set(in_house))
    report["uncited"] = sorted(set(sources) - numbers)
    report["in_house"] = in_house_problems(in_house, malformed, repo or default_repo(research))
    report["strength_violations"], report["no_researcher_record"], report["valid_until"] = strength_problems(
        text, sources, records, claim_list)
    report["claims"] = claim_problems(claim_list) if claim_list is not None else []
    report["maturity"] = maturity_problems(text)
    report["decision"] = decision_problems(text)
    report["cruxes"] = crux_problems(text)
    report["plan"] = plan_problems(text)
    report["reader"] = reader_problems(reader) if reader else []
    return report


FAILING = ("unfetched", "no_identifier", "no_kind", "unknown_citations", "in_house", "strength_violations",
           "valid_until", "claims", "maturity", "decision", "cruxes", "plan", "reader")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check research.md against what was captured.")
    parser.add_argument("--research", required=True)
    parser.add_argument("--captures", required=True)
    parser.add_argument("--results", help="folder of the researchers' saved returns")
    parser.add_argument("--claims", help="the claim checker's saved return (claims.json)")
    parser.add_argument("--repo", help="repository that in-house evidence paths are relative to")
    parser.add_argument("--reader", help="the last reader check's saved return (reader_<n>.json)")
    args = parser.parse_args(argv)
    try:
        report = check(args.research, args.captures, args.results, args.claims, args.repo, args.reader)
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}))
        return 2
    print(json.dumps(report, indent=2))
    return 1 if any(report[key] for key in FAILING) else 0


if __name__ == "__main__":
    sys.exit(main())
