# healthcheck: plan

Plan size: short plan because one script, its test and one doc line make a single deliverable.
Requirements: [requirements.md](requirements.md), checks 1-3.

## Phases

| Phase | Goal | Checkpoint | Detail |
|---|---|---|---|
| P1 | The repository has a health check script that reports ok, is tested and is documented | Checks 1-3 pass | detailed |

## Milestones

| ID | Outcome | Needs | Uses if present | Parallel | Size | Checks |
|---|---|---|---|---|---|---|
| P1-M1 | Running the health check prints ok and exits 0 | - | - | yes | S | 1 |
| P1-M2 | A test proves the health check's output and exit code | P1-M1 | - | yes | S | 2 |
| P1-M3 | The README names the health check | P1-M1 | - | yes | S | 3 |

## Waves

| Wave | Milestones |
|---|---|
| 1 | P1-M1 |
| 2 | P1-M2, P1-M3 |

## Steps

### P1-M1: Running the health check prints ok and exits 0

1. Write the script that prints `ok` and exits 0. Serves Check 1.

### P1-M2: A test proves the health check's output and exit code

1. Write the test that runs the script and asserts its output and exit code. Serves Check 2.

### P1-M3: The README names the health check

1. Add one README line naming the script. Serves Check 3.

## Coverage

| Check | Milestone and steps | Proof | Gap |
|---|---|---|---|
| Check 1 | P1-M1 step 1 | Check 1's command | |
| Check 2 | P1-M2 step 1 | the healthcheck test | |
| Check 3 | P1-M3 step 1 | Check 3's README line | |
