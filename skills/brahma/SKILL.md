---
name: brahma
description: >
  Research harness for Claude Code, first release of brahma. Research mode (sanjaya): settle a
  technical decision before you design: frame the problem, scope, scale and timeline, list the options
  (doing nothing and reusing what exists among them), find the cruxes between them, then research
  literature, articles and open source until the choice is stable, with every claim checked against
  what was fetched. Use when the user says /brahma research or /sanjaya, or asks to research prior art,
  compare approaches or decide whether to build, reuse or adopt before designing. Plan, change, build,
  review, fix and learn modes are work in progress and not in this release.
argument-hint: "research <question or slug> [--preset quick|standard|deep] [role flags]"
---

# brahma

This release ships one mode, **research**. Its full procedure is in `assets/modes/research.md`; read it
and follow it. The alias skill `/sanjaya` forwards here.

| Mode | Alias | Status |
|---|---|---|
| research | sanjaya | ready: `.claude/specs/<slug>/research.md`, decision first, with a plan of action |
| plan, change | drishti | work in progress |
| build | nirmana | work in progress |
| review | vetala | work in progress |
| fix | sanjivani | work in progress |
| learn, consolidate | medha | work in progress |

When the user asks for a mode that is not in this release, say it is a work in progress and offer
research instead. Where research.md points to a later mode (`/brahma plan <slug>`), say that mode is
not released yet; research.md's Plan of action stands on its own.

## Before research

1. Resolve the roles: `python -I <skill base dir>/scripts/roles.py [--preset P] [--<role>s N] [--<role>-model M] [--<role>-effort E] --json`.
   Show the resolved table (role, count, model, effort) to the user before anything launches. Research
   uses the scout, researcher and skeptic roles. Defaults and presets live in `assets/config.json`; flags
   override presets; a count of 0 disables a role. Personal settings (team rule files, library paths)
   go in `~/.claude/brahma.local.json` (or `$BRAHMA_LOCAL_CONFIG`), which overlays config.json and stays
   outside the skill.
2. Read `<skill base dir>/memory/decisions.md` (harness policy) and resolve the project standards:
   `python -I <skill base dir>/scripts/steering.py --mode research [--repo <repo>] --json`
   (`~/.claude/steering/*.md`, overridden per repo by `<repo>/.claude/steering/`). Never re-ask a
   recorded decision or steering rule; apply it.
3. Find the repository: `git rev-parse --show-toplevel` from the current directory. Research also runs
   outside a git repo and then writes under the current directory.
4. Read `assets/asking.md`. It sets the names the user reads and the form of every question (what was
   found, one decision, options with what each leads to, a recommendation).

Before the first model dispatch, read [assets/execution.md](assets/execution.md) and create its
execution record. Reserve and settle each dispatch. `/brahma status <run>` calls
`run_state.py status`; `/brahma resume <run>` calls `run_state.py resume`.

## Research in one paragraph

Frame the decision (problem, scope, scale, timeline), list the options (do nothing and what already
exists, found locally, among them), the requirements and the cruxes that would change which option
wins, run one researcher per source type (literature, articles and news, open source) with
`assets/research_brief.md` (full texts, evidence per crux, citation trails, security and failure
evidence, the case against), verify sources by fetching, then check coverage crux by crux and send
researchers back only for cruxes that could still change the leader, at most
`caps.research_gap_rounds` times, each round on the user's yes. Write research.md from
`assets/research_template.md`, decision first: recommendation, confidence, runner-up, what would change
it and what it holds for, then a plan of action, then the evidence and comparison tables. Researchers
see only a public version of the question that the user approves, with no personal, institutional or
project names, and run as the `brahma-researcher` agent with no web tools; a second opinion on another
model answers the high-rank cruxes, a cold reader (`assets/reader_check_brief.md`) who sees only
research.md must be able to say what to do first and how to know it worked, a fresh claim checker
(`assets/claim_check_brief.md`) checks every claim behind the decision against its capture, and
`scripts/research_check.py` must pass before research.md is shown.

## Guardrails

- No `git commit`, `push`, `checkout`, `switch`, `stash`, `reset` or branch creation unless the user says
  so in this session.
- Every outbound request goes through `scripts/query_check.py`, checked against the withheld-names list;
  nothing is installed, cloned or run.
- Protected data never enters a prompt, a log, a spec or a query: no protected or personal identifiers,
  no data rows, no secrets.
- Everything research writes goes under `<repo>/.claude/specs/` or the session scratchpad.
  `spec_init.py` adds the folder to the repo's local `.git/info/exclude`; the tracked `.gitignore` is
  never edited.
- Windows host: run git through Bash with forward-slash paths; keep each file's existing line endings.
- The user makes every decision; every question follows `assets/asking.md`.

## Files

| Path | Purpose |
|---|---|
| `assets/modes/research.md` | the research procedure |
| `assets/config.json` | role defaults, presets, caps, research sources, blocked hosts and the run policy defaults |
| `assets/asking.md` | names the user reads, the form of every question |
| `assets/execution.md` | the execution record every dispatch is reserved and settled in |
| `assets/research_brief.md`, `claim_check_brief.md`, `reader_check_brief.md` | researcher, claim checker and cold reader briefs |
| `assets/research_template.md`, `spec_template.md`, `status_template.md` | research.md and the spec folder's templates |
| `memory/decisions.md`, `memory/lessons.md` | standing decisions about the harness; the lessons ledger (learn mode is a work in progress) |
| `scripts/*.py` | query_check, research_check, research_terms, research_brief, research_recheck, save_return, roles, steering, spec_init, run_state, run_evals and their helpers (standard library, `python -I`) |
| `evals/unit/` | deterministic tests; `scripts/run_evals.py` runs them |
