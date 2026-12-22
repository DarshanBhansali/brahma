# drishti: plan

Runs for `/brahma plan <what>` and `/drishti` on new work. Interviews the user until requirements.md can be written without guessing, has a critic attack the draft, settles every design choice with the user, then writes a plan sized to the work: every phase outlined, only the next phase detailed into steps, approved phase by phase. A plan says what to build and in which order, never how: no code, file paths or function names. Work that changes existing behaviour uses `modes/change.md`, which builds on this file.

`<skill base dir>` is the brahma skill folder. `<repo>` is `git rev-parse --show-toplevel`. `<spec dir>` is `<repo>/.claude/specs/<slug>/`. Names, the form of every question and which decisions are the user's: `<skill base dir>/assets/asking.md`.

## Steps

1. Read `<skill base dir>/memory/decisions.md` (harness policy) and run `python -I <skill base dir>/scripts/steering.py --mode plan --repo <repo> --json` (project standards). Never ask a question a recorded decision or steering rule answers. Note each that applies; step 8 writes it into requirements.md marked "(decisions.md)" or "(steering: <file>)".
2. Resolve roles. Run `python -I <skill base dir>/scripts/roles.py [the run's flags]` and show the table. Keep the `--json` output as `roles`.
3. Read the input.
   - A sentence: use it as written.
   - An issue number: `gh issue view <n> --json title,body,comments`.
   - A document: read .md directly, .docx through the docx skill, .pdf through the pdf skill.
   Never copy protected records or data rows from the input into anything you write.
4. Propose a short name for the work (`<slug>`: kebab-case, at most 40 characters, in the repo's own words) with one alternative. If `<spec dir>/requirements.md` (or an older `SPEC.md`) already exists with a written Goal, show the Goal and ask whether to revise it or start under a new name. A Goal that still holds only the template comment (standalone research made the folder) counts as new. Once the name is settled, run `python -I <skill base dir>/scripts/spec_init.py --repo <repo> --slug <slug>` (step 8 describes what it does) and create the run record under `<spec dir>/run/` (`assets/execution.md`), so it exists before the scout, the first model dispatch. Note in the run record whether `<spec dir>` existed before this run (`notes: {"spec_dir_existed": true|false}` in the init payload); step 5b's "no plan" relies on it.
5. Scout. First read `<repo>/.claude/specs/CURRENT.md` when it exists: the living spec of what earlier builds made true, kept by build mode (not released yet: when the file is absent, skip this); treat its behaviours as the current state the interview starts from. Then launch `roles.scout.count` Agent calls in one message, subagent_type Explore, model `roles.scout.model`. Brief: "In <repo>, find the code, SQL, deploy files, docs and tests related to: <ask>. Return paths with one line each saying why. Paths only: no file contents, no data rows. Do not edit or run anything." Show the merged path list. Then read the main files yourself: the interview's options and the critic's brief depend on what the code does, not on a path list.
5b. Size the plan. From the ask and the scouting, propose one size with its reason, and ask (AskUserQuestion, recommendation first):
   - no plan: the change fits in one sentence and touches one contained place. Say so, offer to make it directly outside this mode, and stop. Remove only what this run created: when `<spec dir>` was new at step 4, delete it (it holds only the templates and this run's record); when it already existed (a spec being revised), delete only this run's record and leave every earlier file, requirements, research, progress and runs, as it was. The lines `spec_init.py` added to the local `.git/info/exclude` stay; they are local and harmless.
   - short plan: one phase, a few milestones, one part of the system.
   - phased plan: several parts of the system, several independent deliverables, more than about fifteen milestones, or a step that waits on a person or another team.
   Risk outranks size: work on security, protected data or a shared interface gets at least a short plan. The answer sets the interview's depth (a short plan skips the Rollout and Audience banks unless they apply) and is the first line of plan.md.
6. Research. If `<spec dir>/research.md` exists, compare its Decision's "Holds for" (scope, scale, timeline, requirements) with what this run knows; if any changed, or today is past the earliest "Valid until" of its high-rank cruxes (for an older research.md, past `caps.research_window_years`), say what changed and ask whether to refresh it, reuse it, or skip. If it does not exist, ask whether to run it. The question says what scouting found that research could inform (name the two or three open technical choices), what the researchers would look for, and what it costs (`roles.researcher.count` researchers, up to `caps.research_gap_rounds` follow-up rounds), and recommends one way. On run, follow `modes/research.md` as a sub-step (its "Called from plan or change" paragraph), then return here. On skip, note "Research: skipped" for step 8.
7. Interview in rounds with AskUserQuestion, at most four questions per round, from the bank below.
   - A point the interview cannot settle yet goes to Open questions with who answers it (the user, a named person, a query) and which milestones it will block. Record the user's answers word for word, and the number of questions and rounds in progress.md.
   - Name the risk areas the work touches, using the trigger names in `assets/specialists.json` (for example `sensitive_data`, `permissions`, `recovery`, `operations`, `api`, `consumer`, `leakage`). For each, look up the specialist who accepts that kind of work: `python -I <skill base dir>/scripts/roles.py --risk <trigger> --json` (or `--specialty <id>`). Record in requirements.md which checks that specialist accepts. One specialist may accept several checks in turn; this says who accepts, not how many agents run at once.
   - Before each round, settle what the scouting, research.md, decisions.md, steering and earlier answers already answer. Ask only what is left.
   - Every question follows `assets/asking.md`: what you found that makes it necessary, options drawn from the code (file names, existing flags, current defaults), what each option leads to, your recommendation first.
   - Stop when every requirements.md section that applies has an answer or an explicit "unknown". Each "unknown" goes to Open questions.
   - Two or three rounds is usual. Before a fourth, say why it is needed.
8. `spec_init.py` ran at step 4. It created `<spec dir>` with requirements.md and progress.md (or reported the older SPEC.md and STATUS.md if the folder had them) and added `.claude/specs/` and `.claude/reviews/` to the repo's local ignore list, `.git/info/exclude`, once; it never edits the tracked `.gitignore`. Fill requirements.md section by section, with the notes from steps 1 and 6. Fold the research in: three to six lines, the recommendation, and a link to research.md. Delete "Page map and mockup" unless the work is a user-facing page or UI, and "Current behaviour" unless this is change mode.
   - Each check gets a number and a short name that says what it proves: "Check 3: rejects an empty table name".
   - Anything you filled in that the user did not say, the code does not show and neither decisions.md nor steering records is an assumption. Write it, and mark it `[ASSUMPTION]` where it stands.
   - A claim about the user's data is an assumption unless a query result or the user confirms it: a column being there or not, what a label value means, uniqueness, which options can be combined. Put the query or dry run that would settle it next to the tag.
8b. Critic loop on the requirements. Launch one critic (Agent, general-purpose, model and effort from `roles.skeptic`) with `<skill base dir>/assets/critic_brief.md`, `{{KIND}}` = `requirements`, `{{CONTEXT_PATHS}}` = research.md and the scouted paths, `{{DECISIONS}}` = the applying decisions.md rows and steering rules, word for word.
   - For each objection of kind `defect` or `missing`: change the draft, or write one line on why the objection is wrong. Keep the list as "What the critic changed".
   - An objection of kind `user_decision` is never settled by you. It becomes a question in step 9.
   - While an objection of severity high was raised in the last round, send the revised draft to a fresh critic. At most `caps.critic_rounds` rounds. High objections still standing after the last round go to the user in step 9 as they are.
9. Settle the assumptions, the critic's open points, then the requirements.
   - List every `[ASSUMPTION]` and ask the user to accept or reject each (AskUserQuestion, multiSelect, up to four per question; each option says what the assumption is and what it would change if wrong). Accepted: drop the tag and add "(assumed, accepted <date>)". Rejected: ask for the right answer, or move it to Open questions.
   - Ask each `user_decision` objection and each standing high objection as its own question, with the alternatives as options.
   - Show the Goal, the checks, and "What the critic changed" (before → after, one line each). Then ask whether to plan from these requirements: the question names the number of checks and anything still open, and offers "plan from this", "change a check" and "change the goal or scope". Edit and ask again until the answer is to plan. No `[ASSUMPTION]` tag may remain.
9b. User-facing page or UI (requirements.md has a "Page map and mockup" section): before the plan, load the frontend-design skill, write the page map (sections, their order, how the reader moves between them, and for a deck or walkthrough the order it is presented in) and build one representative screen as a mockup under `<spec dir>/mockup/`. Show it (a private artifact or the local preview) and ask whether to build the rest like it, naming what the mockup fixes (layout, type, colour, navigation) and what it leaves open. Change it until the answer is yes. Then add the check "matches the approved mockup at `<spec dir>/mockup/`" with the date of the yes. Scripted checks pass on pages people still find confusing; the mockup is where design and structure get settled.
10. The plan. Do not enter the host's read-only plan mode: step 10b2 writes plan.md and runs the checker. Every approval below is an AskUserQuestion.
   10a. Design choices first, for the whole plan and the detailed phase. Ask now the choices that shape the whole plan (interfaces other phases rely on, data structures and schemas, where code lives, library against own code, error policy across phases, rollout order) and those the detailed phase's milestones need. A choice only a later phase needs waits until that phase is detailed: list it under requirements.md's Open questions with the phase that settles it. In scope now is every choice the build of those milestones would otherwise make on its own (see "Decisions that are the user's" in `assets/asking.md`): interfaces and signatures, data structures and schemas, where code lives, library against own code, error policy, defaults, test approach, rollout order. Ask each through AskUserQuestion: two or three options, what each costs and rules out, the research or code that bears on it, your recommendation first. Write the answers into requirements.md "Design decisions". A plan drafted before these are answered is a plan that made them for the user.
   10b. Draft the plan from `<skill base dir>/assets/plan_template.md`, at the size settled in step 5b. When research.md has a "Plan of action", start from it: its decision steps were answered in the interview, its gate comes first, its other steps are draft milestones, and its **Not doing:** line stays out unless the user brought it back. Say where the plan departs from it and why.
        - Phases first: each phase's goal names the part of the system it changes and what becomes true; its checkpoint names only checks its own milestones serve. A short plan has one phase.
        - Then milestones for every phase: an ID (phase + number, `P1-M3`, never reused or renumbered), an outcome a person can observe, what it needs and what it uses if present, whether it runs beside its wave, an optional size (S, M or L, never days), and the checks it serves. A milestone a person completes says what they hand back and where it is recorded.
        - Steps only for the first phase, which is "detailed"; later phases stay "outline" until they are reached (see "Detailing the next phase"). A step says what it does, the check it serves and the test written first. Keep steps small enough to review and commit one at a time.
        - A milestone claims a check, or a lettered part of one (`8a`), only when that check's test can fully pass once the milestone is done. When a check's test needs work from a later milestone or phase, split the check into lettered parts in requirements.md and give each part to the milestone that completes it. The checker warns when one check is claimed in several phases.
        - Release rule: when finishing a phase alone would leave things unsafe (data written but never read back, a caller half migrated), say under the plan size line that the phase is never released without the next, and ask the user.
        - What, not how: no code, file paths, function or table names anywhere in the plan. Those belong to the build step; requirements.md's Affected areas holds the files.
        - Model updates: milestones change one thing at a time. Start with a fresh baseline on the current model's features, then training windows, then feature sets across the same windows, then estimators. Never jump to the full feature set.
   10b2. Plan checker. Save the draft as `<spec dir>/plan.md` and run `python -I <skill base dir>/scripts/plan_check.py --plan <spec dir>/plan.md --requirements <spec dir>/requirements.md --write` (with `--previous <the plan it revises>` when revising). It fills the Waves table, writes the Coverage table the first time (afterwards it checks that table and never rewrites it, so reviewed proof and open gaps stay), fails on a check no milestone serves or a checkpoint naming a check requirements.md does not have, and draws `<spec dir>/plan.svg`. Fix every problem it reports and run it again until it passes; the critic and the user never see a plan that fails it.
   10b3. The plan's page, from the first draft that passes. Run the page command (see "Keeping the plan's page current") with `--draft`: one self-contained page with the drawing, every phase and milestone with its status, needs, checks and steps, headed as a draft awaiting approval while `--draft` is passed. When the host offers artifacts and `<spec dir>/plan_page.json` records no slug yet, publish it now as a private artifact titled "<short name> plan", write `{"slug": "", "url": "", "published_sha256": ""}` with its values to plan_page.json, add the link to progress.md under Decisions, and give the user the link, so the page follows the critic, analyze and approval rounds instead of appearing only at the end. When plan_page.json already records a slug (a revision, a rerun on an existing spec), republish to it instead; never create a second artifact. Without artifacts, give the local paths of plan.html and plan.svg. Then keep it current as that section says.
   10c. Critic loop on the plan: as step 8b, with `{{KIND}}` = `plan` and `{{CONTEXT_PATHS}}` = requirements.md, research.md and the scouted paths. The critic advises; the checker decides structure. Rerun the checker after any change the critic causes, and republish the page after each round that changed anything.
   10c2. Analyze gate. Launch one fresh agent (general-purpose, model and effort from `roles.skeptic`) with `<skill base dir>/assets/analyze_brief.md`: `{{REQUIREMENTS_PATH}}`, `{{PLAN_PATH}}`, `{{DECISIONS}}` = the applying decisions.md rows and steering rules word for word, `{{CURRENT_PATH}}` = `<repo>/.claude/specs/CURRENT.md` or "(none)". It returns conflicts, gaps, ambiguities, stale claims against the living spec, and order problems across the artifacts — what no single-artifact critic sees. Fix each issue at its source (the artifact its `fix_at_source` names; a fix that changes meaning is the user's call, asked as in `assets/asking.md`) and rerun the gate, at most `caps.analyze_rounds` rounds; republish the page after each round that changed anything. Issues still open after the last round go to the user at 10d as they are.
   10d. Approve phase by phase. Show the drawing (`plan.svg`), the Phases table and what the critic changed.
        - First the outline: ask whether the phases, their order and every phase's milestones are right: approve; change a phase or milestone (the user says what); drop or defer a milestone (it moves to requirements.md "Deferred" with its checks).
        - Then the detailed phase: show its milestones with their steps and ask approve, change or defer, milestone by milestone where the user wants to, for the phase as a whole otherwise. A change that affects a later phase is said before that phase is asked about again.
        - Rerun the checker after every change an approval round causes, and republish the page after it, still as a draft. When the outline and the detailed phase are approved, run step 11's consistency check and add its specialist checks first, and run the checker once more. Then show the assembled plan with the SHA-256 of plan.md and requirements.md as they now stand and ask for the final yes. Those exact bytes are what gets built from: after the yes, either file changes only through a revision that is approved again.
11. Before the final yes (10d), run the consistency check below; the checker wrote its table under "## Coverage". If it finds a gap, settle it with the user (change the requirements, the plan, or both) and approve the changed parts again. After the final yes, record the approved bytes and fill progress.md: Where it is "planned, nothing built"; Next = the first milestone's first step; Decisions = the short name and the role table from step 2, kept beside the page's link from step 10b3.
   - Specialist checks: for each check a specialist accepts (step 7), record in requirements.md the specialist, what they judge and the private evidence file the build must leave for them. A user-facing page that matters gets a check that a person can walk through it unaided; a number that matters gets what it estimates, its assumptions and how to read it.
   - Run record: the detailed phase's milestones are the run record's tasks (`assets/execution.md`); an outline phase's milestones are registered when that phase is detailed. Register each with its ID, its Needs as prerequisites, its checks (an `enabling` milestone with the check `enabling`) and any open question that blocks it; when a milestone is done, `run_state.py complete` marks it, and record the SHA-256 of plan.md and requirements.md as the approved versions. What can start is the checker's first wave less any milestone an open question blocks: write it under Next in progress.md, and each blocked milestone with its blocker. A blocked milestone stays blocked until its answer is recorded.
   - The plan's page. Once progress.md is filled, run the page command without `--draft` and publish as "Keeping the plan's page current" says: the approved plan, with what can start now. (A host that gained artifacts only now has no slug in plan_page.json yet, so this creates the artifact as 10b3 says.)
   - Revising work that has started (progress.md has Done lines): first copy the old plan to `plan-<YYYY-MM-DD>.md` and pass it to the checker as `--previous`, so no milestone is renumbered. A milestone whose outcome changes gets a new ID and its old ID goes under the plan's `## Retired` section, never reused; a Done line under a retired ID stays as history and the page no longer counts it. Record the approval of the revised files with `run_state.py approve` (their SHA-256, the new authority and input, and the tasks the revision makes stale), which keeps finished work and lets resume accept the new bytes. Keep progress.md: put the new plan's unbuilt steps under Next, list under Next any built step the revision makes stale, and add the revision and its date under Decisions. Never reset Done, Not verified, Left as is or the commit choice.
12. Reply with the paths and the plan page's link. Build mode is not released yet: say so, and that the detailed phase's steps are what a person or an agent builds from, one step at a time, keeping progress.md's Done, Next and Checkpoints current; when a phase's checkpoint checks pass, `/brahma plan <slug>` details the next phase. Say also that the page does not follow progress.md on its own: after each Done line, or any other change to plan.md or progress.md, whoever builds runs the page command (give it in full, with these paths, without `--draft`) and publishes as "Keeping the plan's page current" says: from disk, to the slug in plan_page.json, skipped when the bytes match `published_sha256`. Name that section so a later session can follow it. Then the end-of-run question (`assets/asking.md`).

## Keeping the plan's page current

From step 10b3 on, the page is drawn from plan.md and progress.md and never edited by hand; plan.md stays the record.

- The page command is the 10b2 command (`--requirements`, and `--previous` while revising) plus `--html <spec dir>/plan.html --progress <spec dir>/progress.md`, so every redraw also runs the coverage and renumbering checks. Pass `--draft` from the first draft until the final yes (10d), and again while a revision or the next phase is being detailed, until that is approved.
- Any change to either file (a critic or analyze fix, a change an approval causes, a decision or lesson recorded, a milestone done, a checkpoint recorded, a revision, the next phase detailed) runs the page command and then publishes.
- Publishing: compare plan.html's SHA-256 with `published_sha256` in `<spec dir>/plan_page.json` and skip when they match (the checker writes identical bytes for identical inputs). Otherwise publish to the slug plan_page.json records, never a new artifact, so the link never changes; with no slug yet, create it as 10b3 says. Publish from disk: hand the artifacts tool the path of plan.html, served as `index.html` (a file-publishing tool such as `publish_files`), never the page's text, which would cost its whole size in output tokens every time. In a session that did not publish the last version, read the artifact's live version first and pass it as the base version. After a publish succeeds, write the new SHA-256 to `published_sha256`; after one fails, leave it, so the next change publishes again. If the tool refuses the path, do not paste the page: give the local path and say the page is not updated.
- With plan.md unchanged the rerun rewrites the same bytes, so the approved SHA-256 still holds. plan_page.json is not plan.md or progress.md, so writing it does not trigger a republish. Never share or publish the page more widely: who sees it is the user's choice.

## Detailing the next phase

Runs for `/brahma plan <slug>` when plan.md has an outline phase and the detailed phase before it has passed its checkpoint, or when the user asks for the next phase early. Build mode is not released yet, so the checkpoint is recorded here: ask the user whether the detailed phase's checkpoint checks pass and how they were checked, and write `- P<n>: checkpoint passed <date>, <how it was checked>` (or `checkpoint failed`) under progress.md's `## Checkpoints` before going on. Writing that line changes progress.md: run the page command without `--draft` and publish, since nothing is drafted yet.

1. Read requirements.md, plan.md, progress.md and research.md. Copy plan.md to `plan-<YYYY-MM-DD>.md`. From here until this phase's final yes, the page command runs with `--draft` and `--previous <the copy>`.
2. Say what the finished phase taught that bears on the next one: a check that needed a different approach, a deferred milestone, anything progress.md records under Left as is or Not verified. Ask whether the next phase's goal and milestones still hold, and change them first if not.
3. Step 10a for the choices deferred to this phase (requirements.md's Open questions name them) and any the finished phase raised, then 10b for this phase only: mark it "detailed" and write its steps; earlier phases keep their steps, later phases stay outlines.
4. Step 10b2 with `--previous <the copy>`, then 10b3 (republishing to the recorded slug), then 10c, then 10d for this phase (its final yes on the exact bytes), republishing as a draft after each change. Then record the approval with `run_state.py approve` (the new SHA-256 of plan.md, and of requirements.md if it changed), register this phase's milestones in the run record, progress.md (Next = this phase's first milestone's first step) and the plan's page, republished without `--draft` to the artifact plan_page.json records.

## Consistency check

Read-only; you do it, no agents. Compare requirements.md with plan.md and fill one table, Check | Milestone and steps | Proof (test name, command or query) | Gap:

- every check is served by at least one milestone, and every milestone names at least one check or says "enabling"; in the detailed phase, every step names its check;
- every part of the system a phase goal names is under Affected areas, or the gap names it;
- each step's proof is the check's own or a stronger one;
- no step depends on an Open question or an `[ASSUMPTION]`;
- every design choice a step relies on is in "Design decisions" with the user's answer;
- the Test strategy names what proves each check: a test carrying its number, or for a dev run, query or observable, the command or query itself.

An empty Gap column on every row passes. Any gap is settled with the user, never by guessing.

## Question bank

Ask in the user's terms and in the form `assets/asking.md` gives. Skip any question already answered.

### Goal
- What should be true when this is done that is not true today?
- What problem does it solve? Where did the ask come from: an issue, a request, an incident?
- How will you know, a month later, that it was worth doing?

### Audience (docs, walkthroughs, pages, decks)
- Who reads it, and what do they already know?
- Which ideas are new to them? Each one gets an explainer of its own, and a check that names it.
- Will it be presented, read alone, or both? Presented: the content follows the talk order (what you run, what comes back, then how it works). Read: it also needs a way back to any part.

### Design (user-facing pages or UI)
- Is there a look you consider the bar: a site, a page, a deck? Which direction: keynote, product docs, diagram-first, a mix?
- Brand rules that apply (palette, type, logo use)?
- Which screen best represents the whole? It becomes the mockup in step 9b.

### Scale and timeline
Skip what research.md's "Problem and frame" already answers.
- How big is it now, and within the timeline: callers, jobs, records or requests a day, data size? Estimates are fine.
- When is it needed, how long must it last, and what effort is it worth?

### Non-goals
- What is close to this but out of scope?
- What must not change: interfaces, outputs, schedules, other owners' code?

### Users (requirements.md: Goal, "Who uses it")
- Who runs or calls it: a person, a scheduled job, a SQL function, a notebook?
- From where, and with what permissions?
- What do they see when it fails: exit code, message, row, email?

### Checks
Rule: each check is a command, a query or an observable that the reviewer and the judge can run without asking anyone. A check only a person can observe (a page reads clearly, a label is right) names who observes it; build records their observation as its evidence, and a phase whose checkpoint is all observations is passed that way rather than by the verifier. Number them Check 1, Check 2, and so on, each with a short name. Reject "works", "is fast" or "is robust" until it has a command and an expected result, or a number.
- How would you show this works? Which command, and what output do you expect?
- Which query proves the data is right? What count, value or absence?
- Which failure should happen, and what should the caller see?
- What must stay the same: an existing test passes, a signature is unchanged, an output is identical?

### Constraints
Confirm which apply. Do not re-ask what decisions.md or steering records.
- Target runtime from the repo's pins file or CLAUDE.md, else steering; the repo's pinned library versions.
- Data protection, when the work touches protected or personal data: the steering rules that govern it.
- No new hosted services; third-party packages only when unavoidable.
- Scheduler independence: nothing depends on the scheduler passing ids or settings.
- No fixed seeds: randomness draws a seed per run and records it.
- Anything else: run window, memory or time budget, grants and owners?

### Affected areas
- Is the scout's path list complete? Anything to add or drop?
- Which SQL objects, grants, deploy files, cron or service entries change?
- Anything outside this repo: another repo, a request to data engineering, a shared helper?

### Test strategy
- Where do the tests live: this branch, or a separate branch with patches?
- Which checks get unit tests, and which a run on dev?
- Which interpreter runs the tests: the environment with the repo's pins, by path?
- Each test names the check it proves, in its name or docstring (`test_check3_...` or `"""Check 3: ..."""`), so the coverage table, the step reviewer and the judges can find it. Any reason that cannot work here?
- Which fixtures? Synthetic only, never real personal data rows.
- Does anything need output from a system the harness can't reach (a server, a database, a scheduler)? Then plan one capture script the user runs, with a splitter that files its output, instead of asking for pastes piecemeal. Run the checker on the first real capture before trusting it: formats assumed in advance break on real output.

### Rollout and rollback
- Dev first? In what order is it deployed, and by whom?
- How is it rolled back? What cannot be rolled back: data written, a schema dropped?
- Do existing callers need to migrate, and who does it?

### Deferred (requirements.md: Non-goals, "Deferred")
- What are you choosing to leave for later?
- What would make you pick it up?

## Guardrails

- Never re-ask a recorded decision. Never guess an answer: write "unknown" and list it under Open questions. Anything inferred is tagged `[ASSUMPTION]` until the user accepts it.
- Never settle a design choice or a `user_decision` objection yourself. The critic never edits files.
- requirements.md says what and how to check, not how to build. The how goes in plan.md, after the design choices are answered.
- A check you cannot write a command or query for is not finished. Ask again.
- Write only under `<spec dir>`. Nothing commits, pushes, checks out, switches or stashes.
