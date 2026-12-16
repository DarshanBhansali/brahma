# vetala review: {{BRANCH}} ({{DATE}})

The branch was split into slices, every changed file in exactly one; each slice got one comprehensive finder pass with its linked files as context. Findings at the same place were merged and kept once, with how many passes raised them. A grounding check then looked for each finding's quoted evidence at the cited lines and whether the branch changed them. The evidence tier ranks a finding; nothing was deleted by a check or a vote. An unverified finding (evidence not found, or the check failed) is shown one severity lower. Range `{{RANGE}}` against `{{BASE}}`, pinned at `{{HEAD_SHA}}`. Slices and roles are listed at the end. Nothing was edited.

**Mechanical checks:** {{MECHANICAL}}

{{NUMBERS_TABLE}}

## Mechanical scanner

{{SCANNER}}

## Before you test: the ones that block or mislead the test itself

<!-- claude: fill -->

## Findings

Ordered by severity, then evidence tier (grounded before unverified), then how many passes raised it. "Not in changed lines" means the quoted code is not in a hunk this branch changed: check whether the branch made it reachable or worse before fixing.

{{CONFIRMED_TABLE}}

## Previously declined

Findings whose look-alike you declined in an earlier review (matched against `.claude/reviews/suppressions.json`). Resurrect one by deleting its store entry and re-rendering.

{{SUPPRESSED}}

## What the review did not cover

{{NOT_COVERED}}

## Suggested order

<!-- claude: fill -->

## How this review ran

### Slices

{{DIMENSIONS}}

### Rule files and libraries

{{READ_SOURCES}}

### Roles

{{ROLES}}
