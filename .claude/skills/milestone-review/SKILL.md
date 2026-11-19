---
name: milestone-review
description: Milestone review by Claude (the reviewer subagent, plus code-review for a second opinion). Use only at the v0-baseline, v1 and v1.0 milestones.
---
Follow `docs/runbooks/review.md`. Use the `reviewer` subagent, save its report to `.review/review-<date>.md`, and run the `code-review` skill on the same range as a second opinion. Then triage every finding (fix now / new card / reject with reason), record any decisions in `DECISIONS.md`, and summarize the result in `PROGRESS.md`. Before v1.0, also run the `security-review` skill.
