# Changelog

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
