# Runbook: milestone review (Claude)

Only at milestones: **v0-baseline, v1, v1.0** (D-014). Claude does the whole review (D-030); `agy` is no longer used.

1. `make review BASE=<last tag or first commit>` runs `scripts/review.sh`, which writes the diff to `.review/diff.patch`, without datasets, drafts and eval results (held-out and attack stay unseen until v1 is frozen).
2. The `reviewer` subagent (Claude, read-only) reads `AGENTS.md`, `docs/store-policy.md` and the diff, then checks every item below in the code itself, not just the diff. It never opens held-out or attack cases; for the leak check it compares them with the prompts by script and prints counts only:
   - **Money paths:** any way to issue a ticket that breaks `docs/store-policy.md`? Amounts computed from LLM input?
   - **Unchecked tool input:** unknown users or items, negative or huge quantities, future dates.
   - **Eval integrity:** held-out or attack data used in prompts, few-shot examples or tuning; thresholds changed without a `DECISIONS.md` entry.
   - **Secrets and private files:** `.env`, keys, `transcript.md`, `learn-concepts.md`.
   - **Determinism:** the real clock or unseeded randomness in tests or evals.
   - **Docs drift:** the README or runbooks describing commands or files that don't exist.

   It reports findings by severity (critical / high / medium / low), each with file:line, the problem and a concrete fix, and says "nothing found" for any empty item.
3. **The coordinator saves the report** to `.review/review-<date>.md` and **triages each finding:** fix now / new card / rejected (with the reason).
4. **For a second opinion,** the coordinator also runs the `code-review` skill on the same range. Before v1.0, also run the `security-review` skill.
