---
name: brahma
description: >
  Research, planning and review harness for Claude Code. Research mode (sanjaya): settle a technical decision
  before you design: frame the problem, scope, scale and timeline, list the options (doing nothing and
  reusing what exists among them), find the cruxes between them, then research literature, articles and
  open source until the choice is stable, with every claim checked against what was fetched. Plan and
  change modes (drishti): interview to a requirements.md with numbered checks, a critic pass, then a plan
  sized to the work (phases of milestones with stable IDs, only the next phase detailed), checked by a
  script, approved phase by phase and published as a private page. Review mode (vetala): one
  comprehensive pass per slice of a branch, every changed file read, findings merged and ranked by their
  evidence, a report under .claude/reviews/ and a review page, then a comment check that drafts short
  PR comments posted only on the user's yes. Use when the user says /brahma research, /brahma plan,
  /brahma change, /brahma review, /sanjaya, /drishti or /vetala, or asks to research prior art, compare
  approaches, decide whether to build, reuse or adopt, spec and plan new work or a change, or review a
  branch or pull request before testing. Build, fix and learn modes are work in progress and not in this
  release.
argument-hint: "research|plan|change|review <question, ask, slug or branch> [--preset quick|standard|deep] [role flags]"
---

# brahma

This release ships **research**, **plan**, **change** and **review**. Each mode's full procedure is in
`assets/modes/<mode>.md`; read only the one you are running and follow it. The alias skills `/sanjaya`
(research), `/drishti` (plan, or change for existing code) and `/vetala` (review) forward here.

| Mode | Alias | Status |
|---|---|---|
| research | sanjaya | ready: `.claude/specs/<slug>/research.md`, decision first, with a plan of action, and a private research page drawn from it by `scripts/research_page.py` |
| plan, change | drishti | ready: `.claude/specs/<slug>/requirements.md`, `progress.md` and `plan.md`, a phased plan sized to the work, checked by `scripts/plan_check.py`, approved phase by phase, published as a private page |
| build | nirmana | work in progress |
| review | vetala | ready: `.claude/reviews/<branch-slug>-<date>.md` and a review page, every changed file in one slice, findings ranked by their evidence, PR comment drafts posted only on your yes |
| fix | sanjivani | work in progress |
| learn, consolidate | medha | work in progress |

When the user asks for a mode that is not in this release, say it is a work in progress and offer
research, plan or review instead. Where plan mode would hand off to build, say build is not released yet: the
plan's detailed phase is what a person or an agent builds from.

## Before any mode

1. Resolve the roles: `python -I <skill base dir>/scripts/roles.py [--preset P] [--<role>s N] [--<role>-model M] [--<role>-effort E] --json`.
   Show the resolved table (role, count, model, effort) to the user before anything launches. Research
   uses the scout, researcher and skeptic roles; plan and change use the scout, researcher (when research
   runs) and skeptic (the critic and the analyze gate); review uses the finder, merger, checker,
   relocator and commenter roles. Defaults and presets live in `assets/config.json`; flags
   override presets; a count of 0 disables a role. Personal settings (team rule files, library paths)
   go in `~/.claude/brahma.local.json` (or `$BRAHMA_LOCAL_CONFIG`), which overlays config.json and stays
   outside the skill.
2. Read `<skill base dir>/memory/decisions.md` (harness policy) and resolve the project standards:
   `python -I <skill base dir>/scripts/steering.py --mode <mode> [--repo <repo>] --json`
   (`~/.claude/steering/*.md`, overridden per repo by `<repo>/.claude/steering/`). Never re-ask a
   recorded decision or steering rule; apply it. Review resolves repository steering at the trusted
   baseline (`--trusted-ref <base_sha>`), never from the branch under review.
3. Find the repository: `git rev-parse --show-toplevel` from the current directory. Research also runs
   outside a git repo and then writes under the current directory; plan, change and review need a git repo.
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
`scripts/research_check.py` must pass before research.md is shown. `scripts/research_page.py` then draws research.md
as one page (the question as its heading, the short answer, the options against the requirements, the
evidence and the sources), published as a private artifact and redrawn to the same link whenever
research.md changes; research.md stays the record.

## Plan and change in one paragraph

Scouts map the related code (change mode also maps callers, tests, SQL objects, deploy and cron
entries); the plan is sized to the work (no plan, short or phased) and research is offered first;
interview in rounds until every requirements.md section is answered or marked unknown, tagging
inferences `[ASSUMPTION]` until the user accepts them; a critic who has not seen the conversation
attacks the draft (`assets/critic_brief.md`); design choices that shape the whole plan are asked with
options before it is drafted; the plan is drafted from `assets/plan_template.md` as phases of milestones
with stable IDs (`P1-M3`, never reused), every phase outlined and only the next one detailed into steps,
with no code or file paths; `scripts/plan_check.py` must pass (structure, dependencies, waves, coverage
against requirements.md, retired IDs) before the critic, the analyze gate (`assets/analyze_brief.md`)
and the user see it; the user approves the outline and the detailed phase, then gives a final yes on the
exact bytes; the plan is published as a private page from its first checked draft (marked as a draft until
the final yes) and republished to the same link whenever plan.md or progress.md changes. Specialists for
risky work come from `assets/specialists.json`.

## Review in one paragraph

`scripts/scope.py` classifies the diff, suggests a preset by size and picks the applicable entries of
`assets/dimensions.json` as a checklist; the commits are pinned (uncommitted work as a
`scripts/snapshot.py` commit that no branch points to); the deterministic scanner (`scripts/scan.py`:
secrets, destructive SQL, personal paths on added lines, no model calls) runs first, and a pushed pull
request's CI results stand in for local lint (`scripts/lint_changed.py` for an unpushed branch);
`scripts/context_pack.py` maps changed Python symbols to their callers; `scripts/slice.py` splits the
change into slices, every changed file in exactly one (the coverage ledger), each with its linked files as
context; the user sees the scoping table, the slices and the role table and says yes before anything
launches; `assets/review.workflow.js` runs through the Workflow tool (one finder pass per slice, findings
at one place merged and kept with how many passes raised them, a cheap grounding check per finding,
re-checked by a stronger model on a miss, that ranks the finding and never deletes it; a slice no pass
returned is NOT REVIEWED); look-alikes of findings the user declined before are shelved
(`scripts/suppress.py`); `scripts/render_report.py` writes the report and `scripts/render_artifact.py`
the review page; then the comment check (`scripts/comments.py` and `assets/comment_check.workflow.js`:
independent passes draft a one- or two-sentence inline PR comment or a skip per finding, a majority makes a
draft) and nothing is posted without the user's yes for named numbers.

## Guardrails

- No `git commit`, `push`, `checkout`, `switch`, `stash`, `reset` or branch creation unless the user says
  so in this session.
- Every outbound request goes through `scripts/query_check.py`, checked against the withheld-names list;
  nothing is installed, cloned or run.
- Protected data never enters a prompt, a log, a spec, a report or a query: no protected or personal
  identifiers, no data rows, no SQL bind values, no secrets. Quote code only.
- Agents that review never edit files. No PR comment is posted without the user's yes in this session.
- Everything research, plan and change write goes under `<repo>/.claude/specs/` or the session scratchpad;
  review writes under `<repo>/.claude/reviews/`, added to the local `.git/info/exclude`.
  `spec_init.py` adds the folder to the repo's local `.git/info/exclude`; the tracked `.gitignore` is
  never edited.
- Windows host: run git through Bash with forward-slash paths; keep each file's existing line endings.
- The user makes every decision; every question follows `assets/asking.md`.

## Files

| Path | Purpose |
|---|---|
| `assets/modes/research.md`, `plan.md`, `change.md`, `review.md` | the research, plan, change and review procedures |
| `assets/config.json` | role defaults, presets, caps, research sources, blocked hosts and the run policy defaults |
| `assets/asking.md` | names the user reads, the form of every question |
| `assets/execution.md` | the execution record every dispatch is reserved and settled in |
| `assets/research_brief.md`, `claim_check_brief.md`, `reader_check_brief.md` | researcher, claim checker and cold reader briefs |
| `assets/research_template.md`, `spec_template.md`, `status_template.md`, `plan_template.md` | research.md and the spec folder's templates |
| `assets/critic_brief.md`, `analyze_brief.md`, `specialists.json` | the critic and analyze-gate briefs; specialist profiles for risky work |
| `assets/dimensions.json` | the review checklist: kinds of defect with their sources and applies-when globs |
| `assets/review.workflow.js`, `comment_check.workflow.js` | review: slice passes, merge and grounding tiers; the comment check |
| `assets/report_template.md`, `review_artifact.html` | the review report and the review page template |
| `memory/decisions.md`, `memory/lessons.md` | standing decisions about the harness; the template for the lessons ledger, which lives outside the skill at `~/.claude/brahma/lessons.md` or `$BRAHMA_LESSONS` (learn mode is a work in progress) |
| `scripts/*.py` | plan_check, query_check, research_check, research_page (research.md as one page), research_terms, research_brief, research_recheck, save_return; review's scope, slice, context_pack, scan, lint_changed, render_report, render_artifact, comments and suppress; roles, steering, spec_init, snapshot, verify, run_state, run_evals and their helpers (standard library, `python -I`) |
| `evals/unit/` | deterministic tests; `scripts/run_evals.py` runs them |
