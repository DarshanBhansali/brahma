# brahma

**A multi-agent development harness for Claude Code.** It is built to cover the whole loop:
researching prior art, writing the spec, building it step by step, reviewing the branch, fixing
what's found, and learning from every run.

> **This release ships research (`/sanjaya`), plan (`/drishti`) and review (`/vetala`).** Build, fix and
> learn are a work in progress; their sections below are placeholders for now.

<p align="center"><a href="docs/steps.md"><img alt="The brahma loop: a lotus with six petals around brahma (research, plan, build, review, fix and learn), each leading to its steps, who does them, and what it produces" src="docs/brahma-loop.svg" width="100%"></a><br>
<sub>Click the diagram for every step in detail. Research, plan and review are ready; the other petals are a work in progress.</sub></p>

## Why brahma research

- **It settles a decision, not a topic.** It frames the problem, scope, scale and timeline, lists
  the options (doing nothing and reusing what you already have among them), and researches only the
  questions that could change which option wins.
- **Evidence, not opinion.** Every source is fetched before it is cited, every claim behind the
  decision is checked against the page by an agent that didn't write it, and a cold reader must be
  able to act on the result before you see it.
- **You make every decision.** The frame, the requirements, the options, what may be fetched and
  whether to go another round all come to you as clear questions with options and a recommendation.
- **Private by default.** Researchers see a public version of the question with no personal,
  organization or project names, and every request is checked against your withheld-names list.

## Install

```
/plugin marketplace add DarshanBhansali/brahma
/plugin install brahma@brahma
```

With the plugin, add the `brahma:` prefix to the short names used below: `/brahma:sanjaya`, `/brahma:vetala`.

Or install locally: clone this repo, copy or link `skills/*` into `~/.claude/skills/`, and copy
`agents/brahma-researcher.md` into `~/.claude/agents/`.

---

## Research: `/sanjaya`

Settle a technical decision before you design, with evidence from papers, the web and real code.

- **Frames the decision, not a topic:** the problem behind it (asked on its own: what hurts, for
  whom, how you know), its scope, its scale now and later, and the timeline (when it's needed, how
  long it must last, the effort it's worth). An unknown problem keeps "do nothing" in play as a
  local crux, answered by you rather than by research.
- **Lists the options, starting at home:** do nothing, and reuse what already exists, found by
  reading your repo and in-house libraries locally, before building or adopting anything.
- **Finds the cruxes:** the questions whose answers would change which option wins. Research goes
  to those, at a depth that fits the stakes, and stops once no answer it could find would change
  the choice.
- **You approve the requirements**, each tagged with where it came from, and choose the build
  constraints (standard library first, no new hosted services, few packages) and the runtime.
  Then a public brief with no
  personal, organization or project names, rendered by a script so every researcher gets the same
  text. An in-house option is described by what it does, never by its design, so researchers judge
  the evidence rather than the lead's preferred design. You approve it, and can add your own
  sources, which are checked first so a site that refuses automated reading is caught before you
  approve.
- **Searches in parallel:**
  - papers: arXiv, Crossref, OpenAlex (conference papers too), Semantic Scholar for citation trails,
    and OpenReview for machine-learning conferences;
  - the web and Hacker News for practitioner posts, talks and post-mortems;
  - GitHub and your language's package registry (PyPI, npm, crates.io, Maven Central or Go) for
    open-source projects.
- **Reads everything that bears on the question:** full texts and PDFs, documentation, posts, READMEs,
  source files and issue threads. When only an abstract is open, it looks for a free full-text copy
  first. You approve each round's pages as one batch, or approve one policy for the run (which
  hosts, whether other public pages are allowed, how many requests) and batches inside it run
  without asking.
- **Follows leads within a round:** what a researcher reads can point to more (a cited paper, a linked
  post, a repository file), which is fetched and read in the same round, up to two hops.
- **Reads the code of the best-fitting repositories:** how they actually solve the problem, plus license,
  last release, maintenance, dependencies, runtime support, known issues and the cost of borrowing
  the idea. Nothing is installed, cloned or run.
- **Tells production code from demos:** every project gets a maturity class (production, small and
  maintained, demo or tutorial, hobby, abandoned) backed by downloads and releases, a bus factor
  (one maintainer, several, an organisation), and a legitimacy check against invented and lookalike
  package names; anything that could be adopted gets its security record (open advisories, checked
  one package at a time, and its OpenSSF Scorecard) and how it fails in practice. Mature, production-ready solutions are preferred, and only they can be adopted,
  but a good idea from a proof of concept or demo still makes the comparison as something to borrow.
- **Labels every source by type:** peer-reviewed, preprint, official docs, engineering blog, vendor,
  personal blog, forum or code. Evidence resting only on vendor, blog or forum sources never counts
  as strong.
- **Gets a second opinion on the cruxes that matter:** a researcher on a different model answers the
  high-rank cruxes on its own, with the options shuffled under neutral labels; if it leans the other
  way, the crux is marked conflicting. Every researcher states its lean per crux in a fixed field, so
  the comparison is mechanical.
- **Verifies every source and checks coverage** crux by crux, sending researchers back only where an
  answer could still change the decision. When nothing could, you see the coverage table and can
  still ask for one more round. A fresh agent then checks each claim behind the decision
  against the page actually captured, and in-house evidence is cited with its file, lines and an
  exact quote. Before you see `research.md`, a script confirms that the decision, frame and options
  are complete, that every crux has evidence and a valid-until date, that every source was actually
  fetched, that no claim was refuted, that every "strong" finding rests on two sources read in full,
  that agree and are confirmed by the claim check, and that nothing is adopted that is below
  production grade, has a doubtful name, does not run on your runtime or has an open advisory.
  Corrected claims are re-checked on a cheaper model, starting where the first check found them.
- **Reads it cold before you do:** a fresh agent that saw none of the research gets only
  `research.md` and must say what it would do first, how it would know that worked, and what it
  would need to ask. Where the document made it guess, the gap is fixed (or becomes an open
  question for you) and a new reader tries again; a document nobody can act on is never shown as done.
- **Guardrails:**
  - the withheld-names list is seeded from your repository, git identity and private domains for you
    to review, and every request and search is checked against it;
  - researchers run as an agent with no web tools, so every request goes through the checker; they
    do see the local file paths of the pages they read, which never leave your machine, and any
    query or proposed read that repeats a withheld name from them is refused;
  - text inside fetched pages is treated as data, never as instructions;
  - private and internal addresses are never fetched;
  - each site's `robots.txt` is honored and requests to one host are paced;
  - sites that block automated access (Google Scholar, DBLP, the PyPI inspector) are skipped, never
    worked around.

  Optional keys, sent as headers and never in a URL: `GITHUB_TOKEN` (raises GitHub's limit of 60
  requests an hour) and `SEMANTIC_SCHOLAR_API_KEY` (avoids its shared rate limit).

```
/sanjaya whether and how to expire our structured logs
```

**Output:** `.claude/specs/<slug>/research.md`, decision first: the recommendation, how confident it
is, the runner-up, the strongest case against it, what would change it and the scope, scale and
timeline it holds for; then a **plan of action**: the open decisions you answer first, a gate that
must pass before anything is built on it (and what happens if it fails), the steps in order with how
you'll know each is done and a rough size, and what is deliberately not being done. Then the evidence by crux and the comparison of options. Plan mode takes those steps as its draft milestones and offers to refresh stale research. `research_recheck.py`
can run on a schedule you choose: it reports when the research's fast-moving facts pass their
valid-until date and any new security advisories against an adopted package, or against the
runner-up and the packages whose ideas you borrow.

**Details:** [every research step](docs/steps.md#research)

## Plan and change: `/drishti`

Turn an idea, an issue or a document into a spec with numbered checks, and a plan sized to the work.

```text
/drishti add retries with back-off to the nightly export
/drishti change make the writer stop after three attempts
```

A scout maps the related code (in change mode, also its callers, tests, SQL and deploy entries) and
proposes a size: no plan for a one-sentence change, a short plan, or a phased plan. You are
interviewed in short rounds until every part of `requirements.md` is answered; a critic who never saw
the conversation attacks the draft, and every design choice comes to you with options and a
recommendation. The plan is phases of milestones with stable IDs (`P1-M3`), each with an outcome you
can observe, what it needs and the checks it serves. Every phase is outlined; only the next one is
detailed into steps. It says what and in which order, never how. A checker with no model must pass
before anyone reads it (no reused IDs, no broken or circular dependencies, no code or paths, every
check covered), then a critic and an analyze gate read it, and you approve the outline once and each
phase as it is detailed, with a final yes on the exact files.

**Output:** `.claude/specs/<slug>/requirements.md`, `plan.md` and `progress.md`, plus a page with the
plan drawn as a roadmap (`plan.html`, `plan.svg`), published as a private artifact where the host
supports it from the first checked draft (marked as a draft until you approve) and republished under the same link whenever `plan.md` or `progress.md` changes. Build mode is not released yet: the detailed phase's
steps are what you, or an agent you direct, build from.

**Details:** [every plan step](docs/steps.md#plan)

## Build: `/nirmana`: work in progress

Build the approved plan step by step, each step reviewed by an agent that didn't write it, then graded by judges.

## Review: `/vetala`

Find what's broken on a branch before you test it, with every changed file read and every finding
ranked by its evidence.

```mermaid
flowchart LR
    S[Scope] --> L[Slice] --> F[One pass per slice] --> M[Merge] --> G[Grounding check] --> O[Ranked report] --> C[Comment drafts]
```

- Pins exact commits, including uncommitted work, so every agent reads the same code. A deterministic
  scanner checks for secrets, destructive SQL and personal paths before any model runs.
- On a pushed pull request with CI, it reads the PR's check results instead of linting locally. On a
  pull request it never runs the test suite: whether the tests prove the change is part of the review.
- Splits the branch into slices along its folders, every changed file in exactly one (the coverage
  ledger). Each slice gets the files it is most linked to (imports, file names, SQL objects) as context.
- One comprehensive finder reads each slice in full, with the review checklist (correctness, tests,
  security, data hygiene, SQL privilege, schema changes, runtime and more) and your team's rules.
- Findings at one place are merged and kept once, with how many passes raised them.
- A grounding check looks for each finding's quoted code at the cited lines and whether the branch
  changed them. The evidence tier ranks the finding; nothing is deleted by a check or a vote.
- A slice no pass returned is reported as NOT REVIEWED. Findings you've declined before aren't raised
  again.
- A comment check re-reads every finding in independent passes and drafts a short inline PR comment or
  a skip for each; a majority makes a draft. Nothing is posted until you name the numbers and say yes.

```
/vetala                                  # current branch against main or master
/vetala feature/x --base develop --deep
/vetala --passes 2                       # two finder passes per slice
/vetala --no-comments                    # skip the comment check
```

**Output:** `.claude/reviews/<branch>-<date>.md`, plus a review page with one card per finding
(severity, evidence tier, impact, fix, alternatives), tick boxes, sorting, grouping and filters by
severity, file kind, PR comment state, slice and folder, and the PR comment drafts.

**Details:** [every review step](docs/steps.md#review)

## Fix: `/sanjivani`: work in progress

Fix the findings you choose, and remember the ones you decline.

## Learn and consolidate: `/medha`: work in progress

Turn what went wrong into lessons, folded back into the harness after a tested diff you approve.

---

## Configure

**Agents:** `skills/brahma/assets/config.json`. The standard preset:

| Role | Model · effort | Used by |
|---|---|---|
| researcher | opus · high (×3) | research |
| scout | sonnet · medium | research, plan |
| skeptic | opus · high | research claim check, plan critic and analyze gate |
| finder | opus · medium (1 pass per slice) | review |
| merger | opus · high | review |
| checker | haiku · low | review grounding check |
| relocator | sonnet · medium | review, when the checker misses a quote |
| commenter | opus · medium (×3 passes) | review comment check |

The research second opinion runs on a different model from the researchers.

- **Presets:** `quick` uses one researcher, no second opinion and one comment pass; `deep` uses five
  researchers and raises finder effort. Review picks a preset by the size of the diff unless you set one.
- **One-off overrides:** flags such as `--researchers 2`, `--finder-model sonnet` or `--passes 2` change a
  role for one run.
- **Cost:** a review costs about one finder pass per slice, a cheap check per finding, and the comment
  check's passes over batches of findings.
- **Vertex AI and Bedrock:** your project may not allow every model a role asks for. When one is
  refused, brahma reruns that role on your session's model and tells you. To fix it for good, point
  each model name at one your project allows with Claude Code's `ANTHROPIC_DEFAULT_OPUS_MODEL`,
  `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL` and `ANTHROPIC_DEFAULT_FABLE_MODEL`
  (the `env` block of `~/.claude/settings.json`). On Vertex AI, some Claude models also need data
  sharing with Anthropic enabled for the project, which is your project admin's decision.

**Your standards:** runtimes, data-protection rules and house style go in steering files,
`~/.claude/steering/*.md` or `<repo>/.claude/steering/*.md`. Every agent gets them word for word.

**Private settings:** local library paths (searched before anything outside) and team names go in
`~/.claude/brahma.local.json`, which is merged over `config.json` and never ships. Its `research`
section adds sources researchers should always consult, hosts to block, and your organization's
domains to keep private:

```json
{
  "library_sources": {"our_logging_lib": "/path/to/our_logging_lib"},
  "research": {
    "sources": [{"name": "Our platform docs", "url": "https://docs.example.org/", "covers": "deploy limits"}],
    "blocked_hosts": ["paywalled.example.com"],
    "private_domains": ["internal.example.edu"]
  }
}
```

## Guardrails

- No `commit`, `push`, `checkout`, `switch`, `stash` or `reset` unless you say so in that session.
- No data rows, personal identifiers or secrets in prompts, logs, specs or queries.
- Agents that review never edit files. No PR comment is posted without your yes for those numbers.
- Everything it writes goes under `<repo>/.claude/specs/` and `<repo>/.claude/reviews/`, kept out of git
  through `.git/info/exclude`.
- It shows the agent roster before anything launches, and asks before anything leaves your machine.

## Requirements

- Claude Code with `AskUserQuestion` and a web search tool; review also needs the Workflow tool, and
  `gh` for pull request CI results and posting comments.
- git, and Python 3.9 or later. The scripts use the standard library only.
- Developed on Windows with Git Bash; it hasn't been tested on macOS or Linux yet.

Run the tests (no model calls): `python -I skills/brahma/scripts/run_evals.py`. The review workflow
checks also need `node`; without it they are skipped.

## License

MIT. See [LICENSE](LICENSE).
