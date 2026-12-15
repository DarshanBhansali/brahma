# drishti: change

Runs for `/brahma change <what>` and `/drishti` when the work changes existing code. Follow `modes/plan.md` step by step, with the additions below. Its question bank applies unchanged.

`<skill base dir>`, `<repo>` and `<spec dir>` mean what they mean in modes/plan.md.

## Steps

1. Do modes/plan.md steps 1 to 4.
2. Map what the change touches, in place of modes/plan.md step 5. Launch three Explore scouts in one message, one per part of the mapping brief below, model `roles.scout.model`. With `--preset quick` or `--scouts 1`, launch one scout with all three parts. The role table shown at modes/plan.md step 2 gives the scout count this rule produces (3 or 1), not the config's.
   - First name the symbols the change touches: functions, classes, flags, tables, views, SQL functions. Take them from the ask; if the ask names none, grep for the obvious ones and show the list before launching.
   - Merge what comes back into one table: Path:lines | Kind | What it relies on. Show it.
2b. Do modes/plan.md step 5b (size the plan), with the mapping table as the scouting. A change that is "no plan" stops there.
3. Do modes/plan.md step 6 (research).
4. Interview as in modes/plan.md step 7, with two questions added to round 1:
   - "Which of these callers may change, and which must not?" (options from the mapping table).
   - "Is the current behaviour below right?" (show the draft Current → New table, current column only).
5. Do modes/plan.md step 8, then fill requirements.md's "Current behaviour" section with the Current → New table (rules below) and add the migration and rollback note to "Rollout and rollback".
6. Do modes/plan.md steps 8b to 12. Every "unchanged" row's check goes into the plan on the milestone that changes what that caller relies on. When callers must migrate, the migration is its own phase, after the change is released and before anything old is removed. Which callers may change is a design choice (step 10a): it is asked, never assumed.

## Mapping brief

Give each scout this text, with its part.

> You are mapping what a change touches in <repo>. The change: <ask>. The symbols it touches: <list>. Read only. Do not edit, run, commit or check anything out. Return a table of Path:lines | Kind | What it relies on. Kind is one of caller, importer, test, sql, grant, deploy, cron, doc. Quote at most one signature line per row. Never quote file contents beyond that, and never data rows. Say what you could not search (another repo, a server, a scheduler).
>
> Part 1, callers and tests. Every caller and importer of the symbols: Python imports and calls, SQL that calls the functions or reads the tables, notebook cells, shell scripts. The tests that exercise them, and where the tests live (this branch, or a separate branch with patches).
>
> Part 2, SQL, grants and deploy. Views and functions that read or call the changed objects; GRANT and REVOKE lines, owners and SECURITY DEFINER functions involved; deploy steps, cron entries, systemd units and scheduler entries that run them, in their order.
>
> Part 3, docs. READMEs, runbooks, design docs, docstrings and comments that describe the current behaviour. For each, the line that becomes wrong after the change.

## Current behaviour → New behaviour table

Columns: # | Behaviour | Current (file:lines) | New | Callers affected | Check.

- One row per observable behaviour: an output, a signature, a default, an error or exit code, a side effect, a permission. Not one row per file.
- The Current column cites file:lines from the mapping. Read the code; never describe it from memory or from docs alone. Where docs and code disagree, the code is current and the doc gets its own row.
- The New column says what a caller will observe, not how it is built.
- Every changed row maps to a check, by number and short name.
- Every caller in the mapping that is not meant to change gets an "unchanged" row, and a check that proves it: its test passes, its signature is identical, its output is identical.
- A part the change removes keeps a row for each caller that still uses it, until that caller has moved.
- A row whose New column waits on an open decision blocks only the milestones that change it; the others go ahead.
- Owners migrate their own projects. The change does not edit other teams' callers. If a caller must change, the row says so, the old path keeps working until the owner moves (or the break is named), and the migration goes into Rollout and rollback.
- Minimal diffs. A row the goal does not need comes out.

## Migration and rollback note

Add to requirements.md "Rollout and rollback", one short paragraph each:

- Order: what deploys first, and whether old and new run side by side.
- Data or schema: the migration, and its reverse.
- What cannot be undone (dropped columns, rewritten rows, revoked grants), and the backup that covers it.
- Who tells callers' owners, and what they must do.

## Guardrails

- Everything in modes/plan.md's guardrails.
- The mapping is read-only. No scout runs code or queries a database.
- No row in the table is written from memory. If a caller could not be searched, it goes to Open questions.
