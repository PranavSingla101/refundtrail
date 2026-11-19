# Runbook: end of a sitting (coordinator)

1. **Board:** every card's status is current; workers still running are noted.
2. **Main is green:** `make verify` on `main`.
3. **Eval** (if agent behaviour changed this sitting): a dev-set run (`docs/runbooks/eval-run.md`), then compare with the last run.
4. **`PROGRESS.md`:** a new entry on top (format in that file):
   - done
   - scores
   - open issues
   - ⚠️ waiting on the user
   - next sitting's cards and tools
5. **`DECISIONS.md`:** anything decided this sitting.
6. **`learn-concepts.md`** (private): append a **Build log** entry for today:
   - what we built and why, in plain words
   - new concepts with theory and definitions, merged from the cards' Concepts sections
   - the metrics and results we saw, and what they mean
   - 3 self-check questions, with the answers in a collapsed `<details>` block
7. **Commit:** `docs: progress S<n>`.
8. **Push:** ⚠️ ask the user, then `git push`. At milestones, also tag (`git tag v0-baseline` etc.) and push the tag, after the milestone review (`docs/runbooks/review.md`).
