# Standing decisions

Read at the start of every mode. Never re-ask these; apply them. Add a row only through
`/brahma consolidate` or when the user states a decision explicitly.

This file holds harness policy only: how brahma itself behaves. Project standards (what the
work must respect — runtimes, data protection, modelling rules) live in steering files, read
through `scripts/steering.py` (`~/.claude/steering/*.md`, overridable per repo in
`<repo>/.claude/steering/`). Eleven project-standard rows moved there on 2026-12-04.

| Date | Decision | Applies to |
|---|---|---|
| 2026-11-15 | No style remarks in reviews; defects only, with file and lines. | review |
| 2026-11-15 | Reports and specs stay private under `.claude/`; the team sees code and PRs only. | all |
| 2026-11-16 | The user decides whether and how each finding is fixed, through a prompt; the harness never picks between alternatives or between a code change and a design change. | review, fix |
| 2026-12-04 | Project standards live in steering files, never in this file or brahma's mode files; a new standing preference about the work goes to steering, one about the harness goes here. | all |
| 2026-12-18 | PR comments are three lines, one short sentence each, labels in bold: `**Priority:** HIGH/MEDIUM/LOW`, `**Claim/impact:**`, `**Proposed fix:**`. Nothing else. | review |
