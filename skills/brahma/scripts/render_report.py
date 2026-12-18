#!/usr/bin/env python3
"""Render a review Workflow result into the brahma review report (markdown).

Usage:
    python -I render_report.py <result.json> --template <report_template.md>
                               --out <path> [--date YYYY-MM-DD]
                               [--meta key=value ...]

result.json is the review Workflow's return value:
    {meta, numbers, confirmed[], refuted[], design_questions[], edge_cases[],
     tables[], notes[], dropped[]}
confirmed items: {dimension, title, file, lines, corrected_lines?, severity,
                  claim, evidence, suggested_fix?, votes, reasons[],
                  status? (confirmed | partly), original_claim?, not_holding[]?,
                  documented_at[]?, also_raised_by[]? ({dimension, title, lines})}
                  A partly finding's claim is the skeptic's corrected claim; the
                  original claim and what does not hold are listed under the table.
refuted items:   {dimension, title, file, reason, votes}
design_questions items: {dimension, title, file, lines, severity, claim,
                  suggested_fix?, reason, votes}  (refuted only because the
                  code matches a design document)
edge_cases items: {dimension, title, file, lines, when, changed_by_branch}
tables items:    {dimension, table}   (table is markdown; {columns, rows} and
                 {markdown} are also read)
notes items:     {dimension, notes}
dropped items:   {dimension, count}

Placeholders filled: {{DATE}} {{BRANCH}} {{BASE}} {{RANGE}} {{NUMBERS_TABLE}}
{{CONFIRMED_TABLE}} {{DESIGN_QUESTIONS}} {{EDGE_CASES}} {{DROPPED}}
{{REFUTED_LIST}} {{TRACEABILITY}} {{NOT_COVERED}} {{DIMENSIONS}}
{{READ_SOURCES}} {{ROLES}}; {{BEFORE_YOU_TEST}} and
{{SUGGESTED_ORDER}} become "<!-- claude: fill -->" markers. Any other
{{KEY}} is filled from meta when meta has that key. --meta values override
result.meta (a value starting with [ or { is read as JSON).

Confirmed findings are sorted by severity (critical, high, medium, low) and
then dimension; claims and evidence over 600 characters are cut with " …";
pipes in table cells are escaped. Without a template a default layout with the
same sections is used. Creates the output folder and prints the output path.

Exit codes: 0 rendered; 1 rendered, but an entry had a shape this script does
not know (each is named on stderr and marked in the report); 2 bad input,
nothing written.
"""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

FILL = "<!-- claude: fill -->"
LIMIT = 600
SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
TIER_ORDER = {"reproduced": 0, "grounded": 1, "unverified": 2}
# Entries whose shape the renderer does not know; main() reports them and exits 1.
PROBLEMS = []

DEFAULT_TEMPLATE = """# Review: {{BRANCH}} ({{DATE}})

Range `{{RANGE}}` (base `{{BASE}}`).

## Numbers

{{NUMBERS_TABLE}}

## Before you test

{{BEFORE_YOU_TEST}}

## Mechanical scanner

{{SCANNER}}

## Confirmed findings

{{CONFIRMED_TABLE}}

## Previously declined (suppressed; resurrect by removing the store entry)

{{SUPPRESSED}}

## Arbiter

{{ARBITER}}

## Below the confidence bar

{{BELOW_CONFIDENCE}}

## Design questions (your call)

{{DESIGN_QUESTIONS}}

## Edge cases (quote-checked, not verified)

{{EDGE_CASES}}

## Found but dropped by the cap

{{DROPPED}}

## Refuted

{{REFUTED_LIST}}

## Traceability

{{TRACEABILITY}}

## What the review did not cover

{{NOT_COVERED}}

## Suggested order

{{SUGGESTED_ORDER}}

## How this review ran

Dimensions:

{{DIMENSIONS}}

Rule files and libraries:

{{READ_SOURCES}}

Roles:

{{ROLES}}
"""


def truncate(text):
    text = "" if text is None else str(text)
    if len(text) > LIMIT:
        return text[:LIMIT].rstrip() + " …"
    return text


def cell(value):
    """Make a value safe for one markdown table cell."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = ", ".join(str(v) for v in value)
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\\|", "|").replace("|", "\\|")
    return "<br>".join(part.strip() for part in text.split("\n")).strip()


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for row in rows:
        lines.append("| " + " | ".join(cell(v) for v in row) + " |")
    return "\n".join(lines)


def fmt_votes(votes):
    if isinstance(votes, dict):
        kept = votes.get("kept", votes.get("confirm", votes.get("upheld")))
        total = votes.get("total")
        if kept is not None and total is not None:
            return "%s/%s" % (kept, total)
        return ", ".join("%s %s" % (k, v) for k, v in votes.items())
    if isinstance(votes, (list, tuple)):
        return "/".join(str(v) for v in votes)
    return "" if votes is None else str(votes)


def fmt_where(item):
    where = item.get("file") or ""
    lines = item.get("corrected_lines") or item.get("lines")
    if lines not in (None, ""):
        where = "%s:%s" % (where, lines) if where else str(lines)
    return where


# Load by file path: the documented `python -I` invocation excludes script imports.
import importlib.util
_io_spec = importlib.util.spec_from_file_location('brahma_result_io', Path(__file__).with_name('result_io.py'))
_io = importlib.util.module_from_spec(_io_spec)
_io_spec.loader.exec_module(_io)
normalize_result = _io.normalize_result


def coverage_summary(coverage):
    status = coverage.get('status')
    label = 'Incomplete' if status == 'incomplete' else 'Completed assignments' if status == 'completed_assignments' else 'Coverage status unavailable'
    counts = [('failed_finders', 'failed finders'), ('missing_hunter_passes', 'missing hunter passes'),
              ('cap_excluded', 'findings excluded by the cap'), ('inconclusive', 'inconclusive findings')]
    details = ['%s %s' % (coverage[key], text) for key, text in counts if key in coverage]
    if coverage.get("finite_limit"):
        details.append("finite discovery limit")
    if coverage.get("pending_discovery"):
        details.append("continuation pending for " + ", ".join(coverage["pending_discovery"]))
    if coverage.get("skipped_dispatches"):
        details.append("%d dispatches withheld by the run allowance" % coverage["skipped_dispatches"])
    if coverage.get("uncovered_obligations"):
        details.append("%d obligations awaiting consumer evidence" % len(coverage["uncovered_obligations"]))
    for key, observation in (("unavailable_merges", "unavailable merge assessments"), ("edge_quote_failures", "edge quote failures")):
        if coverage.get(key):
            details.append("%d %s" % (coverage[key], observation))
    if coverage.get("not_reviewed"):
        details.append("NOT REVIEWED: " + ", ".join(coverage["not_reviewed"]))
    for key, observation in (("failed_passes", "failed finder passes"), ("check_failures", "grounding checks unavailable")):
        value = coverage.get(key)
        if value:
            details.append("%d %s" % (len(value) if isinstance(value, list) else value, observation))
    if coverage.get("unreported_reads"):
        details.append("%d passes did not report reading all their files" % len(coverage["unreported_reads"]))
    if coverage.get("final_read_status") in ("pending", "sampled", "unavailable"):
        details.append("final read " + coverage["final_read_status"])
    return label + (': ' + ', '.join(details) if details else '') + '.'


def numbers_table(numbers):
    if not numbers:
        return "_No numbers returned._"
    if isinstance(numbers, dict):
        labels = {'merged': 'duplicates merged', 'judged': 'resolved verification outcomes'}
        rows = [(labels.get(k, k.replace('_', ' ')), v) for k, v in numbers.items()]
    else:
        rows = []
        for entry in numbers:
            if isinstance(entry, dict):
                rows.append((entry.get("label", entry.get("name", "")), entry.get("value", "")))
            elif isinstance(entry, (list, tuple)) and len(entry) == 2:
                rows.append(tuple(entry))
            else:
                rows.append((str(entry), ""))
    return table(("Measure", "Value"), rows)


def ordered_confirmed(items):
    """The order that numbers the findings (severity, evidence tier, passes that raised it);
    render_artifact.py uses it too."""
    return sorted(
        items,
        key=lambda i: (
            SEVERITY_ORDER.get(str(i.get("severity", "")).lower(), 9),
            TIER_ORDER.get(str(i.get("tier", "")), 1),
            -confidence(i),
            str(i.get("dimension", "")),
            str(i.get("file", "")),
        ),
    )


def confidence(item):
    value = item.get("confidence")
    return value if type(value) is int and value >= 0 else 0


def numbered_confirmed(items, sort="severity"):
    numbered = [dict(item, display_number=n) for n, item in enumerate(ordered_confirmed(items), 1)]
    return sorted(numbered, key=lambda item: -confidence(item)) if sort == "confidence" else numbered


def dims_of(item):
    """The finding's dimension plus every dimension it was merged from."""
    extra = [a.get("dimension", "") for a in item.get("also_raised_by") or [] if isinstance(a, dict)]
    return [d for d in dict.fromkeys([item.get("dimension", "")] + extra) if d]


def claim_cell(item):
    text = truncate(item.get("claim"))
    if item.get("status") == "partly":
        text = "(partly) " + text
    documented = [d for d in item.get("documented_at") or [] if d]
    if documented:
        text = one_line(text) + " Acknowledged at: %s." % ", ".join(documented)
    return text


def confirmed_table(items):
    if not items:
        return "_No confirmed findings._"
    ordered = items if all("display_number" in item for item in items) else numbered_confirmed(items)
    rows = []
    for n, item in enumerate(ordered, 1):
        n = item["display_number"]
        rows.append(
            (
                n,
                str(item.get("severity", "")) + (" (%s)" % item["severity_note"] if item.get("severity_note") else ""),
                " + ".join(dims_of(item)),
                item.get("title", "") + (" [" + item["finding_id"] + "]" if item.get("finding_id") else ""),
                fmt_where(item),
                claim_cell(item),
                truncate(item.get("impact")),
                truncate(item.get("evidence")),
                truncate(item.get("suggested_fix")),
                fmt_votes(item.get("votes")),
            )
        )
    out = table(
        ("#", "Sev", "Slice", "Title", "Where", "Claim", "Impact", "Evidence", "Fix", "Evidence tier"),
        rows,
    )
    choices = []
    for n, item in enumerate(ordered, 1):
        n = item["display_number"]
        bits = []
        if item.get("rationale"):
            bits.append("why: %s" % truncate(item["rationale"]).replace("\n", " "))
        for alt in item.get("alternatives") or []:
            opt = alt.get("option") if isinstance(alt, dict) else alt
            off = alt.get("tradeoff") if isinstance(alt, dict) else ""
            if opt:
                bits.append("or: %s%s" % (opt, " (%s)" % off if off else ""))
        if bits:
            choices.append("- #%d: %s" % (n, "; ".join(bits)))
    if choices:
        out += "\n\nRationale and alternatives (the user picks):\n\n" + "\n".join(choices)
    partly = []
    for n, item in enumerate(ordered, 1):
        n = item["display_number"]
        if item.get("status") != "partly":
            continue
        line = "- #%d: does not hold: %s" % (
            n, " / ".join(one_line(truncate(x)) for x in item.get("not_holding") or [] if x) or "(not stated)")
        if item.get("original_claim"):
            line += " Finder's claim: %s" % one_line(truncate(item["original_claim"]))
        partly.append(line)
    if partly:
        out += "\n\nPartly confirmed (the claim shown is the best-proved skeptic's correction):\n\n" + "\n".join(partly)
    merged = []
    for n, item in enumerate(ordered, 1):
        n = item["display_number"]
        also = [a for a in item.get("also_raised_by") or [] if isinstance(a, dict)]
        if also:
            merged.append("- #%d also raised as: %s" % (n, "; ".join(
                "%s, \"%s\" (lines %s)" % (a.get("dimension", ""), truncate(a.get("title", "")), a.get("lines", "")) for a in also)))
    if merged:
        out += "\n\nMerged (one defect raised by several passes, kept once):\n\n" + "\n".join(merged)
    notes = []
    for n, item in enumerate(ordered, 1):
        n = item["display_number"]
        reasons = [truncate(r) for r in item.get("reasons") or [] if r]
        if reasons:
            notes.append("- #%d: %s" % (n, " / ".join(r.replace("\n", " ") for r in reasons)))
    if notes:
        out += "\n\nSkeptic reasons:\n\n" + "\n".join(notes)
    return out


def scanner_list(scan):
    """Hits of scripts/scan.py: deterministic, no agent judged them."""
    if scan is None:
        return "_Scanner not run._"
    if isinstance(scan, dict) and scan.get('status') in ('not_run', 'unavailable'):
        return '_Scanner unavailable: %s._' % one_line(scan.get('reason', 'not run'))
    if not isinstance(scan, dict) or not isinstance(scan.get('hits'), list):
        PROBLEMS.append('scanner: missing or malformed hits array')
        return '_Scanner unavailable: invalid result._'
    hits = scan.get("hits") or []
    if not hits:
        return "_No scanner hits._"
    lines = ["Deterministic pattern hits on added lines; a hit needs a look, it is not a verdict.", ""]
    for h in hits:
        if not (h.get("class") and h.get("file")):
            PROBLEMS.append("scanner: entry has no class or file (keys: %s)" % ", ".join(sorted(h)))
            continue
        line = "- **%s** %s:%s (`%s`)" % (h["class"], h["file"], h.get("line", "?"), h.get("pattern", ""))
        if h.get("text"):
            line += ": `%s`" % truncate(h["text"]).replace("`", "'")
        lines.append(line)
    return "\n".join(lines)


def suppressed_list(items):
    """Findings moved aside by suppress.py because the user declined their look-alike before."""
    if not items:
        return "_None._"
    lines = []
    for item in items:
        matched = item.get("matched") or {}
        if not item.get("title") or not matched:
            PROBLEMS.append(
                "suppressed: entry %r has no title or matched entry (keys: %s)"
                % (item.get("title") or "", ", ".join(sorted(item))))
        line = "- **%s** (%s, %s, %s): %s" % (
            item.get("title") or "untitled", item.get("dimension") or "",
            fmt_where(item), item.get("severity") or "", one_line(item.get("claim") or ""))
        line += " Matches \"%s\" declined %s (similarity %s)%s" % (
            matched.get("title", "?"), matched.get("date", "?"), matched.get("similarity", "?"),
            ": %s" % one_line(matched["reason"]) if matched.get("reason") else ".")
        lines.append(line)
    return "\n".join(lines)


def below_confidence_list(items):
    """Hunter-only findings below the agreement bar: never verified, never dropped."""
    if not items:
        return "_None._"
    lines = ["Raised only by hunter passes, by fewer than the required number (unverified):", ""]
    for item in items:
        if not item.get("title"):
            PROBLEMS.append("below_confidence: entry has no title (keys: %s)" % ", ".join(sorted(item)))
        lines.append("- **%s** (%s, %s, %s): %s [%s of %s passes]" % (
            item.get("title") or "untitled", item.get("dimension") or "",
            fmt_where(item), item.get("severity") or "", one_line(item.get("claim") or ""),
            item.get("confidence", "?"), item.get("needed", "?")))
    return "\n".join(lines)


def arbiter_text(arb):
    """Rulings on contested findings, and the final read's unverified observations."""
    if not isinstance(arb, dict) or not arb.get("ran"):
        return "_Arbiter did not run._"
    parts = []
    rulings = arb.get("rulings") or []
    if rulings:
        lines = ["Rulings on contested findings (already applied to the table above):", ""]
        for r in rulings:
            if not r.get("title"):
                PROBLEMS.append("arbiter rulings: entry has no title (keys: %s)" % ", ".join(sorted(r)))
            lines.append("- **%s** (%s): %s -> %s. %s" % (
                r.get("title") or "untitled", r.get("file") or "",
                r.get("before") or "?", r.get("ruling") or "?", one_line(r.get("note") or "")))
        parts.append("\n".join(lines))
    else:
        parts.append("Nothing was contested; no rulings.")
    if arb.get("final_read"):
        obs = arb.get("observations") or []
        if obs:
            lines = ["Final-read observations (the arbiter's own, UNVERIFIED: no skeptic saw them):", ""]
            for o in obs:
                lines.append("- **%s** (%s): %s" % (
                    o.get("title") or "untitled", fmt_where(o), one_line(o.get("note") or "")))
            parts.append("\n".join(lines))
        if arb.get("note"):
            parts.append("Arbiter's read of the branch: %s" % one_line(arb["note"]))
    else:
        parts.append("Final read skipped (preset).")
    return "\n\n".join(parts)


def split_min_severity(items, min_severity):
    """Confirmed findings at or above the bar, and the one-line rest."""
    bar = SEVERITY_ORDER.get(str(min_severity or "low").lower(), 3)
    above = [i for i in items if SEVERITY_ORDER.get(str(i.get("severity", "")).lower(), 9) <= bar]
    below = [i for i in items if i not in above]
    return above, below


def below_bar_list(items, min_severity):
    if not items:
        return ""
    lines = ["", "Below the severity bar (--min-severity %s), not shown above:" % min_severity, ""]
    for item in items:
        lines.append("- **%s** (%s, %s, %s): %s" % (
            (item.get("title") or "untitled") + (" [" + item["finding_id"] + "]" if item.get("finding_id") else ""), item.get("dimension") or "",
            fmt_where(item), item.get("severity") or "", one_line(item.get("claim") or "")))
    return "\n".join(lines)


def bullet_list(items, empty, section):
    if not items:
        return empty
    lines = []
    for item in items:
        if isinstance(item, dict):
            head = item.get("title") or item.get("dimension") or ""
            bits = [b for b in (item.get("dimension"), item.get("file")) if b]
            text = (
                item.get("reason")
                or item.get("note")
                or item.get("notes")
                or item.get("text")
                or ""
            )
            if not text and item.get("count") is not None:
                text = "%s more past the cap" % item["count"]
            if not text:
                PROBLEMS.append(
                    "%s: entry %r has no reason, note, notes, text or count (keys: %s)"
                    % (section, head, ", ".join(sorted(item)))
                )
                text = "(unrecognised entry; see render_report.py stderr)"
            line = "- **%s**" % head if head else "-"
            if bits and head != item.get("dimension"):
                line += " (%s)" % ", ".join(str(b) for b in bits)
            if text:
                line += ": %s" % truncate(text).replace("\n", " ")
            lines.append(line)
        else:
            lines.append("- %s" % truncate(item).replace("\n", " "))
    return "\n".join(lines)


def refuted_list(items):
    if not items:
        return "_None refuted._"
    lines = []
    for item in items:
        bits = [str(b) for b in (item.get("dimension"), item.get("file")) if b]
        line = "- **%s**" % (item.get("title") or "untitled")
        if bits:
            line += " (%s)" % ", ".join(bits)
        if item.get("reason"):
            line += ": %s" % truncate(item.get("reason")).replace("\n", " ")
        votes = fmt_votes(item.get("votes"))
        if votes:
            line += " [votes %s]" % votes
        lines.append(line)
    return "\n".join(lines)


def one_line(text):
    """One line, ending in a full stop, so sentences can be chained"""
    text = truncate(text).replace("\n", " ").strip()
    return text if not text or text[-1] in ".!?…" else text + "."


def design_questions_list(items):
    """Findings the skeptics refuted only because the code matches a design document."""
    if not items:
        return "_None._"
    lines = [
        "The skeptics' only reason to reject each of these is that the code does what a design "
        "document says. Whether that design is right is your call.",
        "",
    ]
    for item in items:
        if not (item.get("title") and item.get("claim")):
            PROBLEMS.append(
                "design_questions: entry %r has no title or claim (keys: %s)"
                % (item.get("title") or "", ", ".join(sorted(item)))
            )
        where = fmt_where(item)
        line = "- **%s** (%s, %s, %s): %s" % (
            (item.get("title") or "untitled") + (" [" + item["finding_id"] + "]" if item.get("finding_id") else ""),
            item.get("dimension") or "",
            where,
            item.get("severity") or "",
            one_line(item.get("claim") or ""),
        )
        if item.get("suggested_fix"):
            line += " Fix if it is a defect: %s" % one_line(item["suggested_fix"])
        if item.get("reason"):
            line += " Why the skeptics rejected it: %s" % one_line(item["reason"])
        votes = fmt_votes(item.get("votes"))
        if votes:
            line += " [votes %s]" % votes
        lines.append(line)
    return "\n".join(lines)


def edge_cases_list(items):
    """Low-severity edge cases: quote-checked, never voted on."""
    if not items:
        return "_None returned._"
    lines = []
    for item in items:
        if not (item.get("title") and item.get("when")):
            PROBLEMS.append(
                "edge_cases: entry %r has no title or when (keys: %s)"
                % (item.get("title") or "", ", ".join(sorted(item)))
            )
        line = "- **%s** (%s, %s): %s" % (
            item.get("title") or "untitled",
            item.get("dimension") or "",
            fmt_where(item),
            one_line(item.get("when") or ""),
        )
        if item.get("changed_by_branch") is False:
            line += " (lines not changed by this branch)"
        lines.append(line)
    return "\n".join(lines)


def read_sources(meta):
    rules = meta.get("rule_files") or []
    libs = meta.get("libraries") or []
    return "- Team rule files: %s\n- Libraries named to the finders: %s" % (
        ", ".join("`%s`" % r for r in rules) or "none found",
        ", ".join(libs) or "none",
    )


def traceability(tables):
    if not tables:
        return "_No traceability tables were produced._"
    parts = []
    for entry in tables:
        if isinstance(entry, str):
            parts.append(entry.strip())
            continue
        if not isinstance(entry, dict):
            PROBLEMS.append(
                "traceability: entry of type %s skipped" % type(entry).__name__
            )
            continue
        title = entry.get("title") or entry.get("dimension") or "Table"
        columns = entry.get("columns") or entry.get("header") or []
        rows = entry.get("rows") or []
        if rows and isinstance(rows[0], dict):
            if not columns:
                columns = list(rows[0].keys())
            rows = [[r.get(c, "") for c in columns] for r in rows]
        if columns:
            body = table([cell(c) for c in columns], rows)
        else:
            body = entry.get("table") or entry.get("markdown") or ""
            if not body:
                PROBLEMS.append(
                    "traceability: %r has no table, markdown or columns (keys: %s)"
                    % (title, ", ".join(sorted(entry)))
                )
        parts.append("### %s\n\n%s" % (title, str(body).strip() or "_Empty._"))
    return "\n\n".join(parts)


def dimensions_text(meta, result):
    slices = meta.get("slices")
    if isinstance(slices, list) and slices and all(isinstance(s, dict) for s in slices):
        out = ["- %s: %s (%s files, %s changed lines)" % (s.get("key", ""), s.get("title", ""), s.get("files", "?"),
                                                          s.get("lines", "?")) for s in slices]
        if meta.get("checklist"):
            out.append("\nChecklist given to every slice: %s." % ", ".join(str(c) for c in meta["checklist"]))
        return "\n".join(out)
    dims = meta.get("dimensions")
    if not dims:
        seen = []
        for item in (result.get("confirmed") or []) + (result.get("refuted") or []):
            d = item.get("dimension")
            if d and d not in seen:
                seen.append(d)
        dims = seen
    if not dims:
        return "_Not recorded._"
    lines = []
    for d in dims:
        if isinstance(d, dict):
            text = d.get("key", "")
            if d.get("title"):
                text += ": %s" % d["title"]
            if d.get("light_mode"):
                text += " (light mode)"
            lines.append("- %s" % text)
        else:
            lines.append("- %s" % d)
    return "\n".join(lines)


def roles_text(meta):
    roles = meta.get("roles")
    if isinstance(roles, dict) and isinstance(roles.get("roles"), dict):
        roles = roles["roles"]
    if not isinstance(roles, dict) or not roles:
        return "_Not recorded._"
    rows = []
    for name, spec in roles.items():
        spec = spec if isinstance(spec, dict) else {}
        rows.append(
            (
                name,
                spec.get("count", "-"),
                spec.get("model", "-"),
                spec.get("effort", "-"),
                spec.get("rule", "-"),
            )
        )
    return table(("Role", "Count", "Model", "Effort", "Rule"), rows)


def parse_meta(pairs):
    meta = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise ValueError("--meta %r is not key=value" % pair)
        key, value = pair.split("=", 1)
        value = value.strip()
        if value[:1] in ("[", "{"):
            try:
                value = json.loads(value)
            except ValueError:
                pass
        meta[key.strip()] = value
    return meta


def main(argv=None):
    parser = argparse.ArgumentParser(description="Render the brahma review report.")
    parser.add_argument("result", help="Workflow result JSON file")
    parser.add_argument("--template", help="report_template.md")
    parser.add_argument("--out", required=True, help="output markdown path")
    parser.add_argument("--date", help="YYYY-MM-DD (default today)")
    parser.add_argument("--meta", nargs="*", default=[], metavar="KEY=VALUE")
    parser.add_argument("--scanner", help="scan.py --json output file; fills {{SCANNER}}")
    parser.add_argument("--sort", choices=("severity", "confidence"), default="severity")
    parser.add_argument("--fixes", help="private finding decisions keyed by stable ID")
    parser.add_argument("--comments", help="comments.json from comments.py merge: adds the severity vote to Sev")
    parser.add_argument(
        "--min-severity", default="low", choices=("critical", "high", "medium", "low"),
        help="confirmed findings below this go to a one-line list under the table (default low: all shown)",
    )
    args = parser.parse_args(argv)
    PROBLEMS.clear()

    try:
        with Path(args.result).open("r", encoding="utf-8") as handle:
            result = normalize_result(json.load(handle))
        if not isinstance(result, dict):
            raise ValueError("result must be a JSON object")
        meta = dict(result.get("meta") or {})
        fixes = json.loads(Path(args.fixes).read_text(encoding="utf-8")) if args.fixes else {}
        if not isinstance(fixes, dict) or any(not isinstance(fix, dict) for fix in fixes.values()):
            raise ValueError("fixes must map finding IDs to decision objects")
        meta.update(parse_meta(args.meta))
        if args.comments:  # the vote annotates Sev; severity and the numbering stay the finder's
            votes = json.loads(Path(args.comments).read_text(encoding="utf-8"))
            if not isinstance(votes, dict):
                raise ValueError("comments must map finding IDs to comment objects")
            for item in result.get("confirmed") or []:
                note = (votes.get(item.get("finding_id") or "") or {}).get("severity_note")
                if note:
                    item["severity_note"] = str(note)
        date = args.date or datetime.date.today().isoformat()
        datetime.date.fromisoformat(date)
    except (OSError, ValueError) as exc:
        print("render_report.py: %s" % exc, file=sys.stderr)
        return 2

    scan = None
    if args.scanner:
        try:
            scan = json.loads(Path(args.scanner).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print("render_report.py: --scanner %s" % exc, file=sys.stderr)
            return 2

    template = None
    if args.template:
        try:
            template = Path(args.template).read_text(encoding="utf-8")
        except OSError:
            print(
                "render_report.py: template %s not found; using the default layout"
                % Path(args.template).as_posix(),
                file=sys.stderr,
            )
    if template is None:
        template = DEFAULT_TEMPLATE

    branch = str(meta.get("branch", ""))
    base = str(meta.get("base", ""))
    rng = str(meta.get("range") or ("%s...%s" % (base, branch) if base or branch else ""))
    values = {
        "DATE": date,
        "BRANCH": branch,
        "BASE": base,
        "RANGE": rng,
        "NUMBERS_TABLE": numbers_table(result.get("numbers")),
        "CONFIRMED_TABLE": "",  # filled below from the severity split
        "SCANNER": scanner_list(scan),
        "SUPPRESSED": suppressed_list(result.get("suppressed") or []),
        "BELOW_CONFIDENCE": below_confidence_list(result.get("below_confidence") or []),
        "ARBITER": arbiter_text(result.get("arbiter")),
        "DESIGN_QUESTIONS": design_questions_list(result.get("design_questions") or []),
        "EDGE_CASES": edge_cases_list(result.get("edge_cases") or []),
        "READ_SOURCES": read_sources(meta),
        "DROPPED": bullet_list(
            result.get("dropped") or [], "_Nothing dropped._", "dropped"
        ),
        "REFUTED_LIST": refuted_list(result.get("refuted") or []),
        "TRACEABILITY": traceability(result.get("tables") or []),
        "NOT_COVERED": bullet_list(
            result.get("notes") or [], "_Nothing noted._", "notes"
        ),
        "DIMENSIONS": dimensions_text(meta, result),
        "ROLES": roles_text(meta),
        "BEFORE_YOU_TEST": FILL,
        "SUGGESTED_ORDER": FILL,
    }
    above, below = split_min_severity(numbered_confirmed(result.get("confirmed") or [], args.sort), args.min_severity)
    values["CONFIRMED_TABLE"] = confirmed_table(above) + below_bar_list(below, args.min_severity)
    lower_meta = {str(k).lower(): v for k, v in meta.items()}
    missing = []

    def substitute(match):
        key = match.group(1)
        if key in values:
            return values[key]
        if key.lower() in lower_meta:
            value = lower_meta[key.lower()]
            return value if isinstance(value, str) else json.dumps(value)
        missing.append(key)
        return match.group(0)

    text = re.sub(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}", substitute, template)
    if meta.get("input_id"):
        text += "\n\nPinned input `" + str(meta["input_id"]) + "`.\n"
    if args.sort == "confidence":
        text += "\n\nConfidence order uses the number of finder passes that raised a finding.\n"
    if result.get('coverage'):
        text += '\n\n## Coverage status\n\n' + coverage_summary(result['coverage']) + '\n'
    if result.get('inconclusive'):
        text += '\n\n## Inconclusive findings\n\n' + '\n'.join('- ' + one_line(f.get('title', 'Untitled')) + ': ' + one_line(f.get('votes', 'not verified')) for f in result['inconclusive']) + '\n'
    if result.get("cap_excluded"):
        text += "\n\n## Findings beyond the finite cap\n\n" + "\n".join(
            "- %s (%s) %s" % (one_line(f.get("title", "Untitled")), fmt_where(f), one_line(f.get("claim", "")))
            for f in result["cap_excluded"]
        ) + "\n"
    if fixes:
        items = numbered_confirmed(result.get("confirmed", []), args.sort) + result.get("design_questions", [])
        rows = []
        for item in items:
            key = item.get("finding_id") or str(item.get("display_number", ""))
            if key in fixes:
                rows.append((key, item.get("title", ""), fixes[key].get("status", ""), fixes[key].get("note", "")))
        if rows:
            text += "\n\n## Fix decisions\n\n" + table(("Finding", "Title", "Status", "Note"), rows) + "\n"
    if missing:
        print(
            "render_report.py: left unfilled: %s" % ", ".join(sorted(set(missing))),
            file=sys.stderr,
        )

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text.replace("\r\n", "\n"))
    print(out.as_posix())
    if PROBLEMS:
        for problem in PROBLEMS:
            print("render_report.py: %s" % problem, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
