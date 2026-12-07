#!/usr/bin/env python3
"""Save a researcher's (or claim checker's) return verbatim from its subagent transcript.

Usage:
    python -I save_return.py --agent <agent id> --out <spec dir>/results/<round>-<hop>-<type>.json
    python -I save_return.py --transcript <agent-....jsonl> --out <file>

The host keeps each subagent's transcript as <projects dir>/<project>/<session>/subagents/
agent-<id>.jsonl (projects dir: $CLAUDE_CONFIG_DIR/projects or ~/.claude/projects). The agent's
return is its last message: a hand-back tool call's text, or its last text block. A surrounding
```json fence is removed; nothing else is changed. The return must be one JSON object, and --out
must not exist yet, so a saved return is never overwritten.

Prints {"out", "chars", "sources", "next_reads", "claims"} and exits 0; 1 when the return is not a
JSON object or --out exists; 2 when no transcript is found.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path


def projects_dir():
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(base) / "projects" if base else Path.home() / ".claude" / "projects"


def find_transcript(agent, root=None):
    found = sorted((root or projects_dir()).glob(f"*/*/subagents/agent-{agent}.jsonl"),
                   key=lambda p: p.stat().st_mtime)
    return found[-1] if found else None


def final_text(path):
    text = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        message = entry.get("message") if isinstance(entry, dict) else None
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        for block in message.get("content") or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and "handback" in str(block.get("name", "")).lower():
                values = [v for v in (block.get("input") or {}).values() if isinstance(v, str)]
                text = values[0] if values else text
            elif block.get("type") == "text" and block.get("text", "").strip():
                text = block["text"]
    return text


def unfence(text):
    stripped = text.strip()
    match = re.fullmatch(r"```(?:json)?\s*\n(.*)\n```", stripped, re.S)
    return match.group(1) if match else stripped


def main(argv=None):
    parser = argparse.ArgumentParser(description="Save a subagent's return verbatim.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--agent")
    source.add_argument("--transcript")
    parser.add_argument("--out", required=True)
    parser.add_argument("--projects-dir", help="default: $CLAUDE_CONFIG_DIR/projects or ~/.claude/projects")
    args = parser.parse_args(argv)
    path = Path(args.transcript) if args.transcript else find_transcript(
        args.agent, Path(args.projects_dir) if args.projects_dir else None)
    if not path or not path.is_file():
        print(json.dumps({"error": "no transcript found"}))
        return 2
    out = Path(args.out)
    if out.exists():
        print(json.dumps({"error": f"{out} exists; a saved return is never overwritten"}))
        return 1
    text = final_text(path)
    if text is None:
        print(json.dumps({"error": "the transcript has no final message"}))
        return 1
    body = unfence(text)
    try:
        data = json.loads(body)
    except ValueError as exc:
        print(json.dumps({"error": f"the return is not JSON: {exc}"[:300]}))
        return 1
    if not isinstance(data, dict):
        print(json.dumps({"error": "the return is not a JSON object"}))
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, encoding="utf-8")
    print(json.dumps({"out": str(out), "chars": len(body), "sources": len(data.get("sources") or []),
                      "next_reads": len(data.get("next_reads") or []), "claims": len(data.get("claims") or [])}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
