---
name: drishti
description: >
  Alias of /brahma plan. Interview to a requirements.md, then a phased plan sized to the work and approved phase by phase, for new work (plan) or for a change to existing code (change). Use when the user says /drishti. Everything else is in the brahma skill.
argument-hint: "[target] [--preset quick|standard|deep] [role and mode flags]"
---

# drishti

Run the `brahma` skill in `plan` mode (or `change` when the user names an existing thing to change) with the same arguments: read
the sibling `brahma` skill's `SKILL.md` (`../brahma/SKILL.md` from this skill's folder), then the mode chosen: `assets/modes/change.md` for a change to existing code (it loads `plan.md` itself, with the caller map and migration steps), or `assets/modes/plan.md` for new work. Follow them.
