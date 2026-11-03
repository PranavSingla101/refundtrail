# Runbook: reviewing and merging a card (coordinator)

1. **Set the card to `review` on `BOARD.md`.**
2. **Read the Handoff:** what changed, check results, deviations, requests.
3. **Scope check:**
   ```bash
   git diff --stat main...task/T-XXX
   ```
   Every changed file must be under the card's "Owned files". If there are extra files: send the work back, or accept it with a note in `DECISIONS.md`.
4. **Contract check:** `src/refundtrail/contracts.py` must be unchanged (unless the card is T-002 or an approved change).
5. **Code review:** read the diff against the acceptance criteria. For money logic, compare it line by line with `docs/store-policy.md`.
6. **Verify on the branch:**
   ```bash
   git -C ../refundtrail-wt/T-XXX status
   ```
   Then run `make verify` inside the worktree.
7. **Merge** (no fast-forward, so each card's history stays visible):
   ```bash
   git merge --no-ff task/T-XXX -m "merge: T-XXX <title>"
   ```
8. **Verify on main:** `make verify`. If the card touched agent behaviour, also `make eval-smoke JUDGE=local`.
9. **Clean up:** `make task-clean T=T-XXX` (removes the worktree; keeps the branch until the milestone).
10. **Record:**
    - `BOARD.md` → `merged`
    - new decisions → `DECISIONS.md`
    - the card's Concepts → the `learn-concepts.md` build log (private)
11. **Push:** only at the end of the sitting, after ⚠️ user approval.

**If a merge conflicts:** the card overlapped with another card's files. That's a card-writing bug. Resolve it, then add a note to `DECISIONS.md` so future cards split files better.
