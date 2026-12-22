# sanjaya: research

Runs for `/brahma research <question or slug>` and `/sanjaya`. Settles one decision. It frames the problem (scope, scale, timeline), lists the options (doing nothing and reusing what exists among them), finds the cruxes that would change which option wins, researches literature, practitioner writing and open source until the leading option is stable, and writes research.md with the decision first. It changes no code.

`<skill base dir>` is the brahma skill folder. `<repo>` is `git rev-parse --show-toplevel`. `<spec dir>` is `<repo>/.claude/specs/<slug>/`, or `<current directory>/.claude/specs/<slug>/` outside a git repo. Names, the form of every question and which decisions are the user's: `<skill base dir>/assets/asking.md`. A folder made before 0.12.0 holds RESEARCH.md: keep writing that file there.

Called from plan or change (their step 6): this is a sub-step. Take the decision and the problem from their input and scouting, and the short name from their step 4; in steps 3 and 5 ask only what they leave open; use their scouting for step 4; create `<spec dir>` as a plain folder, since their step 8 runs `spec_init.py`; at step 12 render the page, at step 13 show the results and return to them instead of stopping; skip step 14.

## Steps

1. Read `<skill base dir>/memory/decisions.md` (harness policy) and run `python -I <skill base dir>/scripts/steering.py --mode research [--repo <repo>] --json` (project standards). Treat every entry of both as a requirement or constraint. Do not ask about it again, except the build constraints and runtime in step 5, which are always offered as a choice.
2. Resolve roles. Run `python -I <skill base dir>/scripts/roles.py [the run's flags]` and show its table as printed. Run it again with `--json` and keep the output as `roles`. If it refuses a flag, show the error and stop.
3. Frame. If the argument names a folder under `<repo>/.claude/specs/`, read its requirements.md (Goal, Non-goals, Users, Constraints, Scale and timeline) and research.md, if any, and ask only what they leave open. Otherwise ask in two AskUserQuestion rounds. First round:
   - The decision. A decision, not a topic: "whether and how to ...". Offer two phrasings of what you understood, each with a short name (`<slug>`, kebab-case, at most 40 characters).
   - The problem, as its own question: what hurts today, for whom, and how we know (an incident, a ticket, a measurement, a request). Offer the problems the argument, the repo or steering suggest, and "nothing hurts yet; this is preparation". Never fold it into another question's notes.
   - Scope: what is in, what is out, and who uses it (one job, one team, many teams, outside users).
   Second round (add, as its own question, how we know the problem when the first answer named the
   problem but not its evidence, for example in free text):
   - Scale, now and expected within the timeline, in numbers: for example callers, jobs, records or requests a day, data size, writers at once. Estimates are fine; mark them as estimates.
   - Timeline: when it is needed, how long it must last, and the effort budget.
   - A token budget for this run's agents: a number, or "uncapped".
   Offer options drawn from what you know (the argument, the repo, steering) and always "unknown". An unknown is recorded as unknown. If the problem is unknown or "nothing hurts yet", doing nothing is a live option: say so in step 4's do-nothing line, and step 6 names it as a local crux. If `<spec dir>` does not exist, run `python -I <skill base dir>/scripts/spec_init.py --repo <repo> --slug <slug>`. Outside a git repo, create the folder instead; never run `spec_init.py` there. Then create the execution record under [execution.md](../execution.md), with the token budget as `limits.tokens` (null for uncapped): step 4's scout is the first model dispatch.
4. Options. Find what already exists before looking outward. Launch `roles.scout.count` Agent calls (subagent_type Explore, model `roles.scout.model`): "In <repo> and in these folders: <config `library_sources` paths>, find code, SQL, docs and tests that already do or partly do: <the decision, in a line>. Return paths with one line each saying what they do. Paths only: no file contents, no data rows. Do not edit or run anything." Read the main files yourself. This is local and nothing leaves the machine. Then draft the options, one line each, saying what each means here:
   - do nothing: keep things as they are, and what that costs at the stated scale;
   - reuse or extend what exists, naming it with its paths (one option per thing found; "nothing found" when the search found nothing);
   - build: write it in-house;
   - adopt: depend on an outside package or service (named candidates come from the research);
   - any other the frame suggests: change the process, narrow the scope, buy instead of build.
5. Requirements, constraints and options. Draft the requirements as a numbered list, each with a short name ("Requirement 2: runs on Python 3.9") and its origin: `(decisions.md)`, `(steering: <file>)`, `(your answer)`, `(the question)` or `(inferred)`. Write only what the frame, the answers, decisions.md and steering say; anything else is `(inferred)`, and stays only if the user keeps it. Add the steering's data-protection rules when the work logs or stores protected or personal data. Then ask in one AskUserQuestion round:
   - Build constraints (multiSelect): standard library first; no new hosted services; minimal third-party packages. None is assumed. Mark an option `(steering: <file>)` or `(decisions.md)` when one records it, and list those first.
   - Target runtime: the version the repo's pins file, CLAUDE.md or steering names (say which), and "any version" (the language still picks the package index and the GitHub language filter).
   - What "better" means, ranked (correctness, simplicity, speed, maintenance, cost to run).
   - The requirements and the options: show both lists inline in the question, with origins, and ask to approve them or say what to drop, change or add. Never point to a file instead.
   Apply the answers and show the final lists. When the user leaves unticked a constraint that steering or decisions.md records, ask in one more question what takes its place (an existing service, a cost limit, nothing) and record the answer as a requirement tagged `(your answer; overrides steering: <file>)`.
6. Cruxes. For each option, write what would have to be true for it to win and what would knock it out, given the frame and the requirements. A crux is a factual question research can answer, stated at the frame's scale and timeline ("does a standard-library queue keep a job from blocking when the database is down, at 10,000 records a day?"), not a topic. Number them Crux 1, Crux 2, and so on, three to eight, and give each the options it decides and a rank:
   - high: one answer or another changes which option leads;
   - medium: it changes how an option is done, not which;
   - low: it would refine the write-up only. Leave low cruxes out of the research and list them under "Not researched".
   Before ranking, check each crux against the requirements: when a requirement already fixes a crux's answer (a requirement "run history in the database" decides whether a database sink is needed), the crux cannot change the leader. Name the requirement next to the crux and ask, in the step 6 question, whether that requirement is a goal or a solution someone chose; a solution becomes an open crux again, a goal makes the crux low.
   A frame unknown that research cannot answer but that could change the leader (an unknown problem, a local measurement) is a local crux: number and rank it like the others, mark it `(local)`, keep it out of the researchers' brief, and carry it to "What would change it" and the open questions. An unknown problem is always a local crux for do nothing.
   For every adoption candidate the research may name, two cruxes are standing: known vulnerabilities and maintenance practice (security), and how it fails in practice (failure evidence). Propose a depth from the stakes, scope × scale × how long it must last: `quick` for one team, small scale or a short life; `deep` for many teams, large scale or years; `standard` otherwise. When the signals point both ways, a deep signal outranks a quick one (one team at small scale for years is `deep`). Raise it one level when the work is security-sensitive, performance-critical, new to the codebase, or depends on something poorly documented; when you cannot tell, go one level deeper, not shallower. Show the options, the cruxes with ranks and the depth with its cost (`roles.researcher.count` researchers at that preset, up to `caps.research_gap_rounds` gap rounds) inline, and ask to approve or change them. In the same round ask the window for articles and news (default `caps.research_window_years`), and show the depth's cost against the step 3 token budget. On a different depth, run `roles.py --preset <depth>` again and keep the new `roles`. Researchers answer cruxes, not a topic.
7. Write the public brief in technical terms, as `<spec dir>/public_brief.json` (the shape is in
   `scripts/research_brief.py`); `research_brief.py show` prints it for the user with its SHA-256.
   Replace personal, institutional, team, project,
   schema and server names, repository paths and code with their general role; an in-house option
   becomes "an existing in-house library that <does what>". Say what it does and its status ("writes
   structured files and a run table; not yet piloted"), never its design choices, limits or field
   names: researchers who are told the design judge evidence against it. Local cruxes stay out of
   the brief. Keep the frame's numbers. Keep replaced
   terms in the local `<spec dir>/do_not_use.txt`, one per line. Seed it first with
   `python -I <skill base dir>/scripts/research_terms.py --repo <repo> --out <spec dir>/do_not_use.txt`
   (the repository, remote owners, your git name and email, private domains, host names), then add
   what the question and step 4 name, and show the user the whole list to trim or extend. Before the
   brief is shown for approval, list the sources in config `research.sources` (with the user's local
   overlay) and ask whether to add any for this run: a site, a documentation set or a repository.
   Check them: `python -I <skill base dir>/scripts/query_check.py --terms <spec dir>/do_not_use.txt
   --preflight <url> ...` checks each route, host and `robots.txt` without fetching the page; for a
   refused source, offer an alternative (a raw source file, the project's repository). Put the
   chosen sources in `public_brief.json` (`user_sources`; they go to the researchers as
   `{{USER_SOURCES}}`), then show the proposed public brief with its SHA-256, how many researchers
   will see it and the scope of outbound requests. Obtain approval for that exact version, so adding
   a source never changes an approved brief, and keep the terms list local. Reserve research
   assignments under [execution.md](../execution.md). Words the user removes from the brief that are not private go to the
   researchers as `{{AVOID_TERMS}}`, so their queries leave them out too.
   Ask how batches are approved: each batch (the default), or one policy for this run. A policy is
   `<spec dir>/policy.json`, `{"hosts": [...], "public_pages": false, "max_requests": <n>, "max_searches": <n>}`:
   the API hosts the brief needs, whether any other public page may be read, and caps. Propose it
   from config `research.policy` (its defaults) and the brief, show its exact bytes, and get one
   approval; its SHA-256 replaces per-batch approval. A batch or search outside the policy, or past
   a cap, is refused and comes back to the user as an ordinary batch. Gap rounds are still asked.
8. Keep the do-not-use list local. Route each outbound HTTPS request through
   `query_check.py --repo <repo> --terms <spec dir>/do_not_use.txt --request <local-json-url> --approved-sha256 <digest> --out <new-local-response>`.
   A request file holds one HTTPS URL as a JSON string, or a list of up to 50 URLs: a batch.
   Propose each round's reads as one batch, so the user approves them at once. Obtain approval
   for the exact request bytes and use that SHA-256; under an approved policy, pass
   `--policy <spec dir>/policy.json --policy-sha256 <digest>` instead and tell the user what ran. Keep requests and responses under
   `<spec dir>/captures/`, one numbered folder per batch; send even a single read as a batch of
   one, so every capture has an `index.json`. Every URL in a batch is checked before any is fetched;
   the batch is written to a new folder with `index.json` and a readable `.txt` beside every HTML
   page (`NNN.extracted.txt`). Captures keep their file type, so a PDF is a `.pdf` the researchers
   can read; PDFs may be up to 25 MB, other responses 2 MB. Give researchers the capture folders.
   - Known APIs keep their exact routes: arXiv query, Crossref and OpenAlex works, Semantic
     Scholar paper search, citations and references, OpenReview notes, GitHub search, security
     advisories, repository metadata, contents, README and issues, PyPI JSON and project pages,
     and Hacker News search. API requests never follow redirects.
   - Any other public page may be read: a public host name that resolves only to public
     addresses, and not a reserved, private or blocked host. Redirects are followed only to
     targets that pass the same checks, at most three. Google Scholar, DBLP and the PyPI inspector are
     always refused, because they block automated access; `research.blocked_hosts` and `research.private_domains`
     in config, or the user's `~/.claude/brahma.local.json`, add more. A page that answers with a
     bot check is recorded as unavailable and never retried.
   - Pages honour each host's `robots.txt` for the `brahma-research` agent, and requests to one
     host are paced (one a second; arXiv one every three). A page that `robots.txt` disallows is
     recorded as unavailable.
   - Semantic Scholar uses `SEMANTIC_SCHOLAR_API_KEY` and the GitHub API uses `GITHUB_TOKEN` when
     they are set, as headers; without them, a 429 or 403 is reported as unavailable. Prefer raw
     GitHub file URLs, which do not count against the API limit.
   - A web search request file holds `{"web_search": "<plain words>"}`. The same command checks it
     and prints `search_approved` with the query; nothing is fetched. Run exactly that query with
     the host's web search tool (no other query, no operators), write the tool's output unchanged to
     a local text file, and save it as a batch with `query_check.py --terms <spec dir>/do_not_use.txt
     --request <the search request> --save-search <that text file> --repo <repo> --out <new folder>`
     with the same approval flags as the check (`--policy` and `--policy-sha256`, or `--approved-sha256`).
     Under a run policy the search counts against `max_searches` when it is saved:
     the tool's "Links" list becomes the results and the rest its summary, in `001.json` with an
     `index.json` whose entry has status `search`. Never retype results by hand.
     Results are leads, not sources: a page is cited only after it is read. If the host has no web search tool, record web search as unavailable.
9. Use the configured researchers for bounded source planning and interpretation of sanitized,
   captured responses. Give them the approved public brief: the decision, the public frame
   (`{{FRAME}}`), the options (`{{OPTIONS}}`), the cruxes (`{{CRUXES}}`), the requirements, source
   type, time window, source limit, follow-up, the user's sources and `{{READ_HOPS}}` (config
   `caps.research_read_hops`). Keep private terms out of their briefs. Render every brief from the
   approved `public_brief.json`, never by hand: `python -I <skill base dir>/scripts/research_brief.py
   render --brief <spec dir>/public_brief.json --type <source types> --follow-up <file> --terms
   <spec dir>/do_not_use.txt --out <spec dir>/briefs/<name>.md`. Launch each researcher as
   the `brahma-researcher` agent (`brahma:brahma-researcher` when brahma is installed as a plugin;
   roles `researcher.agent`), which has no network tools, so every request goes through the
   dispatcher. If that agent type is not available, do not launch researchers: read the captures
   in the lead's session instead.
   - The first launch of a round is a planning pass: researchers get the brief and no captures,
     and return `next_reads` (searches and API queries), high-rank cruxes first, which become the
     round's first batch.
   - Save every researcher return verbatim to `<spec dir>/results/<round>-<hop>-<source type>.json`
     before condensing anything, with `python -I <skill base dir>/scripts/save_return.py --agent
     <agent id> --out <file>` (it reads the agent's transcript and refuses a return that is not JSON);
     `research_check.py --results` reads them.
   - Reading loop, within a round: researchers return `next_reads`. Batch them, get the user's
     approval, capture, and give the same source type the new capture folder. At most
     `caps.research_read_hops` hops per round (default 2); hops are separate from gap rounds. When
     you ask for a researcher's complete list so far, it still returns at most `caps.research_sources_per_type`.
   - Token counts the host reports for an agent continued with a message are cumulative: settle
     each dispatch with the difference from the previous report (`execution.md`).
   - Count 3: one researcher each for `literature`, `articles`, `open_source`.
   - Count 2: one researcher with `literature`, one with `articles, open_source`.
   - Count 1: one researcher with `literature, articles, open_source`, in that order.
   - Count 4 or 5: the extra researchers split literature (arXiv, Semantic Scholar and OpenReview / Crossref and OpenAlex), then open source (GitHub / package registries). Give each split assignment its routes: write them to a file and pass `--routes <file>` to `research_brief.py render`. Above 5: use the existing ceiling of five.
   - Local paths: researchers, the claim checker and the reader need absolute paths to read captures and briefs, and those paths may hold your user name or folder names from the do-not-use list. They stay on this machine; any query or proposed read that repeats one is refused by `query_check.py`. Never put a local path into the public brief itself.
   - Second opinion, unless the depth is `quick` or config `research.second_opinion` is `off`: after
     a round's reading, launch one more `brahma-researcher` on a different model from
     `roles.researcher.model` (`sonnet` when that is `opus`, otherwise `opus`), with the brief
     rendered by `research_brief.py render --second-opinion --key-out <spec dir>/run/second_key.json`
     (high-rank cruxes only; the options shuffled under neutral labels, the key kept local), every
     capture folder of the round, but none of the other researchers' returns. It answers each crux
     independently and returns the same shape; save it as `<round>-<hop>-second.json` and map its
     approach labels back with the key. Its `next_reads` join the next batch like any other.
10. Check what comes back before writing anything.
   - Drop every source marked `verified: false`.
   - Check whether each captured source's evidence supports the summary and applies to this
     decision at the frame's scale. Preserve disagreement, abstract-only support, source and
     capture time. Use `query_check.py --results` for existing transcript audits, with the local
     terms file. A rejected request produces no source evidence. Mark unresolved coverage in research.md.
10b. Coverage by crux. You do it, no agents. Fill one table, Crux | Rank | Sources | Read in full | Agree or conflict | Strength | Leans to | Valid until:
   - strong: at least two independent sources, read in full (not the abstract alone), that agree;
   - thin: one source, or abstracts and landing pages only, or sources that all trace to one origin, or only vendor, personal-blog and forum sources;
   - conflicting: sources that disagree, with what each says;
   - none.
   "Leans to" is the option the evidence favours, or "neither". Compare the returns' `crux_views` with `python -I <skill base dir>/scripts/research_brief.py views --results <spec dir>/results`; when the second opinion leans to a different option than the other researchers, the crux is conflicting, with what each says. "Valid until" is a date: 90 days from today for fast-moving facts (versions, security advisories, prices, vendor offerings, API behaviour), otherwise today plus `caps.research_window_years`. A local crux gets the row "Local: answered in the interview", strength none. Evidence for an in-house option comes from the local files of step 4, cited as `[L1]`, `[L2]`, ... with an exact quote (see step 11). Add below it: approaches the sources name that nobody investigated, and claims with a number and no method behind it.
10c. Is the decision stable? Name the leading option. For every crux that is not strong, ask whether any answer it could plausibly have would change the leader. If none could, the decision is stable: show the coverage table and the leader, say why no open crux can change it, and ask once: stop and write up (the default), or send a gap round on a crux the user names. Then go to step 11, with those cruxes reported as thin but not deciding. Otherwise:
   - Write one follow-up per crux that could still change the leader, and per uninvestigated approach that could, in the public brief's terms: what to find, what would settle it (a primary source, a benchmark with its method, a second independent report, the reference a source leans on), and which source type should look. Do not chase cruxes that cannot change the decision.
   - Show the coverage table, the leader and the follow-ups. Ask whether to send them: send (the default; say how many researchers and that this is round n of `caps.research_gap_rounds`), edit them, or stop and write up with the gaps marked. Nothing new leaves the machine without this answer.
   - Continue only the researchers whose source type has a follow-up: message the same researcher when the host allows it, else relaunch it with the same brief and `{{FOLLOW_UP}}` filled. Either way, give it the follow-ups and the sources already found, so they are not returned again. Repeat steps 10 and 10b on what comes back.
   - At most `caps.research_gap_rounds` gap rounds. If the decision is still not stable after the last one, the recommendation says so and names the crux it hangs on; it becomes the user's call in the interview. A crux still thin is never written up as settled.
11. Write `<spec dir>/research.md` from `<skill base dir>/assets/research_template.md`, decision first, following the table and recommendation rules below. Cite every claim to a numbered source `[n]` or, for in-house evidence, an entry `[Ln]` under "## In-house evidence": `L1. <path>:<first>-<last> "<exact quote from those lines>"`, the path relative to `<repo>` or absolute for a `library_sources` folder. The coverage table goes in as "Evidence by crux", and what stayed thin, conflicting or empty goes under "What the research could not establish". Then write the "## Plan of action" (rules below): what the decision means in practice, the steps plan mode starts from.
11a. Reader check. Launch one fresh `brahma-researcher` agent on config `research.reader_check_model` (default `sonnet`) with `<skill base dir>/assets/reader_check_brief.md`, `{{RESEARCH_PATH}}` = `<spec dir>/research.md`. It reads research.md and nothing else, as the person who must act on it, and says what it would do first, how it would know that worked, what it would need to ask, and where the document failed it. Save its return verbatim to `<spec dir>/reader_1.json` (`save_return.py`). For each gap, fix research.md: state the missing step, reconcile the sections that disagree, or, when only the user can answer, put the question in the Plan of action's decision step and the open questions. When `can_act` is false or a gap blocks acting, run a fresh reader on the fixed file (`reader_2.json`, ...), at most `caps.reader_rounds` rounds (default 2). If the last reader still cannot act, say so in the recommendation and ask the user how to proceed before step 11b.
11b. Claim check. Launch one fresh `brahma-researcher` agent, model and effort from `roles.skeptic`, with `<skill base dir>/assets/claim_check_brief.md`: `{{RESEARCH_PATH}}`, `{{CAPTURES}}` = `<spec dir>/captures`, `{{REPO}}`, `{{SCOPE}}` = every cited claim in the Decision and the Plan of action, and the claims behind every strong row, and `{{PRIOR_CHECKS}}` = none. It has not seen the researchers' returns. Save its return verbatim to `<spec dir>/claims.json` (`save_return.py`). For each refuted claim, fix research.md (correct the claim, cite the source that does say it, or drop it and downgrade the row), then check the changed claims again with a fresh checker on config `research.claim_recheck_model` (default `sonnet`), `{{SCOPE}}` = the changed claims only and `{{PRIOR_CHECKS}}` = their first-round checks (capture and place), and replace their entries in claims.json with the new checks; keep the first round as `claims_round1.json`. At most `caps.claim_recheck_rounds` re-checks (default 2): a claim still refuted after the last one is dropped, and its row downgraded, never argued past the checker. An abstain is not evidence: a strong row needs two of its sources admitted.
11c. Check it: `python -I <skill base dir>/scripts/research_check.py --research <spec dir>/research.md --captures <spec dir>/captures --results <spec dir>/results --claims <spec dir>/claims.json --reader <spec dir>/reader_<n>.json --repo <repo>`, with the last reader's return. It fails when the last reader could not act (`can_act` false or a gap that blocks acting); when the Decision lacks a recommendation, a confidence, what would change it, what it holds for, the runner-up, the strongest case against or the **Adopt:** line; a claim was refuted, or a strong row has fewer than two sources admitted by the claim check; an `[Ln]` quote is not at its path and lines; a crux row has no valid-until date; the frame lacks scope, scale or timeline; the problem is unknown and "What would change it" does not say when doing nothing wins; the options lack "do nothing"; the Plan of action is missing, a step has no "Done when" or no citation (unless tagged decision, rollout or scheduled), there is no gate step with "If it fails" (or a **No gate:** line), or there is no **Not doing:** line; a crux has no row in the evidence table; a source was never captured, has no identifier or no kind tag; an `[n]` has no source; a "strong" row has fewer than two sources read in full (by the table, read source by source, or by the researchers' records), says its sources conflict, or rests only on vendor, blog or forum sources; an open-source row has no maturity class or legitimacy; or the **Adopt:** line names a project that is not production, not legitimacy `ok`, not shown to run on the target runtime (Runtime support starting yes, meets or any) or not free of open advisories (Security starting none or no open advisory). Fix each problem (drop the source or the claim, or downgrade the row) and run it again until it passes; never show a research.md that fails it.
12. The research page. Once `research_check.py` passes, run the page command (see "Keeping the research page current"): one self-contained page drawn from research.md and nothing else (no plan.md or requirements.md), with the research question as its heading, the author (from the optional `Author:` line), the question with the requirements it is judged against, the short answer, the decision, the comparison table, the evidence by crux, the Plan of action and the sources. A section research.md lacks shows on the page as missing; fix research.md, never the page. When the host offers artifacts and `<spec dir>/research_page.json` records no slug yet, publish it as a private artifact titled "<short name> research", write `{"slug": "", "url": "", "published_sha256": ""}` with its values to research_page.json, and give the user the link. When research_page.json already records a slug (a rerun on an existing spec, a refreshed research), republish to it instead; never create a second artifact. Without artifacts, give the local path of research.html. Then keep it current as that section says.
13. Show the user: the path, the research page's link, the recommendation with its confidence, the runner-up, what would change it, what it holds for, the Plan of action, the reader's first action and done signal, the evidence by crux, the comparison table and the open questions. Always write `<spec dir>/recheck.json` (`{"valid_until": "<earliest valid-until of the high-rank cruxes>", "packages": [{"name": "", "ecosystem": "pip|npm|rust|maven|go", "advisories": ["<GHSA ids found>"]}], "watch": [<the same shape>]}`, with `packages` empty when nothing is adopted). `watch` lists packages that are not adopted but could change the decision: the runner-up, and packages whose ideas are borrowed when the Plan of action re-checks them. When `packages` or `watch` is not empty, also write `<spec dir>/recheck_request.json` (the advisory URL of each listed package, one URL per package, as a batch) and show the request's bytes. Offer a re-check either way: `python -I <skill base dir>/scripts/research_recheck.py --spec <spec dir> --repo <repo> --terms <spec dir>/do_not_use.txt --approved-sha256 <digest>` reports new advisories (for watched packages separately) and an expired valid-until; with nothing listed it only checks the date and fetches nothing. Offer to run it on a schedule with the host's scheduler; set nothing up without a yes. Then stop. Next is the Plan of action in research.md. `/brahma plan <slug>` or `/brahma change <slug>` starts from it.
14. The end-of-run question (`assets/asking.md`). Learn mode is a work in progress in this release: on a yes, add the lesson as a row to the user's ledger (`~/.claude/brahma/lessons.md`, or `$BRAHMA_LESSONS`; see `assets/asking.md`) with its date, what happened and the change it suggests.

## Keeping the research page current

From step 12 on, the page is drawn from research.md and never edited by hand; research.md stays the record.

- The page command: `python -I <skill base dir>/scripts/research_page.py --research <spec dir>/research.md --html <spec dir>/research.html`.
- Any change to research.md (a fix, a reader or claim-check correction, a re-check, a refreshed or revised decision) runs the page command and then publishes.
- Publishing: compare research.html's SHA-256 with `published_sha256` in `<spec dir>/research_page.json` and skip when they match (the script writes identical bytes for identical inputs). Otherwise publish to the slug research_page.json records, never a new artifact, so the link never changes; with no slug yet, create it as step 12 says. Publish from disk: hand the artifacts tool the path of research.html, served as `index.html` (a file-publishing tool such as `publish_files`), never the page's text, which would cost its whole size in output tokens every time. In a session that did not publish the last version, read the artifact's live version first and pass it as the base version. After a publish succeeds, write the new SHA-256 to `published_sha256`; after one fails, leave it, so the next change publishes again. If the tool refuses the path, do not paste the page: give the local path and say the page is not updated.
- research_page.json is not research.md, so writing it does not trigger a republish. Never share or publish the page more widely: who sees it is the user's choice.

## Source order

1. Literature: the arXiv, Crossref, OpenAlex (with a conference-paper filter for proceedings), Semantic Scholar (citation trails) and OpenReview (machine-learning conferences) APIs. Any year; surveys and peer-reviewed work first. Google Scholar and DBLP are not used: both block automated access.
2. Articles and news: practitioner posts, engineering blogs, conference talks, post-mortems and migration write-ups, dated within the window (default 3 years), found through web search, Hacker News and the Stack Exchange API.
3. Open source: GitHub, then the target language's package index (PyPI for Python), reading the code, README and issues of the candidates whose approach best fits, mature or not, and the security record of any that could be adopted.

Use the same local dispatcher for follow-up requests. Report unavailable full text or
practitioner coverage in the relevant evidence rows.

## Plan of action

- It says what the decision means in practice: ordered steps someone could start on Monday, not a build plan. Plan mode turns them into milestones with checks and files, and still interviews and approves each.
- One line per step: `N. **<name>** (<tags>; <size>; after <n>): <what it delivers> [cites]. *Done when:* <observable>.` At most eight steps, in dependency order.
- Tags: `decision` for each open question the steps depend on (answered by the user; first); `gate` for a check that must pass before anything is built on it, with *If it fails:* naming the runner-up or a stop; `rollout`; `scheduled` (the re-check at the earliest valid-until). Every other step cites the evidence or `[Ln]` it rests on.
- Sizes are estimates and say so. Never present an estimate, a risk or a status of the user's project as fact.
- Steps follow the Decision: no step builds what the Decision did not recommend, and the borrow list and open questions become steps or the **Not doing:** line, never loose ends.
- End with **Not doing:** what this plan deliberately leaves out and what would bring it back. When the leader is do nothing, the plan is one decision step (confirm nothing hurts) and **No gate:** with the reason.

## Comparison table

- Rows are the options and approaches: do nothing, each reuse option, build, and the outside approaches worth comparing (a paper's method, a practice, a library). At most eight.
- Columns are the requirements that separate the options, by number and short name, then "Cost to borrow", then "Sources". Name the requirements every option meets alike in one line under the table.
- Each requirement cell is `meets`, `partial`, `no` or `unknown`, plus at most ten words of why. Use `unknown` when no source says. Never guess. A cell that rests on thin evidence says "(thin)".
- Always keep the "Do nothing" row and a "Standard library / in-house" row, so adoption is compared with building it ourselves, whatever constraints were chosen.
- A Maturity column follows the approach: production, small-maintained, demo-tutorial, hobby or abandoned (in-house and do nothing are production by definition).
- One row per approach, not per source. Several sources may back one row.
- Maturity does not decide which rows appear: an approach from a demo or proof of concept gets a row when its idea is distinct.

## Borrow or adopt

- Follow the build constraints the user chose in step 5. With standard library first or minimal third-party packages, the default is borrow: take the idea and write it in standard-library or in-house code, citing the source, and adopt a third-party package only when that would be clearly worse. Say which reason applies: a correctness or security risk we would likely get wrong, a maintained standard format, or a large amount of hard code. With neither, weigh adopting against building on the ranking from step 5 and say which wins and why.
- Weigh every option against the frame: at the stated scale, is it enough or too much? Within the timeline, can it be done, and will it last as long as needed?
- Copy code only under a licence compatible with the repo (MIT, BSD, Apache 2.0) and name it.
- Prefer mature, production-ready solutions: when two approaches serve the requirements about equally, recommend the production one. A better idea from less mature code is still recommended, as something to borrow.
- Adopt only a `production` project whose legitimacy is `ok` and with no open advisory against the version to adopt. Legitimacy: `ok` when the registry page was fetched and names the repository that was read; `suspicious` when the name is one edit from a more popular package in the same results, the registry names a different or no repository, or the first release is under 90 days old with few downloads; `unconfirmed` otherwise. A name that came from a search snippet or from memory is `unconfirmed` until both the registry and the repository confirm it, and missing metadata (no `requires_python`, no licence field) is never evidence. A suspicious package goes to the open questions for the user to check. Demo, tutorial, hobby and abandoned code is a design reference: borrow its idea, never depend on it. Name the maturity evidence (downloads, releases, maintainers, Scorecard) and the security record.
- Name the runner-up, the option that would win if the leader fell, and the strongest case against the leader: the best argument or evidence for not choosing it, in a sentence, cited.
- End the Decision with an `**Adopt:**` line: `none`, or the projects to adopt.
- An adopted package must support the target runtime, when one was chosen, have a release in the last two years, a compatible licence and few dependencies. Name each.
- With no new hosted services chosen, never recommend anything that needs one. Otherwise name any service a recommendation needs and what it costs to run.
- Confidence: high when every high-rank crux is strong; medium when the leader is stable but a high-rank crux is thin; low when the decision is not stable. The recommendation's first sentence says which.
- "What would change it" names, for each thin or conflicting high-rank crux and each frame number marked as an estimate, the answer that would make a different option win.
- Adoption is a recommendation, not a decision. It goes to the interview as an open question.

## Guardrails

- No personal, institutional or project names in any query, URL or request header, here, in a brief or in a follow-up. No email address in an API `mailto` parameter or User-Agent.
- A query that holds a term from the do-not-use list voids that researcher's results, whatever they found.
- Every DOI, arXiv id, title and URL in research.md was fetched and matched. Nothing is cited from memory.
- No installs, clones or package downloads. Read package metadata and source files through APIs and pages only.
- At most one short quote per source. Summarise in your own words.
- Write only under `<spec dir>`. Nothing commits, pushes, checks out, switches or stashes.
