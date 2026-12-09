# Changelog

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
