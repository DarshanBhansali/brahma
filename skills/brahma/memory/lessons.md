# Lessons ledger

Append-only; the row number is the id. In this release add rows by hand: learn mode, with
`scripts/lessons.py` and `consolidate`, is a work in progress.
Status is `open` or `consolidated <date>`.

| date | mode | repo | lesson | artifact | repro | status |
|---|---|---|---|---|---|---|
| 2026-12-15 | plan, change | course-course-topk | After any plan edit, run plan_check.py with --write before showing the plan for approval; a run without --write can leave stale Waves that surface after approval. | plan.md | plan_check.py run without --write after editing Needs | open |
| 2026-12-15 | plan, change | student-org-endpoint-health-check | On a host that cannot enforce token caps for agent calls, ask the uncapped-or-skip choice before the first review dispatch; the run record refuses the dispatch otherwise and the run stops mid-plan. | run/state.json (observe-open) | observe-open with a token allowance and enforceable tokens null: 'host cannot enforce allowance for tokens' | open |
