# {{SLUG}}: research

Author: <!-- optional: the person this research is for, shown on its page; delete the line to leave the page without one -->

Written {{DATE}}. Every source below was fetched, its title matched and its summary checked against the abstract or page.

## Decision

**Recommendation:** <!-- The option, in one sentence, and how strong the evidence behind it is. -->

**Short answer:** <!-- optional: the answer in plain words, for the page's heading ("Keep X, change Y"), never a bare option letter; without it the page uses the Recommendation's first sentence -->

**Confidence:** <!-- high (every high-rank crux strong), medium (stable, but a high-rank crux is thin) or low (not stable: name the crux it hangs on) -->

**Runner-up:** <!-- The option that would win if the leader fell, and why it is second. -->

**Strongest case against:** <!-- The best argument or evidence for not choosing the leader, cited. -->

**What would change it:** <!-- For each thin or conflicting high-rank crux and each estimated frame number: the answer that would make a different option win. -->

**Holds for:** <!-- The scope, scale and timeline below, and the requirements as of the date above. If any of them changes, the research is stale. -->

**Adopt:** none <!-- or the projects to adopt, each listed as production in the open-source table -->

## Plan of action

<!-- What the decision means in practice, as ordered steps; plan mode takes them as draft milestones and still interviews and approves each. One step per line:
N. **<name>** (<tags>; <size, marked estimate>; after <n>): <what it delivers> [cites]. *Done when:* <what shows it is done>. *If it fails:* <what then> (gate steps only)
Tags: gate (a check that must pass before anything is built on it; at least one, before the steps that build), decision (answered by the user, from the open questions), rollout, scheduled. Every step except decision, rollout and scheduled cites a source or [Ln]. At most eight steps. Then one **Not doing:** line: what this plan deliberately leaves out, and what would bring it back. A plan whose leader is do nothing has one decision step and **No gate:** <why> instead of a gate. -->

1. **<name>** (decision; <size>): <what>. *Done when:* <what>.
2. **<name>** (gate; <size>; after 1): <what> [n]. *Done when:* <what>. *If it fails:* <runner-up or stop>.

**Not doing:** <!-- what is left out and what would bring it back -->

## Problem and frame

<!-- The research question, ending in a question mark (the page's heading), then the decision in one sentence ("whether and how to ..."). -->

- **Problem:** <!-- what hurts today, for whom, and how we know; or "unknown" (then What would change it says when doing nothing wins) -->
- **Scope:** <!-- in, out, who uses it; or "unknown" -->
- **Scale:** <!-- numbers now and expected within the timeline, estimates marked as estimates; or "unknown" -->
- **Timeline:** <!-- needed by, how long it must last, effort budget; or "unknown" -->
- **Better means:** <!-- ranked -->

## Requirements

<!-- Numbered, each with a short name, one line, and its origin: (decisions.md), (steering: <file>), (your answer), (the question) or (inferred). Only the build constraints and runtime the user chose. -->

1. Requirement 1: <short name>:

## Options

<!-- One line each, what it means here. Always "Do nothing" and the reuse options found in the repo and library_sources (with paths), or "Reuse: nothing found". -->

- Do nothing:
- Reuse:
- Build:
- Adopt:

## Cruxes

<!-- Numbered. What would have to be true for an option to win or to be knocked out, at the frame's scale and timeline. Each with the options it decides and its rank: high (changes which option leads), medium (changes how). A frame unknown research cannot answer is a local crux, marked (local), answered in the interview. -->

1. Crux 1: <question> (decides: <options>; rank: high)

### Not researched

<!-- Low-rank cruxes: they would refine the write-up, not change the decision. -->

## Evidence by crux

<!-- From the coverage check, after the last gap round. Strength: strong (two or more independent sources read in full that agree, two of them admitted by the claim check), thin, conflicting or none. Leans to: the option the evidence favours, or neither. Valid until: a date, 90 days out for fast-moving facts (versions, advisories, prices, vendor offerings, API behaviour), otherwise the end of the article window. -->

| Crux | Rank | Sources | Read in full | Agree or conflict | Strength | Leans to | Valid until |
|---|---|---|---|---|---|---|---|

### What the research could not establish

<!-- Every crux still thin, conflicting or empty, what was tried in each gap round, and what would settle it. -->

## Comparison table

<!-- Options and approaches × the requirements that separate them (name the rest in one line under the table). Cells: meets, partial, no or unknown, plus at most ten words. Always the do-nothing and standard library / in-house rows. At most eight rows. -->

| Approach | Maturity | Requirement 1: <short name> | Requirement 2: <short name> | Cost to borrow | Sources |
|---|---|---|---|---|---|
| Do nothing | production | | | | |
| Standard library / in-house | production | | | | |

## Borrow-or-adopt detail

<!-- Borrow (which idea, from where, under which licence) or adopt (which package, which reason makes standard library clearly worse when that constraint was chosen, its support for the chosen runtime, last release, licence, dependencies and security record). A new hosted service only when the user did not rule it out, with its running cost. How each option fares at the stated scale and within the timeline. -->

## Literature

<!-- What the papers found, grouped by approach, two to four lines each, cited [n]. -->

## Articles and news

<!-- Practitioner and vendor experience within the window set for this run (default 3 years), cited [n] with dates, failure reports and migrations included. Mark vendor content as vendor. -->

## Open source

<!-- One row per candidate. Maturity: production, small-maintained, demo-tutorial, hobby or abandoned (by use and release history), with its evidence under Maintenance. Bus factor: one maintainer, several or organisation. Legitimacy: ok, suspicious or unconfirmed. Security starts with "none", "no open advisory" or the open advisories, then the Scorecard. Runtime support starts with "meets <runtime>", "yes", "any" or "no". An adopted project needs production, ok, a Runtime support of meets, yes or any, and a Security of none or no open advisory. Cost to borrow: rough size and the hard part of doing it in standard-library code. -->

| Project | Maturity | Bus factor | Legitimacy | Security | Licence | Last release | Maintenance | Size | Dependencies | Runtime support | How it solves it | Cost to borrow | Source |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

## Open questions for the interview

<!-- What the research could not settle, frame numbers still unknown, and adoption itself when recommended. -->

## In-house evidence

<!-- Local files that bear on a crux, cited [L1], [L2], ...: `L1. <path>:<first>-<last> "<exact quote from those lines>"`, the path relative to the repo, or absolute for a library_sources folder. research_check.py confirms the quote is there. -->

## Sources

<!-- Numbered. Each starts with its kind: [peer-reviewed], [preprint], [official-docs], [org-engineering-blog], [vendor], [personal-blog], [forum] or [code]. Then authors, title, venue or site, year or date, DOI or URL. Only fetched and matched sources. -->

1.
