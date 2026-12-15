# {{SLUG}}: plan

<!-- What to build and in which order, not how. No code, no file paths, no function or table names:
those belong to the build step that does the work. Refer to requirements.md's checks by number. -->

Plan size: <!-- no plan, short plan (one phase) or phased plan, as proposed and confirmed --> because <!-- one line: what in the request sets the size -->.
Requirements: [requirements.md](requirements.md), checks <!-- the range -->.
<!-- Release rule, only when finishing a phase alone would leave things unsafe: "Release rule: P2 is never released without P3, because <why>." -->

## Phases

<!-- One row per phase, in order. A short plan has one phase.
- Goal: what becomes true, naming the part of the system it changes ("The job logger records ...", not "two packages change").
- Checkpoint: what proves the phase is done, naming only checks its own milestones serve.
- Detail: "detailed" for the phase being worked on next; "outline" for later phases. An outline phase has
  milestones but no steps until it is reached; that is on purpose, not a gap. -->

| Phase | Goal | Checkpoint | Detail |
|---|---|---|---|
| P1 | | | detailed |

## Milestones

<!-- One row per milestone, every phase.
- ID: phase + number (P1-M3). A number is never reused or renumbered; an inserted milestone takes the
  next free number in its phase.
- Outcome: what is true when it is done, in the user's words. A milestone a person completes says
  what they hand back and where it is recorded ("labels for three runs recorded in progress.md").
- Needs: milestone IDs that must finish before it can start.
- Uses if present: milestone IDs whose result it uses when there, and works without (showing unknown).
- Parallel: "no" when it must not run beside the others in its wave (it changes the same part, or
  needs a person); otherwise "yes". Waves come from Needs, not from this column.
- Size: S, M or L, or blank. Never days.
- Checks: the numbers it serves, or "enabling". Claim a check, or a lettered part of one (8a), only when its
  test can fully pass once this milestone is done; split a check that needs later work into lettered parts. -->

| ID | Outcome | Needs | Uses if present | Parallel | Size | Checks |
|---|---|---|---|---|---|---|
| P1-M1 | | - | - | yes | | |

## Waves

<!-- Written by the plan checker from Needs, phase by phase: within a phase, wave 1 needs nothing in it and wave n waits only on earlier waves; a milestone marked Parallel: no gets a wave of its own. -->

| Wave | Milestones |
|---|---|
| 1 | |

## Steps

<!-- Only for milestones in the "detailed" phase. Each step: what it does, the check it serves, the
test written first. Small enough to review and commit one at a time. -->

### P1-M1: <!-- outcome -->

1.

## Retired

<!-- Milestone IDs no longer in the plan, one per line with the outcome they had and the date:
"- P2-M1: <outcome> (retired <date>)". A retired ID is never used again; changed work gets a new ID. -->

## Coverage

<!-- The consistency check's table, appended on approval. -->
