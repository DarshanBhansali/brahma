#!/usr/bin/env python3
"""Resolve the brahma role table from config.json, a preset and per-run flags.

Usage:
    python -I roles.py [--config <config.json>] [--preset quick|standard|deep]
                       [--<role>s N] [--<role>-model M] [--<role>-effort E] [--json]

Roles: scout, researcher, interviewer, finder, merger, checker, relocator, skeptic,
judge, implementer.
Examples: --skeptics 5 sets skeptic.count, --skeptic-model opus,
--finder-effort medium.

Order of application: config.json roles, then the preset's dotted overrides
(for example "skeptic.count": 5), then the flags. Models must be one of
opus, sonnet, haiku, fable, inherit; efforts one of low, medium, high, xhigh,
max (config.json may replace these lists with "models_allowed" and
"efforts_allowed", e.g. to allow effort "inherit"); a count is an integer >= 0
(0 disables the role) or "per-dimension" / "per-area".

Prints a readable table, or with --json the resolved
{"preset", "roles": {...}, "caps": {...}}. A bad value or an unknown role
prints a message on stderr and exits 2.
"""

import argparse
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config_io

ROLES = (
    "scout",
    "researcher",
    "interviewer",
    "finder",
    "hunter",
    "merger",
    "checker",
    "relocator",
    "skeptic",
    "arbiter",
    "judge",
    "implementer",
)
MODELS = ("opus", "sonnet", "haiku", "fable", "inherit")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
COUNT_WORDS = ("per-dimension", "per-area")
FIELDS = ("count", "model", "effort", "rule", "agent", "alias", "escalate")
DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "assets" / "config.json"


class ConfigError(Exception):
    """A bad config, preset or flag value."""


def parse_count(value):
    """Return an int >= 0 (0 disables the role) or one of COUNT_WORDS; raise ConfigError otherwise."""
    if isinstance(value, bool):
        raise ConfigError("count must be an integer >= 0, not %r" % (value,))
    if isinstance(value, int):
        if value < 0:
            raise ConfigError("count must be an integer >= 0, got %d" % value)
        return value
    if isinstance(value, str):
        text = value.strip()
        if text in COUNT_WORDS:
            return text
        if text.isdigit():
            return int(text)
    raise ConfigError(
        "count must be an integer >= 0 or one of %s, got %r"
        % (", ".join(COUNT_WORDS), value)
    )


def check_role(name, spec, models=MODELS, efforts=EFFORTS):
    """Validate one resolved role entry in place (normalises count)."""
    if not isinstance(spec, dict):
        raise ConfigError("role %r must be an object" % name)
    if "model" in spec and spec["model"] not in models:
        raise ConfigError(
            "role %r: model %r is not one of %s"
            % (name, spec["model"], ", ".join(models))
        )
    if "effort" in spec and spec["effort"] not in efforts:
        raise ConfigError(
            "role %r: effort %r is not one of %s"
            % (name, spec["effort"], ", ".join(efforts))
        )
    if "count" in spec:
        try:
            spec["count"] = parse_count(spec["count"])
        except ConfigError as exc:
            raise ConfigError("role %r: %s" % (name, exc)) from None


def apply_dotted(roles, key, value, source):
    """Apply one "role.field" override to the roles dict."""
    if not isinstance(key, str) or key.count(".") != 1:
        raise ConfigError(
            "%s: override %r is not of the form role.field" % (source, key)
        )
    role, field = key.split(".")
    if role not in roles:
        raise ConfigError("%s: unknown role %r" % (source, role))
    if field not in FIELDS:
        raise ConfigError("%s: unknown field %r in %r" % (source, field, key))
    roles[role][field] = value


def resolve(config, preset_name, flags):
    """Return the resolved {"preset", "roles", "caps"} dict."""
    if not isinstance(config, dict) or not isinstance(config.get("roles"), dict):
        raise ConfigError('config has no "roles" object')
    roles = copy.deepcopy(config["roles"])
    for name in ROLES:
        roles.setdefault(name, {})
    presets = config.get("presets") or {}
    if not isinstance(presets, dict):
        raise ConfigError('config "presets" must be an object')
    preset = preset_name or config.get("preset") or "standard"
    if preset not in presets and (preset_name or presets):
        raise ConfigError(
            "unknown preset %r (config has: %s)"
            % (preset, ", ".join(sorted(presets)) or "none")
        )
    overrides = presets.get(preset) or {}
    if not isinstance(overrides, dict):
        raise ConfigError("preset %r must be an object" % preset)
    for key, value in overrides.items():
        apply_dotted(roles, key, value, "preset %r" % preset)
    for key, value in flags:
        apply_dotted(roles, key, value, "flag")
    models = tuple(config.get("models_allowed") or MODELS)
    efforts = tuple(config.get("efforts_allowed") or EFFORTS)
    for name, spec in roles.items():
        check_role(name, spec, models, efforts)
    caps = config.get("caps") or {}
    return {"preset": preset, "roles": roles, "caps": caps}


def format_table(resolved):
    """Return the resolved roles as a plain-text table."""
    header = ("role", "count", "model", "effort", "rule")
    rows = []
    for name, spec in resolved["roles"].items():
        rows.append(
            (
                name,
                str(spec.get("count", "-")),
                str(spec.get("model", "-")),
                str(spec.get("effort", "-")),
                str(spec.get("rule", "-")),
            )
        )
    widths = [max(len(r[i]) for r in [header] + rows) for i in range(len(header))]
    lines = ["preset: %s" % resolved["preset"]]
    lines.append("  ".join(h.ljust(w) for h, w in zip(header, widths)).rstrip())
    lines.append("  ".join("-" * w for w in widths))
    for row in rows:
        lines.append("  ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip())
    caps = resolved.get("caps") or {}
    if caps:
        lines.append(
            "caps: " + ", ".join("%s=%s" % (k, caps[k]) for k in sorted(caps))
        )
    return "\n".join(lines)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Resolve the brahma role table (config + preset + flags)."
    )
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG),
        help="config.json (default: ../assets/config.json next to this script)",
    )
    parser.add_argument("--preset", help="quick, standard, deep, or a config preset")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--cap", help="nonnegative findings limit or 'none'")
    parser.add_argument("--sort", choices=("severity", "confidence"), default="severity")
    parser.add_argument("--discovery", choices=("per_dimension", "grouped"), default="per_dimension")
    parser.add_argument("--verification", choices=("majority", "singleton", "complementary"), default="majority")
    parser.add_argument("--acceptance", choices=("all_judges", "targeted"), default="all_judges")
    parser.add_argument("--specialty", action="append", default=[], help="show a named specialist profile")
    parser.add_argument("--risk", action="append", default=[], help="show profiles matching a named risk")
    for role in ROLES:
        parser.add_argument(
            "--%ss" % role,
            dest="%s__count" % role,
            metavar="N",
            help="%s.count" % role,
        )
        parser.add_argument(
            "--%s-model" % role,
            dest="%s__model" % role,
            metavar="M",
            help="%s.model" % role,
        )
        parser.add_argument(
            "--%s-effort" % role,
            dest="%s__effort" % role,
            metavar="E",
            help="%s.effort" % role,
        )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    flags = []
    for role in ROLES:
        for field in ("count", "model", "effort"):
            value = getattr(args, "%s__%s" % (role, field))
            if value is not None:
                flags.append(("%s.%s" % (role, field), value))
    config_path = Path(args.config)
    try:
        config = config_io.load(config_path)
    except OSError as exc:
        print(
            "roles.py: cannot read config %s: %s"
            % (config_path.as_posix(), exc.strerror),
            file=sys.stderr,
        )
        return 2
    except ValueError as exc:
        print(
            "roles.py: config %s is not valid JSON: %s" % (config_path.as_posix(), exc),
            file=sys.stderr,
        )
        return 2
    try:
        resolved = resolve(config, args.preset, flags)
        cap = args.cap if args.cap is not None else resolved["caps"].get("findings_per_dimension", 6)
        if cap != "none":
            if not str(cap).isascii() or not str(cap).isdigit():
                raise ConfigError("cap must be a nonnegative integer or 'none'")
            cap = int(cap)
        resolved["review"] = {"cap": cap, "sort": args.sort, "discovery": args.discovery,
                              "verification": args.verification}
        resolved["acceptance"] = args.acceptance
        if args.specialty or args.risk:
            roster = json.loads((DEFAULT_CONFIG.parent / "specialists.json").read_text(encoding="utf-8"))
            profiles = {profile["id"]: profile for profile in roster["profiles"]}
            known = {risk for profile in profiles.values() for risk in profile["triggers"]}
            if set(args.specialty) - profiles.keys() or set(args.risk) - known:
                raise ConfigError("unknown specialist or risk; inspect assets/specialists.json")
            selected = set(args.specialty)
            selected.update(p["id"] for p in profiles.values() if set(p["triggers"]) & set(args.risk))
            resolved["specialties"] = [profiles[key] for key in sorted(selected)]
    except ConfigError as exc:
        print("roles.py: %s" % exc, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(resolved, indent=2))
    else:
        print(format_table(resolved))
        print("Review: cap %s, order %s, discovery %s, verification %s. Acceptance: %s." %
              (cap, args.sort, args.discovery, args.verification, args.acceptance))
        for profile in resolved.get("specialties", []):
            print("%s (%s): %s" % (profile["name"], profile["id"], profile["deliverable"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
