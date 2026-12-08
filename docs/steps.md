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

**Output:** `<repo>/.claude/specs/<slug>/research.md` (under the current directory outside a git repo), with `do_not_use.txt` kept local beside it. When plan mode later finds that the scope, scale, timeline or requirements have changed, or a high-rank crux is past its valid-until date, it offers to refresh it. Research always offers `research_recheck.py`: it reports an expired valid-until and re-fetches the advisories of adopted packages, and of watched ones (the runner-up and packages whose ideas are borrowed), with a request you approved once, reporting anything new; on a schedule only if you ask for one. Next is `/drishti <slug>` for new work or `/brahma change <slug>` for existing code.

[↑ back to the diagram](../README.md)

<a id="plan"></a>
## 2 · Plan (`/drishti`): work in progress

<a id="plan-1"></a><a id="plan-2"></a><a id="plan-3"></a><a id="plan-4"></a><a id="plan-5"></a><a id="plan-6"></a>

Not in this release yet. Research is the first mode published; this one follows.

[↑ back to the diagram](../README.md)

<a id="build"></a>
## 3 · Build (`/nirmana`): work in progress

<a id="build-1"></a><a id="build-2"></a><a id="build-3"></a><a id="build-4"></a><a id="build-5"></a><a id="build-6"></a>

Not in this release yet. Research is the first mode published; this one follows.

[↑ back to the diagram](../README.md)

<a id="review"></a>
## 4 · Review (`/vetala`): work in progress

<a id="review-1"></a><a id="review-2"></a><a id="review-3"></a><a id="review-4"></a><a id="review-5"></a><a id="review-6"></a>

Not in this release yet. Research is the first mode published; this one follows.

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
