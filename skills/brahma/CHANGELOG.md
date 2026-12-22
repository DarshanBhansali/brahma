# Changelog

## 1.2.4 (2026-12-22)

Research mode: the research page.

- `scripts/research_page.py` draws research.md as one self-contained page,
  from research.md and nothing else: the research question as its heading,
  the author, the question with the requirements it is judged against, the
  short answer, a summary strip in plain words, the decision, the options
  against the requirements (option letters in their own column, cells
  coloured meets, partial, no or unknown), the evidence by crux with its
  strength, the Plan of action, and the sources, collapsible and linked. A
  section research.md lacks shows as missing; nothing is filled in for it.
- The template gains two optional lines: `Author:` at the top, and
  `**Short answer:**` in the Decision, shown whole; without it the page uses
  the Recommendation's first sentence. The frame now opens with the research
  question, ending in a question mark.
- Step 12 publishes the page as a private artifact once `research_check.py`
  passes and keeps it current as the plan's page is kept: one link, recorded
  with the SHA-256 of the last published bytes in `research_page.json`,
  republished from disk after any change to research.md and skipped when the
  bytes match.

## 1.2.3 (2026-12-22)

Plan mode: the plan's page stays current.

- The page is published as soon as the first draft passes `plan_check.py`,
  headed as a draft awaiting approval (`plan_check.py --draft`; once any
  milestone is done the banner says only the changes await approval), and
  republished to the same artifact after each critic and analyze round and
  each change made while approving. The final yes drops the banner.
- Any change to `plan.md` or `progress.md` republishes it, not only changes to
  `plan.md`. The slug, link and SHA-256 of the last published bytes live in
  `<spec dir>/plan_page.json`; a republish whose bytes match is skipped.
- Pages (plan and review) are published from disk by path, never pasted into
  the tool call, which cost the page's size in output tokens each time.
- While build mode is unreleased, step 12's reply gives whoever builds by hand
  the full checker command to rerun and republish after each Done line.

## 1.2.2 (2026-12-18)

- Lessons now live outside the skill, in `~/.claude/brahma/lessons.md` (or the
  file `$BRAHMA_LESSONS` names), so a plugin update no longer leaves them
  behind and your repository names stay on your machine. `memory/lessons.md`
  is now only the template for a new ledger.

## 1.2.1 (2026-12-18)

Review mode: the comment check.

- PR comments are three lines, labels in bold: `**Priority:** HIGH|MEDIUM|LOW`,
  `**Claim/impact:**`, `**Proposed fix:**`. `comments.py merge` marks a draft
  in any other shape as not postable; the limit is 380 characters.
- Each comment-check pass also votes a severity with a reason, at no extra
  agent. When more than half agree, that severity is the posted Priority and
  the report (`render_report.py --comments`) and page show it beside the
  finder's; without a majority the finder's stands. Order and numbers stay
  the finder's.

## 1.2.0 (2026-12-15)

Review mode (`/vetala`, `/brahma review`).

- Scope and pin: the base and head commits are pinned (uncommitted work as a
  `scripts/snapshot.py` commit no branch points to); `scripts/scope.py`
  classifies the diff, suggests a preset by size and picks the applicable
  entries of the review checklist (`assets/dimensions.json`); the
  deterministic scanner (`scripts/scan.py`) runs before any model. A pushed
  pull request with CI uses its CI results; an unpushed branch gets
  `scripts/lint_changed.py`. A pull request's test suite is never run.
- Slices: `scripts/slice.py` splits the change along its folders, every
  changed file in exactly one slice (the coverage ledger), each with the
  changed files it is most linked to as context; `scripts/context_pack.py`
  maps changed Python symbols to their callers.
- `assets/review.workflow.js`: one comprehensive finder pass per slice
  (`--passes N`), findings at one place merged and kept with how many passes
  raised them, and a grounding check per finding (a cheap checker, then a
  relocator on a miss) whose tier ranks the finding and never deletes it. A
  slice no pass returned is reported as NOT REVIEWED.
- Findings you decline and don't want raised again go to a per-repo
  suppression store (`scripts/suppress.py`); later reviews shelve their
  look-alikes.
- Report and page: `scripts/render_report.py` writes
  `.claude/reviews/<slug>-<date>.md` from `assets/report_template.md`;
  `scripts/render_artifact.py` fills `assets/review_artifact.html`, a page
  with one card per finding and filters by severity, file kind, PR comment
  state, test verdict, slice and folder. Every number shown is the report's.
- Comment check: `scripts/comments.py` and `assets/comment_check.workflow.js`
  run independent passes that draft a one- or two-sentence inline PR comment
  or a skip per finding; a majority makes a draft and anchors are checked at
  the pinned commit. Nothing is posted without your yes for named numbers.
- Roles: `finder` is now one pass per slice; new `merger`, `checker`,
  `relocator` and `commenter`; the unused `hunter` and `arbiter` roles and
  `findings_per_dimension` are gone. New caps `slice_lines`,
  `slice_context`, `slice_passes`, `comment_batch`; `roles.py --passes`
  replaces `--cap`, `--discovery` and `--verification`.
- Tests: review unit tests (render, inputs, scan, slice, suppress, context
  pack, comments) and `evals/unit/workflow_checks.cjs` for both workflows
  (needs `node`; skipped without it).
- Fixes from a trial review of a private 81-file, 15,000-line pull request:
  `snapshot.py` reads blobs with one `git cat-file --batch` (pinning a
  4,758-file repository went from over fifteen minutes to fifteen seconds);
  an empty local config overlay counts as none, and a bad one is named in
  the error; the workflow records its roles, so the report's Roles section
  is filled; `comments.py merge` reads the saved Workflow output and fails
  when no verdict matches instead of writing an empty file; review step 3
  spells out `authority.json`.

## 1.1.1 (2026-12-15)

- `scripts/plan_check.py` no longer rejects the Coverage table it wrote: the
  check for code, file paths and calls in plan prose skips the Coverage
  section, whose Proof column copies each check's proof from
  `requirements.md`. The table's own checks are unchanged.
- The user guide says you confirm each phase checkpoint before the next
  phase is detailed.
- The unit tests stop at the start if the temp folder resolves inside the
  repo.
- Two open lessons in `memory/lessons.md`: rerun `plan_check.py --write`
  after any plan edit, and ask about token caps before the first review
  dispatch on a host that can't enforce them.

## 1.1.0 (2026-12-15)

Plan and change modes (`/drishti`, `/brahma plan`, `/brahma change`).

- A scout maps the related code and proposes a plan size: no plan, a short
  plan or a phased plan. Change mode also maps callers, tests, SQL and deploy
  entries, and keeps a Current to New behaviour table.
- An interview in short rounds fills `requirements.md` with numbered checks;
  inferences stay `[ASSUMPTION]` until you accept them. A critic who never
  saw the conversation attacks the requirements and the plan
  (`assets/critic_brief.md`), and an analyze gate reads them together
  (`assets/analyze_brief.md`). Risky work names the specialist who accepts
  it (`assets/specialists.json`).
- Plans follow `assets/plan_template.md`: phases of milestones with stable
  IDs (`P1-M3`), outcomes, needs, optional sizes and the checks each serves.
  Every phase is outlined and only the next one is detailed into steps; no
  code or file paths. Retired IDs are never reused.
- `scripts/plan_check.py` (standard library, no model) must pass before
  anyone reads a plan: IDs, dependencies, checkpoints, coverage of every
  check, and the no-code rule. It works out the waves and draws the plan as
  `plan.svg` and a roadmap page, `plan.html`, published as a private artifact
  where the host supports it and republished as the plan changes.
- Approval is phase by phase, with a final yes on the exact files; their
  hashes are recorded in the run record (`run_state.py approve`, `complete`,
  run notes).
- Build mode is not released yet: the detailed phase's steps are what you,
  or an agent you direct, build from.

## 1.0.2 (2026-12-09)

Fix from a trial on Vertex AI.

- A role whose model the provider refuses (a 403 such as Vertex AI's data
  sharing requirement, or a model the project has not enabled) reruns once on
  the session's model. Later roles on that model go straight to it, and the
  user is told which model was refused and which roles switched
  (`assets/execution.md`, "Refused model").
- README: a Vertex AI and Bedrock note under Configure, with the
  `ANTHROPIC_DEFAULT_*_MODEL` settings that fix it for good.

## 1.0.1 (2026-12-08)

Fixes from the first install trial.

- Research runs outside a git repository, as documented: `query_check.py`
  checks that capture folders are Git-excluded only inside a work tree (they
  must still be under `.claude/specs/`). It refused every batch before.
- Saved web searches count against the run policy's `max_searches`: approving
  a search checks the cap, saving it spends it. `--save-search` needs the same
  approval flags as the search (`--policy` and `--policy-sha256`, or
  `--approved-sha256`). The usage file is `<policy stem>.usage.json`.
- Research mode asks the token budget in step 3, with scale and timeline, and
  creates the execution record there, before step 4's scout; step 6 shows the
  depth's cost against it.
- Tests: test_research_plugin_trial.py.

## 1.0.0 (2026-12-07)

First public release: research mode (`/brahma research`, `/sanjaya`).

- Decision-first research: problem, scope, scale and timeline; options with
  doing nothing and local reuse; ranked cruxes; research stops when no answer
  could change the leading option.
- Literature (arXiv, Crossref, OpenAlex, Semantic Scholar, OpenReview),
  articles (web search, Hacker News, Stack Exchange) and open source (GitHub,
  package registries), fetched through one checked dispatcher with a
  withheld-names list, robots.txt, pacing and an optional run policy.
- Maturity, legitimacy and security for every candidate; a second opinion on
  another model; a claim checker and a cold reader before research.md is
  shown; `research_check.py` must pass; `research_recheck.py` for adopted and
  watched packages.
- Plan, change, build, review, fix and learn modes are a work in progress.
