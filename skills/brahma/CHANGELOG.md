# Changelog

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
