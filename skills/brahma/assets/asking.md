# Names, questions and decisions

Read at the start of every mode. It covers everything the user reads or is asked: chat, questions, the files under `.claude/specs/` and `.claude/reviews/`, pages.

## Names

Write the plain word. Never show an abbreviation or an internal label the user did not use first.

| Say | Never |
|---|---|
| "Check 3: rejects an empty table name" (a number and a short name; the short name alone after first use) | AC3, "the AC", "criteria ids" |
| "Requirement 2: runs on the target runtime" (research) | R2, "the R list" |
| `requirements.md`, `plan.md`, `progress.md`, `research.md` | SPEC, PLAN, STATUS, RESEARCH, "the spec" |
| "the short name for this work" (`<slug>` only inside a command the user can copy) | slug |
| researcher, critic, reviewer, judge | sanjaya, vetala, yama and the other alias names, except as a slash command |
| "left as is, your decision of <date>" | ruling |
| what a thing is, when it is a harness part: "the lint and test script" | bare script and workflow file names |

Names the harness invents (the short name for the work, a branch, a milestone, a check, a test) say what the thing does in the repo's own words, and are proposed with one alternative when the user will see them again.

When the user asks for a name (a tool, a package, a product, a command), research it before asking anything: find candidates, and look each one up where a clash would matter (the package index, GitHub). Then give six to ten candidates in the message itself, each with its meaning or origin, why it fits, and any clash found. Ask once which to use, with "none of these" as an answer that sends you back for more in the direction the user names. Never offer names one option prompt at a time.

Folders made before 0.12.0 hold `SPEC.md`, `PLAN.md`, `STATUS.md`, `RESEARCH.md` and checks numbered `AC1`. Read and keep writing those files where they are; `spec_init.py` reports them. Call them by the new words in chat. Rename only when the user asks.

## Every question

A question is read on its own: the user may see only the dialog, not the text before it.

1. Say what was found or done that makes the question necessary, in one or two sentences, with the file, number or name involved. "Is requirements.md right?" is not a question; "The requirements have 6 checks; the critic changed 2 (listed above) and one is still open: should a missing config file be an error or use defaults?" is.
2. Ask one decision per question. Split "X and Y?".
3. Give two to four concrete options. Each option's description says what happens next if it is picked and what it costs or rules out (time, tokens, files touched, what cannot be undone).
4. Put your recommendation first and mark it "(Recommended)". If you have none, say what would decide it.
5. Use the user's and the repo's terms. No harness labels (see Names).
6. Never ask what `memory/decisions.md`, the requirements or an earlier answer already settles. Never ask for a yes on something that has no real alternative; say what you are doing instead.
7. A question with more than one fixed answer set goes through AskUserQuestion, at most four per round, related ones together.

## Decisions that are the user's

Stop and ask, with options, before acting on any of these. Never pick and report afterwards.

- A design choice with more than one reasonable answer: an interface or signature, a data structure or schema, where code lives, a library against own code, an error-handling policy, a default value, a trade-off between two requirements.
- Anything that changes what was approved: a requirement, a check, a milestone, the files a step may touch.
- A check that still fails after the retries the mode allows: try a named different approach, change the requirement, or leave it as is. Nothing is "left as is" without the user's answer; `progress.md` records the answer and its date.
- Removing or keeping work nobody asked for.
- Anything git beyond what the user agreed in this run.

Not the user's: which file to read next, how to phrase a search, the order of independent steps, a fix for a failing lint or test that has one right answer. Do those and say so.

## End-of-run question

Every mode ends with one question about the harness, built from the run and not a fixed sentence. Name up to two moments where the run went worse than it should: the user corrected something, a loop went round more than once for the same reason, a question turned out to be unnecessary or missing. Ask, for example: "The step reviewer sent step 3 back twice for an untested error path. Should build require a test for every error path before the review?" with options yes (record it as a lesson), no, and other. If the run had no such moment, ask nothing. On a yes, record it as a row in the user's ledger, `~/.claude/brahma/lessons.md` (or the file `$BRAHMA_LESSONS` names), created from the template `<skill base dir>/memory/lessons.md` when missing; never in the skill folder, which an update replaces (learn mode, which folds lessons back into the harness, is a work in progress in this release).

## A repeat is a lesson

When the same kind of problem comes back twice in one run (a critic, reviewer or judge raises it again; the user corrects the same thing again), draft a one-line lesson at that point and ask whether to record it. Do not wait for the end of the run. Record only on yes.
# Decision batching

Group independent choices with the evidence already available. Keep dependencies between questions
visible, and ask a dependent choice only after its prerequisite has an answer. Record reserved
choices as task blockers until the user answers. Continue independent tasks when permitted.
Retain per-step check-ins unless the user approves a specific combined cadence. Count questions,
interruptions, unanswered decisions and later rework when evaluating a cadence.

