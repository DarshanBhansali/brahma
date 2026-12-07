# {{SLUG}}: requirements

Written {{DATE}} from the planning interview. Plan: [plan.md](plan.md). Progress: [progress.md](progress.md). Research: [research.md](research.md).

<!-- Anything inferred rather than said, read in code or recorded in decisions.md or steering is marked [ASSUMPTION] until the user accepts it. Build will not start while one remains. -->
## Goal

<!-- What is true when this is done that is not true today, in two or three sentences. -->

### Who uses it

<!-- Who runs or calls it, from where, with what permissions, and what they see on failure. For docs and pages: who reads it, which ideas are new to them, and whether it is presented, read alone, or both. -->

### Page map and mockup

<!-- User-facing pages or UI only; delete otherwise. The sections in order, how the reader moves between them, and the approved mockup (path, date of the yes). Build won't start without the yes. -->

### Scale and timeline

<!-- Numbers now and expected (estimates marked), when it is needed, how long it must last, the effort budget. From research.md's frame when research ran. -->

## Non-goals

<!-- What is close to this but out of scope, and what must not change. -->

### Deferred

<!-- What is left for later, and what would bring it back. -->

## Current behaviour

<!-- change mode only; delete this section for plan mode. -->

| # | Behaviour | Current (file:lines) | New | Callers affected | Check |
|---|---|---|---|---|---|

## Research summary

<!-- From research.md: the recommendation with its confidence, what would change it, the Adopt line, and the link. Or "Research: skipped". -->

## Checks

<!-- How we know it is done. Numbered Check 1, Check 2, ..., each with a short name that says what it proves. Each is a command, a query or an observable, with its expected result. "Unchanged" items for callers not meant to change. Test names the test that proves it, which carries the check's number in its name or docstring; for a dev run, query or observable, write "run" and the How to check column is the proof. -->

| Check | What must be true | How to check (command, query or observable) | Expected | Test |
|---|---|---|---|---|
| Check 1: <short name> | | | | |

## Constraints

<!-- Keep the ones that apply and delete the rest; add "(decisions.md)" or "(steering: <file>)" where a recorded decision or steering rule settles it. -->

- Target runtime: <!-- from the repo's pins file or CLAUDE.md, else steering --> ; the repo's pinned library versions.
- Data protection: <!-- the steering rules for protected or personal data, when the work touches it -->
- No new hosted services; third-party packages only when unavoidable.
- Scheduler independence: nothing depends on the scheduler passing ids or settings.
- No fixed seeds: a seed is drawn per run and recorded.

## Design decisions

<!-- Every choice with more than one reasonable answer, asked before the plan was written or when a build step reached it. Never filled in without the user's answer. -->

| Decision | Chosen | Alternatives considered | Decided |
|---|---|---|---|

## Affected areas

<!-- Paths from the scouts and the interview, one line each on what changes. Things outside the repo named separately. -->

## Test strategy

<!-- Where tests live, the interpreter that runs them (path to the environment with the repo's pins), which checks get unit tests and which a dev run, fixtures (synthetic only). Each test carries the number of the check it proves (test_check3_... or a docstring starting "Check 3:"). -->

## Rollout and rollback

<!-- Order of deploy, who deploys, how to roll back, what cannot be undone and the backup that covers it, callers' migration. -->

## Open questions

<!-- Every "unknown" from the interview, each with who can answer it. -->

| ID | Uncertainty | Evidence or next check | Decision owner | Affected task IDs | Status |
|---|---|---|---|---|---|

## Execution and evidence

<!-- Record the approved contract revision, applicable policy source and version, user-reserved decisions, and resource limits or explicit uncapped choice. Link consequential checks to independently owned evidence. List prerequisites and the task IDs they block. For an external observation, name the environment, time, collector and expected result. -->

| Check | Preserved consumer or journey | Required evidence | Independent owner | Applicability |
|---|---|---|---|---|
