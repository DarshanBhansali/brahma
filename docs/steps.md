# brahma, step by step

This page explains each step of the README diagram, where a dot is one agent (the main session or a single subagent), three dots are several agents, a diamond is a check that runs without a model, and `YOU` is your decision. Models and efforts named below are the `standard` preset defaults in `assets/config.json`; presets and flags change them.

<a id="research"></a>
## 1 · Research (`/sanjaya`)

Use it to settle a technical decision before you design: start it with a question, or with the short name of an existing spec folder.

<a id="research-1"></a>
### 1. Frame the decision

The main session frames a decision, not a topic, before anyone searches. If you named a spec folder, it reads what that folder already says and asks only what is missing. Otherwise it asks two rounds of questions. The first: the decision, with a short name for the folder; the problem behind it, as its own question (what hurts, for whom, how we know); and the scope (in, out, who uses it). The second: the scale now and later, in numbers, estimates allowed, and the timeline (when it's needed, how long it must last, the effort it's worth), and a token budget for the run's agents (or "uncapped"). Any answer can be "unknown"; an unknown that could change the choice becomes a crux, and one research cannot answer (an unknown problem keeps doing nothing in play) is a local crux, answered in the interview. A scout then reads your repository and the folders in `library_sources`, locally, for what already does the job, so the options start with doing nothing and reusing what exists, then building and adopting.

<a id="research-2"></a>
### 2. Approve options and cruxes

You approve the requirements and the options in one round of questions, and the main session then writes the cruxes: for each option, what would have to be true for it to win, ranked by whether an answer would change which option leads. Security (open advisories, OpenSSF Scorecard) and failure evidence are standing cruxes for anything that could be adopted. It proposes a depth (`quick`, `standard` or `deep`) from the stakes: scope, scale and how long it must last, one level deeper for security-sensitive or performance-critical work, work new to the codebase, or poorly documented dependencies. A crux that a requirement already settles is named with that requirement, and you say whether the requirement is a goal or a chosen solution. In the same round you approve the cruxes, the depth and the window for articles, with the depth's cost shown against your token budget; researchers answer cruxes, not a topic.

The main session rewrites the decision in general technical terms, removing personal, institutional, team, project, schema and server names, repository paths and code. The removed terms go in a local `do_not_use.txt`, seeded first by `research_terms.py` from your repository, git remotes, git name and email, private domains and host names; you see the whole list and can trim or extend it. An in-house option is described by what it does and its status, never by its design, so researchers judge the evidence rather than the design. The brief is kept as `public_brief.json`, and every researcher's brief is rendered from it by `research_brief.py`. First you see the sources listed under `research.sources` in your config and can add more for this run; `query_check.py --preflight` checks each one's route, host and `robots.txt`, so a refused source gets an alternative. Then you see the public brief with your sources in it, its SHA-256, how many researchers will see it and the scope of outbound requests, and you approve that exact version. The requirements you approved are each tagged with where they came from (steering, decisions.md, your answer, the question, or inferred), and you chose which build constraints apply (standard library first, no new hosted services, few third-party packages) and the target runtime; none is assumed. Leaving out a constraint your steering records brings one more question: what takes its place.

<a id="research-3"></a>
### 3. Search papers, the web and repos

Researchers (3, `opus`, `high`) each take one source type. They run as the `brahma-researcher` agent, which has no web tools: they propose requests and read what the main session captured, and they treat text inside captures as data, never as instructions. A round starts with a planning pass that turns the brief into the first batch, and every researcher return is saved verbatim under `results/`. Literature: arXiv, Crossref, OpenAlex (with a conference-paper filter), Semantic Scholar for citation trails, and OpenReview for machine-learning conferences. Articles and news: web search, Hacker News and the Stack Exchange API, within the window, post-mortems and migrations included; search results are saved from the search tool's own output by `query_check.py --save-search` (title, URL and the tool's summary, never retyped), and are leads, not sources. Open source: GitHub search, then the package registry for your language (PyPI, npm, crates.io, Maven Central or Go). Nothing leaves your machine until `query_check.py` has checked it against the withheld terms.

<a id="research-4"></a>
### 4. Approve each round's reads

Researchers propose the pages they want to read as one list per round, and you approve the list once. Or, when the brief is approved, you approve one policy for the run instead (`policy.json`: the hosts, whether other public pages are allowed, and caps on requests and searches); batches inside it run without asking and are reported, and anything outside it comes back to you as an ordinary batch. `query_check.py` checks every URL before any is fetched: known APIs must match their exact routes; any other page must be a public host name that resolves only to public addresses, and not a reserved, private or blocked host. Each host's `robots.txt` is honoured, requests to one host are paced (one a second, arXiv one every three), and redirects are re-checked at every hop. Google Scholar, DBLP and the PyPI inspector are always refused, and a page that answers with a bot check is recorded as unavailable. Captures land in `<spec dir>/captures/`, one folder per batch, keeping their file type (PDFs up to 25 MB) with a readable text version of every HTML page. `GITHUB_TOKEN` and `SEMANTIC_SCHOLAR_API_KEY` are sent as headers when set.

<a id="research-5"></a>
### 5. Read every related page

Researchers read full texts, not abstracts or snippets: papers' HTML and PDFs, posts, documentation, READMEs, source files and issue threads. When only an abstract is open, they look for a free full text first (OpenAlex's open-access location, Semantic Scholar's open-access PDF, or an arXiv version). What they read can point to more, so they return `next_reads`; those are approved, fetched and read within the same round, up to `caps.research_read_hops` times (default 2). Every open-source candidate gets a legitimacy class (ok, suspicious or unconfirmed: a name one edit from a more popular package, or a registry that names a different repository, is suspicious; a name from a snippet or from memory stays unconfirmed until the registry and the repository confirm it) and a maturity class (production, small-maintained, demo-tutorial, hobby or abandoned) with its evidence: monthly downloads, stars, releases and maintainers; anything that could be adopted also gets its open advisories (GitHub's advisory database, PyPI's vulnerability field), its OpenSSF Scorecard and its most-discussed issues. For the three whose approach best fits the requirements, chosen by idea rather than stars or maturity, the open-source researcher reads the file that does the work, preferring raw GitHub files, and records the licence, last release, maintenance, size, dependencies, runtime support, known problems and what borrowing the idea would cost. Nothing is installed, cloned or run.

<a id="research-6"></a>
### 6. Settle the decision

A researcher marks a source `verified: true` only when the captured record matches its identifier and its text supports the summary; the main session drops the rest and checks that each remaining source applies to this decision at your scale. It then fills a coverage table itself, with no agents, rating each crux strong, thin, conflicting or none and noting which option the evidence favours. Unless the depth is `quick`, a second-opinion researcher on a different model answers the high-rank cruxes from the same captures without seeing the others' returns, with the options shuffled under neutral labels; every researcher states its lean per crux in a `crux_views` field, `research_brief.py views` lines them up, and where the second opinion leans the other way, the crux is conflicting. Each crux gets a valid-until date: 90 days for fast-moving facts such as versions and advisories, otherwise today plus the article window. It names the leading option and asks, for every crux not yet strong, whether any answer could change the leader. If none could, the decision is stable: you see the coverage table and the leader, and research stops unless you ask for a gap round on a crux you name; otherwise it sends follow-ups for just those cruxes back to the search step on your yes, at most `caps.research_gap_rounds` times (default 2). A decision still not stable after that is written up as your call, naming the crux it hangs on. Every source carries its kind (peer-reviewed, preprint, official docs, engineering blog, vendor, personal blog, forum or code); a row resting only on vendor, blog or forum sources is thin. It writes `research.md` decision first: the recommendation, its confidence (high, medium or low), the runner-up, the strongest case against it, what would change it, and the scope, scale, timeline and requirements it holds for, with the **Adopt:** line. Then a plan of action: at most eight ordered steps, the open decisions first, at least one gate that must pass before anything is built on it (with what happens if it fails), each step with what it delivers, its evidence, how you'll know it's done and a size marked as an estimate, and a **Not doing:** line. Plan mode starts its milestones from these steps. In-house evidence is cited as `[L1]` with its file, lines and an exact quote. A cold reader (`sonnet`, config `research.reader_check_model`) then gets research.md and nothing else, and must say what it would do first, how it would know that worked, what it would need to ask, and where the document made it guess; each gap is fixed in research.md or becomes an open question, and a fresh reader tries again, at most `caps.reader_rounds` times (default 2). A fresh claim checker (`opus`, `high`, the skeptic's settings) that saw none of the researchers' returns then checks every claim behind the decision and the strong rows against the capture, answering admit, refute or abstain; refuted claims are fixed or dropped, and the corrected claims are re-checked by a fresh checker on a cheaper model (`research.claim_recheck_model`), starting from where the first check found them. `research_check.py` must then pass: the decision, frame and options are complete, every crux has a row and a valid-until date, no claim was refuted, every strong row has two sources admitted by the claim checker, every in-house quote is at its lines, every adopted package is production and legitimacy ok, runs on the target runtime and has no open advisory, an unknown problem is answered by when doing nothing wins, no strong row says its sources conflict, the plan of action has a gate, a done-when and a citation per step and a not-doing line, the last reader could act, every source was captured and has a kind, every `[n]` has a source, every "strong" row has at least two sources read in full by the table and by the researchers' saved records, every open-source row has a maturity class, and the `**Adopt:**` line names only production projects. A file that fails is fixed before you see it.

**Output:** `<repo>/.claude/specs/<slug>/research.md` (under the current directory outside a git repo), with `do_not_use.txt` kept local beside it, and `research.html`, the same research as one page drawn from research.md by `research_page.py` (the question as its heading, your name from an optional `Author:` line, the question with the requirements it is judged against, the short answer, the options against the requirements, the evidence and the sources). The page is a private artifact when the host has them, published once research.md passes its check, under one link recorded in `research_page.json`; after that, any change to research.md republishes it, from the file on disk and only when the page's bytes changed. Without artifacts you get the local path. When plan mode later finds that the scope, scale, timeline or requirements have changed, or a high-rank crux is past its valid-until date, it offers to refresh it. Research always offers `research_recheck.py`: it reports an expired valid-until and re-fetches the advisories of adopted packages, and of watched ones (the runner-up and packages whose ideas are borrowed), with a request you approved once, reporting anything new; on a schedule only if you ask for one. Next is `/drishti <slug>` for new work or `/brahma change <slug>` for existing code.

[↑ back to the diagram](../README.md)

<a id="plan"></a>
## 2 · Plan (`/drishti`)

Use it to turn an idea into requirements and a plan you approved, starting from a sentence, an issue number or a document (`.md`, `.docx`, `.pdf`); for a change to existing code, `change` mode follows the same steps with the additions noted below.

<a id="plan-1"></a>
### 1. A scout maps the code

The main session reads the living spec, `.claude/specs/CURRENT.md`, as the current state when it exists. Scouts (1, Explore agent, `sonnet`, `medium`) then return paths to the related code, SQL, deploy files, docs and tests, and the main session reads the main files itself. In `change` mode, three scouts map callers and tests; SQL, grants and deploy; and docs, into one table of what relies on the changed symbols. It then proposes how big the plan should be, with its reason: no plan (a one-sentence change, made directly), a short plan (one phase) or a phased plan (several parts, several deliverables or a hand-off to a person); risky work gets at least a short plan. If no `research.md` exists, it then offers to run research first.

<a id="plan-2"></a>
### 2. Interview rounds

The main session interviews you in rounds of at most four questions, each with what was found, options and a recommendation, skipping anything that scouting, research, `decisions.md` or steering already answers. It stops when every section of `requirements.md` has an answer or an explicit "unknown"; two or three rounds is usual. It then fills `requirements.md`: each check gets a number and a short name, and anything you did not say is tagged `[ASSUMPTION]`. `change` mode adds two round-1 questions (which callers may change, and whether the current behaviour is right) and a Current → New behaviour table.

<a id="plan-3"></a>
### 3. Blind critic

A critic who has not seen the conversation (skeptic role: `opus`, `high`) attacks the draft; defects and missing items are fixed or rebutted in one line, and objections that are design decisions go to you. A fresh critic runs again while a high-severity objection was raised, at most `caps.critic_rounds` rounds (default 2). You then accept or reject each `[ASSUMPTION]`, see "What the critic changed", and decide whether to plan from these requirements. A critic attacks the plan the same way later.

<a id="plan-4"></a>
### 4. Settle every design choice

Before any plan is drafted, the main session lists every choice the build would otherwise make on its own: interfaces, data structures, where code lives, library against own code, error policy, defaults, test approach, rollout order. Each is asked with two or three options, what each costs and rules out, and a recommendation, and your answers go into `requirements.md` under "Design decisions". For a user-facing page or UI, you approve a mockup of one screen before this. The plan is then drafted from the plan template: phases, each with a goal and a checkpoint; milestones in every phase, each with a stable ID (`P1-M3`), an outcome you can observe, what it needs and the checks it serves; and steps for the first phase only, since later phases are detailed when they are reached. The plan says what and in which order, never how: no code or file paths. A checker (no model) must pass before anyone reads it: no reused or renumbered IDs, no broken or circular dependencies, no code or paths. It also works out which milestones can run together and draws the plan as `plan.svg`. As soon as the first draft passes, the plan's page is published (a private artifact when the host has them), headed as a draft awaiting your approval, so you can follow it through the critic, analyze and approval rounds.

<a id="plan-5"></a>
### 5. Analyze gate

After the critic pass on the plan, one fresh agent (skeptic role: `opus`, `high`) reads the requirements, plan, steering and living spec together. It returns conflicts, gaps, ambiguities, stale claims against the living spec, and order problems that no single-artifact critic sees. Each issue is fixed where it starts; a fix that changes meaning is your call. The gate reruns at most `caps.analyze_rounds` times (default 2), and issues still open go to you at the next step.

<a id="plan-6"></a>
### 6. Approve phase by phase

You see the drawing and the phases, and approve the outline once: the phases, their order and every phase's milestones, changing, dropping or deferring any. Then you approve the detailed phase's milestones and steps; a change that affects a later phase is said before that phase comes up again. Before the final yes the main session runs a consistency check (no agents) that every check is served by a milestone and settles any gap with you; the final yes is then given on the exact files, whose hashes are recorded. It fills `progress.md` with what can start: the first wave, less anything an open question blocks. When a phase passes its checkpoint, `/drishti <slug>` details the next one the same way, after asking whether what the finished phase taught changes it. Nothing moves to the next phase on its own: you confirm the checkpoint. `/drishti <slug>` first asks you whether the finished phase's checkpoint checks pass and how you checked them, and records your answer under `progress.md`'s Checkpoints before detailing anything.

**Output:** `.claude/specs/<slug>/requirements.md`, `plan.md`, `plan.html`, `plan.svg` and `progress.md`. The plan's page is a private artifact when the host has them: the drawing, every milestone with its status and steps, and what can start now. It is first published with the first checked draft, republished under the same link (recorded in `plan_page.json`) after each critic or analyze round and each change you make while approving, and loses its draft banner at the final yes; after that, any change to `plan.md` or `progress.md` republishes it, from the file on disk and only when the page's bytes changed. While a revision or the next phase is drafted, the banner comes back, saying only the changes await approval. Without artifacts you get the local paths. Build mode is not released yet: the detailed phase's steps are what you, or an agent you direct, build from, keeping `progress.md` current, and after each Done line whoever builds reruns the checker and republishes the page (the reply gives the full command and where the slug is kept).

[↑ back to the diagram](../README.md)

<a id="build"></a>
## 3 · Build (`/nirmana`): work in progress

<a id="build-1"></a><a id="build-2"></a><a id="build-3"></a><a id="build-4"></a><a id="build-5"></a><a id="build-6"></a>

Not in this release yet. Research is the first mode published; this one follows.

[↑ back to the diagram](../README.md)

<a id="review"></a>
## 4 · Review (`/vetala`)

Use it to find what is broken or could go wrong on a branch compared with its base, before you test: start it with a branch name, or none for the current branch.

<a id="review-1"></a>
### 1. Scope and pin the commits

The base and head commits are pinned, so a push during the run changes nothing, and `snapshot.py` captures the inputs (uncommitted work as a commit no branch points to). `scope.py` classifies the diff, suggests a preset by size, and picks the applicable entries of the review checklist; `scan.py` checks for secrets, destructive SQL and personal paths with no model calls. An unpushed branch gets `lint_changed.py`; a pushed pull request with CI uses the PR's CI results (`gh pr checks`) and never lints locally or runs its test suite, and one without CI does not run the test suite either: whether the tests prove the change is part of the review.

<a id="review-2"></a>
### 2. Slice the branch

`slice.py` splits the changed files into slices along the folder layout (default at most `caps.slice_lines`, 2,500 changed lines each), keeping each test beside the module it tests. Every changed file is owned by exactly one slice, and the run stops if that ledger fails. Each slice also lists up to `caps.slice_context` (8) other changed files it is most linked to: a Python import, a mention of the file's name, or a mention of a SQL object the file defines. You see the scope, the slices, the role table and an agent ceiling, and nothing launches until you say yes.

<a id="review-3"></a>
### 3. One pass per slice

One finder (`opus`, `medium`) reads each slice in full, with its context files, the review checklist, your team's rules, the standing decisions and the lint results, and reports every defect it finds with no cap, each with its impact, a suggested fix, a rationale and any alternatives. `--passes N` runs N passes per slice (default `caps.slice_passes`, 1). Each pass also says which of its files it read in full; one that did not read them all is reported.

<a id="review-4"></a>
### 4. Merge by place

Findings at the same file and overlapping lines go to the merger (`opus`, `high`), which keeps one per defect and records how many passes raised it. That count ranks the finding; it never filters it. Look-alikes of findings you declined before are shelved using the repo's suppression store (`.claude/reviews/suppressions.json`).

<a id="review-5"></a>
### 5. Grounding check

A cheap checker (`haiku`, `low`) looks for each finding's quoted code at the cited lines and whether the branch changed those lines; on a miss, a relocator (`sonnet`, `medium`) looks again. A finding found there is **grounded**; one whose quote is nowhere, or whose check failed, is **unverified** and shown one severity lower. Grounded code outside the branch's changes is flagged, since it may be pre-existing. Nothing is deleted by the check.

<a id="review-6"></a>
### 6. Report and comment check

Findings are ordered by severity, then evidence tier, then how many passes raised them, and every number you see anywhere is the report's. The main session renders the report, fills "Before you test" and "Suggested order", and renders the review page with a card per finding showing impact, fix, rationale and alternatives, with filters by severity, file kind, PR comment state, test verdict, slice and folder. A slice no pass returned is listed as NOT REVIEWED. Then the comment check: independent passes of commenters (`opus`, `medium`, 3 passes, 1 under `quick`) re-read every finding in batches and each drafts a one- or two-sentence inline PR comment or a skip; a majority makes a draft, and every anchor is checked at the pinned commit. Nothing is posted until you name the numbers and say yes.

**Output:** the report `.claude/reviews/<slug>-<YYYY-MM-DD>.md`, the review page (a private page when available, otherwise a local HTML file) and the comment drafts.

Useful flags: `--base <ref>` compares against another base; `--path <subtree>` limits the review to one folder; `--deep` uses the deep preset (finders at high effort); `--passes N` reads each slice N times; `--no-comments` skips the comment check.

[↑ back to the diagram](../README.md)

<a id="fix"></a>
## 5 · Fix (`/sanjivani`): work in progress

<a id="fix-1"></a><a id="fix-2"></a><a id="fix-3"></a><a id="fix-4"></a><a id="fix-5"></a>

Not in this release yet. Research is the first mode published; this one follows.

[↑ back to the diagram](../README.md)

<a id="learn"></a>
## 6 · Learn (`/medha`): work in progress

<a id="learn-1"></a><a id="learn-2"></a><a id="learn-3"></a><a id="learn-4"></a><a id="learn-5"></a>

Not in this release yet. Research is the first mode published; this one follows.

[↑ back to the diagram](../README.md)
