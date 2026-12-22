#!/usr/bin/env python3
"""Draw a research.md written from assets/research_template.md as one self-contained HTML page.

    python -I research_page.py --research <spec dir>/research.md --html <spec dir>/research.html [--json]

research.md is the record; the page is drawn from it and from nothing else (no plan.md, no
requirements.md), and is redrawn whenever research.md changes, never edited by hand. Everything on the
page is text from research.md, numbers counted from it, or one of the fixed labels in LABELS. A
section research.md lacks, or one that holds only the template's comment, shows as missing; nothing
is filled in for it.

The page: the research question as the heading (the first sentence of "## Problem and frame" that ends
in a question mark, else its first sentence, the decision, with a question mark); the author, from an
optional "Author: <name>" line above "## Decision"; the short answer (the Decision's optional
**Short answer:** line, else the Recommendation's first sentence without its confidence, option letter
and citations); a summary strip in plain words; the Decision; the comparison table with the option
letter in its own column and meets, partial, no and unknown cells colour-coded; the cruxes with their
strength (strong, thin, conflicting, none or local) and what they lean to; the Plan of action; what the
research could not establish; the frame, requirements and options; the open-source table; the open
questions; the reading notes; and the sources and in-house evidence, collapsible and linked.

Reads HTML comments out first, so the template's guidance is never shown. Exit 0 when the page was
written (missing sections are listed as warnings), 2 when research.md is not found.
Standard library only; Python 3.9.
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path

# Every fixed text the page shows. Everything else on the page comes from research.md.
LABELS = {
    "eyebrow": "research",
    "by": "By",
    "with": "researched with Claude",
    "short": "Short answer",
    "judged": "Judged against these requirements:",
    "s_rec": "Recommendation",
    "s_conf": "Confidence",
    "s_evid": "Evidence",
    "s_due": "Re-check due",
    "sources": "sources",
    "inhouse": "in-house notes",
    "strong_of": "of",
    "strong_tail": "high-rank questions strong",
    "not_stated": "not stated",
    "nav_decision": "Decision",
    "nav_options": "Options",
    "nav_evidence": "Evidence",
    "nav_plan": "Plan of action",
    "nav_gaps": "Not established",
    "nav_frame": "Frame",
    "nav_oss": "Open source",
    "nav_questions": "Open questions",
    "nav_sources": "Sources",
    "h_decision": "The decision",
    "rec": "Recommendation",
    "conf": "Confidence",
    "runner": "Runner-up",
    "against": "Strongest case against",
    "change": "What would change it",
    "holds": "Holds for",
    "adopt": "Adopt",
    "h_matrix": "Options against the requirements",
    "matrix_lede": "Each cell: meets, partial, no or unknown, with the reason.",
    "col_opt": "Option",
    "col_ap": "Approach",
    "recommended": "recommended",
    "runner_tag": "runner-up",
    "meets": "meets",
    "partial": "partial",
    "no": "no",
    "unknown": "unknown",
    "lead_edge": "Green edge: the recommendation",
    "h_cruxes": "Evidence, question by question",
    "crux_lede": "The questions that decide between the options.",
    "leans": "Leans to:",
    "rank": "rank",
    "decides": "decides",
    "valid": "valid until",
    "no_row": "No row in the evidence table.",
    "not_in_list": "Not in the list of cruxes.",
    "local": "local",
    "not_researched": "Not researched",
    "h_plan": "Plan of action",
    "done_when": "Done when:",
    "if_fails": "If it fails:",
    "after": "after",
    "not_doing": "Not doing:",
    "no_gate": "No gate:",
    "h_gaps": "What the research could not establish",
    "h_frame": "The frame",
    "h_reqs": "Requirements",
    "h_opts": "Options",
    "h_oss": "Open-source candidates",
    "all_cols": "All columns",
    "h_questions": "Open questions for the interview",
    "h_notes": "Reading notes",
    "h_sources": "Sources",
    "show": "Show all",
    "h_inhouse": "In-house evidence",
    "missing": "research.md has no section",
    "empty": "This section of research.md is empty:",
    "footer": "Drawn from research.md, written",
    "footer_tail": "research.md is the record; this page is redrawn from it whenever it changes.",
    "high": "every high-rank crux strong",
    "medium": "stable, but a high-rank crux is thin",
    "low": "not stable",
}
T = LABELS

TEMPLATE_SECTIONS = [
    "Decision", "Plan of action", "Problem and frame", "Requirements", "Options", "Cruxes",
    "Evidence by crux", "Comparison table", "Borrow-or-adopt detail", "Literature", "Articles and news",
    "Open source", "Open questions for the interview", "In-house evidence", "Sources",
]
SUBSECTIONS = {"What the research could not establish": "Evidence by crux", "Not researched": "Cruxes"}
VERDICTS = ("meets", "partial", "no", "unknown")
STRENGTHS = ("strong", "thin", "conflicting", "none", "local")
STEP_TAGS = ("decision", "gate", "rollout", "scheduled")
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
OSS_SUMMARY = ("project", "maturity", "security", "runtime support", "how it solves it", "cost to borrow", "source")


def write_file(path, text):
    """Python 3.9: Path.write_text has no newline argument before 3.10."""
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def esc(text):
    return html.escape(str(text), quote=True)


# ---- reading research.md
def uncomment(text):
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def section(text, title):
    """A "## title" section's body, or None when research.md has no such heading."""
    match = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return match.group(1) if match else None


def subsection(block, title):
    if block is None:
        return None
    match = re.search(rf"^### {re.escape(title)}\s*$(.*?)(?=^#{{2,3}} |\Z)", block, re.M | re.S)
    return match.group(1) if match else None


def before_sub(block):
    """A section's body before its first ### heading."""
    return re.split(r"^### ", block, maxsplit=1, flags=re.M)[0] if block is not None else None


def labelled(block, label):
    """The text after **label:**, up to the next bold label or heading; None when the label is absent."""
    if not block:
        return None
    match = re.search(rf"\*\*{re.escape(label)}:\*\*(.*?)(?=^\s*(?:[-*]\s*)?\*\*[A-Z][^*\n]*:\*\*|^#|\Z)",
                      block, re.M | re.S)
    return match.group(1).strip() if match else None


def cells(line):
    """A table row's cells; an escaped pipe (\\|) stays inside its cell."""
    row = line.strip()
    row = row[1:] if row.startswith("|") else row
    row = row[:-1] if row.endswith("|") and not row.endswith("\\|") else row
    return [p.strip().replace("\\|", "|") for p in re.split(r"(?<!\\)\|", row)]


def table(block):
    """(header, rows, the text outside the table)."""
    if not block:
        return [], [], ""
    lines, rest = [], []
    for line in block.splitlines():
        (lines if line.strip().startswith("|") else rest).append(line)
    rows = [cells(line) for line in lines]
    rows = [r for r in rows if not all(re.fullmatch(r":?-{3,}:?", c) or not c for c in r)]
    if not rows:
        return [], [], "\n".join(rest)
    head = rows[0]
    body = [r + [""] * (len(head) - len(r)) for r in rows[1:]]
    return head, body, "\n".join(rest)


def items(block, numbered=True):
    """Numbered (or bulleted) list items, continuation lines joined; returns [(marker, text)]."""
    out = []
    pattern = r"^\s*(\d+)\.\s+(.*)$" if numbered else r"^\s*[-*]\s+(.*)$"
    for line in (block or "").splitlines():
        match = re.match(pattern, line)
        if match:
            out.append(list(match.groups()) if numbered else [None, match.group(1)])
        elif line.strip() and out and line.startswith((" ", "\t")):
            out[-1][1] += " " + line.strip()
    return [(m, t.strip()) for m, t in out]


def sentences(text):
    return [s for s in re.split(r"(?<=[.?!])\s+(?=[A-Z\"'(])", text.strip()) if s]


def strip_cites(text):
    return re.sub(r"\s*(?:\[L?\d+\])+", "", text)


# ---- inline Markdown: code, bold, italics, citations and links; everything else escaped
def inline(text):
    parts = re.split(r"`([^`\n]+)`", text)
    out = []
    for i, part in enumerate(parts):
        if i % 2:
            out.append(f"<code>{esc(part)}</code>")
            continue
        s = esc(part)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", s)
        s = re.sub(r"\[(\d+)\]", r'<a class="cite" href="#s-\1">[\1]</a>', s)
        s = re.sub(r"\[L(\d+)\]", r'<a class="cite" href="#l-\1">[L\1]</a>', s)
        s = re.sub(r"https?://[^\s<\"]+?(?=[.,;:)]*(?:\s|$|<))", lambda m: f'<a href="{m.group(0)}">{m.group(0)}</a>', s)
        out.append(s)
    return "".join(out)


def blocks(text):
    """Paragraphs and lists of a free-text section."""
    out, para, kind, entries = [], [], None, []

    def flush():
        nonlocal para, kind, entries
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
        if entries:
            tag = "ol" if kind == "ol" else "ul"
            start = f' start="{entries[0][0]}"' if kind == "ol" and entries[0][0] != "1" else ""
            out.append(f"<{tag}{start}>" + "".join(f"<li>{inline(t)}</li>" for _, t in entries) + f"</{tag}>")
        para, kind, entries = [], None, []

    for line in (text or "").splitlines():
        bullet = re.match(r"^\s*[-*]\s+(.*)$", line)
        number = re.match(r"^\s*(\d+)\.\s+(.*)$", line)
        if bullet or number:
            want = "ul" if bullet else "ol"
            if para or (kind and kind != want):
                flush()
            kind = want
            entries.append([number.group(1), number.group(2)] if number else [None, bullet.group(1)])
        elif not line.strip():
            flush()
        elif entries and line.startswith((" ", "\t")):
            entries[-1][1] += " " + line.strip()
        else:
            if entries:
                flush()
            para.append(line.strip())
    flush()
    return "".join(out)


def missing(title, block):
    """The note shown in place of a section research.md lacks or left empty; None when it has content."""
    if block is None:
        return f'<p class="missing">{esc(T["missing"])} &ldquo;{esc(title)}&rdquo;.</p>'
    if not block.strip():
        return f'<p class="missing">{esc(T["empty"])} &ldquo;{esc(title)}&rdquo;.</p>'
    return None


# ---- the parts
def question(frame):
    """(the heading, the rest of the frame's opening text, all of it), from the lines before its bullets."""
    lead = []
    for line in (frame or "").splitlines():
        if re.match(r"^\s*[-*]\s+", line):
            break
        if line.strip():
            lead.append(line.strip())
    said = sentences(" ".join(lead))
    if not said:
        return None, "", ""
    whole = " ".join(said)
    for i, s in enumerate(said):
        if s.endswith("?"):
            return s, " ".join(said[:i] + said[i + 1:]), whole
    first = said[0].rstrip(".")
    return first[:1].upper() + first[1:] + "?", " ".join(said[1:]), whole


ORIGIN = re.compile(r"\s*\((?:your answer|decisions\.md|steering:|the question|inferred)[^()]*(?:\([^()]*\)[^()]*)*\)", re.I)


def requirement_lines(block):
    """[(number, short name, the rest of its line)] from "Requirement N: <short name>: <line> (<origin>)" items.
    The origin in brackets is dropped here (the full line, origin and all, is under the frame further down):
    a bracket that starts with one of the template's origins, and a bracket that ends the line."""
    out = []
    for number, text in items(block):
        end = r"\s*(?::\s|\s\(|\.\s|\.?$)"  # a short name ends at a colon, its origin in brackets or a full stop
        match = re.match(r"Requirement (\d+)\s*:\s*(.+?)" + end, text) or re.match(r"()(.+?)" + end, text)
        name = strip_cites(match.group(2)).strip().rstrip(".")
        rest = text[match.end(2):]
        rest = ORIGIN.sub("", rest)
        rest = re.sub(r"\s*\([^()]*\)\s*\.?\s*$", "", rest)
        rest = rest.strip().lstrip(":.;,").strip().rstrip(".").strip()
        out.append((match.group(1) or number, name[:1].upper() + name[1:], rest))
    return out


def letter_of(text):
    match = re.search(r"\boption ([A-Z])\b", text or "")
    return match.group(1) if match else None


def plain(text):
    """The Recommendation's first sentence in plain words, for when research.md has no **Short answer:** line:
    no confidence prefix, option letter or citations, and nothing cut inside the sentence."""
    s = strip_cites(text)
    s = re.sub(r"^\s*(?:high|medium|low)\s+confidence\s*[:.,-]\s*", "", s, flags=re.I)
    s = re.sub(r"\s*\((?:option\s+)?[A-Z]\)", "", s)
    s = re.sub(r"\s*,?\s*\boption [A-Z]\b,?", "", s)
    s = s.strip().rstrip(".,:;")
    return s[:1].upper() + s[1:]


def confidence(text):
    """(level, reason) from the Confidence line."""
    if not text:
        return None, None
    match = re.match(r"\s*(high|medium|low)\b[.,:;]?\s*(.*)", text, re.I | re.S)
    if not match:
        return None, text
    level, rest = match.group(1).lower(), match.group(2).strip()
    reason = sentences(rest)[0] if rest else T[level]
    return level, reason


def plan_steps(block):
    steps = []
    for number, text in items(block):
        match = re.match(r"\*\*(.+?)\*\*\s*(?:\(([^()]*(?:\([^()]*\)[^()]*)*)\))?\s*:?\s*(.*)$", text, re.S)
        if not match:
            steps.append({"n": number, "name": "", "tags": [], "facts": [], "what": text, "done": "", "fails": ""})
            continue
        name, meta, body = match.groups()
        tags, facts = [], []
        for part in [p.strip() for p in (meta or "").split(";") if p.strip()]:
            (tags if part.lower() in STEP_TAGS else facts).append(part)
        fails = re.split(r"\*If it fails:\*", body, maxsplit=1)
        done = re.split(r"\*Done when:\*", fails[0], maxsplit=1)
        steps.append({"n": number, "name": name, "tags": [t.lower() for t in tags], "facts": facts,
                      "what": done[0].strip(), "done": done[1].strip() if len(done) > 1 else "",
                      "fails": fails[1].strip() if len(fails) > 1 else ""})
    return steps


def crux_list(block):
    out = {}
    for _, text in items(before_sub(block)):
        match = re.match(r"Crux (\d+)\s*(\(local\))?\s*:\s*(.*)$", text, re.S)
        if not match:
            continue
        number, local, body = match.groups()
        meta = re.search(r"\(([^()]*\brank:[^()]*)\)\s*$", body)
        decides = rank = ""
        if meta:
            body = body[:meta.start()].strip()
            for part in meta.group(1).split(";"):
                key, _, value = part.partition(":")
                if key.strip().lower() == "decides":
                    decides = value.strip()
                elif key.strip().lower() == "rank":
                    rank = value.strip().lower()
        out[number] = {"question": body.strip(), "local": bool(local), "decides": decides, "rank": rank}
    return out


def evidence_rows(block):
    head, rows, _ = table(before_sub(block))
    keys = [h.lower() for h in head]
    out = {}
    for row in rows:
        r = dict(zip(keys, row))
        match = re.match(r"Crux (\d+)\s*(\(local\))?\s*:?\s*(.*)$", r.get("crux", ""))
        if match:
            out[match.group(1)] = dict(r, name=match.group(3).strip(), local=bool(match.group(2)))
    return out


def source_list(block):
    out = []
    for number, text in items(block):
        kind = re.match(r"\[([a-z][a-z-]*)\]\s*", text)
        rest = text[kind.end():] if kind else text
        urls = re.findall(r"https?://\S+", rest)
        url = urls[-1].rstrip(".,;)") if urls else ""
        if url:
            rest = rest.replace(urls[-1], "").strip()
        title = re.search(r"[\"“](.+?)[\"”]", rest)
        if title:
            before, after = rest[:title.start()].strip(" ."), rest[title.end():].strip(" .")
            meta = re.sub(r"\s*,(?:\s*,)+", ",", re.sub(r"\s+", " ", ". ".join(x for x in (before, after) if x)))
            name = title.group(1).rstrip(".")
        else:
            name, meta = rest.rstrip(". "), ""
        out.append({"n": number, "kind": kind.group(1) if kind else "", "title": name, "meta": meta, "url": url})
    return out


def inhouse_list(block):
    out = []
    for line in (block or "").splitlines():
        match = re.match(r"^\s*L(\d+)\.\s+(\S+?)(?::(\d+(?:-\d+)?))?\s+(.*)$", line)
        if match:
            out.append({"n": match.group(1), "path": match.group(2), "lines": match.group(3) or "",
                        "quote": match.group(4).strip()})
    return out


def cite_cell(text):
    refs = re.findall(r"L?\d+", text)
    if not refs:
        return inline(text)
    return " ".join(f'<a class="cite" href="#{"l-" + r[1:] if r.startswith("L") else "s-" + r}">{esc(r)}</a>'
                    for r in refs)


def verdict_cell(text):
    match = re.match(r"\s*(meets|partial|no|unknown)\b\s*[:,.;-]?\s*(.*)$", text, re.I | re.S)
    if not match:
        return f"<td>{inline(text)}</td>" if text.strip() else "<td></td>"
    v = match.group(1).lower()
    why = match.group(2).strip()
    return f'<td><div class="c {v}"><b>{esc(v)}</b>{inline(why)}</div></td>'


# ---- the page
PAGE_CSS = """
:root{color-scheme:light dark;--bg:light-dark(#FAFAF7,#14120F);--card:light-dark(#FFFFFF,#1D1A16);--lane:light-dark(#F4F1EA,#1A1814);
--ink:light-dark(#1F1B16,#EDE7DC);--muted:light-dark(#6B645C,#A39A8E);--line:light-dark(#E4DED3,#34302A);--edge:light-dark(#A39A8E,#6F675D);
--go:light-dark(#2F4A7A,#8EA6D6);--bad:light-dark(#A8322A,#E58A7E);--ok:light-dark(#3F7D4E,#7CC28E);--mid:light-dark(#9A6B12,#E0B45A);--gilt:#B08A3E;
--okbg:light-dark(#E3EFE5,#1F3326);--midbg:light-dark(#F6EBD3,#3A2F18);--badbg:light-dark(#F5DFDC,#3D211E);--unkbg:light-dark(#ECE8E1,#2A2622)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 'Segoe UI',system-ui,-apple-system,BlinkMacSystemFont,Helvetica,Arial,sans-serif;overflow-x:clip}
a{color:var(--go);overflow-wrap:anywhere}a.cite{text-decoration:none;font-size:.86em}
code{overflow-wrap:anywhere;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.88em;background:var(--lane);border-radius:4px;padding:0 3px}
.wrap{max-width:1180px;margin:0 auto;padding:clamp(20px,4vw,44px) max(4vw,16px) 64px}
.eyebrow{display:flex;gap:8px;align-items:center;font-size:13px;color:var(--muted)}
.eyebrow b{width:8px;height:8px;border-radius:2px;background:var(--gilt);display:inline-block}
h1{font-size:clamp(28px,4vw,42px);line-height:1.1;font-weight:650;letter-spacing:-.015em;margin:12px 0 10px;max-width:30ch}
.byline{margin:0 0 16px;font-size:14px;color:var(--muted)}.byline b{color:var(--ink);font-weight:600}
.answer{margin:0 0 12px;font-size:clamp(19px,2.2vw,23px);font-weight:600;border-left:5px solid var(--ok);padding:4px 0 4px 14px}
.answer span{display:block;font-size:12.5px;font-weight:600;color:var(--ok);margin-bottom:2px}
.sub{color:var(--muted);margin:0;max-width:72ch}
.intro{margin:0 0 18px;max-width:80ch}.intro .q{margin:0 0 10px;font-size:16px}
.jl{margin:0 0 4px;font-size:13px;font-weight:600;color:var(--muted)}
.reqs{margin:0;padding-left:24px;font-size:14.5px}.reqs li{margin:2px 0}.reqs li::marker{color:var(--muted)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:12px;overflow:hidden;margin:26px 0 8px}
.stats div{background:var(--card);padding:14px 16px}.stats span{display:block;font-size:13px;color:var(--muted)}
.stats strong{display:block;font-size:16px;font-weight:600;line-height:1.35;margin-top:2px}
h2{font-size:21px;font-weight:650;margin:44px 0 6px;letter-spacing:-.01em}
h3.sm{font-size:15px;font-weight:600;margin:18px 0 6px}
.lede{color:var(--muted);margin:0 0 14px;max-width:75ch;font-size:15px}
.card{border:1px solid var(--line);border-radius:12px;background:var(--card);padding:16px 18px}
.card>p:first-child,.card>ul:first-child,.card>ol:first-child{margin-top:0}.card>:last-child{margin-bottom:0}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:12px}
.dec h3{margin:0 0 4px;font-size:13px;font-weight:600;color:var(--muted)}
.dec p{margin:0 0 6px;font-size:15px}.dec ul{margin:4px 0 0;padding-left:20px;font-size:15px}.dec>:last-child{margin-bottom:0}
.rec{border-color:var(--ok);border-left-width:5px}.rec p{font-size:16.5px;font-weight:550}
.missing{margin:0;padding:10px 14px;border:1px dashed var(--edge);border-radius:10px;color:var(--muted);font-size:14px;background:var(--lane)}
.scroll{overflow-x:auto}
table{border-collapse:separate;border-spacing:0;width:100%;font-size:14px}
.mx{border:1px solid var(--line);border-radius:12px;background:var(--card);overflow:hidden}
.mx table{min-width:980px}
.mx th{font-size:12.5px;font-weight:600;color:var(--muted);text-align:left;padding:10px 10px;border-bottom:1px solid var(--line);vertical-align:bottom}
.mx th small{display:block;font-weight:400}
.mx td{padding:6px;border-bottom:1px solid var(--line);vertical-align:top;font-size:13px}
.mx tr:last-child td{border-bottom:0}
.mx td.opt{padding:10px 6px 10px 14px;font-weight:700;font-size:18px;color:var(--muted);width:56px;text-align:center}
.mx td.ap{padding:10px 12px;font-weight:600;font-size:14px;width:200px}
.mx td.ap small{display:block;font-weight:400;color:var(--muted);font-size:12.5px}
.mx tr.lead td.opt{color:var(--ok);box-shadow:inset 4px 0 0 var(--ok)}
.mx tr.lead{background:light-dark(#F7FBF7,#18211A)}
.c{border-radius:7px;padding:6px 8px;font-size:12.5px;line-height:1.35;height:100%}
.c b{display:block;font-size:11.5px;margin-bottom:1px}
.c.meets{background:var(--okbg)}.c.meets b{color:var(--ok)}
.c.partial{background:var(--midbg)}.c.partial b{color:var(--mid)}
.c.no{background:var(--badbg)}.c.no b{color:var(--bad)}
.c.unknown{background:var(--unkbg)}.c.unknown b{color:var(--muted)}
.legend{display:flex;flex-wrap:wrap;gap:8px 18px;margin:10px 0 0;font-size:13px;color:var(--muted)}
.legend span{display:inline-flex;align-items:center;gap:7px}.legend i{width:12px;height:12px;border-radius:3px;display:inline-block}
.note{color:var(--muted);font-size:14px;margin:10px 0 0;max-width:80ch}
.crux{display:grid;grid-template-columns:44px minmax(0,1fr) 130px;gap:6px 14px;align-items:start;padding:14px 16px;border-top:1px solid var(--line)}
.crux:first-child{border-top:0}
.cn{font-size:22px;font-weight:700;color:var(--muted);line-height:1}
.crux h3{margin:0 0 3px;font-size:15.5px;font-weight:600}
.crux p{margin:0 0 4px;font-size:14px;color:var(--muted)}
.crux .lean{font-size:13px;margin-top:6px;color:var(--ink)}
.crux .facts{font-size:12.5px;color:var(--muted);margin-top:4px}
.str{justify-self:end;text-align:right;font-size:12.5px;color:var(--muted)}
.pill{display:inline-block;font-size:12px;font-weight:700;border-radius:999px;padding:2px 10px;margin-bottom:4px}
.pill.strong{background:var(--okbg);color:var(--ok)}.pill.thin{background:var(--midbg);color:var(--mid)}
.pill.conflicting{background:var(--badbg);color:var(--bad)}.pill.local,.pill.none{background:var(--unkbg);color:var(--muted)}
.rank{display:block}
.steps{list-style:none;margin:0;padding:0}
.steps li{display:grid;grid-template-columns:40px minmax(0,1fr);gap:4px 14px;padding:14px 0;border-top:1px solid var(--line)}
.steps li:first-child{border-top:0;padding-top:0}
.sn{width:32px;height:32px;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:14px;background:var(--lane);border:1.5px solid var(--edge)}
.steps li.gate .sn{background:var(--go);color:#fff;border-color:var(--go)}
.steps h3{margin:4px 0 2px;font-size:15.5px;font-weight:600}
.tag{font-size:11.5px;font-weight:700;border:1px solid var(--edge);color:var(--muted);border-radius:5px;padding:0 6px;margin-left:6px;vertical-align:2px}
.gate .tag.gate{border-color:var(--go);color:var(--go)}
.steps p{margin:2px 0;font-size:14.5px}.steps .done,.steps .meta{color:var(--muted);font-size:14px}
.notdoing{margin-top:12px;border-left:4px solid var(--edge);padding:8px 14px;color:var(--muted);font-size:14.5px}
.gaps li,.plainlist li{margin:6px 0;font-size:14.5px}
.frame{display:grid;grid-template-columns:140px minmax(0,1fr);gap:8px 16px;margin:0}
.frame dt{font-weight:600;font-size:14px;color:var(--muted)}.frame dd{margin:0;font-size:14.5px}
.opts{list-style:none;margin:0;padding:0}.opts li{display:grid;grid-template-columns:36px minmax(0,1fr);gap:10px;padding:7px 0;border-top:1px solid var(--line);font-size:14.5px}
.opts li:first-child{border-top:0;padding-top:0}.opts .ol{font-weight:700;color:var(--muted);text-align:center}.opts li.lead .ol{color:var(--ok)}
.os td,.os th{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;font-size:13.5px}
.os th{font-size:12.5px;color:var(--muted);font-weight:600}
.os tr:last-child td{border-bottom:0}
details.more{margin-top:12px}
details.more>summary,details.src>summary{cursor:pointer;font-weight:600;min-height:44px;display:flex;align-items:center}
details>summary:focus-visible{outline:2px solid var(--go);outline-offset:2px}
.srcs{columns:2 380px;column-gap:28px;font-size:13.5px;margin:6px 0 0;padding-left:28px}
.srcs li{break-inside:avoid;margin:0 0 8px;color:var(--muted)}
.srcs li b{font-weight:600;color:var(--ink)}
.k{font-size:11px;font-weight:700;color:var(--muted);border:1px solid var(--line);border-radius:4px;padding:0 4px;margin-right:4px}
.nav{display:flex;gap:6px 16px;overflow-x:auto;padding:12px 0;margin-top:18px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);font-size:14px}
.nav a{flex:none;color:var(--muted);text-decoration:none}.nav a:hover{color:var(--ink)}
@media(min-width:900px){.nav{position:sticky;top:0;background:var(--bg);z-index:2}}
html{scroll-padding-top:60px}
footer{margin-top:44px;font-size:13px;color:var(--muted)}
@media(max-width:720px){.crux{grid-template-columns:32px minmax(0,1fr)}.str{grid-column:2;justify-self:start;text-align:left}
.mx td.ap{width:160px}.frame{grid-template-columns:minmax(0,1fr)}.frame dd{margin-bottom:6px}}
"""

PAGE_JS = """
for(const a of document.querySelectorAll('a.cite')){a.addEventListener('click',()=>{
const t=document.getElementById(a.getAttribute('href').slice(1));const d=t&&t.closest('details');if(d)d.open=true;});}
if(location.hash){const t=document.getElementById(location.hash.slice(1));const d=t&&t.closest('details');if(d)d.open=true;}
"""


def parse(raw):
    text = uncomment(raw)
    first = text.lstrip().splitlines()[0] if text.strip() else ""
    title = re.sub(r"^#\s*", "", first).strip() if first.startswith("#") else "research"
    top = re.split(r"^## ", text, maxsplit=1, flags=re.M)[0]
    author = re.search(r"^\s*(?:\*\*)?Author:(?:\*\*)?\s*(.+?)\s*$", top, re.M)
    written = re.search(r"\bWritten\s+(\d{4}-\d{2}-\d{2})", top)
    parts = {t: section(text, t) for t in TEMPLATE_SECTIONS}
    for sub, parent in SUBSECTIONS.items():
        parts[sub] = subsection(parts[parent], sub)
    return {"title": title, "slug": re.sub(r":\s*research\s*$", "", title, flags=re.I).strip(),
            "author": author.group(1).strip() if author and author.group(1).strip() else None,
            "written": written.group(1) if written else None, "parts": parts}


def page(doc):
    p = doc["parts"]
    decision = p["Decision"]
    rec = labelled(decision, "Recommendation")
    short = labelled(decision, "Short answer")
    level, reason = confidence(labelled(decision, "Confidence"))
    leader = letter_of(rec)
    runner = letter_of(labelled(decision, "Runner-up"))
    asked, rest, whole = question(p["Problem and frame"])
    heading = asked or doc["title"]
    # an explicit Short answer line is shown whole, never cut; only the fallback is trimmed to plain words
    answer = " ".join(short.split()) if short else (plain(sentences(rec)[0]) if rec else None)
    warnings = [f"no section {t!r}" if p[t] is None else f"section {t!r} is empty"
                for t in list(TEMPLATE_SECTIONS) + list(SUBSECTIONS) if p[t] is None or not p[t].strip()]

    # summary strip
    sources = source_list(p["Sources"])
    inhouse = inhouse_list(p["In-house evidence"])
    cruxes = crux_list(p["Cruxes"])
    rows = evidence_rows(p["Evidence by crux"])
    high = [n for n in rows if (rows[n].get("rank", "") or cruxes.get(n, {}).get("rank", "")).lower().startswith("high")
            and not rows[n]["local"] and not cruxes.get(n, {}).get("local")]
    strong = [n for n in high if rows[n].get("strength", "").lower().startswith("strong")]
    dues = sorted(d for n in high for d in DATE.findall(rows[n].get("valid until", "")))
    stats = []
    if answer:
        stats.append((T["s_rec"], esc(answer)))
    if level:
        why = f"{len(strong)} {T['strong_of']} {len(high)} {T['strong_tail']}" if high else T[level]
        stats.append((T["s_conf"], esc(f"{level.capitalize()}: {why}")))
    if sources or inhouse:
        ev = f"{len(sources)} {T['sources']}" + (f", {len(inhouse)} {T['inhouse']}" if inhouse else "")
        stats.append((T["s_evid"], esc(ev)))
    if rows:
        stats.append((T["s_due"], esc(dues[0] if dues else T["not_stated"])))
    strip = "".join(f"<div><span>{esc(a)}</span><strong>{b}</strong></div>" for a, b in stats)

    out = []
    eyebrow = " · ".join(x for x in (doc["slug"], T["eyebrow"], doc["written"]) if x)
    out.append(f'<div class="eyebrow"><b></b>{esc(eyebrow)}</div><h1>{inline(heading)}</h1>')
    if doc["author"]:
        out.append(f'<p class="byline">{esc(T["by"])} <b>{esc(doc["author"])}</b>, {esc(T["with"])}</p>')
    # first: the question in full and the requirements it is judged against
    reqs = requirement_lines(p["Requirements"])
    intro = f'<p class="q">{inline(whole)}</p>' if whole else ""
    if reqs:
        lis = "".join(f'<li value="{esc(n)}"><b>{inline(name)}{":" if rest else ""}</b>{" " + inline(rest) if rest else ""}</li>'
                      for n, name, rest in reqs)
        intro += f'<p class="jl">{esc(T["judged"])}</p><ol class="reqs">{lis}</ol>'
    else:
        intro += missing("Requirements", p["Requirements"]) or f'<div class="reqs">{blocks(p["Requirements"])}</div>'
    out.append(f'<div class="intro">{intro}</div>')
    if answer:
        out.append(f'<p class="answer"><span>{esc(T["short"])}</span>{inline(answer)}</p>')
    if strip:
        out.append(f'<div class="stats">{strip}</div>')
    nav = [("decision", "nav_decision"), ("matrix", "nav_options"), ("cruxes", "nav_evidence"), ("plan", "nav_plan"),
           ("gaps", "nav_gaps"), ("frame", "nav_frame"), ("oss", "nav_oss"), ("questions", "nav_questions"),
           ("sources", "nav_sources")]
    out.append('<nav class="nav" aria-label="Sections">' + "".join(
        f'<a href="#{i}">{esc(T[k])}</a>' for i, k in nav) + "</nav>")

    # the decision
    out.append(f'<h2 id="decision">{esc(T["h_decision"])}</h2>')
    note = missing("Decision", decision)
    if note:
        out.append(note)
    else:
        if level and reason:
            out.append(f'<p class="lede">{esc(level.capitalize())}: {inline(reason)}</p>')
        cards = []
        for label, key, cls in (("Recommendation", "rec", "rec"), ("Runner-up", "runner", ""),
                                ("Strongest case against", "against", ""), ("What would change it", "change", ""),
                                ("Holds for", "holds", ""), ("Adopt", "adopt", "")):
            value = labelled(decision, label)
            body = blocks(value) if value else missing(label, None if value is None else "")
            cards.append(f'<div class="card dec {cls}"><h3>{esc(T[key])}</h3>{body}</div>')
        conf_text = labelled(decision, "Confidence")
        if conf_text is None:
            cards.insert(1, f'<div class="card dec"><h3>{esc(T["conf"])}</h3>{missing("Confidence", None)}</div>')
        out.append(f'<div class="grid2">{"".join(cards)}</div>')

    # the comparison table
    out.append(f'<h2 id="matrix">{esc(T["h_matrix"])}</h2>')
    block = p["Comparison table"]
    head, body, after = table(block)
    note = missing("Comparison table", block)
    if note or not head:
        out.append(note or missing("Comparison table", ""))
    else:
        out.append(f'<p class="lede">{esc(T["matrix_lede"])}</p>')
        keys = [h.lower() for h in head]
        mat = keys.index("maturity") if "maturity" in keys else None
        ths = [f'<th>{esc(T["col_opt"])}</th><th>{esc(T["col_ap"])}</th>']
        for i, h in enumerate(head[1:], 1):
            if i == mat:
                continue
            req = re.match(r"(Requirement \d+)\s*:\s*(.*)$", h)
            ths.append(f"<th>{esc(req.group(2)[:1].upper() + req.group(2)[1:])}<small>{esc(req.group(1))}</small></th>"
                       if req else f"<th>{esc(h)}</th>")
        trs = []
        for row in body:
            m = re.match(r"(.*?)\s*\(([A-Z])\)\s*$", row[0])
            name, letter = (m.group(1), m.group(2)) if m else (row[0], "")
            small = [row[mat]] if mat is not None and row[mat] else []
            if letter and letter == leader:
                small.append(T["recommended"])
            elif letter and letter == runner:
                small.append(T["runner_tag"])
            tds = [f'<td class="opt">{esc(letter)}</td>',
                   f'<td class="ap">{inline(name)}' + (f"<small>{esc(' · '.join(small))}</small>" if small else "") + "</td>"]
            for i, cell in enumerate(row[1:], 1):
                if i == mat:
                    continue
                if keys[i].startswith("requirement"):
                    tds.append(verdict_cell(cell))
                elif keys[i] == "sources":
                    tds.append(f"<td>{cite_cell(cell)}</td>")
                else:
                    tds.append(f"<td>{inline(cell)}</td>")
            trs.append(f'<tr class="{"lead" if letter and letter == leader else ""}">{"".join(tds)}</tr>')
        out.append(f'<div class="mx scroll"><table><thead><tr>{"".join(ths)}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>')
        legend = "".join(f'<span><i style="background:var(--{bg});outline:1px solid var(--{fg})"></i>{esc(T[v])}</span>'
                         for v, bg, fg in (("meets", "okbg", "ok"), ("partial", "midbg", "mid"), ("no", "badbg", "bad"),
                                           ("unknown", "unkbg", "edge")))
        if leader:
            legend += f"<span>{esc(T['lead_edge'])}</span>"
        out.append(f'<div class="legend">{legend}</div>')
        if after.strip():
            out.append(f'<div class="note">{blocks(after)}</div>')

    # the cruxes
    out.append(f'<h2 id="cruxes">{esc(T["h_cruxes"])}</h2>')
    note = missing("Cruxes", p["Cruxes"]) if not cruxes else None
    enote = missing("Evidence by crux", p["Evidence by crux"]) if not rows else None
    if note:
        out.append(note)
    if enote:
        out.append(enote)
    if cruxes or rows:
        out.append(f'<p class="lede">{esc(T["crux_lede"])}</p>')
        divs = []
        for n in sorted(set(cruxes) | set(rows), key=int):
            c, r = cruxes.get(n, {}), rows.get(n)
            local = c.get("local") or (r or {}).get("local")
            name = (r or {}).get("name") or c.get("question", "")
            name = name[:1].upper() + name[1:]
            parts = []
            if c.get("question") and c["question"].lower() != name.lower():
                parts.append(f"<p>{inline(c['question'])}</p>")
            if not c:
                parts.append(f"<p>{esc(T['not_in_list'])}</p>")
            if r:
                if r.get("agree or conflict"):
                    parts.append(f"<p>{inline(r['agree or conflict'])}</p>")
                lean = r.get("leans to", "").strip()
                if lean and lean not in ("–", "-", "—"):
                    parts.append(f'<div class="lean">{esc(T["leans"])} <b>{inline(lean)}</b></div>')
                facts = []
                if c.get("decides"):
                    facts.append(esc(f"{T['decides']}: {c['decides']}"))
                if r.get("sources", "").strip() not in ("", "–", "-", "—"):
                    facts.append(cite_cell(r["sources"]))
                if r.get("valid until"):
                    facts.append(esc(f"{T['valid']} {r['valid until']}"))
                if facts:
                    parts.append(f'<div class="facts">{" · ".join(facts)}</div>')
            else:
                parts.append(f"<p>{esc(T['no_row'])}</p>")
            strength = (r or {}).get("strength", "").strip().lower().split(" ")[0] if r else ""
            pill = "local" if local else (strength if strength in STRENGTHS else "")
            shown = T["local"] if local else (r or {}).get("strength", "")
            rank = c.get("rank") or (r or {}).get("rank", "")
            side = (f'<span class="pill {pill}">{esc(shown)}</span>' if shown else "") + \
                   (f'<span class="rank">{esc(rank)} {esc(T["rank"])}</span>' if rank else "")
            divs.append(f'<div class="crux" id="crux-{esc(n)}"><div class="cn">{esc(n)}</div><div><h3>{inline(name)}</h3>'
                        f'{"".join(parts)}</div><div class="str">{side}</div></div>')
        out.append(f'<div class="card" style="padding:0">{"".join(divs)}</div>')
        nr = p["Not researched"]
        if nr is not None and nr.strip():
            out.append(f'<h3 class="sm">{esc(T["not_researched"])}</h3><div class="note">{blocks(nr)}</div>')

    # the plan of action
    out.append(f'<h2 id="plan">{esc(T["h_plan"])}</h2>')
    block = p["Plan of action"]
    steps = plan_steps(block)
    note = missing("Plan of action", block) if not steps else None
    if note:
        out.append(note)
    else:
        lis = []
        for s in steps:
            tags = "".join(f'<span class="tag {esc(t)}">{esc(t)}</span>' for t in s["tags"])
            lines = [f"<h3>{inline(s['name'])}{tags}</h3>" if s["name"] else ""]
            if s["facts"]:
                lines.append(f'<p class="meta">{esc(" · ".join(s["facts"]))}</p>')
            lines.append(f"<p>{inline(s['what'])}</p>")
            if s["done"]:
                lines.append(f'<p class="done"><b>{esc(T["done_when"])}</b> {inline(s["done"])}</p>')
            if s["fails"]:
                lines.append(f'<p class="done"><b>{esc(T["if_fails"])}</b> {inline(s["fails"])}</p>')
            cls = "gate" if "gate" in s["tags"] else ""
            lis.append(f'<li class="{cls}"><div class="sn">{esc(s["n"])}</div><div>{"".join(lines)}</div></li>')
        tail = ""
        for label, key in (("Not doing", "not_doing"), ("No gate", "no_gate")):
            value = labelled(block, label)
            if value:
                tail += f'<div class="notdoing"><b>{esc(T[key])}</b> {inline(" ".join(value.split()))}</div>'
        out.append(f'<div class="card"><ol class="steps">{"".join(lis)}</ol>{tail}</div>')

    # what could not be established
    out.append(f'<h2 id="gaps">{esc(T["h_gaps"])}</h2>')
    block = p["What the research could not establish"]
    out.append(missing("What the research could not establish", block) or f'<div class="card gaps">{blocks(block)}</div>')

    # frame, requirements, options
    out.append(f'<h2 id="frame">{esc(T["h_frame"])}</h2>')
    block = p["Problem and frame"]
    note = missing("Problem and frame", block)
    if note:
        out.append(note)
    else:
        dl = []
        for label in ("Problem", "Scope", "Scale", "Timeline", "Better means"):
            value = labelled(block, label)
            dl.append(f"<dt>{esc(label)}</dt><dd>{inline(' '.join(value.split())) if value else missing(label, None)}</dd>")
        out.append(f'<div class="card"><dl class="frame">{"".join(dl)}</dl></div>')
    out.append(f'<h3 class="sm">{esc(T["h_reqs"])}</h3>')
    block = p["Requirements"]
    out.append(missing("Requirements", block) or f'<div class="card plainlist">{blocks(block)}</div>')
    out.append(f'<h3 class="sm">{esc(T["h_opts"])}</h3>')
    block = p["Options"]
    opts = items(block, numbered=False)
    if missing("Options", block) or not opts:
        out.append(missing("Options", block) or f'<div class="card">{blocks(block)}</div>')
    else:
        lis = []
        for _, text in opts:
            m = re.match(r"(.*?)\s*\(([A-Z])\)\s*:\s*(.*)$", text, re.S)
            letter, shown = (m.group(2), f"<b>{inline(m.group(1))}</b>: {inline(m.group(3))}") if m else ("", inline(text))
            lis.append(f'<li class="{"lead" if letter and letter == leader else ""}"><span class="ol">{esc(letter)}</span>'
                       f"<span>{shown}</span></li>")
        out.append(f'<div class="card"><ul class="opts">{"".join(lis)}</ul></div>')

    # open source
    out.append(f'<h2 id="oss">{esc(T["h_oss"])}</h2>')
    block = p["Open source"]
    head, body, after = table(block)
    note = missing("Open source", block)
    if note or not head:
        out.append(note or f'<div class="card">{blocks(block)}</div>')
    else:
        keys = [h.lower() for h in head]
        pick = [i for i, k in enumerate(keys) if k in OSS_SUMMARY] or list(range(len(head)))

        def render(cols):
            ths = "".join(f"<th>{esc(head[i])}</th>" for i in cols)
            trs = "".join("<tr>" + "".join(
                (f"<td><b>{inline(r[i])}</b></td>" if i == 0 else
                 f"<td>{cite_cell(r[i]) if keys[i] == 'source' else inline(r[i])}</td>") for i in cols) + "</tr>"
                for r in body)
            return f'<div class="card scroll" style="padding:0"><table class="os"><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table></div>'
        out.append(render(pick))
        if len(pick) < len(head):
            out.append(f'<details class="more"><summary>{esc(T["all_cols"])}</summary>{render(range(len(head)))}</details>')
        if after.strip():
            out.append(f'<div class="note">{blocks(after)}</div>')

    # open questions
    out.append(f'<h2 id="questions">{esc(T["h_questions"])}</h2>')
    block = p["Open questions for the interview"]
    out.append(missing("Open questions for the interview", block) or f'<div class="card plainlist">{blocks(block)}</div>')

    # reading notes
    notes = [(t, p[t]) for t in ("Borrow-or-adopt detail", "Literature", "Articles and news")]
    out.append(f'<h2 id="notes">{esc(T["h_notes"])}</h2>')
    for t, block in notes:
        out.append(f'<details class="more"><summary>{esc(t)}</summary>'
                   f'{missing(t, block) or "<div class=card>" + blocks(block) + "</div>"}</details>')

    # sources and in-house evidence
    out.append(f'<h2 id="sources">{esc(T["h_sources"])}</h2>')
    note = missing("Sources", p["Sources"]) if not sources else None
    if note:
        out.append(note)
    else:
        lis = []
        for s in sources:
            title = f'<a href="{esc(s["url"])}">{esc(s["title"])}</a>' if s["url"] else esc(s["title"])
            kind = f'<span class="k">{esc(s["kind"].replace("-", " "))}</span>' if s["kind"] else ""
            meta = f"<br>{inline(s['meta'])}" if s["meta"] else ""
            lis.append(f'<li id="s-{esc(s["n"])}" value="{esc(s["n"])}">{kind}<b>{title}</b>{meta}</li>')
        out.append(f'<details class="src"><summary>{esc(T["show"])} {len(sources)} {esc(T["sources"])}</summary>'
                   f'<ol class="srcs">{"".join(lis)}</ol></details>')
    block = p["In-house evidence"]
    if inhouse:
        lis = "".join(f'<li id="l-{esc(e["n"])}"><b>L{esc(e["n"])}</b> <code>{esc(e["path"])}'
                      f'{":" + esc(e["lines"]) if e["lines"] else ""}</code><br>{esc(e["quote"])}</li>' for e in inhouse)
        out.append(f'<details class="src"><summary>{esc(T["h_inhouse"])}: {len(inhouse)}</summary>'
                   f'<ul class="srcs" style="list-style:none;padding-left:0">{lis}</ul></details>')
    elif block is not None and block.strip():
        out.append(f'<details class="src"><summary>{esc(T["h_inhouse"])}</summary><div class="card">{blocks(block)}</div></details>')

    footer = f'{esc(T["footer"])} {esc(doc["written"])}. ' if doc["written"] else ""
    out.append(f"<footer>{footer}{esc(T['footer_tail'])}</footer>")

    search = (f"Research on {heading} The recommendation, the options compared against the requirements, the evidence "
              f"question by question, the plan of action and the sources. Like a decision memo or a technology evaluation.")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(doc["title"])}</title>
<meta name="claude:search" content="{esc(search)}">
<style>{PAGE_CSS}</style></head><body><div class="wrap">
{"".join(out)}
</div><script>{PAGE_JS}</script></body></html>
""", warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--research", required=True, help="research.md, written from assets/research_template.md")
    parser.add_argument("--html", required=True, help="where to write the page")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    path = Path(args.research)
    if not path.is_file():
        print(f"research_page.py: {path} not found", file=sys.stderr)
        return 2
    doc = parse(path.read_text(encoding="utf-8"))
    text, warnings = page(doc)
    write_file(args.html, text)
    report = {"html": str(args.html), "title": doc["title"], "missing": warnings}
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        for w in warnings:
            print(f"WARN {w}: the page shows it as missing")
        print(f"wrote {args.html}; {len(warnings)} sections missing or empty")
    return 0


if __name__ == "__main__":
    sys.exit(main())
