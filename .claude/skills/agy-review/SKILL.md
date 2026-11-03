---
name: agy-review
description: Milestone review using Antigravity CLI (agy, Gemini) plus Claude's own checklist. Use only at the v0-baseline, v1 and v1.0 milestones.
---
Use the `reviewer` subagent, which follows `docs/runbooks/review.md`. Then triage every finding (fix now / new card / reject with reason), record any decisions in `DECISIONS.md`, and summarize the result in `PROGRESS.md`. Before v1.0, also run the `security-review` skill.
