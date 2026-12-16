"""Read brahma's config.json with the user's local overlay.

Personal settings (team rule files, library paths) live outside the skill in
~/.claude/brahma.local.json, or the file $BRAHMA_LOCAL_CONFIG names. The overlay's
top-level objects merge key by key into the shipped config; other values replace it.
An empty overlay file counts as no overlay.
"""
import json
import os
from pathlib import Path


def local_path():
    named = os.environ.get("BRAHMA_LOCAL_CONFIG")
    return Path(named) if named else Path.home() / ".claude" / "brahma.local.json"


def load(path, local=None):
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    overlay = Path(local) if local is not None else local_path()
    if not isinstance(config, dict) or not overlay.is_file():
        return config
    text = overlay.read_text(encoding="utf-8")
    if not text.strip():
        return config
    try:
        extra = json.loads(text)
    except ValueError as exc:
        raise ValueError("local config %s is not valid JSON: %s" % (overlay.as_posix(), exc))
    if not isinstance(extra, dict):
        raise ValueError("local config %s must be a JSON object" % overlay.as_posix())
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            config[key] = {**config[key], **value}
        else:
            config[key] = value
    return config
